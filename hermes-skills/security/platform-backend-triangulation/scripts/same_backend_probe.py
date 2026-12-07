#!/usr/bin/env python3
"""多域后端归属探针：同一 Bearer 打多个域名，比对返回体。

用法:
    python3 same_backend_probe.py https://a.com,https://b.com /api/user/user/info token.txt

token.txt 里放纯 token（不带 Bearer 前缀也可）。
"""
import sys

import curl_cffi.requests as requests


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    domains = [d.strip().rstrip("/") for d in sys.argv[1].split(",") if d.strip()]
    path = sys.argv[2]
    tok = ""
    if len(sys.argv) > 3:
        tok = open(sys.argv[3], encoding="utf-8").read().strip()
    if tok.lower().startswith("bearer "):
        tok = tok[7:]

    headers = {
        "Authorization": f"Bearer {tok}",
        "platform": "h5",
        "version": "1.0.0",
        "deviceid": "tri-probe",
        "Accept": "application/json",
        "User-Agent": "Mozilla/5.0 (Linux; Android 13) Chrome/131.0.0.0 Mobile",
    }

    for d in domains:
        try:
            r = requests.get(d + path, headers=headers, impersonate="chrome",
                             timeout=20, verify=False)
            body = " ".join(r.text.split())[:200]
            print(f"{d:38s} {r.status_code:3d} {len(r.content):7d}B {body}")
        except Exception as exc:  # noqa: BLE001
            print(f"{d:38s} ERR {type(exc).__name__}: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
