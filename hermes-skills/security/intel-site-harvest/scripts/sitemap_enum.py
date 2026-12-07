#!/usr/bin/env python3
"""sitemap_enum.py — 枚举一个站点的全部 sitemap URL，按 lastmod 筛时间窗。

用法:
    python3 sitemap_enum.py https://www.threatwire.tech --since 2026-10-20
    python3 sitemap_enum.py https://site --since 2026-10-20 --json /tmp/urls.json
    python3 sitemap_enum.py https://site --all
"""
import argparse
import json
import re
import subprocess
import sys

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"
URL_RE = re.compile(r"<loc>([^<]+)</loc>\s*<lastmod>([^<]+)</lastmod>")
LOC_RE = re.compile(r"<loc>([^<]+)</loc>")


def fetch(url: str, timeout: int = 30) -> str:
    r = subprocess.run(["curl", "-sL", "-m", str(timeout), "-A", UA, url],
                       capture_output=True, text=True)
    return r.stdout or ""


def parse(xml: str):
    rows = URL_RE.findall(xml)
    if rows:
        return rows
    return [(u, "") for u in LOC_RE.findall(xml)]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("--since", default="", help="YYYY-MM-DD, only keep lastmod >= this")
    ap.add_argument("--json", default="", help="write picked URLs to JSON")
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()

    base = a.base.rstrip("/")
    root = base + "/sitemap.xml"
    body = fetch(root)
    if not body:
        print(f"FAIL {root}", file=sys.stderr)
        return 2

    children = [u for u in LOC_RE.findall(body) if u.endswith(".xml")]
    targets = children or [root]

    picked, total = [], 0
    for sm in targets:
        xml = body if sm == root else fetch(sm)
        rows = parse(xml)
        total += len(rows)
        latest = max((lm for _, lm in rows if lm), default="-")
        keep = [u for u, lm in rows
                if a.all or not a.since or (lm and lm[:10] >= a.since)]
        picked.extend(keep)
        print(f"{sm.rsplit('/', 1)[-1]:34s} rows={len(rows):5d} latest={latest or '-'}  keep={len(keep)}")

    print(f"TOTAL rows={total}  kept={len(picked)}")
    print("\n".join(picked[:12]))
    if len(picked) > 12:
        print(f"... (+{len(picked) - 12})")
    if a.json:
        open(a.json, "w").write(json.dumps(picked, indent=1, ensure_ascii=False))
        print(f"-> {a.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
