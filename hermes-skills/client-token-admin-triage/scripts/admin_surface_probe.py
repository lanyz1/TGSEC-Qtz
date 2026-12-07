#!/usr/bin/env python3
"""Probe an admin API surface with a low-privilege client token.

Classifies each route into: 401 (unauthenticated), 403 (permission annot.),
gate (custom interceptor message), 200 (missing authz, readable).

Usage:
  python3 admin_surface_probe.py --base https://host --token <jwt> --paths routes.txt
"""
import argparse
import concurrent.futures as cf
import json
import sys

import requests

requests.packages.urllib3.disable_warnings()

GATE_HINTS = ("暂无权限", "暂无可用线路", "暂无线路", "系统繁忙")
AUTH_HINTS = ("认证失败", "未登录", "token", "Token")
DENY_HINTS = ("没有访问权限", "无权限", "Forbidden")


def classify(status, body):
    if status == 404 or "Not Found" in body or '"status":404' in body:
        return "404"
    if status == 401 or any(h in body for h in AUTH_HINTS) and "认证失败" in body:
        return "401"
    if any(h in body for h in GATE_HINTS):
        return "GATE"
    if status == 403 or any(h in body for h in DENY_HINTS):
        return "403"
    if status == 200:
        return "200"
    return str(status)


def probe(base, token, path, header, scheme, timeout):
    h = {"User-Agent": "Mozilla/5.0", header: scheme + token}
    try:
        r = requests.get(base.rstrip("/") + path, headers=h, timeout=timeout, verify=False)
        return path, classify(r.status_code, r.text), r.text[:200]
    except Exception as e:  # noqa: BLE001
        return path, "ERR", str(e)[:120]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--token", required=True)
    ap.add_argument("--paths", required=True)
    ap.add_argument("--header", default="Authorization")
    ap.add_argument("--scheme", default="Bearer ")
    ap.add_argument("--threads", type=int, default=10)
    ap.add_argument("--timeout", type=float, default=10)
    ap.add_argument("--json-out", default="admin_surface_probe.json")
    a = ap.parse_args()

    paths = [p.strip() for p in open(a.paths, encoding="utf-8") if p.strip() and not p.startswith("#")]
    buckets = {}
    with cf.ThreadPoolExecutor(max_workers=a.threads) as ex:
        futs = [ex.submit(probe, a.base, a.token, p, a.header, a.scheme, a.timeout) for p in paths]
        for fut in cf.as_completed(futs):
            path, kind, body = fut.result()
            buckets.setdefault(kind, []).append((path, body))

    for kind in ("200", "GATE", "403", "401", "404", "ERR"):
        rows = buckets.get(kind) or []
        if not rows:
            continue
        print(f"\n== {kind} ({len(rows)}) ==")
        for path, body in sorted(rows):
            print(f"  {path}  {body[:110]}")

    json.dump({k: [p for p, _ in v] for k, v in buckets.items()}, open(a.json_out, "w"), indent=1)
    print(f"\n[+] {len(paths)} paths -> {a.json_out}")
    print("[!] 200 = 漏配权限优先读; GATE = 前置门,不是漏洞; 404 = 路由不存在")


if __name__ == "__main__":
    sys.exit(main())
