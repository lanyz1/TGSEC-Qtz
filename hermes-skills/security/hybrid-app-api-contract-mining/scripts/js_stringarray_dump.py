#!/usr/bin/env python3
"""Deobfuscate a javascript-obfuscator string-array bundle (uni-app / SPA).

What it does:
  1. locate the string-array function and its decoder function
  2. cut the file right after the array-rotation IIFE `}(<arrayFn>,0xNNNN)`
     and close the dangling paren so the prefix is valid JS on its own
  3. run the prefix in node, dump index -> decoded string
  4. rewrite every `alias(0xNNNN)` call site to a string literal

Usage:
  python3 js_stringarray_dump.py app-service.js -o deob.js [--strings strings.json] [--max-index 0x4000]

Requires node on PATH and nothing else.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

ARRAY_FN_RE = re.compile(
    r"function\s+([A-Za-z0-9_$]+)\s*\(\s*\)\s*\{\s*var\s+_0x[0-9a-fA-F]+\s*=\s*\["
)


def find_array_fn(src):
    m = ARRAY_FN_RE.search(src)
    return m.group(1) if m else None


def find_decoder_fn(src, arr_fn):
    start = src.find("function " + arr_fn)
    if start < 0:
        return None
    for m in re.finditer(r"function\s+([A-Za-z0-9_$]+)\s*\([^)]*\)\s*\{", src[start:]):
        name = m.group(1)
        if name == arr_fn:
            continue
        body = src[start + m.start(): start + m.start() + 2500]
        if "decodeURIComponent" in body and "charAt" in body:
            return name
    return None


def find_cut(src, arr_fn):
    pat = re.compile(r"\}\(\s*" + re.escape(arr_fn) + r"\s*,\s*0x[0-9a-fA-F]+\s*\)")
    last = None
    for m in pat.finditer(src):
        last = m
    return last.end() if last else None


def dump_strings(src, arr_fn, dec_fn, cut, out_path, max_index):
    dump_js = (
        "\n;(function(){\n"
        f"  var arr={arr_fn}();\n"
        "  var out={};\n"
        f"  for (var i=0;i<{max_index};i++){{\n"
        f"    try {{ var v={dec_fn}(i); if (typeof v==='string' && v.length) out[i]=v; }} catch(e){{}}\n"
        "  }\n"
        f"  require('fs').writeFileSync({json.dumps(out_path)}, JSON.stringify(out));\n"
        "  console.log('DUMPED='+Object.keys(out).length+' ARR='+arr.length);\n"
        "})();\n"
    )
    # the outer '(' that wraps the rotation expression usually needs closing
    for closer in (",0)", ")", ";", ""):
        tmpdir = tempfile.mkdtemp(prefix="deob-")
        js = os.path.join(tmpdir, "prefix.js")
        with open(js, "w", encoding="utf-8") as f:
            f.write(src[:cut] + closer + dump_js)
        proc = subprocess.run(["node", js], capture_output=True, text=True, timeout=180)
        if proc.returncode == 0 and os.path.exists(out_path):
            print(proc.stdout.strip() or "node ok", file=sys.stderr)
            with open(out_path, encoding="utf-8") as f:
                return {int(k): v for k, v in json.load(f).items()}
        print(f"closer {closer!r} failed: {proc.stderr.strip().splitlines()[-1:]}", file=sys.stderr)
    raise SystemExit("all closers failed - inspect the rotation IIFE manually")


def build_aliases(src, dec_fn):
    aliases = {dec_fn}
    changed = True
    while changed:
        changed = False
        for m in re.finditer(r"([A-Za-z0-9_$]+)\s*=\s*([A-Za-z0-9_$]+)\s*;", src):
            lhs, rhs = m.group(1), m.group(2)
            if rhs in aliases and lhs not in aliases:
                aliases.add(lhs)
                changed = True
    return aliases


def rewrite(src, aliases, mapping):
    names = "|".join(sorted((re.escape(a) for a in aliases), key=len, reverse=True))
    pat = re.compile(r"\b(" + names + r")\(\s*(0x[0-9a-fA-F]+|\d+)\s*\)")

    def sub(m):
        idx = int(m.group(2), 0)
        if idx in mapping:
            val = mapping[idx].replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n")
            return "'" + val + "'"
        return m.group(0)

    return pat.subn(sub, src)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("js")
    ap.add_argument("-o", "--output", default="deob.js")
    ap.add_argument("--strings", default="strings.json")
    ap.add_argument("--max-index", default="0x4000")
    args = ap.parse_args()

    src = open(args.js, encoding="utf-8", errors="ignore").read()
    arr_fn = find_array_fn(src)
    if not arr_fn:
        raise SystemExit("string-array function not found")
    dec_fn = find_decoder_fn(src, arr_fn)
    if not dec_fn:
        raise SystemExit("decoder function not found")
    cut = find_cut(src, arr_fn)
    if not cut:
        raise SystemExit("rotation IIFE not found")
    print(f"array={arr_fn} decoder={dec_fn} cut={cut}", file=sys.stderr)

    mapping = dump_strings(src, arr_fn, dec_fn, cut, args.strings, args.max_index)
    aliases = build_aliases(src, dec_fn)
    out, n = rewrite(src, aliases, mapping)
    with open(args.output, "w", encoding="utf-8") as f:
        f.write(out)
    print(f"strings={len(mapping)} aliases={len(aliases)} replaced={n} -> {args.output}")


if __name__ == "__main__":
    main()
