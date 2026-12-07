#!/usr/bin/env python3
"""逐个探测 IP 伪造头，找出本地有效的那一个。

用法:
    python3 probe_ip_headers.py https://target/api/ping [期望特征串]

只要有一个头返回 200 且 body 含期望特征串（不传则只看 200），即判为有效头。
只打 GET，不改目标状态。
"""
import sys

import requests
import urllib3

urllib3.disable_warnings()

HEADERS = [
    "X-Forwarded-For",
    "X-Real-IP",
    "Client-IP",
    "True-Client-IP",
    "CF-Connecting-IP",
    "X-Client-IP",
    "X-Originating-IP",
    "Forwarded",
]

# 只用公网段；内网段不涨权限，部分实现还会直接 403
PROBE_IPS = ["1.1.1.1", "8.8.8.8", "114.114.114.114"]


def probe(url, marker=None, timeout=10):
    base = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
    }

    print(f"target: {url}")
    print(f"marker: {marker or '(none, 200 only)'}\n")

    # 对照组：什么头都不带
    try:
        r = requests.get(url, headers=base, timeout=timeout, verify=False)
        print(f"{'<baseline>':22s} {'':15s} {r.status_code:4d} {len(r.content):8d}")
    except Exception as exc:  # noqa: BLE001
        print(f"{'<baseline>':22s} {'':15s} ERR  {type(exc).__name__}")

    hits = []
    for name in HEADERS:
        for ip in PROBE_IPS:
            headers = dict(base)
            headers[name] = ip
            try:
                r = requests.get(url, headers=headers, timeout=timeout, verify=False)
            except Exception as exc:  # noqa: BLE001
                print(f"{name:22s} {ip:15s} ERR  {type(exc).__name__}")
                continue
            body = r.text
            ok = r.status_code == 200 and (marker is None or marker in body)
            flag = "  <== HIT" if ok else ""
            snippet = body[:50].replace("\n", " ")
            print(f"{name:22s} {ip:15s} {r.status_code:4d} {len(r.content):8d} {snippet}{flag}")
            if ok:
                hits.append((name, ip))
                break  # 这个头成立，换下一个头

    print("\n== verdict ==")
    if hits:
        name, ip = hits[0]
        print(f"有效头: {name}  (probe value {ip})")
        print("后续：每发换一个随机四段 IP，即可无限速直连，不必再上代理。")
    else:
        print("八个头全无效 —— 不是头的问题。转 egress-rotation-and-ban-hygiene。")
    return hits


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    probe(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
