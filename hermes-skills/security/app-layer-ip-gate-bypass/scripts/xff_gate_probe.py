#!/usr/bin/env python3
"""XFF 门型探针：先打基线，再逐头试，打印 code/message 差分。

用法:
  python3 xff_gate_probe.py https://api.example /api/client/app/health '{}'

判定：只有某个头把业务 code 翻成 200 ⇒ 应用层地理门，只读那一个头。
     全部不变（且回显 socket IP）⇒ 静态白名单，换出口。
"""
import json
import ssl
import sys
import urllib.error
import urllib.request

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE

SPOOF_IP = "223.5.5.5"
HEADERS = [
    ("X-Forwarded-For", SPOOF_IP),
    ("X-Real-IP", SPOOF_IP),
    ("CF-IPCountry", "CN"),
    ("X-Client-IP", SPOOF_IP),
    ("True-Client-IP", SPOOF_IP),
    ("Client-IP", SPOOF_IP),
    ("X-Forwarded-For", f"1.1.1.1, {SPOOF_IP}"),
]


def call(url, body, extra=None):
    data = body.encode() if body else b""
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("User-Agent", "Mozilla/5.0 (Linux; Android 13)")
    for k, v in (extra or {}).items():
        req.add_header(k, v)
    op = urllib.request.build_opener(urllib.request.HTTPSHandler(context=CTX))
    try:
        with op.open(req, timeout=12) as r:
            raw = r.read().decode("utf-8", "replace")
            try:
                j = json.loads(raw)
                return r.status, str(j.get("code")), str(j.get("message"))[:40]
            except Exception:
                return r.status, "raw", raw[:60]
    except urllib.error.HTTPError as e:
        return e.code, "http", e.read()[:60].decode("utf-8", "replace")
    except Exception as e:
        return 0, "err", type(e).__name__


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    base = sys.argv[1].rstrip("/")
    path = sys.argv[2]
    body = sys.argv[3] if len(sys.argv) > 3 else "{}"
    url = base + path
    print("baseline:", call(url, body))
    for k, v in HEADERS:
        print(f"{k}: {v}", call(url, body, {k: v}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
