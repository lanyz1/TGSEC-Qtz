#!/usr/bin/env python3
"""Endpoint x method matrix for global non-GET gates.

Finds API paths that pass a global "all non-GET blocked" filter.
A PASS is any response that does NOT match the gate regex.

Usage:
  python3 method_matrix.py --base https://host --token "<bearer>" --paths paths.txt
  python3 method_matrix.py ... --envelope /path/to/module.py   # module exposes enc(dict)->str
  python3 method_matrix.py ... --gate-re "暂无可用线路|暂无权限"

paths.txt: one API path per line (e.g. /client/mine/getCustomerInfo).
--prefix is prepended to every path (default /api).
"""
import argparse
import concurrent.futures as cf
import importlib.util
import json
import re

import requests


def load_enc(path):
    if not path:
        return None
    spec = importlib.util.spec_from_file_location("envmod", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.enc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--prefix", default="/api")
    ap.add_argument("--token", default="")
    ap.add_argument("--paths", required=True)
    ap.add_argument("--envelope", default="", help="python file exposing enc(dict)->str")
    ap.add_argument("--body", default="{}", help="JSON body passed to enc()")
    ap.add_argument("--gate-re", default="暂无可用线路|暂无权限|Not Allowed|Access Denied|认证失败")
    ap.add_argument("--methods", default="PUT,PATCH,DELETE")
    ap.add_argument("--timeout", type=float, default=8)
    ap.add_argument("--workers", type=int, default=24)
    ap.add_argument("--out", default="method_matrix.json")
    args = ap.parse_args()

    enc = load_enc(args.envelope)
    gate = re.compile(args.gate_re)
    paths = [l.strip() for l in open(args.paths, encoding="utf-8") if l.strip() and not l.startswith("#")]
    methods = [m.strip().upper() for m in args.methods.split(",") if m.strip()]

    headers = {"User-Agent": "okhttp/3.12.0", "Content-Type": "application/json;charset=UTF-8"}
    if args.token:
        headers["authorization"] = "Bearer " + args.token

    def call(method, path):
        try:
            body = enc(json.loads(args.body)) if enc else args.body
            r = requests.request(
                method,
                args.base.rstrip("/") + args.prefix + path,
                data=body.encode() if isinstance(body, str) else body,
                headers=headers,
                timeout=args.timeout,
                verify=False,
            )
            return method, path, r.status_code, r.text[:400]
        except Exception as e:
            return method, path, 0, "ERR " + str(e)[:120]

    tasks = [(m, p) for p in paths for m in methods]
    hits = []
    with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
        for method, path, code, text in ex.map(lambda t: call(*t), tasks):
            if code and not gate.search(text):
                hits.append({"method": method, "path": path, "status": code, "body": text})
                print("[PASS] %s %s -> %s %s" % (method, path, code, text[:160].replace("\n", " ")), flush=True)

    json.dump(hits, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("done: %d requests, %d pass -> %s" % (len(tasks), len(hits), args.out))


if __name__ == "__main__":
    requests.packages.urllib3.disable_warnings()
    main()
