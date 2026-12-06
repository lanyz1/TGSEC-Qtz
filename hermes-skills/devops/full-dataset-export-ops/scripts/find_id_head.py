#!/usr/bin/env python3
"""Binary-search the highest existing object id on an id-addressed API.

Why: registration is live, so the max id moves while a sweep runs. Recompute the
head before claiming full coverage instead of trusting the max seen at start.

Usage:
  python3 find_id_head.py \
      --url https://host/api/item/info \
      --header 'Host: example.com' \
      --header 'Authorization: Bearer XXX' \
      --lo 8600000 --hi 9100000

Prints {"head": N, "first_missing": M}.
Exists = code 200 AND data carries an id. Transient codes (429/503/999) are
retried with backoff and are never treated as 'missing'.
"""
import argparse
import json
import time

import requests
import urllib3

urllib3.disable_warnings()


def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True, help="endpoint that takes a JSON body with the id")
    ap.add_argument("--header", action="append", default=[], help="'Key: Value' (repeatable)")
    ap.add_argument("--lo", type=int, required=True, help="known-existing id")
    ap.add_argument("--hi", type=int, required=True, help="known-missing id above the head")
    ap.add_argument("--body-key", default="id")
    ap.add_argument("--sleep", type=float, default=0.05)
    ap.add_argument("--max-retries", type=int, default=6)
    return ap.parse_args()


def main():
    a = parse_args()
    headers = {"Content-Type": "application/json"}
    for h in a.header:
        k, _, v = h.partition(":")
        headers[k.strip()] = v.strip()

    s = requests.Session()
    s.verify = False

    def exists(uid):
        for attempt in range(a.max_retries):
            try:
                r = s.post(a.url, headers=headers, json={a.body_key: uid}, timeout=12)
                j = r.json()
            except Exception:
                time.sleep(0.6 + attempt)
                continue
            code = j.get("code")
            if code == 200:
                data = j.get("data")
                return bool(isinstance(data, dict) and data.get("id"))
            if code in (429, 503, 999):
                time.sleep(1.5 + attempt * 1.5)
                continue
            # 401/403 or anything else: not a coverage answer
            time.sleep(0.4)
        raise SystemExit(f"could not resolve id {uid} after {a.max_retries} retries")

    if not exists(a.lo):
        raise SystemExit(f"--lo {a.lo} does not exist; pass a known-good id")
    if exists(a.hi):
        raise SystemExit(f"--hi {a.hi} exists; raise --hi")

    lo, hi = a.lo, a.hi
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if exists(mid):
            lo = mid
        else:
            hi = mid
        time.sleep(a.sleep)

    print(json.dumps({"head": lo, "first_missing": hi}))


if __name__ == "__main__":
    main()
