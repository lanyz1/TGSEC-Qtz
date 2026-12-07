#!/usr/bin/env python3
"""Decide whether a host is dead, or just blocking YOU / your egress class.

Usage:
    python3 host_vs_blocked.py <DIST_IP>:8443 [--proxy http://ip:port]

Why: `000` / 'Network is unreachable' from your own box proves nothing about the
host. This asks third-party vantage points first, so a live host is never written
up as a dead end, and a geo-keyed block is never mistaken for a closed port.

Exit codes: 0 = host reachable from outside, 2 = host really down everywhere,
            3 = inconclusive (no usable node answers).
"""
import argparse
import socket
import sys
import time

import requests

CHK = "https://check-host.net"
HDR = {"Accept": "application/json", "User-Agent": "Mozilla/5.0"}


def local_probe(host: str, port: int, proxy: str | None) -> str:
    proxies = {"http": proxy, "https": proxy} if proxy else None
    try:
        s = socket.create_connection((host, port), timeout=6)
        s.close()
        return "local: TCP open"
    except OSError as exc:
        pass
    if proxy:
        try:
            requests.get(f"https://{host}:{port}/", proxies=proxies, timeout=10,
                         verify=False, headers={"User-Agent": "Mozilla/5.0"})
            return "local: reachable via proxy"
        except Exception as exc:  # noqa: BLE001
            return f"local: unreachable ({str(exc)[:60]})"
    return "local: unreachable"


def remote_probe(host: str, port: int) -> tuple[int, int]:
    r = requests.post(f"{CHK}/check-tcp",
                      params={"host": f"{host}:{port}", "max_nodes": 15},
                      headers=HDR, timeout=30)
    r.raise_for_status()
    rid = r.json()["request_id"]
    time.sleep(20)
    res = requests.get(f"{CHK}/check-result/{rid}", headers=HDR, timeout=30).json()
    ok = fail = 0
    for node, out in res.items():
        if not out:
            continue
        v = out[0] if isinstance(out, list) else out
        if not isinstance(v, dict):
            continue
        if v.get("error"):
            fail += 1
            print(f"  {node:28} refused/err {str(v['error'])[:40]}")
        else:
            ok += 1
            print(f"  {node:28} open {v.get('time')}s")
    return ok, fail


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("target", help="host:port")
    ap.add_argument("--proxy", default=None, help="optional http proxy to also test")
    args = ap.parse_args()
    host, _, port_s = args.target.partition(":")
    port = int(port_s or 443)

    print(f"== {host}:{port} ==")
    print(local_probe(host, port, args.proxy))

    try:
        ok, fail = remote_probe(host, port)
    except Exception as exc:  # noqa: BLE001
        print(f"check-host unavailable: {str(exc)[:70]}")
        print("VERDICT: inconclusive (retry later, do NOT record as dead)")
        return 3

    print(f"remote: open={ok} refused={fail}")
    if ok and not fail:
        print("VERDICT: host ALIVE - the block is source-specific (you / your egress class)")
        print("  next: change the egress CLASS (country), not just the IP of the same class")
        return 0
    if ok and fail:
        print("VERDICT: host ALIVE but partially filtered (per-source filtering)")
        return 0
    if fail and not ok:
        print("VERDICT: host appears DOWN everywhere")
        return 2
    print("VERDICT: inconclusive (no node reported)")
    return 3


if __name__ == "__main__":
    sys.exit(main())
