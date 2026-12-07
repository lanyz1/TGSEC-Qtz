#!/usr/bin/env python3
"""Download a uni-app wgt/zip and print manifest version, API base, hosts, endpoints.

Usage: python3 mine_wgt.py <url-or-local-path>
"""
import io
import json
import re
import sys
import urllib.request
import zipfile


def read_source(src):
    if src.startswith("http"):
        req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0"})
        return urllib.request.urlopen(req, timeout=30).read()
    with open(src, "rb") as fh:
        return fh.read()


def main(src):
    z = zipfile.ZipFile(io.BytesIO(read_source(src)))
    names = z.namelist()

    manifest = None
    for n in names:
        if n.endswith("manifest.json"):
            try:
                manifest = json.loads(z.read(n).decode("utf-8-sig", "ignore"))
            except Exception:
                pass
            break
    if manifest:
        print("app:", manifest.get("name"))
        print("version:", manifest.get("version"))

    svc = None
    for n in names:
        if n.endswith("app-service.js"):
            svc = z.read(n).decode("utf-8", "ignore")
            break
    if not svc:
        print("no app-service.js found; files:", names[:20])
        return

    for m in re.finditer(r'API_BASE_URL\s*[:=]\s*["\']([^"\']+)', svc):
        print("API_BASE_URL:", m.group(1))

    for h in sorted(set(re.findall(r"https?://[a-zA-Z0-9._:-]+", svc))):
        print("host:", h)

    eps = sorted(set(re.findall(r'["\'](/api/[A-Za-z0-9_/.-]{2,80})["\']', svc)))
    print("endpoints:", len(eps))
    for e in eps:
        print("  ", e)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: mine_wgt.py <url-or-local-path>")
    main(sys.argv[1])
