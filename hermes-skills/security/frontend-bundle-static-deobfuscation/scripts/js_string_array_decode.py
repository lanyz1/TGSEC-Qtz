#!/usr/bin/env python3
"""Static decoder for obfuscator.io / javascript-obfuscator string-array obfuscation.

Nothing obfuscated is executed. The array is extracted with a string-aware text
scan, the rotate checksum gate is re-implemented in Python (including JS NaN
semantics), and every referenced index is decoded in a single pass.

Usage:
    python3 js_string_array_decode.py bundle.js
    python3 js_string_array_decode.py bundle.js --grep 'front-api|upload'
    python3 js_string_array_decode.py bundle.js --dump decoded.json
    python3 js_string_array_decode.py bundle.js --target 0x2efec   # force checksum

Note: handles the FIRST obfuscator block in a file. Most bundles ship one.
"""
from __future__ import annotations

import argparse
import json
import re
import sys

ARR_RE = re.compile(
    r"function\s+([A-Za-z_$][\w$]*)\s*\(\s*\)\s*\{\s*(?:const|let|var)\s+"
    r"[A-Za-z_$][\w$]*\s*=\s*\["
)
OFFSET_RE = re.compile(r"([A-Za-z_$][\w$]*)\s*=\s*\1\s*-\s*(0x[0-9a-fA-F]+)")
TAIL_RE = re.compile(r"\}\s*\(\s*[A-Za-z_$][\w$]*\s*,\s*(0x[0-9a-fA-F]+)\s*\)")
CALL_RE = re.compile(r"[A-Za-z_$][\w$]*\s*\(\s*(0x[0-9a-fA-F]+)\s*\)")
WHILE_RE = re.compile(r"while\s*\(\s*!!\[\]\s*\)")
EXPR_RE = re.compile(
    r"(?:const|let|var)\s+[A-Za-z_$][\w$]*\s*=\s*(.+?);\s*if\s*\(", re.S
)

MAXPRINT = 320


def extract_array(src: str, start: int) -> list:
    """Scan from `start` (just past '[') to the matching ']', honouring strings."""
    out = []
    buf = None
    quote = ""
    i, n = start, len(src)
    while i < n:
        c = src[i]
        if buf is None:
            if c in "'\"":
                quote, buf = c, []
                i += 1
                continue
            if c == "]":
                break
            i += 1
            continue
        if c == "\\":
            nxt = src[i + 1] if i + 1 < n else ""
            if nxt == "x":
                try:
                    buf.append(chr(int(src[i + 2:i + 4], 16)))
                except ValueError:
                    buf.append(nxt)
                i += 4
                continue
            if nxt == "u":
                try:
                    buf.append(chr(int(src[i + 2:i + 6], 16)))
                except ValueError:
                    buf.append(nxt)
                i += 6
                continue
            escapes = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v"}
            buf.append(escapes.get(nxt, nxt))
            i += 2
            continue
        if c == quote:
            out.append("".join(buf))
            buf = None
            i += 1
            continue
        buf.append(c)
        i += 1
    return out


def js_parse_int(value):
    """Mimic JS parseInt: leading integer or NaN (NaN must propagate!)."""
    if not isinstance(value, str):
        return float("nan")
    m = re.match(r"^[ \t\n\r]*([+-]?\d+)", value)
    return int(m.group(1)) if m else float("nan")


def rotate_to_target(arr: list, offset: int, expr: str, target: int):
    """Rotate arr in place until the checksum matches target."""
    arr_ref = arr

    def get(idx):
        j = idx - offset
        return arr_ref[j] if 0 <= j < len(arr_ref) else None

    code = compile(translate(expr), "<checksum>", "eval")
    ns = {"_get": get, "_pi": js_parse_int}

    for rot in range(len(arr_ref) + 1):
        try:
            val = eval(code, {"__builtins__": {}}, ns)  # noqa: S307 - local static analysis
        except Exception:
            return rot, None
        if val == target:
            return rot, val
        arr_ref.append(arr_ref.pop(0))
    return len(arr_ref), None


def translate(expr: str) -> str:
    """Rewrite the JS checksum expression into Python-evaluable form."""
    expr = CALL_RE.sub(lambda m: "_get(%s)" % m.group(1), expr)
    expr = re.sub(r"\bparseInt\b", "_pi", expr)
    expr = expr.replace("!0x1", "0").replace("!0x0", "1")
    return expr


def find_formula(src: str):
    for m in WHILE_RE.finditer(src):
        seg = src[m.end():m.end() + 1600]
        em = EXPR_RE.search(seg)
        if em:
            return em.group(1)
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("bundle")
    ap.add_argument("--grep", default=None, help="regex filter on decoded values")
    ap.add_argument("--dump", default=None, help="write all decoded kv to json")
    ap.add_argument("--target", default=None, help="force checksum target, e.g. 0x2efec")
    args = ap.parse_args()

    src = open(args.bundle, encoding="utf-8", errors="ignore").read()

    m = ARR_RE.search(src)
    if not m:
        sys.exit("no string-array function found (not obfuscator.io style?)")
    arr_name = m.group(1)
    arr = extract_array(src, m.end())
    if not arr:
        sys.exit("array extracted empty")

    om = OFFSET_RE.search(src)
    offset = int(om.group(2), 16) if om else 0

    if args.target:
        target = int(args.target, 16)
    else:
        tm = TAIL_RE.search(src)
        target = int(tm.group(1), 16) if tm else None

    expr = find_formula(src)
    if expr and target is not None:
        rot, val = rotate_to_target(arr, offset, expr, target)
        print(
            "# array=%s len=%d offset=0x%x target=0x%x rotations=%d check=%s"
            % (arr_name, len(arr), offset, target, rot, val),
            file=sys.stderr,
        )
        if val is None:
            print("# WARNING: checksum never matched - decoded output is WRONG", file=sys.stderr)
    else:
        print("# no checksum recovered; array used as-is (pass --target to force)", file=sys.stderr)

    keys = sorted({int(k, 16) for k in CALL_RE.findall(src)})
    decoded = {}
    for k in keys:
        j = k - offset
        if 0 <= j < len(arr):
            decoded[k] = arr[j]

    print("# decoded %d referenced keys" % len(decoded), file=sys.stderr)

    out = {}
    for k in sorted(decoded):
        val = decoded[k]
        if args.grep and not re.search(args.grep, val, re.I):
            continue
        out["0x%x" % k] = val
        shown = val if len(val) <= MAXPRINT else val[:MAXPRINT] + "...[%d chars]" % len(val)
        print("0x%x => %s" % (k, json.dumps(shown, ensure_ascii=False)))

    if args.dump:
        json.dump(
            {"0x%x" % k: v for k, v in decoded.items()},
            open(args.dump, "w", encoding="utf-8"),
            ensure_ascii=False,
            indent=0,
        )
        print("# dumped %d -> %s" % (len(decoded), args.dump), file=sys.stderr)


if __name__ == "__main__":
    main()
