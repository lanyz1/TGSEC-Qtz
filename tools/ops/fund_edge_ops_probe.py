#!/usr/bin/env python3
"""资金面边缘探针 — doctor / matrix / wallet-swap / cors 四子命令。

纯 stdlib。wallet-swap 会查别人钱包余额（只读，不改状态）；其余全只读。

用法:
  python3 tools/ops/fund_edge_ops_probe.py doctor --base https://授权会员站 --token '<JWT>'
  python3 tools/ops/fund_edge_ops_probe.py matrix --base https://授权会员站 --token '<JWT>'
  python3 tools/ops/fund_edge_ops_probe.py wallet-swap --base https://授权 --token '<JWT>' --wallet-id 999 --self-id 10086
  python3 tools/ops/fund_edge_ops_probe.py cors --base https://授权 --token '<JWT>' --origin https://evil.example
  python3 tools/ops/fund_edge_ops_probe.py doctor --base https://授权 --dry-run
"""
from __future__ import annotations

import argparse
import json
import os
import time
import urllib.error
import urllib.request

UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36'

FUND_PATHS = [
    '/api/wallet/info', '/api/wallet/balance', '/api/user/wallet', '/api/user/balance',
    '/api/member/wallet', '/api/account/balance', '/api/fund/balance',
    '/api/recharge/config', '/api/recharge/channels', '/api/deposit/channels',
    '/api/pay/channels', '/api/withdraw/config', '/api/withdraw/bank/list',
    '/api/user/bank/list', '/api/wallet/transactions', '/api/wallet/log',
    '/api/fund/flow', '/api/order/list', '/api/withdraw/list', '/api/recharge/list',
    '/api/user/realname', '/api/user/kyc', '/api/user/info', '/api/user/profile',
]


def req(url: str, token: str = '', method: str = 'GET', payload: dict | None = None,
        origin: str = '', timeout: float = 10.0) -> tuple[int, dict, str]:
    h = {'User-Agent': UA, 'Accept': 'application/json'}
    if token:
        h['Authorization'] = 'Bearer ' + token
    data = None
    if payload is not None:
        data = json.dumps(payload).encode()
        h['Content-Type'] = 'application/json'
        method = 'POST'
    if origin:
        h['Origin'] = origin
    r = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, dict(resp.headers), resp.read(65536).decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers) if e.headers else {}, (e.read(65536).decode('utf-8', 'replace') if e.fp else '')
    except Exception as e:  # noqa: BLE001
        return 0, {}, str(e)[:200]


def write_case(case_dir: str, row: dict) -> None:
    os.makedirs(case_dir, exist_ok=True)
    with open(os.path.join(case_dir, 'ledger.jsonl'), 'a', encoding='utf-8') as f:
        f.write(json.dumps({'type': 'evidence', 'ts': int(time.time()), **row}, ensure_ascii=False) + '\n')


def cmd_doctor(a) -> int:
    base = a.base.rstrip('/')
    print('[fund] doctor  base=%s  token=%s  %s' % (
        base, '有' if a.token else '无', '*** DRY-RUN ***' if a.dry_run else ''))
    if a.dry_run:
        for p in FUND_PATHS[:8]:
            print('  [dry] %s%s' % (base, p))
        print('  [dry] 共 %d 条' % len(FUND_PATHS))
        return 0

    live = []
    for p in FUND_PATHS:
        code, hdr, body = req(base + p, a.token, timeout=a.timeout)
        if code in (200, 201, 204, 401, 403):
            tag = ''
            if code in (200, 201, 204) and ('balance' in body.lower() or 'wallet' in body.lower()):
                tag = ' *** 有资金字段 ***'
            print('  %3d  %6dB  %s%s' % (code, len(body), p, tag))
            live.append({'path': p, 'status': code, 'len': len(body), 'tag': tag.strip()})
            if a.case:
                write_case(a.case, {'kind': 'fund_doctor', 'url': base + p,
                                    'status': code, 'excerpt': body[:200]})
    print()
    print('[fund] 存活 %d / %d' % (len(live), len(FUND_PATHS)))
    return 0


