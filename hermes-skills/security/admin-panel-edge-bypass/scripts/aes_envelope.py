#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AES 信封编码器 —— 把 JSON 包成 {"X": "<base64 密文>"}。

适用：前端 bundle 里形如
    {X: encrypt(JSON.stringify(payload), {key: parse(t.k), iv: parse(t.v)})}
的接口（k/v 通常由同源接口下发，base64 编码）。

用法：
    python3 aes_envelope.py <k_b64> <v_b64> '{"name":"x","password":"..."}'
    echo '<json>' | python3 aes_envelope.py <k_b64> <v_b64> -

输出：可以直接作为 requests 的 json= 传的字典。
依赖：node（Node 10+ 自带 crypto）。
"""
import json
import subprocess
import sys

NODE_SRC = r'''
const c = require("crypto");
const key = Buffer.from(process.argv[1], "base64");
const iv  = Buffer.from(process.argv[2], "base64");
const ci = c.createCipheriv("aes-256-cbc", key, iv);
const out = Buffer.concat([ci.update(process.argv[3], "utf8"), ci.final()]).toString("base64");
process.stdout.write(out);
'''


def encrypt(k_b64: str, v_b64: str, obj) -> dict:
    """obj -> {"X": base64(AES-256-CBC(json))}"""
    plain = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    out = subprocess.check_output(
        ["node", "-e", NODE_SRC, k_b64, v_b64, plain], timeout=20
    ).decode()
    return {"X": out}


def main():
    if len(sys.argv) < 4:
        print(__doc__)
        return 1
    k, v, payload = sys.argv[1], sys.argv[2], sys.argv[3]
    if payload == "-":
        payload = sys.stdin.read()
    print(json.dumps(encrypt(k, v, json.loads(payload)), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
