#!/usr/bin/env python3
"""
PHP(FastAdmin/ThinkPHP5) 全量方法枚举 + 未授权面扫描

用途：拿到成品系统的源码树后，不再只看 `$noNeedLogin` 注解，
     而是把每个 controller 的 public 方法都变成 URL 打一遍。

实测产出（沃德云商协 V4.3.2 客户站）：212 个方法 → 97 个未授权可达，
其中 4 个直接返回明文手机号。注解只覆盖其中一部分。

用法：
    python3 php_api_method_enum.py --src ./application/api/controller \
        --base https://target.example.com --out api_scan.json

    # 只枚举不打（快速出 URL 清单）
    python3 php_api_method_enum.py --src ./application/api/controller --dump-only

前置：源码目录下要能看到 application/api/controller/**/*.php
依赖：requests
"""
import argparse
import json
import os
import re
import sys
import time

import requests
import urllib3

urllib3.disable_warnings()

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

# 非业务方法
SKIP = {"__construct", "__destruct", "__call", "__get", "__set",
        "_initialize", "initialize", "_empty", "__initialize"}

RE_FUNC = re.compile(r"public\s+function\s+([A-Za-z_]\w*)\s*\(")


def collect_methods(src_dir):
    """扫源码，产出 [(ctrl_path, method, url_path)]

    ctrl_path = 相对于 controller 根目录的路径，如 wdsxh/member/Member
    url_path  = ThinkPHP5 风格全小写 URL，如 /api/wdsxh/member/member
    """
    out = []
    for root, _dirs, files in os.walk(src_dir):
        for fn in files:
            if not fn.endswith(".php"):
                continue
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, src_dir)[:-4].replace(os.sep, "/")
            # 只保留末段作为类名，目录层级全部保留
            try:
                text = open(full, encoding="utf-8", errors="ignore").read()
            except OSError:
                continue
            methods = [m for m in RE_FUNC.findall(text) if m not in SKIP]
            for meth in methods:
                out.append((rel, meth, "/api/" + rel.lower() + "/" + meth))
    return sorted(set(out), key=lambda x: x[2])


def classify(resp):
    """看 body 判定，不看状态码。返回 open / blocked / missing / unknown"""
    if resp.status_code in (401, 403):
        return "blocked"
    body = (resp.text or "")[:4000]
    if resp.status_code == 404 or "页面错误" in body or "controller not exists" in body.lower():
        return "missing"
    for kw in ("请登录", "请先登录", "未登录", "登录后操作", "token", "token无效"):
        if kw in body:
            return "blocked_flag"
    # 关键的正面信号：过了鉴权，只是参数不对
    for kw in ("参数错误", "缺少参数", "参数不正确", "参数不能为空"):
        if kw in body:
            return "open_no_param"
    if '"code":0' in body or '"code": 0' in body:
        return "open_data"
    return "unknown"


def scan(base, entries, delay=0.12, timeout=12):
    sess = requests.Session()
    sess.headers.update({"User-Agent": UA, "Accept": "application/json,*/*"})
    results = []
    for i, (ctrl, meth, path) in enumerate(entries, 1):
        url = base.rstrip("/") + path
        rec = {"ctrl": ctrl, "method": meth, "url": path}
        try:
            # 带一组最小参数，目的是区分「参数错」与「要登录」
            r = sess.get(url, params={"id": 1, "limit": 1}, timeout=timeout,
                         verify=False, allow_redirects=False)
            rec["status"] = r.status_code
            rec["len"] = len(r.content)
            rec["verdict"] = classify(r)
            rec["peek"] = (r.text or "")[:160].replace("\n", " ")
            if r.status_code in (301, 302):
                rec["verdict"] = "redirect"
                rec["location"] = r.headers.get("Location", "")[:120]
        except Exception as e:  # noqa: BLE001
            rec["verdict"] = "error"
            rec["peek"] = str(e)[:120]
        results.append(rec)
        if i % 40 == 0:
            print(f"  ... {i}/{len(entries)}", file=sys.stderr)
        time.sleep(delay)
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="controller 根目录")
    ap.add_argument("--base", help="目标站根，如 https://x.example.com")
    ap.add_argument("--out", default="api_scan.json")
    ap.add_argument("--dump-only", action="store_true")
    ap.add_argument("--delay", type=float, default=0.12)
    args = ap.parse_args()

    entries = collect_methods(args.src)
    print(f"[+] 枚举到 {len(entries)} 个 public 方法", file=sys.stderr)

    if args.dump_only:
        json.dump([{"ctrl": c, "method": m, "url": u} for c, m, u in entries],
                  open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"[+] 已写 {args.out}", file=sys.stderr)
        return

    if not args.base:
        ap.error("--base 必填（除非 --dump-only）")

    results = scan(args.base, entries, delay=args.delay)
    json.dump(results, open(args.out, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    tally = {}
    for r in results:
        tally[r["verdict"]] = tally.get(r["verdict"], 0) + 1
    print("\n=== 汇总 ===")
    for k, v in sorted(tally.items(), key=lambda x: -x[1]):
        print(f"  {k:14s} {v}")

    print("\n=== open_data（有数据，重点看）===")
    for r in results:
        if r["verdict"] == "open_data":
            print(f"  {r['status']} {r['len']:7d} {r['url']}")

    print("\n=== open_no_param（过鉴权，差参数名）===")
    for r in results:
        if r["verdict"] == "open_no_param":
            print(f"  {r['status']} {r['len']:7d} {r['url']}")

    print(f"\n[+] 明细写入 {args.out}")


if __name__ == "__main__":
    main()
