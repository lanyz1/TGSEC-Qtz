#!/usr/bin/env python3
"""子域枚举 — crt.sh 证书透明度 + DNS 字典 + 泛解析识别。

纯 stdlib（urllib + socket）。只做 DNS 查询。

用法:
  python3 tools/ops/test_subdomain_enum.py enum --domain example.com
  python3 tools/ops/test_subdomain_enum.py enum --domain example.com --wordlist /root/sub.txt
  python3 tools/ops/test_subdomain_enum.py enum --domain example.com --no-crt --threads 30
  python3 tools/ops/test_subdomain_enum.py enum --domain example.com --case <案卷>
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import os
import random
import socket
import string
import time
import urllib.parse
import urllib.request

UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36'

WORDS = """www mail smtp pop imap webmail api app m mobile wap admin manage manager console
dev test uat stage staging pre prod production beta alpha demo sandbox lab
git svn gitlab github gitea jenkins ci cd build deploy release
db mysql mssql postgres pgsql oracle redis mongo mongodb es elastic search
ns ns1 ns2 dns dns1 dns2 mx mx1 mx2 txt cdn static assets img image images file files
download upload up backup bak old new vpn vpn1 vpn2 sso auth login oauth idp cas
oa erp crm hr finance fin pay payment trade order shop store mall
log logs monitor mon grafana prometheus kibana zabbix nagios
k8s kube kubeadm docker registry harbor
intranet internal office office365 exchange mail1 mail2 remote rdp
forum bbs blog news wiki docs help support service kf
portal gateway proxy lb nginx apache web web1 web2
wiki confluence jira gitbook docs api1 api2 open devapi testapi""".split()

VENDOR_CNAME = {
    'aliyun': ['aliyuncs.com', 'w.kunlunaq.com'],
    'tencent': ['myqcloud.com', 'qcloud.com'],
    'aws': ['.amazonaws.com', 'cloudfront.net', 'elb.amazonaws.com'],
    'cloudflare': ['.cloudflare.net', 'cloudflare.com'],
    'fastly': ['fastly.net'],
    'azure': ['azurewebsites.net', 'cloudapp.azure.com', 'trafficmanager.net'],
    'github': ['github.io'],
}


def resolve(host: str) -> str | None:
    try:
        return socket.gethostbyname(host)
    except Exception:  # noqa: BLE001
        return None


def crt_sh(domain: str, timeout: float = 25.0) -> list[str]:
    url = 'https://crt.sh/?q=%25.%s&output=json' % urllib.parse.quote(domain)
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read(8 * 1024 * 1024).decode('utf-8', 'replace') or '[]')
    except Exception as e:  # noqa: BLE001
        print('[sub] crt.sh 失败: %s' % str(e)[:100])
        return []
    names = set()
    for row in data:
        for n in str(row.get('name_value', '')).split('\n'):
            n = n.strip().lower().lstrip('*.')
            if n.endswith('.' + domain) or n == domain:
                names.add(n)
    return sorted(names)


def write_case(case_dir: str, row: dict) -> None:
    os.makedirs(case_dir, exist_ok=True)
    with open(os.path.join(case_dir, 'ledger.jsonl'), 'a', encoding='utf-8') as f:
        f.write(json.dumps({'type': 'evidence', 'ts': int(time.time()), **row}, ensure_ascii=False) + '\n')


def cmd_enum(a) -> int:
    domain = a.domain.strip().lower().lstrip('http://').lstrip('https://').split('/')[0]
    print('[sub] domain=%s  crt=%s  words=%d  threads=%d  %s' % (
        domain, not a.no_crt, len(WORDS), a.threads, '*** DRY-RUN ***' if a.dry_run else ''))

    if a.dry_run:
        print('  [dry] GET https://crt.sh/?q=%%.%s&output=json' % domain)
        for w in WORDS[:6]:
            print('  [dry] DNS %s.%s' % (w, domain))
        return 0

    # 泛解析检测
    rnd = ''.join(random.choices(string.ascii_lowercase, k=12)) + '.' + domain
    wildcard_ip = resolve(rnd)
    if wildcard_ip:
        print('[sub] *** 泛解析 detected → 随机子域解析到 %s，后续需按 IP 去重过滤' % wildcard_ip)
    else:
        print('[sub] 无泛解析')

    cands: set[str] = set()
    if not a.no_crt:
        t0 = time.time()
        got = crt_sh(domain, a.timeout)
        print('[sub] crt.sh → %d 个子域  %.1fs' % (len(got), time.time() - t0))
        cands.update(got)

    words = WORDS
    if a.wordlist:
        with open(a.wordlist, encoding='utf-8', errors='ignore') as f:
            words = [x.strip() for x in f if x.strip()]
    for w in words:
        cands.add('%s.%s' % (w, domain))

    print('[sub] 待解析 %d 个' % len(cands))
    live: list[tuple[str, str]] = []
    with cf.ThreadPoolExecutor(max_workers=a.threads) as ex:
        futs = {ex.submit(resolve, h): h for h in cands}
        for f in cf.as_completed(futs):
            h = futs[f]
            ip = f.result()
            if ip and not (wildcard_ip and ip == wildcard_ip):
                live.append((h, ip))

    live.sort(key=lambda x: (len(x[0].split('.')), x[0]))
    print()
    print('[sub] 存活 %d 个' % len(live))
    ip_map: dict[str, list[str]] = {}
    for h, ip in live:
        ip_map.setdefault(ip, []).append(h)
        print('  %-40s %s' % (h, ip))
        if a.case:
            write_case(a.case, {'kind': 'subdomain', 'host': h, 'ip': ip})

    print()
    print('[sub] IP 聚合（旁站线索）:')
    for ip, hosts in sorted(ip_map.items(), key=lambda kv: -len(kv[1]))[:10]:
        print('  %-16s %d 个: %s' % (ip, len(hosts), ', '.join(h.split('.')[0] for h in hosts[:6])))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description='子域枚举（crt.sh + DNS）')
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('enum')
    p.add_argument('--domain', required=True)
    p.add_argument('--wordlist')
    p.add_argument('--no-crt', action='store_true')
    p.add_argument('--threads', type=int, default=32)
    p.add_argument('--timeout', type=float, default=25.0)
    p.add_argument('--case', help='案卷目录')
    p.add_argument('--dry-run', action='store_true')
    p.set_defaults(func=cmd_enum)
    a = ap.parse_args()
    return a.func(a)


if __name__ == '__main__':
    raise SystemExit(main())
