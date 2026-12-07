#!/usr/bin/env python3
"""Test a free proxy list against one probe URL; keep the exits that answer like the direct hit.

Usage:
  python proxy_test.py --proxies cn_raw.txt --url https://1.2.3.4:8088/api/index/ping \
      --host 1.2.3.4:8088 --expect PONG --out cn_working.txt --limit 200 --workers 20

The --host flag reproduces a vhost gateway that only routes Host: <IP>:<PORT>.
Without --expect, any status < 400 counts as a hit.
"""
import argparse
import concurrent.futures as cf

import requests
import urllib3

urllib3.disable_warnings()


def probe(proxy, url, host, expect, timeout):
    headers = {"Host": host} if host else {}
    try:
        r = requests.get(
            url,
            headers=headers,
            proxies={"http": proxy, "https": proxy},
            verify=False,
            timeout=timeout,
            allow_redirects=False,
        )
    except Exception:
        return None
    ok = (expect in r.text) if expect else (r.status_code < 400)
    if not ok:
        return None
    return (proxy, r.status_code, len(r.content), r.text[:80].replace("\n", " "))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--proxies", required=True)
    ap.add_argument("--url", required=True)
    ap.add_argument("--host", default="")
    ap.add_argument("--expect", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--limit", type=int, default=200)
    ap.add_argument("--workers", type=int, default=20)
    ap.add_argument("--timeout", type=float, default=8.0)
    args = ap.parse_args()

    proxies = [l.strip() for l in open(args.proxies) if l.strip()][: args.limit]
    hits = []
    with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(probe, p, args.url, args.host, args.expect, args.timeout) for p in proxies]
        for f in cf.as_completed(futs):
            r = f.result()
            if r:
                hits.append(r)
                print("HIT", r, flush=True)

    if args.out:
        with open(args.out, "w") as fh:
            fh.write("\n".join(h[0] for h in hits) + ("\n" if hits else ""))
    print(f"done: {len(hits)}/{len(proxies)} alive")


if __name__ == "__main__":
    main()
