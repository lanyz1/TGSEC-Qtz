#!/usr/bin/env python3
"""GitHub Advisory Database 拉取器 —— REST 版（无需 gh CLI / 无需 token）。

与 fetch_ghsa.py 的区别：那条走 `gh api graphql`，必须有 GitHub 认证；
这条走公开 REST `GET /advisories`，匿名可用（未认证 60 req/h，per_page=100
→ 每小时最多 6,000 条），适合没有 token 的机器。

用法:
    python3 fetch_ghsa_rest.py NPM --since 30d --min-cvss 9.0
    python3 fetch_ghsa_rest.py PIP --since 3y --severity CRITICAL,HIGH --diff
    python3 fetch_ghsa_rest.py GO --since 90d --output /tmp/go.json

输出字段：ghsa_id / cve_id / cvss / severity / summary / published_at /
vulnerabilities[]（package.name + vulnerable_version_range + patched）
"""

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ECO_MAP = {
    "PIP": "pip", "GO": "go", "NPM": "npm", "MAVEN": "maven",
    "NUGET": "nuget", "RUBYGEMS": "rubygems", "RUST": "rust",
}
API = "https://api.github.com/advisories"
UA = "Mozilla/5.0 (compatible; ghsa-rest-fetcher/1.0)"


def parse_since(s: str) -> datetime:
    s = s.strip().lower()
    now = datetime.now(timezone.utc)
    for suffix, days in (("y", 365), ("m", 30), ("d", 1), ("w", 7)):
        if s.endswith(suffix) and s[:-1].isdigit():
            return now - timedelta(days=int(s[:-1]) * days)
    try:
        return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)
    except ValueError:
        raise SystemExit(f"无法解析 --since {s!r}，用 3y/6m/30d/2026-01-01")


def get(url: str, retries: int = 3):
    for i in range(retries):
        req = urllib.request.Request(url, headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": UA,
        })
        try:
            with urllib.request.urlopen(req, timeout=45) as r:
                return json.loads(r.read().decode()), r.headers.get("Link", "")
        except urllib.error.HTTPError as e:
            if e.code == 403 and i < retries - 1:
                reset = e.headers.get("X-RateLimit-Reset")
                wait = 60
                if reset:
                    wait = max(5, int(reset) - int(time.time()) + 2)
                print(f"  限速，等 {wait}s …", file=sys.stderr)
                time.sleep(min(wait, 120))
                continue
            if e.code == 404:
                return [], ""
            raise
        except urllib.error.URLError:
            if i < retries - 1:
                time.sleep(5 * (i + 1))
                continue
            raise
    return [], ""


def has_next(link: str) -> bool:
    return 'rel="next"' in (link or "")


def fetch(eco: str, sevs: list, since: datetime, min_cvss: float):
    out, page = [], 1
    while page <= 100:
        q = {
            "ecosystem": eco,
            "published": f">={since.strftime('%Y-%m-%d')}",
            "per_page": "100",
            "page": str(page),
        }
        if sevs:
            q["severity"] = sevs[0]
        url = API + "?" + urllib.parse.urlencode(q)
        data, link = get(url)
        if not data:
            break
        for a in data:
            if sevs and a.get("severity", "").lower() not in sevs:
                continue
            score = (a.get("cvss") or {}).get("score") or 0
            if score < min_cvss:
                continue
            out.append({
                "ghsa_id": a.get("ghsa_id"),
                "cve_id": a.get("cve_id"),
                "cvss": score,
                "severity": a.get("severity"),
                "summary": (a.get("summary") or "")[:300],
                "published_at": a.get("published_at"),
                "vulnerabilities": [
                    {
                        "package": (v.get("package") or {}).get("name"),
                        "range": v.get("vulnerable_version_range"),
                        "patched": v.get("first_patched_version"),
                    }
                    for v in (a.get("vulnerabilities") or [])[:5]
                ],
            })
        print(f"  page {page}: +{len(data)} 条累计 {len(out)}", file=sys.stderr)
        if not has_next(link):
            break
        page += 1
        time.sleep(0.8)
    return out


def main():
    ap = argparse.ArgumentParser(description="GHSA 拉取（公开 REST，无需 token）")
    ap.add_argument("ecosystem", choices=list(ECO_MAP))
    ap.add_argument("--min-cvss", type=float, default=8.0)
    ap.add_argument("--severity", default="CRITICAL,HIGH")
    ap.add_argument("--since", default="3y")
    ap.add_argument("--diff", action="store_true", help="只输出相比已有文件新增的")
    ap.add_argument("--output", default=None)
    a = ap.parse_args()

    eco = ECO_MAP[a.ecosystem]
    sevs = [s.strip().lower() for s in a.severity.split(",") if s.strip()]
    # CVSS 封顶剪枝：high 档最高 8.9，要 9.0+ 就只剩 critical。
    # 不剪会白翻 high 的十几页，额度一次打光（PIP 实测 10 页全是 0 命中）。
    _CEIL = {"critical": 10.0, "high": 8.9, "moderate": 6.9, "low": 3.9}
    _before = list(sevs)
    sevs = [s for s in sevs if _CEIL.get(s, 10.0) >= a.min_cvss]
    if _before != sevs:
        print(f"  CVSS>={a.min_cvss} 剪枝 {_before} → {sevs}（high 封顶 8.9）", file=sys.stderr)
    if not sevs:
        raise SystemExit(f"--min-cvss {a.min_cvss} 高于所请求 severity 的封顶，无结果")
    since = parse_since(a.since)
    out_path = Path(a.output or f"data/{eco}.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"[{eco}] severity={sevs} since={since:%Y-%m-%d} min_cvss={a.min_cvss}", file=sys.stderr)
    items, seen = [], set()
    for sev in sevs:
        for it in fetch(eco, [sev], since, a.min_cvss):
            gid = it.get("ghsa_id")
            if gid and gid not in seen:
                seen.add(gid)
                items.append(it)

    if a.diff and out_path.exists():
        try:
            old = json.loads(out_path.read_text(encoding="utf-8"))
            old_ids = {x.get("ghsa_id") for x in (old if isinstance(old, list) else old.get("items", []))}
            items = [x for x in items if x["ghsa_id"] not in old_ids]
            print(f"  增量：新增 {len(items)} 条", file=sys.stderr)
        except Exception as e:
            print(f"  增量比对失败（按全量写）: {e}", file=sys.stderr)

    out_path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"OK {len(items)} 条 → {out_path}")
    for x in items[:10]:
        print(f"  {x['ghsa_id']}  {x['cvss']}  {x['summary'][:70]}")


if __name__ == "__main__":
    main()
