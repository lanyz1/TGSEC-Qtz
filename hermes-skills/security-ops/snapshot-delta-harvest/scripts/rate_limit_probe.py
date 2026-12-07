#!/usr/bin/env python3
"""Measure a login/API rate limit before committing to any enumeration.

Usage:
  python3 rate_limit_probe.py https://api.example.com /api/auth/login \
      '{"phone":"13800000000","password":"probe_wrong_pw"}' [--n 15] [--proxy socks5h://127.0.0.1:9050]

Prints ok / 429 / other counts for an n-request burst and the implied
steady-state throughput. Run it against the origin AND the CDN entry: if the
counts match, they share one bucket and rotating entries buys nothing.

Decision rule: budget = 10**hidden_digits * targets / measured_rate. If that
number is absurd (thousands of masked phones -> tens of millions of requests),
declare the enumeration infeasible now instead of discovering it mid-run.
"""
import argparse
import json
import time

import requests
import urllib3

urllib3.disable_warnings()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("base", help="scheme://host[:port]")
    ap.add_argument("path", help="/api/auth/login")
    ap.add_argument("body", help="JSON body sent to every attempt")
    ap.add_argument("--n", type=int, default=15, help="burst size (default 15)")
    ap.add_argument("--proxy", default=None, help="e.g. socks5h://127.0.0.1:9050")
    ap.add_argument("--ua", default="Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120")
    args = ap.parse_args()

    url = args.base.rstrip("/") + args.path
    payload = json.loads(args.body)
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": args.ua,
    }
    proxies = {"http": args.proxy, "https": args.proxy} if args.proxy else None

    ok = limited = other = 0
    started = time.time()
    for _ in range(args.n):
        try:
            r = requests.post(url, json=payload, headers=headers, timeout=12,
                              verify=False, proxies=proxies)
            body = r.text.strip()
            code = None
            if body.startswith("{"):
                try:
                    code = json.loads(body).get("status_code")
                except ValueError:
                    pass
            if code == 429 or r.status_code == 429:
                limited += 1
            elif r.status_code == 200 and code in (None, 0, 1, 400):
                # 200-with-business-error still means the server handled it
                ok += 1
            else:
                other += 1
        except Exception:
            other += 1
    elapsed = time.time() - started

    handled = ok + other
    rate = handled / elapsed if elapsed else 0.0
    print(f"{args.base}{args.path}")
    print(f"  burst={args.n} elapsed={elapsed:.1f}s handled={handled} 429={limited} other={other}")
    print(f"  effective rate ~= {rate:.2f} handled/s ({rate * 60:.0f}/min)")
    if limited >= args.n * 0.3:
        print("  -> limit is active; per-window budget is roughly the handled count per burst")
    else:
        print("  -> no strong limit in this burst; alternate entries likely share the same bucket anyway")


if __name__ == "__main__":
    main()
