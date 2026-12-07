#!/usr/bin/env python3
"""Threaded title/status sweep of a cloud subnet.

Usage:
    python3 subnet_titles.py 95.40.134
    python3 subnet_titles.py 95.40.134 80 443 8080

Prints one line per live URL: url status bytes [server] title
"""
import concurrent.futures as cf
import re
import sys

import requests
from urllib3 import disable_warnings

disable_warnings()

PORTS_DEFAULT = [80, 443, 8080, 8443, 8888, 3000, 8000, 9000]


def urls_for(host, ports):
    for port in ports:
        scheme = "https" if port in (443, 8443) else "http"
        yield f"{scheme}://{host}:{port}/"


def probe(url):
    try:
        r = requests.get(url, timeout=6, verify=False, allow_redirects=False)
    except Exception:
        return None
    title = re.search(r"<title[^>]*>(.*?)</title>", r.text, re.S | re.I)
    t = title.group(1).strip()[:40] if title else ""
    srv = r.headers.get("server", "")[:20]
    return f"{url} {r.status_code} {len(r.content)} [{srv}] {t}"


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    base = sys.argv[1]
    ports = [int(p) for p in sys.argv[2:]] or PORTS_DEFAULT
    hosts = [f"{base}.{i}" for i in range(1, 255)]
    with cf.ThreadPoolExecutor(max_workers=40) as ex:
        futs = [ex.submit(probe, u) for h in hosts for u in urls_for(h, ports)]
        for f in cf.as_completed(futs):
            line = f.result()
            if line:
                print(line, flush=True)


if __name__ == "__main__":
    main()
