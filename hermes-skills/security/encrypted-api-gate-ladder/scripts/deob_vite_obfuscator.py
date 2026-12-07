#!/usr/bin/env python3
"""obfuscator.io (javascript-obfuscator) + Vite bundle deobfuscator.

两件事:
  1. dump 字符串表 —— 把 a9_0x32a9(0x21c) 这种取值全部还原成明文
  2. 就地替换 —— 把源码里所有 alias(0xNNN) 调用换成字符串字面量,
     产出可 grep / 可读的 .deob.js

实战验证于 2026-11 Vite + uni-app + AES-ECB 目标;通用。

用法:
    python3 deob_vite_obfuscator.py bundle.js /tmp/bundle.deob.js
    grep -oE "'/front-api/[a-zA-Z0-9_/-]+'" /tmp/bundle.deob.js | sort -u

必坑(踩过):
  * IIFE 必须一起搬。数组函数后面紧跟
        (function(a,b){ ... push(shift()) ... }(a9_0x49d0,0x2efec));
    只 copy 数组函数 → 索引整体错位,dump 出来全是垃圾。
    提取 IIFE 要从匹配点往前 rfind('(function('),不能只截 '}(arr,0x..));'。
  * 别名是一层: const _0x58c5e9=a9_0x32a9; 真实调用是 _0x58c5e9(0x21c)。
    必须先把所有 `= base` 的别名收集齐再替换。
  * 每个 chunk 自带一套字符串表(a9_/a38_/a52_),对每个文件单独跑。
"""

import re
import json
import sys
import subprocess


def extract_fn(src, sig):
    """从 sig (形如 'function a9_0x49d0(') 开始,按花括号配对截出完整函数体。"""
    start = src.find(sig)
    if start < 0:
        return None
    i = src.find('{', start)
    if i < 0:
        return None
    depth = 0
    instr = None
    esc = False
    for j in range(i, len(src)):
        ch = src[j]
        if instr:
            if esc:
                esc = False
                continue
            if ch == '\\':
                esc = True
                continue
            if ch == instr:
                instr = None
            continue
        if ch in "'\"`":
            instr = ch
            continue
        if ch == '{':
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0:
                return src[start:j + 1]
    return None


def deob(path, out=None, max_idx=0x3000):
    out = out or (path + '.deob.js')
    src = open(path, encoding='utf-8', errors='ignore').read()

    # 1) 解密函数名: 文件头通常是 const a9_0x3eb1a7 = a9_0x542b;
    m = re.search(r'const\s+(\w+)\s*=\s*(\w+)\s*;', src[:300])
    base = m.group(2) if m else None
    if not base:
        print('FAIL: 找不到 base 解密函数 (const X = Y;)')
        return None

    # 2) 数组函数名: IIFE 的第二个实参形式 }(arrName,0x2efec));
    m2 = re.search(r'\}\((\w+_0x[0-9a-f]+),(0x[0-9a-f]+)\)\);', src)
    if not m2:
        print('FAIL: 找不到字符串表 IIFE')
        return None
    arr_name = m2.group(1)

    arr = extract_fn(src, 'function %s(){' % arr_name)
    dec = extract_fn(src, 'function %s(' % base)

    # 3) IIFE 完整提取 —— 往前找开括号,往后找到闭合
    iife = ''
    s2 = src.rfind('(function(', 0, m2.start())
    if s2 >= 0:
        e2 = src.find('}(%s,' % arr_name, s2)
        if e2 >= 0:
            e2 = src.find('));', e2) + 3
            iife = src[s2:e2]

    if not arr or not dec:
        print('FAIL: arr=%s dec=%s base=%s arr_name=%s' % (bool(arr), bool(dec), base, arr_name))
        return None
    if not iife:
        print('WARN: IIFE 没提到 —— 索引可能错位,结果不可信')

    # 4) node 里跑一遍,把表 dump 成 JSON
    js = "globalThis.window=globalThis;\n" + arr + "\n" + iife + "\n" + dec + (
        "\nconst out={};\nfor(let i=0x0;i<%d;i++){"
        "try{const v=%s(i);if(typeof v==='string'){out[i]=v;}}catch(e){}}\n"
        "console.log(JSON.stringify(out));\n" % (max_idx, base)
    )
    tmp = '/tmp/_deob_dump.js'
    open(tmp, 'w').write(js)
    r = subprocess.run(['node', tmp], capture_output=True, text=True, timeout=180)
    if r.returncode != 0:
        print('NODE ERR:', r.stderr[:400])
        return None
    table = {int(k): v for k, v in json.loads(r.stdout).items()}
    print('%s: 字符串表 %d 条' % (path, len(table)))

    # 5) 收集所有指向 base 的别名
    aliases = set()
    for mm in re.finditer(r'(?:const|let|var)\s+([\w$]+)\s*=\s*' + re.escape(base) + r'\b', src):
        aliases.add(mm.group(1))
    aliases.add(base)
    print('别名 %d 个' % len(aliases))

    names = '|'.join(sorted((re.escape(n) for n in aliases), key=len, reverse=True))

    def repl(mo):
        idx = int(mo.group(2), 16)
        if idx in table:
            v = table[idx]
            if '"' in v or '\\' in v:
                return json.dumps(v)
            return "'" + v.replace("'", "\\'") + "'"
        return mo.group(0)

    out_src = re.sub(r'(' + names + r')\((0x[0-9a-f]+)\)', repl, src)
    open(out, 'w').write(out_src)
    print('-> %s (%d bytes)' % (out, len(out_src)))
    return out


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    deob(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
