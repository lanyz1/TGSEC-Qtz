#!/usr/bin/env python3
"""Decode offset-base64 JSON from Chinese Go/proto APIs.

Usage:
  python3 decode_offset_b64.py '<base64-data>'
  echo '<base64-data>' | python3 decode_offset_b64.py
"""
import base64
import json
import sys


def decode(data: str):
    b = base64.b64decode(data)
    for pre in range(4):
        try:
            pt = base64.b64decode(b"A" * pre + b + b"===")
        except Exception:
            continue
        i = pt.find(b'{"')
        if i >= 0:
            return json.loads(pt[i:])
    return None


if __name__ == "__main__":
    raw = sys.argv[1] if len(sys.argv) > 1 else sys.stdin.read().strip()
    out = decode(raw)
    print(json.dumps(out, ensure_ascii=False, indent=1) if out else "decode failed")
