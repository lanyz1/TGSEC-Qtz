#!/usr/bin/env python3
"""Benchmark a proxy list against one URL and print the fastest working proxies.

Usage:
    python3 proxy_benchmark.py <proxy_file> <url> [timeout_seconds]

Proxy file lines: http://host:port, https://host:port, socks5://host:port,
 socks5h://host:port. Blank lines and leading # comments are ignored.
Output: one line per usable proxy, sorted by elapsed time:
    <seconds>s <status> <proxy>
Usable = an HTTP response was received (any status).
"""
import sys
import time
import concurrent.futures as cf

import requests
import urllib3

urllib3.disable_warnings()


def test(proxy: str, url: str, timeout: float):
    start = time.time()
    try:
        resp = requests.get(
            url,
            proxies={"http": proxy, "https": proxy},
            verify=False,
            timeout=timeout,
            allow_redirects=False,
        )
        return (round(time.time() - start, 2), proxy, resp.status_code)
    except Exception:
        return None


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    path, url = sys.argv[1], sys.argv[2]
    timeout = float(sys.argv[3]) if len(sys.argv) > 3 else 5.0

    with open(path, encoding="utf-8", errors="ignore") as fh:
        proxies = [
            line.strip()
            for line in fh
            if line.strip() and not line.lstrip().startswith("#")
        ]
    if not proxies:
        print("no proxies in", path, file=sys.stderr)
        return 1

    hits = []
    with cf.ThreadPoolExecutor(max_workers=min(32, len(proxies))) as ex:
        for result in ex.map(lambda p: test(p, url, timeout), proxies):
            if result:
                hits.append(result)

    hits.sort()
    for elapsed, proxy, status in hits:
        print(f"{elapsed:.2f}s {status} {proxy}")
    print(f"# usable {len(hits)}/{len(proxies)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
