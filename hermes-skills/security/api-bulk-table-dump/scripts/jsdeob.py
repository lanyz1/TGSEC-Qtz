#!/usr/bin/env python3
"""javascript-obfuscator 字符串数组还原（旋转 IIFE + 多解码器 + 全部别名）。

用法: python3 jsdeob.py <bundle.js> <out.deob.js>
产出: out.deob.js + out.deob.js.strings.txt（去重字符串表，直接 grep 路由/域名/密钥）
依赖: node（已在 PATH）

原理: 字符串数组函数 + 旋转 IIFE + 解码器 function(i){i=i-0xNN; return arr[i]}，
每个函数顶部 const _0x1=解码器; 然后 _0x1(0xNN) 调用。漏掉旋转 IIFE 会解出全错的字符串，
所以 prelude 必须把旋转段一并 eval。
"""
import os
import re
import subprocess
import sys
import tempfile

NODE = r'''
const fs = require('fs');
const mod = require('__PRELUDE__');
const inPath = process.argv[2], outPath = process.argv[3];
let src = fs.readFileSync(inPath, 'utf8');
const decNames = Object.keys(mod);
const aliasMap = new Map();
for (const dn of decNames) {
  aliasMap.set(dn, mod[dn]);
  const re = new RegExp(`([A-Za-z_$][\\w$]*)\\s*=\\s*${dn}\\b`, 'g');
  let m; while ((m = re.exec(src))) aliasMap.set(m[1], mod[dn]);
}
let replaced = 0, failed = 0;
for (const [alias, fn] of aliasMap) {
  const re = new RegExp(`\\b${alias.replace(/\$/g, '\\$')}\\s*\\(\\s*(0x[0-9a-fA-F]+)\\s*\\)`, 'g');
  src = src.replace(re, (full, hex) => {
    let v; try { v = fn(parseInt(hex, 16)); } catch (e) { v = undefined; }
    if (typeof v !== 'string') { failed++; return full; }
    replaced++; return JSON.stringify(v);
  });
}
fs.writeFileSync(outPath, src);
const set = new Set(); const re2 = /"((?:[^"\\\\]|\\\\.){2,200})"/g; let s;
while ((s = re2.exec(src))) set.add(s[1]);
fs.writeFileSync(outPath + '.strings.txt', [...set].sort().join('\n'));
console.error(`decoders=${decNames.length} aliases=${aliasMap.size} replaced=${replaced} failed=${failed}`);
console.log('ok', src.length);
'''


def slice_braces(s, start):
    i = s.index('{', start)
    depth = 0
    j = i
    q = None
    while j < len(s):
        c = s[j]
        if q:
            if c == '\\':
                j += 2
                continue
            if c == q:
                q = None
        elif c in ('"', "'", '`'):
            q = c
        elif c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return s[start:j + 1]
        j += 1
    raise SystemExit('unterminated brace')


def slice_parens(s, start):
    i = s.index('(', start)
    depth = 0
    j = i
    q = None
    while j < len(s):
        c = s[j]
        if q:
            if c == '\\':
                j += 2
                continue
            if c == q:
                q = None
        elif c in ('"', "'", '`'):
            q = c
        elif c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
            if depth == 0:
                return s[start:j + 1]
        j += 1
    raise SystemExit('unterminated paren')


def score(b):
    return len(re.findall(r"'[^']{2,80}'", b)) + len(re.findall(r'"[^"]{2,80}"', b))


def main():
    if len(sys.argv) < 3:
        raise SystemExit('usage: jsdeob.py <bundle.js> <out.deob.js>')
    src_path, out_path = sys.argv[1], sys.argv[2]
    src = open(src_path, encoding='utf-8', errors='ignore').read()
    defs = []
    for m in re.finditer(r'function\s+([A-Za-z_$][\w$]*)\s*\(', src):
        try:
            defs.append((m.group(1), slice_braces(src, m.start()), m.start()))
        except SystemExit:
            continue
    arr_name, arr_body, arr_pos = max(defs, key=lambda d: score(d[1]))
    decs = [(n, b) for n, b, _p in defs
            if n != arr_name and arr_name in b and re.search(r'-\s*0x[0-9a-f]+', b)]
    if not decs:
        raise SystemExit('decoder not found')
    rot = ''
    for m in re.finditer(r'\(function\s*\(', src[:arr_pos]):
        end = slice_parens(src, m.start())
        if arr_name in end:
            rot = end
            break
    prelude = rot + '\n' + arr_body + '\n'
    for n, b in decs:
        prelude += b + '\n'
    prelude += 'module.exports={' + ','.join('%s:%s' % (n, n) for n, _ in decs) + '};\n'
    fd, pre = tempfile.mkstemp(suffix='.prelude.js')
    with os.fdopen(fd, 'w') as f:
        f.write(prelude)
    js = tempfile.NamedTemporaryFile('w', suffix='.deob.js', delete=False)
    js.write(NODE.replace('__PRELUDE__', pre))
    js.close()
    try:
        r = subprocess.run(['node', js.name, src_path, out_path], capture_output=True, text=True)
        sys.stderr.write(r.stderr)
        print(r.stdout.strip())
        if r.returncode != 0:
            raise SystemExit('node failed')
    finally:
        os.unlink(js.name)
        os.unlink(pre)


if __name__ == '__main__':
    main()
