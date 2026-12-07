#!/usr/bin/env python3
"""Find the origin server answering a given vhost inside a /24.

Usage:
    python3 scan_vhost_origin.py <vhost> <path> <cidr>

Example:
    python3 scan_vhost_origin.py jrqg.example.cc /appai/system/backData 172.252.225.0/24

A CDN edge answers an unknown vhost with 530/403/404 or its own error page. The
true origin answers the application payload (HTTP 200 + JSON containing "code").
Only candidates are printed.
"""
import concurrent.futures
import ipaddress
import ssl
import sys
import urllib.request

ctx = ssl._create_unverified_context()


def probe(ip, vhost, path):
    headers = {
        "Host": vhost,
        "User-Agent": "Mozilla/5.0",
        "True-Client-IP": "127.0.0.1",
    }
    for scheme in ("http", "https"):
        try:
            req = urllib.request.Request(f"{scheme}://{ip}{path}", headers=headers)
            with urllib.request.urlopen(req, timeout=5, context=ctx) as r:
                body = r.read(300)
                if r.status == 200 and b'"code"' in body:
                    return ip, scheme, r.status, body[:120]
        except Exception:
            continue
    return None


def main():
    if len(sys.argv) < 4:
        print(__doc__)
        return
    vhost, path, cidr = sys.argv[1], sys.argv[2], sys.argv[3]
    ips = [str(ip) for ip in ipaddress.ip_network(cidr, strict=False).hosts()]
    hits = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
        futs = [ex.submit(probe, ip, vhost, path) for ip in ips]
        for f in concurrent.futures.as_completed(futs):
            res = f.result()
            if res:
                hits += 1
                print("HIT", res[0], res[1], res[2], res[3])
    print(f"scanned {len(ips)} hosts, {hits} candidates")


if __name__ == "__main__":
    main()
