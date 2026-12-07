#!/usr/bin/env python3
"""解 cloaking 落地页里的 window.data_char（单字节 XOR）。

用法:
    python3 cloak_xor.py https://cdn.example:8443/api/c/abc123
    python3 cloak_xor.py page.html

思路: 取 data_char 字符串（或整页），逐 key 0..255 异或，命中分组键/.com 即输出。
"""
import re
import sys

MARKERS = ('"zhongguo"', '"jingwai"', '"zhongzhuan"', '"yange"', '.com', '.cn', 'http')


def load(src: str) -> str:
    if src.startswith("http"):
        import curl_cffi.requests as requests
        r = requests.get(src, impersonate="chrome", timeout=20, verify=False)
        return r.text
    return open(src, encoding="utf-8", errors="ignore").read()


def extract(body: str) -> str:
    for pat in (r'data_char\s*=\s*["\']([^"\']{20,})["\']',
                r'data_char\s*=\s*([A-Za-z0-9+/=]{20,})'):
        m = re.search(pat, body)
        if m:
            return m.group(1)
    return body


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    raw = extract(load(sys.argv[1]))
    hits = 0
    for key in range(256):
        try:
            dec = "".join(chr(ord(c) ^ key) for c in raw)
        except Exception:  # noqa: BLE001
            continue
        score = sum(1 for m in MARKERS if m in dec)
        if score >= 2:
            hits += 1
            print(f"=== key 0x{key:02X} (score {score}) ===")
            print(dec[:800])
            print()
    if not hits:
        print("no single-byte XOR hit; try base64/unquote first or inspect the page manually")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
