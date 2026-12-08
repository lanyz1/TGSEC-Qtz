#!/usr/bin/env python3
"""TrueType 字体异常扫描 — 找 fpgm 体积 / IDEF opcode / maxp 异常 / 复合字形 SHZ。

用于把「字体武器化」的判据落成可执行检查（FreeType SHZ OOB 一类）。
纯 stdlib（struct）。

用法:
  python scripts/scan_ttf.py font.ttf
  python scripts/scan_ttf.py font.ttf --json
  python scripts/scan_ttf.py --dir /usr/share/fonts --top 10
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import struct
import sys

# TrueType 指令 opcode
IDEF = 0x89
SHZ = 0x25
SHC = 0x24
SHZ0 = 0x26  # 部分实现里 SHZ 的变体


def parse_tables(data: bytes) -> dict[str, tuple[int, int]]:
    if len(data) < 12:
        raise ValueError('文件过短')
    tag = data[:4]
    if tag not in (b'\x00\x01\x00\x00', b'true', b'OTTO', b'ttcf'):
        raise ValueError('不是 TTF/OTF: %r' % tag)
    if tag == b'ttcf':
        raise ValueError('TTC 集合，需先拆单字体')
    num = struct.unpack('>H', data[4:6])[0]
    tables = {}
    off = 12
    for _ in range(num):
        if off + 16 > len(data):
            break
        t, _cs, o, l = struct.unpack('>4sIII', data[off:off + 16])
        tables[t.decode('latin-1')] = (o, l)
        off += 16
    return tables


def scan_one(path: str) -> dict:
    out: dict = {'file': path, 'flags': [], 'info': {}}
    try:
        data = open(path, 'rb').read()
    except Exception as e:  # noqa: BLE001
        out['error'] = str(e)
        return out
    out['size'] = len(data)
    try:
        tables = parse_tables(data)
    except Exception as e:  # noqa: BLE001
        out['error'] = str(e)
        return out
    out['tables'] = sorted(tables.keys())

    # ① fpgm 体积
    if 'fpgm' in tables:
        o, l = tables['fpgm']
        out['info']['fpgm_bytes'] = l
        out['info']['fpgm_instructions'] = max(0, l - 1)
        if l > 4096:
            out['flags'].append('fpgm 体积 %dB > 4KB（异常，正常字体通常 <1KB）' % l)
        elif l > 1024:
            out['flags'].append('fpgm 体积 %dB 偏大' % l)
        fpgm = data[o:o + l]
        # ② IDEF / SHZ opcode 出现次数
        out['info']['IDEF_count'] = fpgm.count(bytes([IDEF]))
        out['info']['SHZ_count'] = fpgm.count(bytes([SHZ]))
        out['info']['SHC_count'] = fpgm.count(bytes([SHC]))
        if out['info']['SHZ_count'] or out['info']['SHC_count']:
            out['flags'].append('fpgm 含 SHZ/SHC 指令（复合字形越界高危面）')
    else:
        out['info']['fpgm_bytes'] = 0

    # ③ maxp
    if 'maxp' in tables:
        o, l = tables['maxp']
        if l >= 32:
            ver, numGlyphs = struct.unpack('>IH', data[o:o + 6])
            maxPoints, maxContours, maxCompPoints, maxCompContours, _mc, _md = struct.unpack(
                '>6H', data[o + 6:o + 18])
            out['info'].update({
                'numGlyphs': numGlyphs,
                'maxPoints': maxPoints,
                'maxContours': maxContours,
                'maxCompositePoints': maxCompPoints,
                'maxCompositeContours': maxCompContours,
            })
            if numGlyphs == 0:
                out['flags'].append('numGlyphs=0（空字体，可疑）')
            if maxCompContours > 2000:
                out['flags'].append('maxCompositeContours=%d 异常大' % maxCompContours)
            if maxPoints == 0 and numGlyphs > 10:
                out['flags'].append('maxPoints=0 但 numGlyphs=%d（声明与内容不符）' % numGlyphs)

    # ④ glyf 复合字形数
    if 'glyf' in tables and 'loca' in tables and 'maxp' in tables:
        out['info']['has_glyf'] = True
        go, gl = tables['glyf']
        lo, ll = tables['loca']
        if ll >= 4:
            # 简化：只报 glyf 体积与 loca 条数
            out['info']['glyf_bytes'] = gl
            out['info']['loca_entries'] = ll // 2 if ll % 2 == 0 else ll // 4
    else:
        out['info']['has_glyf'] = False

    out['verdict'] = 'SUSPECT' if out['flags'] else 'OK'
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description='TrueType 字体异常扫描')
    ap.add_argument('file', nargs='?')
    ap.add_argument('--dir', help='扫描整个目录')
    ap.add_argument('--top', type=int, default=20, help='--dir 模式只打印最可疑的 N 个')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()

    targets: list[str] = []
    if a.file:
        targets = [a.file]
    elif a.dir:
        for ext in ('ttf', 'otf', 'TTF', 'OTF'):
            targets.extend(glob.glob(os.path.join(a.dir, '**', '*.' + ext), recursive=True))
    else:
        ap.error('需要 file 或 --dir')

    results = [scan_one(t) for t in targets]
    suspect = [r for r in results if r.get('verdict') == 'SUSPECT']
    err = [r for r in results if 'error' in r]

    if a.json:
        print(json.dumps({'total': len(results), 'suspect': len(suspect),
                          'errors': len(err), 'results': results},
                         ensure_ascii=False, indent=2))
        return 0

    print('扫描 %d 个字体：SUSPECT=%d  ERROR=%d' % (len(results), len(suspect), len(err)))
    print()
    order = sorted(results, key=lambda r: (0 if r.get('verdict') == 'SUSPECT' else 1,
                                           -r.get('info', {}).get('fpgm_bytes', 0)))
    shown = 0
    for r in order:
        if a.dir and r.get('verdict') == 'OK' and shown >= a.top:
            continue
        if 'error' in r:
            print('  [ERR]   %-52s %s' % (os.path.basename(r['file']), r['error']))
            continue
        mark = '[SUSPECT]' if r['verdict'] == 'SUSPECT' else '[ok]     '
        info = r.get('info', {})
        print('  %s %-52s fpgm=%sB IDEF=%s SHZ=%s' % (
            mark, os.path.basename(r['file']),
            info.get('fpgm_bytes', '?'), info.get('IDEF_count', '?'), info.get('SHZ_count', '?')))
        for f in r['flags']:
            print('           ! %s' % f)
        shown += 1
        if a.dir and shown >= a.top and not r.get('flags'):
            break
    return 1 if suspect else 0


if __name__ == '__main__':
    raise SystemExit(main())
