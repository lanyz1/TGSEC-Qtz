#!/usr/bin/env python3
"""Redis 未授权探针 — PING / INFO / CONFIG GET / KEYS 最小只读探测。

纯 stdlib（socket 手搓 RESP）。只读，不写 key、不执行 CONFIG SET / SLAVEOF / MODULE。

用法:
  python3 tools/ops/redis_unauth_probe.py check --host 1.2.3.4 --port 6379
  python3 tools/ops/redis_unauth_probe.py check --host 1.2.3.4 --password 'xxx'
  python3 tools/ops/redis_unauth_probe.py check --host 1.2.3.4 --dry-run
  python3 tools/ops/redis_unauth_probe.py check --host 1.2.3.4 --keys-limit 50 --case <案卷>

判定:
  +PONG                  → 未授权（可读可写）
  -NOAUTH                → 有密码但连上了（弱口令可试）
  -DENIED / -ERR         → 命令被禁（部分未授权）
  连接超时/拒绝          → 端口不通
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import time

DANGER_CMDS = {'CONFIG SET', 'SLAVEOF', 'REPLICAOF', 'MODULE LOAD', 'FLUSHALL', 'FLUSHDB',
               'DEBUG', 'SHUTDOWN', 'SCRIPT', 'CLIENT KILL'}


def send(host: str, port: int, payload: bytes, timeout: float) -> bytes:
    with socket.create_connection((host, port), timeout=timeout) as s:
        s.sendall(payload)
        s.settimeout(timeout)
        chunks = []
        try:
            while True:
                b = s.recv(65536)
                if not b:
                    break
                chunks.append(b)
                if len(b) < 65536:
                    break
        except socket.timeout:
            pass
        return b''.join(chunks)


def resp(*args: str) -> bytes:
    out = ('*%d\r\n' % len(args)).encode()
    for a in args:
        out += ('$%d\r\n%s\r\n' % (len(a.encode()), a)).encode()
    return out


def write_case(case_dir: str, row: dict) -> None:
    os.makedirs(case_dir, exist_ok=True)
    with open(os.path.join(case_dir, 'ledger.jsonl'), 'a', encoding='utf-8') as f:
        f.write(json.dumps({'type': 'evidence', 'ts': int(time.time()), **row}, ensure_ascii=False) + '\n')


def cmd_check(a) -> int:
    host, port = a.host, a.port
    print('[redis] %s:%d  timeout=%.1fs  %s' % (host, port, a.timeout,
                                                '*** DRY-RUN ***' if a.dry_run else ''))
    if a.dry_run:
        print('  [dry] PING')
        print('  [dry] INFO server')
        print('  [dry] CONFIG GET dir / dbfilename')
        if a.keys_limit:
            print('  [dry] KEYS *  (limit=%d)' % a.keys_limit)
        return 0

    auth = b''
    if a.password:
        auth = resp('AUTH', a.password)

    try:
        r = send(host, port, auth + resp('PING'), a.timeout)
    except Exception as e:  # noqa: BLE001
        print('[redis] 连接失败: %s' % str(e)[:120])
        return 1

    txt = r.decode('utf-8', 'replace')
    print('[redis] PING → %s' % txt.strip()[:80].replace('\r\n', ' | '))

    unauth = '+PONG' in txt
    noauth = 'NOAUTH' in txt.upper()
    if noauth:
        print('[redis] 有密码保护（NOAUTH）→ 弱口令可试（见 unauth-middleware 卡）')
    if not unauth:
        print('[redis] 未拿到 PONG，后续命令大概率被拒')
        return 1

    findings = {'unauth': True, 'info': {}, 'config': {}}

    # INFO server
    r = send(host, port, auth + resp('INFO', 'server'), a.timeout)
    info = r.decode('utf-8', 'replace')
    for line in info.splitlines():
        if ':' in line and not line.startswith('#'):
            k, v = line.split(':', 1)
            if k in ('redis_version', 'os', 'arch_bits', 'process_id', 'tcp_port',
                     'uptime_in_seconds', 'executable', 'config_file', 'run_id'):
                findings['info'][k] = v.strip()
    print('[redis] INFO server:')
    for k, v in findings['info'].items():
        print('        %-20s %s' % (k, v))

    # CONFIG GET（只读）
    for k in ('dir', 'dbfilename', 'requirepass', 'maxmemory'):
        r = send(host, port, auth + resp('CONFIG', 'GET', k), a.timeout)
        t = r.decode('utf-8', 'replace')
        if '-ERR' in t or '-DENIED' in t:
            print('[redis] CONFIG GET %-10s → 被禁' % k)
            continue
        # 解析 *2\r\n$3\r\ndir\r\n$N\r\nVALUE
        parts = [x for x in t.split('\r\n') if x and not x.startswith('*') and not x.startswith('$')]
        val = parts[1] if len(parts) >= 2 else ''
        findings['config'][k] = val
        if k == 'requirepass':
            val = '*** 非空 ***' if val else '（空）'
        print('[redis] CONFIG GET %-10s → %s' % (k, val[:90]))

    # 数据库规模
    r = send(host, port, auth + resp('DBSIZE'), a.timeout)
    t = r.decode('utf-8', 'replace').strip()
    if t.startswith(':'):
        print('[redis] DBSIZE → %s keys' % t[1:])
        findings['dbsize'] = int(t[1:] or 0)

    # KEYS 抽样
    if a.keys_limit:
        r = send(host, port, auth + resp('KEYS', a.key_pattern), a.timeout)
        keys = [x for x in r.decode('utf-8', 'replace').split('\r\n')
                if x and not x.startswith('*') and not x.startswith('$')]
        print('[redis] KEYS %s → %d 个（显示 %d）' % (a.key_pattern, len(keys), min(len(keys), a.keys_limit)))
        for k in keys[: a.keys_limit]:
            print('        %s' % k[:100])
        findings['keys_sample'] = keys[: a.keys_limit]

    print()
    print('[redis] 结论: 未授权可读%s' % ('可写（PING 通即能写）' if unauth else ''))
    print('[redis] 下一步（写操作需授权+案卷）:')
    print('        config set dir /root/.ssh  && config set dbfilename authorized_keys')
    print('        config set dir /var/spool/cron  && config set dbfilename root')
    print('        （上述命令会改目标状态，只在案卷允许时执行）')
    if a.case:
        write_case(a.case, {'kind': 'redis_unauth', 'host': host, 'port': port, **findings})
        print('[redis] 已写 %s/ledger.jsonl' % a.case)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description='Redis 未授权探针（只读）')
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('check')
    p.add_argument('--host', required=True)
    p.add_argument('--port', type=int, default=6379)
    p.add_argument('--password', help='有密码时试这个')
    p.add_argument('--timeout', type=float, default=6.0)
    p.add_argument('--keys-limit', type=int, default=0, help='>0 时跑 KEYS * 并显示前 N 个')
    p.add_argument('--key-pattern', default='*')
    p.add_argument('--case', help='案卷目录')
    p.add_argument('--dry-run', action='store_true')
    p.set_defaults(func=cmd_check)
    a = ap.parse_args()
    return a.func(a)


if __name__ == '__main__':
    raise SystemExit(main())