def cmd_matrix(a) -> int:
    base = a.base.rstrip('/')
    print('[fund] matrix  base=%s  %s' % (base, '*** DRY-RUN ***' if a.dry_run else ''))
    if a.dry_run:
        print('  [dry] 每个端点跑 无token / 有token 两遍，比对状态码')
        return 0

    rows = []
    for p in FUND_PATHS:
        c0, _, b0 = req(base + p, '', timeout=a.timeout)
        c1, _, b1 = req(base + p, a.token, timeout=a.timeout)
        leak = c1 in (200, 201) and c0 in (200, 201) and b0 == b1
        diff = (c0 != c1)
        mark = ' *** 无鉴权即可读 ***' if (c0 in (200, 201) and b0 and 'login' not in b0.lower()) else ''
        print('  %-32s 无token=%3d 有token=%3d%s%s' % (p, c0, c1, ' [diff]' if diff else '', mark))
        rows.append({'path': p, 'anon': c0, 'auth': c1, 'same_body': leak, 'mark': mark.strip()})
        if a.case and mark:
            write_case(a.case, {'kind': 'fund_matrix', 'url': base + p, 'anon': c0, 'auth': c1})
    return 0


def cmd_wallet_swap(a) -> int:
    base = a.base.rstrip('/')
    print('[fund] wallet-swap  self=%s → target=%s  %s' % (
        a.self_id, a.wallet_id, '*** DRY-RUN ***' if a.dry_run else ''))
    paths = ['/api/wallet/info?walletId=%s', '/api/wallet/balance?walletId=%s',
             '/api/wallet/detail?id=%s', '/api/user/wallet?wid=%s']
    if a.dry_run:
        for p in paths:
            print('  [dry] GET %s%s' % (base, p % a.wallet_id))
        return 0

    for p in paths:
        code, _, body = req(base + (p % a.wallet_id), a.token, timeout=a.timeout)
        if code not in (200, 201):
            continue
        # 判定：返回体里出现非本人标识 → 越权
        other = (a.self_id and a.self_id not in body) or ('balance' in body.lower())
        print('  %3d  %s%s' % (code, p.split('?')[0], '  *** 返余额 ***' if other else ''))
        print('      %s' % body[:200].replace('\n', ' '))
        if a.case:
            write_case(a.case, {'kind': 'fund_wallet_swap', 'url': base + (p % a.wallet_id),
                                'status': code, 'bal_visible': other, 'excerpt': body[:300]})
    return 0


def cmd_cors(a) -> int:
    base = a.base.rstrip('/')
    print('[fund] cors  origin=%s  %s' % (a.origin, '*** DRY-RUN ***' if a.dry_run else ''))
    if a.dry_run:
        print('  [dry] GET %s/api/wallet/info  Origin: %s' % (base, a.origin))
        return 0

    p = a.path or '/api/wallet/info'
    code, hdr, body = req(base + p, a.token, origin=a.origin, timeout=a.timeout)
    acao = hdr.get('Access-Control-Allow-Origin', '')
    acac = hdr.get('Access-Control-Allow-Credentials', '')
    print('  %3d  ACAO=%r  ACAC=%r' % (code, acao, acac))
    if acao in (a.origin, '*') and acac.lower() == 'true':
        print('[fund] *** CORS 反射 + 携带凭据 → 可跨站读资金数据 ***')
        if a.case:
            write_case(a.case, {'kind': 'fund_cors', 'url': base + p, 'acao': acao, 'acac': acac})
        return 0
    print('[fund] CORS 未反射或未带凭据')
    return 1


def main() -> int:
    ap = argparse.ArgumentParser(description='资金面边缘探针')
    sub = ap.add_subparsers(dest='cmd', required=True)

    def common(p):
        p.add_argument('--base', required=True)
        p.add_argument('--token', default='')
        p.add_argument('--timeout', type=float, default=10.0)
        p.add_argument('--case', help='案卷目录')
        p.add_argument('--dry-run', action='store_true')

    p = sub.add_parser('doctor', help='资金端点存活扫描')
    common(p); p.set_defaults(func=cmd_doctor)
    p = sub.add_parser('matrix', help='鉴权矩阵（无token/有token 比对）')
    common(p); p.set_defaults(func=cmd_matrix)
    p = sub.add_parser('wallet-swap', help='walletId 旁路')
    common(p)
    p.add_argument('--wallet-id', required=True)
    p.add_argument('--self-id', default='')
    p.set_defaults(func=cmd_wallet_swap)
    p = sub.add_parser('cors', help='资金面 CORS 检查')
    common(p)
    p.add_argument('--origin', default='https://evil.example')
    p.add_argument('--path', default='/api/wallet/info')
    p.set_defaults(func=cmd_cors)

    a = ap.parse_args()
    return a.func(a)


if __name__ == '__main__':
    raise SystemExit(main())
