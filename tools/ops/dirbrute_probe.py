#!/usr/bin/env python3
"""目录爆破探针 — 内置小字典 + 状态码/长度判定 + 并发。

纯 stdlib（threading + urllib）。只 GET/HEAD，不写目标。

用法:
  python3 tools/ops/dirbrute_probe.py scan --base https://授权站 --case <案卷>
  python3 tools/ops/dirbrute_probe.py scan --base https://授权站 --ext php,asp,html
  python3 tools/ops/dirbrute_probe.py scan --base https://授权站 --wordlist /root/list.txt --threads 20
  python3 tools/ops/dirbrute_probe.py scan --base https://授权站 --dry-run

判定:
  200 + 长度与基线不同 → 真页面
  301/302             → 重定向（记 Location）
  401                 → 有认证（有价值）
  403                 → 存在但禁访（有价值）
  404                 → 忽略
"""
from __future__ import annotations

import argparse
import json
import os
import queue
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36'

WORDLIST = """admin administrator login logout dashboard console manage manager panel
api api/v1 api/v2 api/v3 api/admin api/internal rest graphql swagger swagger-ui.html
swagger-ui doc.html knife4j v2/api-docs v3/api-docs openapi.json api-docs actuator
actuator/env actuator/health actuator/info actuator/heapdump actuator/mappings
backup backups bak old temp tmp test dev debug staging beta upload uploads file files
download downloads export exportData import data db database dump sql mysql redis
config configuration config.php config.json config.yaml appsettings.json .env .git
.git/config .svn .DS_Store .htaccess .htpasswd web.config phpinfo.php info.php test.php
admin.php admin/index.php admin/login.php login.php user.php index.php index.html
server-status server-info status health metrics prometheus console/login
wp-admin wp-login.php wp-config.php xmlrpc.php .well-known robots.txt sitemap.xml
crossdomain.xml static assets js css img images fonts media public private internal
user users account accounts member members order orders pay payment trade admin/#/
error log logs access.log error.log debug.log trace.axd elmah.axd webdav
jenkins grafana kibana nacos druid easymon hystrix monitor""".split()

STATUS_KEEP = {200, 201, 204, 301, 302, 307, 308, 401, 403}


def fetch(url: str, timeout: float = 8.0) -> tuple[int, int, str]:
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': '*/*'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read(65536)
            return r.status, len(body), r.headers.get('Location', '')
    except urllib.error.HTTPError as e:
        return e.code, 0, e.headers.get('Location', '') if e.headers else ''
    except Exception:  # noqa: BLE001
        return 0, 0, ''


def write_case(case_dir: str, row: dict) -> None:
    os.makedirs(case_dir, exist_ok=True)
    with open(os.path.join(case_dir, 'ledger.jsonl'), 'a', encoding='utf-8') as f:
        f.write(json.dumps({'type': 'evidence', 'ts': int(time.time()), **row}, ensure_ascii=False) + '\n')


def cmd_scan(a) -> int:
    base = a.base.rstrip('/')
    words = list(WORDLIST)
    if a.wordlist:
        with open(a.wordlist, encoding='utf-8', errors='ignore') as f:
            words = [x.rstrip('\n') for x in f if x.strip()]
    paths = list(words)
    if a.ext:
        for w in list(words)[:60]:
            for e in a.ext.split(','):
                paths.append('%s.%s' % (w, e.strip()))

    print('[dir] base=%s  paths=%d  threads=%d  %s' % (
        base, len(paths), a.threads, '*** DRY-RUN ***' if a.dry_run else ''))

    if a.dry_run:
        for p in paths[:8]:
            print('  [dry] GET %s/%s' % (base, p))
        print('  [dry] 总 %d 条' % len(paths))
        return 0

    # 基线：打一个不存在的随机路径
    code0, len0, _ = fetch('%s/%s' % (base, 'zz_no_such_%d' % int(time.time())), a.timeout)
    print('[dir] 基线 404 → %d（长度 %d）' % (code0, len0))

    q: queue.Queue = queue.Queue()
    for p in paths:
        q.put(p)
    results: list[dict] = []
    lock = threading.Lock()

    def worker() -> None:
        while True:
            try:
                p = q.get_nowait()
            except queue.Empty:
                return
            url = '%s/%s' % (base, p.lstrip('/'))
            code, ln, loc = fetch(url, a.timeout)
            if code in STATUS_KEEP and not (code == 200 and ln == len0 and len0 > 0):
                with lock:
                    results.append({'path': p, 'status': code, 'len': ln, 'loc': loc})
            q.task_done()

    ts = [threading.Thread(target=worker, daemon=True) for _ in range(a.threads)]
    [t.start() for t in ts]
    [t.join() for t in ts]

    results.sort(key=lambda r: (r['status'], -r['len']))
    print()
    print('[dir] 命中 %d 条' % len(results))
    for r in results:
        extra = ('  → %s' % r['loc'][:60]) if r['loc'] else ''
        print('  %3d  %6dB  /%s%s' % (r['status'], r['len'], r['path'], extra))
        if a.case:
            write_case(a.case, {'kind': 'dirbrute', 'url': '%s/%s' % (base, r['path']), **r})
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description='目录爆破探针')
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('scan')
    p.add_argument('--base', required=True, help='目标根 URL')
    p.add_argument('--wordlist', help='自定义字典（默认内置 %d 条）' % len(WORDLIST))
    p.add_argument('--ext', help='额外加扩展名，如 php,asp,html')
    p.add_argument('--threads', type=int, default=12)
    p.add_argument('--timeout', type=float, default=8.0)
    p.add_argument('--case', help='案卷目录')
    p.add_argument('--dry-run', action='store_true')
    p.set_defaults(func=cmd_scan)
    a = ap.parse_args()
    return a.func(a)


if __name__ == '__main__':
    raise SystemExit(main())
