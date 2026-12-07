#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""沃德云商协 V4.3.2 — 客户站 member/index 未授权批量拉取

背景：`member/Member::index()` 的门是配置项 `AuthConfig.member_details == 3`，
不是 noNeedLogin 注解。客户站该值普遍 != 3 → 整张会员名录免登录。
`?limit=1000` 一次全量（默认 10/页）。返回 id/姓名/头像/籍贯/级别/行业/经纬度/积分，**无手机号**。

用法：
    python3 wdsxh_member_index_pull.py                     # 用内置客户站列表
    python3 wdsxh_member_index_pull.py --domain qdmwd.cn   # 先 certspotter 拉子域再筛
    python3 wdsxh_member_index_pull.py --sites a,b,c --out /tmp/x.csv

输出：CSV（site,id,name,native_place,level,industry,lat,lng,points）+ 同名 .json
"""
import argparse, csv, json, sys, time

import requests
import urllib3
urllib3.disable_warnings()

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/156.0.0.0 Safari/537.36")
PATH = "/api/wdsxh/member/member/index"
LIMIT = 1000

# 2026-11 实测命中过的 wdsxh 客户站（qdmwd.cn 下）
DEFAULT_SITES = [
    "weavex", "qnqyjxh", "mmfjsh", "yinni", "xmhbsh", "mykjcxqsh",
    "bjqnsjh", "dzswxh", "yjxha", "taipangra", "sdhbsh", "hlbecfsh",
    "qdxyh", "ceccdev",
]


def certspotter(domain):
    url = ("https://api.certspotter.com/v1/issuances"
           f"?domain={domain}&include_subdomains=true&expand=dns_names")
    try:
        r = requests.get(url, timeout=25, verify=False)
        names = set()
        for item in r.json():
            names.update(item.get("dns_names") or [])
        return sorted(n.split(".")[0] for n in names
                      if n.endswith("." + domain) and n.count(".") == 1)
    except Exception as e:
        print(f"[certspotter] {e}", file=sys.stderr)
        return []


def probe(site, domain, timeout=15):
    host = site if "." in site else f"{site}.{domain}"
    url = f"https://{host}{PATH}?limit={LIMIT}"
    hdr = {"User-Agent": UA, "Accept": "application/json",
           "Referer": f"https://{host}/"}
    try:
        r = requests.get(url, headers=hdr, timeout=timeout, verify=False)
    except Exception as e:
        return None, f"{type(e).__name__}"
    if r.status_code != 200:
        return None, f"HTTP {r.status_code}"
    try:
        j = r.json()
    except Exception:
        return None, "non-json"
    if str(j.get("code")) != "1":
        return None, str(j.get("msg"))[:40]
    data = j.get("data") or {}
    rows = data.get("data") if isinstance(data, dict) else data
    if not isinstance(rows, list) or not rows:
        return None, "empty"
    return rows, "ok"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--domain", default="qdmwd.cn")
    ap.add_argument("--sites", default="")
    ap.add_argument("--out", default="WDSXH_MEMBERS.csv")
    args = ap.parse_args()

    if args.sites:
        sites = [s.strip() for s in args.sites.split(",") if s.strip()]
    elif args.domain:
        subs = certspotter(args.domain)
        print(f"[certspotter] {len(subs)} 个子域", file=sys.stderr)
        sites = subs or DEFAULT_SITES
    else:
        sites = DEFAULT_SITES

    out, total = [], 0
    for s in sites:
        rows, why = probe(s, args.domain)
        if not rows:
            print(f"  - {s:16s} {why}", file=sys.stderr)
            time.sleep(0.3)
            continue
        for m in rows:
            out.append({
                "site": s,
                "id": m.get("id"),
                "name": m.get("name"),
                "native_place": m.get("native_place"),
                "level": m.get("level_name"),
                "industry": m.get("industry_category_name"),
                "lat": m.get("latitude"),
                "lng": m.get("longitude"),
                "points": m.get("total_points"),
            })
        total += len(rows)
        print(f"  + {s:16s} {len(rows):4d} 会员", file=sys.stderr)
        time.sleep(0.3)

    if not out:
        print("\n零命中。先核位：该站是不是 wdsxh？member_details 是不是 ==3？")
        return 1

    with open(args.out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)
    with open(args.out.rsplit(".", 1)[0] + ".json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    print(f"\n总计 {total} 条 / {len({o['site'] for o in out})} 站 → {args.out}")
    print("字段注意：**无手机号**。手机在 details() / address_book()，两者都要登录。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
