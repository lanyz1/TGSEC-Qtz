#!/usr/bin/env python3
"""Mine a uni-app .wgt (or any zipped web build) for manifest, API base, domains, endpoints.

Usage:
    python3 wgt_mine.py <path-or-url> [--diff old_app-service.js]

Prints manifest version, largest JS md5/size, API_BASE_URL values, all domains,
endpoint count/list, and an optional endpoint diff against an older build.
"""
import argparse
import hashlib
import json
import os
import re
import tempfile
import zipfile
from urllib.request import urlopen


def fetch(src: str) -> str:
    if re.match(r"^https?://", src):
        with urlopen(src, timeout=120) as r:
            data = r.read()
        fd, path = tempfile.mkstemp(suffix=".wgt")
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        return path
    return src


def read(p: str) -> str:
    return open(p, encoding="utf-8", errors="ignore").read()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("source", help="local path or http(s) URL")
    ap.add_argument("--diff", help="older app-service.js to diff endpoints against")
    args = ap.parse_args()

    path = fetch(args.source)
    out = tempfile.mkdtemp(prefix="wgt_")
    with zipfile.ZipFile(path) as z:
        z.extractall(out)

    man = os.path.join(out, "manifest.json")
    if os.path.exists(man):
        try:
            m = json.load(open(man, encoding="utf-8"))
            print("manifest:", json.dumps(
                {"id": m.get("id"), "name": m.get("name"), "version": m.get("version")},
                ensure_ascii=False))
        except Exception as exc:
            print("manifest parse error:", exc)

    js = []
    for base, _dirs, files in os.walk(out):
        for f in files:
            if f.endswith(".js"):
                p = os.path.join(base, f)
                js.append((os.path.getsize(p), p))
    js.sort(reverse=True)
    if not js:
        print("no js in bundle")
        return
    print("largest js:", [(size, os.path.basename(p)) for size, p in js[:3]])

    code = read(js[0][1])
    print("app-service md5:", hashlib.md5(code.encode()).hexdigest(), "len:", len(code))

    bases = set(re.findall(r'API_BASE_URL\s*[:=]\s*["\']([^"\']+)', code))
    bases |= set(re.findall(r'baseUrl\s*[:=]\s*["\'](https?://[^"\']+)', code))
    for b in sorted(bases):
        print("API base:", b)

    for d in sorted(set(re.findall(r'https?://[a-zA-Z0-9._:-]+', code))):
        print("domain:", d)

    pat = r'["\'](/api/[A-Za-z0-9_/.-]{2,60})["\']'
    eps = set(re.findall(pat, code))
    print("endpoints:", len(eps))

    if args.diff:
        old = set(re.findall(pat, read(args.diff)))
        print("only in new bundle:", sorted(eps - old))
        print("only in old build:", sorted(old - eps))
    else:
        for e in sorted(eps):
            print(" ", e)


if __name__ == "__main__":
    main()
