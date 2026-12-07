#!/usr/bin/env python3
"""Download every webpack lazy chunk when all chunks share one hash.

Use when a SPA auth guard keeps you on /login and only the first-screen
chunks load. If every chunk filename uses the same hash (Vue CLI `[hash]`
instead of `[contenthash]`), the rest is just URL concatenation.

Usage:
  python3 download_all_chunks.py --app-js /tmp/app.js \
      --base https://host/js --hash 50528528 --out chunks/
"""
import argparse
import os
import re
import sys
import urllib.request


def extract_ids(text: str):
    return sorted(set(re.findall(r"chunk-[0-9a-f]{8}", text)))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--app-js", required=True, help="local copy of app/runtime bundle")
    ap.add_argument("--base", required=True, help="e.g. https://host/js")
    ap.add_argument("--hash", required=True, help="shared chunk hash, e.g. 50528528")
    ap.add_argument("--out", default="chunks")
    ap.add_argument("--timeout", type=float, default=15)
    args = ap.parse_args()

    ids = extract_ids(open(args.app_js, encoding="utf-8", errors="ignore").read())
    if not ids:
        print("no chunk-xxxxxxxx ids found in", args.app_js, file=sys.stderr)
        return 1
    os.makedirs(args.out, exist_ok=True)
    ok = 0
    for cid in ids:
        dst = os.path.join(args.out, f"{cid}.js")
        if os.path.exists(dst) and os.path.getsize(dst) > 0:
            ok += 1
            continue
        url = f"{args.base.rstrip('/')}/{cid}.{args.hash}.js"
        try:
            with urllib.request.urlopen(url, timeout=args.timeout) as r:
                body = r.read()
            open(dst, "wb").write(body)
            ok += 1
            print(f"{cid} {len(body)}")
        except Exception as e:
            print(f"{cid} ERR {e}", file=sys.stderr)
    print(f"done {ok}/{len(ids)} -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
