#!/usr/bin/env python3
"""GET/POST method-differential sweep for AES-ECB-encrypted CN app APIs.

Many CN member-platform backends gate POST business endpoints on a per-line
config while the GET handler of the same path is ungated. This script sweeps
every extracted path with both methods and classifies the response:

  DATA  - code 200 with non-empty data
  GATE  - the known gate strings (no-line / auth / permission)
  OTHER - everything else (param validation, 404, ...)

Usage:
  python3 api_method_sweep.py --base https://host --paths paths.txt \
      --key <64-hex> [--token JWT] [--params '{"pageNum":1,"pageSize":5}'] \
      [--delay 0.3] [-o sweep.jsonl]

Requires requests + pycryptodome.
"""
import argparse
import base64
import json
import sys
import time

import requests
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad

GATE = ("暂无可用线路", "线路", "认证失败", "没有访问权限", "暂无权限")


def make_codec(key_hex):
    key = bytes.fromhex(key_hex)

    def enc(obj):
        raw = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
        return base64.b64encode(AES.new(key, AES.MODE_ECB).encrypt(pad(raw.encode(), 16))).decode()

    def dec(b64):
        return unpad(AES.new(key, AES.MODE_ECB).decrypt(base64.b64decode(b64)), 16).decode()

    return enc, dec


def parse(resp, dec):
    try:
        j = resp.json()
    except Exception:
        return None, resp.text[:300]
    if isinstance(j, dict) and isinstance(j.get("o"), str):
        try:
            j = json.loads(dec(j["o"]))
        except Exception:
            return None, resp.text[:300]
    return j, None


def classify(j, raw):
    if isinstance(j, dict):
        code = j.get("code")
        msg = str(j.get("msg") or j.get("message") or "")
        data = j.get("data")
        if code == 200 and data not in (None, "", [], {}):
            return "DATA", msg, data
        if any(g in msg for g in GATE):
            return "GATE", msg, None
        return "OTHER", msg or f"code={code}", None
    return "OTHER", (raw or "")[:120], None


def call(base, path, method, payload, headers, enc, dec, timeout):
    url = base.rstrip("/") + "/api" + path
    if method == "GET":
        q = enc(payload).replace("+", "-").replace("/", "_").rstrip("=")
        r = requests.get(url, params={"o": q}, headers=headers, timeout=timeout, verify=False)
    else:
        r = requests.post(url, data=enc(payload).encode(), headers=headers, timeout=timeout, verify=False)
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--paths", required=True, help="file with one /client/... path per line")
    ap.add_argument("--key", required=True, help="32/64 hex AES key")
    ap.add_argument("--token")
    ap.add_argument("--params", default='{"pageNum":1,"pageSize":5}')
    ap.add_argument("--delay", type=float, default=0.3)
    ap.add_argument("-o", "--output", default="method_sweep.jsonl")
    args = ap.parse_args()

    requests.packages.urllib3.disable_warnings()
    enc, dec = make_codec(args.key)
    payload = json.loads(args.params)
    headers = {"Content-Type": "application/json;charset=UTF-8", "User-Agent": "okhttp/3.12.0"}
    if args.token:
        headers["authorization"] = "Bearer " + args.token

    paths = [l.strip().strip("'\"") for l in open(args.paths) if l.strip()]
    out = open(args.output, "w", encoding="utf-8")
    summary = {"DATA": 0, "GATE": 0, "OTHER": 0}
    for path in paths:
        row = {"path": path}
        for method in ("GET", "POST"):
            try:
                r = call(args.base, path, method, payload, headers, enc, dec, 15)
                j, raw = parse(r, dec)
                kind, msg, data = classify(j, raw)
                row[method] = {"kind": kind, "msg": msg[:120], "http": r.status_code}
                summary[kind] += 1
                if kind == "DATA":
                    row[method]["sample"] = json.dumps(data, ensure_ascii=False)[:300]
                    print(f"[DATA] {method:4s} {path}  {row[method]['sample'][:140]}")
            except Exception as e:
                row[method] = {"kind": "ERR", "msg": type(e).__name__}
            time.sleep(args.delay / 2)
        out.write(json.dumps(row, ensure_ascii=False) + "\n")
        time.sleep(args.delay / 2)
    out.close()
    print("summary:", summary, "->", args.output, file=sys.stderr)


if __name__ == "__main__":
    main()
