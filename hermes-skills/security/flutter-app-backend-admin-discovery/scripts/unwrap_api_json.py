#!/usr/bin/env python3
"""Decode API envelopes of the form {"code":200,"data":"<base64>"} where the
base64 decodes to a few random chars followed by base64(JSON).

Usage: python3 unwrap_api_json.py '<data-string-or-json-file>'
Prints the decoded JSON, or the raw data if it is not wrapped.
"""
import base64
import json
import sys


def unwrap(data: str):
    try:
        raw = base64.b64decode(data)
    except Exception:
        return None
    for pre in range(4):
        try:
            pt = base64.b64decode(b"A" * pre + raw + b"===")
        except Exception:
            continue
        i = pt.find(b'{"')
        if i >= 0:
            try:
                return json.loads(pt[i:])
            except Exception:
                continue
    return None


if __name__ == "__main__":
    arg = sys.argv[1]
    if arg.endswith(".json"):
        j = json.load(open(arg, encoding="utf-8"))
        data = j.get("data", j)
    else:
        data = arg
    out = unwrap(data) if isinstance(data, str) else None
    print(json.dumps(out if out is not None else data, ensure_ascii=False, indent=1))
