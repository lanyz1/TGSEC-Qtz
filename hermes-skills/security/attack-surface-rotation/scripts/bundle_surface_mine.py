#!/usr/bin/env python3
"""bundle_surface_mine.py — 前端产物一次扫出所有「漏面」线索。

用法:
    python3 bundle_surface_mine.py <dist_dir> [--json out.json]

吐五类东西:
  1. 真 API 域名: VITE_*_BASE_URL / import.meta.env 替换块 / 裸域名常量
  2. 全部 /api/<seg>/ 顶层前缀(用于逐段爆破; 只扫 admin 会漏 public)
  3. 上传类端点(upload/oss/sts/multipart)
  4. i18n 占位/风控文案(判断功能是否真实存在)
  5. 可疑硬编码凭据(AK/SK/DB URL/JWT secret)

设计取向: 只读本地文件, 不发网络请求。
"""
import argparse
import json
import os
import re
import sys

JS_EXT = (".js", ".mjs", ".cjs", ".ts", ".html", ".map", ".json")

PAT_VITE = re.compile(r'(VITE_[A-Z0-9_]*BASE_URL\w*)\s*:\s*["\']([^"\']{4,200})["\']')
PAT_VITE_ANY = re.compile(r'(VITE_[A-Z0-9_]+)\s*:\s*["\']([^"\']{2,200})["\']')
PAT_API = re.compile(r'["\'`](/api/[A-Za-z0-9_\-/{}$.:]{2,90})["\'`]')
PAT_URL = re.compile(r'https?://([A-Za-z0-9.\-]+\.[A-Za-z]{2,12})')
PAT_UPLOAD = re.compile(r'["\'`]([^"\'`]{0,70}(?:upload|oss|sts|multipart)[^"\'`]{0,70})["\'`]', re.I)
PAT_CRED = [
    ("aws_ak", re.compile(r'AKIA[0-9A-Z]{16}')),
    ("aliyun_ak", re.compile(r'LTAI[0-9A-Za-z]{12,24}')),
    ("db_url", re.compile(r'(?:mysql|postgres|postgresql|mongodb|redis)://[^\s"\']{10,140}')),
    ("jwt_secret", re.compile(r'(?i)(?:jwt[_-]?secret|token[_-]?secret|secretOrKey)\s*[:=]\s*["\']([^"\']{8,64})["\']')),
    ("internal_ip", re.compile(r'\b(?:10\.|172\.(?:1[6-9]|2\d|3[01])\.|192\.168\.)\d{1,3}\.\d{1,3}\b')),
]
STUB_HINTS = ("待接入", "暂未开放", "not connected", "coming soon", "appOnly", "请在 App 内")
RISK_HINTS = ("超时", "自行承担", "小时内", "回执", "人工审核", "审核通过")


def iter_files(root):
    for dirpath, _dirnames, filenames in os.walk(root):
        for fn in filenames:
            if fn.lower().endswith(JS_EXT):
                yield os.path.join(dirpath, fn)


