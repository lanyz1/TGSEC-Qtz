#!/usr/bin/env python3
"""Diff /api/ endpoints and domain literals between two uni-app app-service.js bundles.

Usage: diff_endpoints.py old_app-service.js new_app-service.js
"""
import re
import sys


def eps(path):
    s = open(path, encoding="utf-8", errors="ignore").read()
    return set(re.findall(r'["\'](/api/[A-Za-z0-9_/]+)["\']', s)), s


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    old_e, old_s = eps(sys.argv[1])
    new_e, new_s = eps(sys.argv[2])
    print(f"old endpoints: {len(old_e)}   new endpoints: {len(new_e)}")
    only_new = sorted(new_e - old_e)
    removed = sorted(old_e - new_e)
    print(f"\n=== NEW ONLY ({len(only_new)}) ===")
    for e in only_new:
        print(" ", e)
    print(f"\n=== REMOVED ({len(removed)}) ===")
    for e in removed:
        print(" ", e)
    for label, s in (("old", old_s), ("new", new_s)):
        doms = sorted(set(re.findall(r'https?://[a-zA-Z0-9.-]+', s)))
        print(f"\n=== {label} domains ({len(doms)}) ===")
        for d in doms[:20]:
            print(" ", d)


if __name__ == "__main__":
    main()
