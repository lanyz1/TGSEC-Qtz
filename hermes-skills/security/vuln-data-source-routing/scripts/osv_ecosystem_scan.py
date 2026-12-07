#!/usr/bin/env python3
"""OSV 全量镜像拉取 + 本地过滤。

用途: GHSA 对 maven / rubygems 覆盖稀疏（Java 走 NVD+厂商 Jira，Ruby 走 rubygems.org），
这两个生态改用 OSV 全量镜像：每日更新、无额度限制、不需认证。

用法:
    python3 osv_ecosystem_scan.py Maven    --since 60d --severity CRITICAL
    python3 osv_ecosystem_scan.py RubyGems --since 60d --severity CRITICAL
    python3 osv_ecosystem_scan.py Maven    --since 30d --severity CRITICAL,HIGH
    python3 osv_ecosystem_scan.py Maven    --since 60d --keywords keycloak,jackson

输出: /tmp/osv_<eco>_filtered.json（列表，每条含 id/alias/pub/sev/pkg/summary/refs/fixed）

实测（2026-11，60 天窗口 CRITICAL）:
    Maven    82 条（GHSA REST 只有 5 条）
    RubyGems  8 条（GHSA REST 是 0）

注意: OSV 的 severity 字段是 CVSS 向量不是分数，本脚本用 database_specific.severity 判级。
"""
import argparse
import datetime
import io
import json
import os
import sys
import urllib.request
import zipfile
from collections import Counter

BASE = "https://osv-vulnerabilities.storage.googleapis.com/{eco}/all.zip"
UA = {"User-Agent": "osv-ecosystem-scan/1.0"}


def parse_since(s):
    """3y / 6m / 60d / 4w -> datetime"""
    unit = s[-1].lower()
    n = int(s[:-1])
    days = n * {"d": 1, "w": 7, "m": 30, "y": 365}[unit]
    return datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days)


def parse_dt(v):
    if not v:
        return None
    try:
        return datetime.datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        return None


def fetch_zip(eco, cache_dir):
    os.makedirs(cache_dir, exist_ok=True)
    p = os.path.join(cache_dir, f"{eco}_all.zip")
    if os.path.exists(p) and os.path.getsize(p) > 100_000:
        print(f"[cache] {p} ({os.path.getsize(p) // 1024} KB)", file=sys.stderr)
        return open(p, "rb").read()
    url = BASE.format(eco=eco)
    print(f"[get] {url}", file=sys.stderr)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=300) as r:
        data = r.read()
    open(p, "wb").write(data)
    print(f"[saved] {p} ({len(data) // 1024} KB)", file=sys.stderr)
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ecosystem", help="Maven / RubyGems / PyPI / Go / npm / NuGet / Rust ...")
    ap.add_argument("--since", default="60d")
    ap.add_argument("--severity", default="CRITICAL", help="逗号分隔，匹配 database_specific.severity")
    ap.add_argument("--keywords", default="", help="逗号分隔，匹配包名或 summary（不区分大小写）")
    ap.add_argument("--max", type=int, default=0, help="最多打印多少条（0=全部）")
    ap.add_argument("--out", default="")
    ap.add_argument("--cache-dir", default="/tmp/osv_cache")
    args = ap.parse_args()

    cut = parse_since(args.since)
    want = {s.strip().upper() for s in args.severity.split(",") if s.strip()}
    kws = [k.strip().lower() for k in args.keywords.split(",") if k.strip()]

    zdata = fetch_zip(args.ecosystem, args.cache_dir)
    zf = zipfile.ZipFile(io.BytesIO(zdata))
    names = [n for n in zf.namelist() if n.endswith(".json")]
    print(f"[zip] {len(names)} json files", file=sys.stderr)

    out = []
    for n in names:
        try:
            a = json.loads(zf.read(n))
        except Exception:
            continue
        pub = parse_dt(a.get("published"))
        if not pub or pub < cut:
            continue
        ds = a.get("database_specific") or {}
        sev = (ds.get("severity") or "").upper()
        if want and sev not in want:
            continue
        pkgs = []
        for aff in a.get("affected") or []:
            p = aff.get("package") or {}
            nm = p.get("name")
            if nm:
                pkgs.append(f"{p.get('ecosystem', '')}:{nm}")
        if not pkgs:
            pkgs = [""]
        summary = a.get("summary") or ""
        if kws and not any(k in summary.lower() or any(k in p.lower() for p in pkgs) for k in kws):
            continue
        out.append({
            "id": a.get("id"),
            "alias": a.get("aliases") or [],
            "pub": pub.date().isoformat(),
            "sev": sev,
            "pkg": pkgs,
            "summary": summary[:220],
            "refs": [r.get("url") for r in (a.get("references") or [])][:6],
            "fixed": sorted({e.get("fixed")
                              for aff in (a.get("affected") or [])
                              for r in (aff.get("ranges") or [])
                              for e in (r.get("events") or [])
                              if e.get("fixed")}),
        })

    out.sort(key=lambda x: x["pub"], reverse=True)
    op = args.out or f"/tmp/osv_{args.ecosystem.lower()}_filtered.json"
    json.dump(out, open(op, "w"), ensure_ascii=False, indent=1)

    cnt = Counter()
    for x in out:
        for p in x["pkg"]:
            cnt[p.split(":")[-1]] += 1
    print(f"\n=== {args.ecosystem} {args.since} {','.join(sorted(want))} -> {len(out)} 条")
    if cnt:
        print("TOP 组件: " + ", ".join(f"{k}({v})" for k, v in cnt.most_common(15)))
    for x in out[: (args.max or len(out))]:
        print(f"{x['pub']} | {x['id']:<22} | {(x['pkg'][0] or '')[:38]:<38} | {x['summary'][:60]}")
    print(f"\n[saved] {op}")


if __name__ == "__main__":
    main()