def mine(root):
    out = {
        "root": os.path.abspath(root),
        "files_scanned": 0,
        "vite_base_urls": {},
        "vite_other": {},
        "api_prefixes": {},
        "api_paths": [],
        "url_hosts": [],
        "upload_endpoints": [],
        "stub_strings": [],
        "risk_strings": [],
        "credentials": {},
    }
    seen_paths, seen_up, seen_stub, seen_risk = set(), set(), set(), set()

    for path in iter_files(root):
        out["files_scanned"] += 1
        try:
            text = open(path, errors="ignore").read()
        except Exception:
            continue
        rel = os.path.relpath(path, root)

        for k, v in PAT_VITE.findall(text):
            out["vite_base_urls"].setdefault(k, v)
        for k, v in PAT_VITE_ANY.findall(text):
            if k not in out["vite_base_urls"]:
                out["vite_other"].setdefault(k, v)

        for m in PAT_API.finditer(text):
            p = re.sub(r'\$\{[^}]*\}', ':id', m.group(1))
            if p in seen_paths:
                continue
            seen_paths.add(p)
            out["api_paths"].append(p)
            segs = p.split("/")
            if len(segs) > 2:
                key = "/".join(segs[:3])
                out["api_prefixes"][key] = out["api_prefixes"].get(key, 0) + 1

        for h in PAT_URL.findall(text):
            if h not in out["url_hosts"]:
                out["url_hosts"].append(h)

        for m in PAT_UPLOAD.finditer(text):
            s = m.group(1).strip()
            if len(s) > 6 and s not in seen_up:
                seen_up.add(s)
                out["upload_endpoints"].append({"file": rel, "str": s})

        low = text.lower()
        for hint in STUB_HINTS:
            if hint.lower() in low and hint not in seen_stub:
                seen_stub.add(hint)
                out["stub_strings"].append({"file": rel, "hint": hint})
        for hint in RISK_HINTS:
            if hint in text and hint not in seen_risk:
                seen_risk.add(hint)
                out["risk_strings"].append({"file": rel, "hint": hint})

        for name, pat in PAT_CRED:
            for m in pat.finditer(text):
                val = m.group(1) if m.lastindex else m.group(0)
                if len(val) <= 160:
                    out["credentials"].setdefault(name, [])
                    if val not in out["credentials"][name]:
                        out["credentials"][name].append(val)

    out["api_prefixes"] = dict(sorted(out["api_prefixes"].items(), key=lambda kv: -kv[1]))
    out["api_paths"].sort()
    return out


def report(o):
    print(f"scanned: {o['files_scanned']} files under {o['root']}\n")

    print("== 真 API 域名常量 (VITE_*_BASE_URL) ==")
    if o["vite_base_urls"]:
        for k, v in o["vite_base_urls"].items():
            print(f"  {k:32} {v}")
    else:
        print("  (none — bundle 可能被压缩/未内联)")

    print("\n== 其他 VITE_* 常量 ==")
    for k, v in list(o["vite_other"].items())[:20]:
        print(f"  {k:32} {v}")

    print("\n== API 顶层前缀 (逐段爆破用; 别只打 admin) ==")
    for k, n in o["api_prefixes"].items():
        print(f"  {k:28} x{n}")

    print("\n== 域名/主机常量 ==")
    for h in o["url_hosts"][:40]:
        print("  " + h)

    print("\n== 上传类端点/字符串 (先核对是否为占位) ==")
    for u in o["upload_endpoints"][:30]:
        print(f"  [{u['file'][:28]:28}] {u['str']}")

    print("\n== 占位文案 (命中=该面不存在, 别浪费轮次) ==")
    for s in o["stub_strings"][:20]:
        print(f"  {s['hint']:16} [{s['file'][:40]}]")

    print("\n== 风控/业务话术 (审核节奏、时限) ==")
    for s in o["risk_strings"][:20]:
        print(f"  {s['hint']:16} [{s['file'][:40]}]")

    print("\n== 可疑硬编码凭据 ==")
    if o["credentials"]:
        for k, vals in o["credentials"].items():
            for v in vals[:10]:
                print(f"  {k:12} {v}")
    else:
        print("  (none)")


def main():
    ap = argparse.ArgumentParser(description="mine SPA bundles for missed attack surfaces")
    ap.add_argument("root", help="dist / chunks / apk-www directory")
    ap.add_argument("--json", dest="json_out", help="also write full result as JSON")
    a = ap.parse_args()
    if not os.path.isdir(a.root):
        sys.exit(f"not a directory: {a.root}")
    o = mine(a.root)
    report(o)
    if a.json_out:
        with open(a.json_out, "w", encoding="utf-8") as f:
            json.dump(o, f, ensure_ascii=False, indent=1)
        print(f"\n[json] {a.json_out}")


if __name__ == "__main__":
    main()
