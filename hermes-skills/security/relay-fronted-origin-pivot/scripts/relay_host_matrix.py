#!/usr/bin/env python3
"""Probe a relay/CDN IP across web ports with candidate Host headers.

Usage:
    python3 relay_host_matrix.py <relay-ip> <host1> [host2 ...] [port ...]

For each port it takes a bare-IP request as the baseline, then repeats the
request with each Host header. Any (status, size) that differs from the
baseline is flagged as a candidate vhost/origin hit (a proxy 400 whose body
length tracks the Host also differs, so eyeball the status too).

Example:
    python3 relay_host_matrix.py 140.150.28.120 api.target.com admin.target.com 8080 8888 9000
"""
import sys

import requests
import urllib3

urllib3.disable_warnings()

DEFAULT_PORTS = [8080, 8888, 9000, 10000]


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    ip = sys.argv[1]
    hosts = [a for a in sys.argv[2:] if not a.isdigit()]
    ports = [int(a) for a in sys.argv[2:] if a.isdigit()] or DEFAULT_PORTS
    if not hosts:
        print("need at least one hostname")
        return 2

    for port in ports:
        url = f"http://{ip}:{port}/"
        try:
            base = requests.get(url, timeout=6, verify=False, allow_redirects=False)
        except Exception as exc:
            print(f"## port {port}: baseline failed ({type(exc).__name__})")
            continue
        baseline = (base.status_code, len(base.content))
        print(f"## port {port} baseline {baseline[0]} {baseline[1]}B")
        for host in hosts:
            try:
                r = requests.get(
                    url,
                    headers={"Host": host},
                    timeout=6,
                    verify=False,
                    allow_redirects=False,
                )
            except Exception as exc:
                print(f"   ERR  {host} {type(exc).__name__}")
                continue
            key = (r.status_code, len(r.content))
            flag = "  <== differs" if key != baseline else ""
            print(f"   {r.status_code} {len(r.content)}B {host}{flag}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
