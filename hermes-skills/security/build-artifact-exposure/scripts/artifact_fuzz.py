#!/usr/bin/env python3
"""并发扫描部署产物/备份包暴露（build artifact fuzz）。

用法:
    python3 artifact_fuzz.py https://target
    python3 artifact_fuzz.py https://target --workers 32 --timeout 6

判据：GET 真字节看魔数（zip/rar/7z/gzip/tar/sql 文本），不看状态码也不看 HEAD。
SPA catch-all 会对任意路径回 200 text/html，必须用魔数排除。

输出: ./artifact_hits.txt  每行  path<TAB>bytes<TAB>magic<TAB>content-type
"""
import argparse
import sys

import requests
from concurrent.futures import ThreadPoolExecutor

requests.packages.urllib3.disable_warnings()

NAMES = [
    "web", "www", "wwwroot", "html", "public", "dist", "build", "release", "deploy",
    "h5", "app", "pc", "front", "frontend", "static", "upload", "uploads", "source",
    "src", "code", "go", "server", "backend", "bin", "api", "service", "core", "main",
    "admin", "admindist", "manage", "manager", "console", "panel", "system", "proj",
    "project", "uniapp", "vue", "site", "site2", "web2", "www2", "h5dist", "old",
    "new", "bak", "backup", "prod", "online", "live", "data", "db", "sql", "dump",
    "srv", "app2", "web_bak", "webbak", "yun", "yunwei", "ops",
]
EXTS = [".zip", ".tar.gz", ".tgz", ".rar", ".7z", ".war", ".jar", ".sql", ".gz", ".bak"]
DIRS = ["", "static/", "assets/", "download/"]

MAGIC = {
    b"PK\x03\x04": "zip",
    b"PK\x05\x06": "zip-empty",
    b"Rar!": "rar",
    b"7z\xbc\xaf": "7z",
    b"\x1f\x8b": "gzip",
    b"BZh": "bzip2",
    b"\xfd7zXZ": "xz",
    b"ustar": "tar",
}
TEXT_LEADS = (b"-- ", b"CREATE TABLE", b"INSERT INTO", b"DROP TABLE", b"/*!", b"SET ")


def build_paths():
    paths = []
    for name in NAMES:
        for ext in EXTS:
            paths.append(f"/{name}{ext}")
            paths.append(f"/{name}/{name}{ext}")
            for d in DIRS[1:]:
                paths.append(f"/{d}{name}{ext}")
    # 去重保序
    seen, out = set(), []
    for p in paths:
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out


def detect(head, ctype):
    for magic, label in MAGIC.items():
        if head.startswith(magic):
            return label
    if "html" in ctype.lower():
        return None
    if any(head.startswith(t) for t in TEXT_LEADS):
        return "sql/text"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base", help="https://target")
    ap.add_argument("--workers", type=int, default=24)
    ap.add_argument("--timeout", type=float, default=6.0)
    ap.add_argument("--out", default="artifact_hits.txt")
    args = ap.parse_args()

    base = args.base.rstrip("/")
    paths = build_paths()
    headers = {"User-Agent": "Mozilla/5.0", "Range": "bytes=0-511"}
    hits = []

    def check(path):
        try:
            r = requests.get(base + path, headers=headers, timeout=args.timeout,
                             allow_redirects=False, verify=False, stream=True)
            if r.status_code not in (200, 206):
                return None
            head = next(r.iter_content(512), b"") or b""
            ctype = r.headers.get("Content-Type", "")
            label = detect(head, ctype)
            if label:
                total = r.headers.get("Content-Length", "?")
                return (path, total, label, ctype)
        except Exception:
            return None
        return None

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        for res in ex.map(check, paths):
            if res:
                hits.append(res)
                print("HIT", res, flush=True)

    with open(args.out, "w", encoding="utf-8") as f:
        for path, size, label, ctype in hits:
            f.write(f"{path}\t{size}\t{label}\t{ctype}\n")

    print(f"tested {len(paths)} hits {len(hits)} -> {args.out}")
    return 0 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
