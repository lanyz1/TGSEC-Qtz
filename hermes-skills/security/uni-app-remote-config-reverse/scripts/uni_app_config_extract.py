#!/usr/bin/env python3
"""Extract backend/config clues from a uni-app app-service.js.

Usage:
    python3 uni_app_config_extract.py /path/to/app-service.js

Prints URLs, /api paths, and context windows around crypto/remote-config keys.
No third-party dependencies.
"""
import argparse
import re
import sys

KEYS = [
    "BASE_URL",
    "CDN_BOOTSTRAP_URL",
    "PAYLOAD_CRYPTO",
    "REQUEST_SIGN",
    "DOMAIN_ROUTES",
    "__enc_binary",
    "_enc",
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("js", help="path to app-service.js or app-config-service.js")
    ap.add_argument("--window", type=int, default=220, help="context chars around keys")
    args = ap.parse_args()

    try:
        s = open(args.js, encoding="utf-8", errors="ignore").read()
    except OSError as e:
        print(f"read failed: {e}", file=sys.stderr)
        return 1

    print("== URLs ==")
    for u in sorted(set(re.findall(r"https?://[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]+", s))):
        print(u)

    print("\n== /api paths ==")
    for p in sorted(set(re.findall(r'["\'](/api/[A-Za-z0-9_./-]+)["\']', s))):
        print(p)

    print("\n== config/crypto contexts ==")
    for key in KEYS:
        for m in re.finditer(re.escape(key), s):
            lo = max(0, m.start() - args.window)
            hi = min(len(s), m.end() + args.window)
            print(f"\n--- {key} @ {m.start()} ---")
            print(s[lo:hi].replace("\n", " "))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
