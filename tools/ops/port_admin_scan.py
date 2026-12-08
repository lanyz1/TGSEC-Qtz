#!/usr/bin/env python3
"""端口 / 管理面扫描 — TCP connect 扫端口 + 常见管理面板 HTTP 探测。

纯 stdlib（socket + urllib）。只做 connect 与 GET，不做利用。

用法:
  python3 tools/ops/port_admin_scan.py ports --host 1.2.3.4
  python3 tools/ops/port_admin_scan.py ports --host 1.2.3.4 --ports 22,80,443,8080-8090
  python3 tools/ops/port_admin_scan.py admin --host 1.2.3.4 --port 8080 --case <案卷>
  python3 tools/ops/port_admin_scan.py ports --host 1.2.3.4 --dry-run
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import os
import socket
import time
import urllib.error
import urllib.request

UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36'

TOP_PORTS = [21, 22, 23, 25, 53, 80, 81, 110, 135, 139, 143, 389, 443, 445, 465, 587,
             873, 993, 995, 1080, 1433, 1521, 1723, 2049, 2181, 2375, 2376, 2379, 3000,
             3306, 3389, 4444, 5000, 5432, 5601, 5672, 5900, 5984, 6379, 6443, 7001,
             7002, 8000, 8001, 8008, 8009, 8010, 8042, 8069, 8080, 8081, 8082, 8088,
             8090, 8161, 8180, 8443, 8500, 8848, 8888, 9000, 9001, 9042, 9060, 9090,
             9092, 9200, 9300, 9418, 9999, 10000, 10250, 11211, 15672, 16379, 27017,
             27018, 50000, 50070, 61616]

PORT_FINGERPRINT = {
    21: 'FTP', 22: 'SSH', 23: 'Telnet', 25: 'SMTP', 53: 'DNS', 80: 'HTTP', 443: 'HTTPS',
    445: 'SMB', 1433: 'MSSQL', 1521: 'Oracle', 2375: 'Docker', 2379: 'etcd', 3306: 'MySQL',
    3389: 'RDP', 5432: 'PostgreSQL', 5601: 'Kibana', 5672: 'RabbitMQ', 6379: 'Redis',
    6443: 'K8s', 8000: 'HTTP/Dev', 8080: 'HTTP-Alt', 8443: 'HTTPS-Alt', 8848: 'Nacos',
    9000: 'MinIO/PHP', 9090: 'Prometheus', 9200: 'Elasticsearch', 10250: 'kubelet',
    11211: 'Memcached', 15672: 'RabbitMQ-Mgmt', 27017: 'MongoDB',
}

ADMIN_PATHS = ['/admin', '/login', '/manage', '/console', '/admin/login', '/admin/index',
               '/doc.html', '/swagger-ui.html', '/actuator', '/actuator/env', '/druid',
               '/nacos', '/jenkins', '/grafana', '/kibana', '/phpinfo.php', '/.git/config']


def parse_ports(spec: str) -> list[int]:
    out: list[int] = []
    for part in spec.split(','):
        part = part.strip()
        if not part:
            continue
        if '-' in part:
            a, b = part.split('-', 1)
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def tcp_open(host: str, port: int, timeout: float) -> float | None:
    t0 = time.time()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return time.time() - t0
    except Exception:  # noqa: BLE001
        return None


def write_case(case_dir: str, row: dict) -> None:
    os.makedirs(case_dir, exist_ok=True)
    with open(os.path.join(case_dir, 'ledger.jsonl'), 'a', encoding='utf-8') as f:
        f.write(json.dumps({'type': 'evidence', 'ts': int(time.time()), **row}, ensure_ascii=False) + '\n')


def cmd_ports(a) -> int:
    ports = parse_ports(a.ports) if a.ports else TOP_PORTS
    print('[port] host=%s  %d 个端口  timeout=%.1fs  threads=%d  %s' % (
        a.host, len(ports), a.timeout, a.threads, '*** DRY-RUN ***' if a.dry_run else ''))
    if a.dry_run:
        print('  [dry] 扫 %s: %s%s' % (a.host, ','.join(map(str, ports[:20])),
                                       ' ...' if len(ports) > 20 else ''))
        return 0

    opens: list[tuple[int, float]] = []
    with cf.ThreadPoolExecutor(max_workers=a.threads) as ex:
        futs = {ex.submit(tcp_open, a.host, p, a.timeout): p for p in ports}
        for f in cf.as_completed(futs):
            p = futs[f]
            dt = f.result()
            if dt is not None:
                opens.append((p, dt))
    opens.sort()
    print()
    print('[port] 开放 %d 个' % len(opens))
    for p, dt in opens:
        fp = PORT_FINGERPRINT.get(p, '?')
        print('  %5d  %-16s %6.0fms' % (p, fp, dt * 1000))
        if a.case:
            write_case(a.case, {'kind': 'port', 'host': a.host, 'port': p, 'fp': fp})
    return 0


def fetch(url: str, timeout: float = 8.0) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': '*/*'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(30000).decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return e.code, (e.read(30000).decode('utf-8', 'replace') if e.fp else '')
    except Exception as e:  # noqa: BLE001
        return 0, str(e)[:200]


ADMIN_SIGNS = {
    '/actuator/env': ['propertySources', 'activeProfiles', 'systemProperties'],
    '/actuator': ['_links', 'self'],
    '/druid': ['druid', 'Druid Stat'],
    '/nacos': ['nacos', 'Nacos'],
    '/doc.html': ['knife4j', 'swagger', '文档'],
    '/swagger-ui.html': ['swagger', 'Swagger'],
    '/.git/config': ['[core]', 'repositoryformatversion'],
    '/phpinfo.php': ['PHP Version', 'phpinfo()'],
}


def cmd_admin(a) -> int:
    scheme = 'https' if a.port in (443, 8443) or a.https else 'http'
    base = '%s://%s:%d' % (scheme, a.host, a.port)
    print('[admin] base=%s  paths=%d' % (base, len(ADMIN_PATHS)))
    if a.dry_run:
        for p in ADMIN_PATHS[:5]:
            print('  [dry] GET %s%s' % (base, p))
        return 0

    hits = 0
    for p in ADMIN_PATHS:
        url = base + p
        code, body = fetch(url, a.timeout)
        if code == 0:
            continue
        signs = ADMIN_SIGNS.get(p, [])
        confirmed = any(s in body for s in signs) if signs else False
        if code in (200, 401, 403, 302) or confirmed:
            tag = '*** HIT ***' if confirmed else ''
            print('  %3d  %6dB  %-22s %s' % (code, len(body), p, tag))
            hits += 1
            if a.case:
                write_case(a.case, {'kind': 'admin_surface', 'url': url, 'status': code,
                                    'confirmed': confirmed, 'excerpt': body[:200]})
    print()
    print('[admin] 命中 %d 条' % hits)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description='端口 / 管理面扫描')
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('ports')
    p.add_argument('--host', required=True)
    p.add_argument('--ports', help='如 22,80,8080-8090（默认 %d 个常见端口）' % len(TOP_PORTS))
    p.add_argument('--timeout', type=float, default=2.0)
    p.add_argument('--threads', type=int, default=64)
    p.add_argument('--case', help='案卷目录')
    p.add_argument('--dry-run', action='store_true')
    p.set_defaults(func=cmd_ports)
    p = sub.add_parser('admin')
    p.add_argument('--host', required=True)
    p.add_argument('--port', type=int, default=80)
    p.add_argument('--https', action='store_true')
    p.add_argument('--timeout', type=float, default=8.0)
    p.add_argument('--case', help='案卷目录')
    p.add_argument('--dry-run', action='store_true')
    p.set_defaults(func=cmd_admin)
    a = ap.parse_args()
    return a.func(a)


if __name__ == '__main__':
    raise SystemExit(main())
