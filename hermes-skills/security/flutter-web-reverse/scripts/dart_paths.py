#!/usr/bin/env python3
"""从 Flutter Web 的 main.dart.js 提取 API 路径。

用法:
    python3 dart_paths.py ./main.dart.js
    python3 dart_paths.py https://target/assets/main.dart.js
"""
import re
import sys

import requests

PAT = re.compile(
    r'["\x27](/(?:api|v\\d|admin|auth|user|media|upload)[A-Za-z0-9_/{}$.\\-]{2,80})["\x27]'
)


def load(src: str) -> str:
    if src.startswith("http"):
        r = requests.get(src, timeout=60, headers={"User-Agent": "Mozilla/5.0 Chrome/156"})
        r.raise_for_status()
        return r.text
    with open(src, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(2)
    js = load(sys.argv[1])
    print(f"# size={len(js)}")
    hits = sorted(set(PAT.findall(js)))
    for p in hits:
        print(p)
    print(f"# total={len(hits)}")


if __name__ == "__main__":
    main()
