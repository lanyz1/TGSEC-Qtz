#!/usr/bin/env python3
"""多租户农场实例地图：扫一段 CIDR 的同端口，抠 window.siteCode /
highDefenseApi / __BASE_URL_LIST__ / accountAuthDomain，判每台是哪个盘。

用法:
    python3 fleet_sitemap.py 154.38.99.0/24 8088
    python3 fleet_sitemap.py 200.222.224.0/23 443,8090

只做 TCP + HTTPS GET，不登录、不发任何凭据。
注意：农场端口多为 TLS-only，用 http:// 探会得到 Empty reply 的假死信号。
"""
import re
import socket
import sys
import ipaddress
import concurrent.futures as cf

import requests

requests.packages.urllib3.disable_warnings()

PAT = {
    "site": re.compile(r'window\.siteCode\s*=\s*"([^"]+)"'),
    "highDef": re.compile(r'window\.highDefenseApi\s*=\s*"([^"]+)"'),
    "base": re.compile(r'window\.__BASE_URL_LIST__\s*=\s*\[([^\]]*)\]'),
    "auth": re.compile(r'window\.accountAuthDomain\s*=\s*"([^"]+)"'),
}


def tcp_open(ip, port, timeout=3):
    s = socket.socket()
    s.settimeout(timeout)
    try:
        s.connect((ip, port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def fingerprint(ip, port):
    if not tcp_open(ip, port):
        return None
    try:
        r = requests.get("https://%s:%d/" % (ip, port), verify=False, timeout=8)
        body = r.text or ""
    except Exception as exc:  # noqa: BLE001
        return (ip, port, "tls_err:%s" % type(exc).__name__, "-", "-", "-", "-", 0)
    vals = []
    for key in ("site", "highDef", "base", "auth"):
        m = PAT[key].search(body)
        vals.append(m.group(1).replace("\\/", "/") if m else "-")
    return (ip, port, str(r.status_code), vals[0], vals[1], vals[2][:90], vals[3], len(body))


def main():
    cidr = sys.argv[1] if len(sys.argv) > 1 else "154.38.99.0/24"
    ports = [int(p) for p in (sys.argv[2] if len(sys.argv) > 2 else "8088").split(",")]
    net = ipaddress.ip_network(cidr, strict=False)
    jobs = [(str(ip), port) for ip in net.hosts() for port in ports]
    print("# cidr=%s ports=%s hosts=%d" % (cidr, ports, len(net.hosts())), flush=True)
    print("%-16s %-5s %-8s %-5s %-34s %-16s %s" % (
        "IP", "PORT", "HTTP", "SITE", "HIGH_DEFENSE_API", "AUTH_DOM", "BASE_URL_LIST"), flush=True)
    with cf.ThreadPoolExecutor(32) as ex:
        for row in ex.map(lambda a: fingerprint(*a), jobs):
            if row is None:
                continue
            ip, port, status, site, highdef, base, auth, _n = row
            print("%-16s %-5d %-8s %-5s %-34s %-16s %s" % (ip, port, status, site, highdef, auth, base), flush=True)


if __name__ == "__main__":
    main()
