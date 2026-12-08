#!/usr/bin/env python3
"""PDF 拆分 — 按页拆成单文件，或按区间拆。

依赖: pypdf   (pip install pypdf)

用法:
  python scripts/split_pdf.py input.pdf --output-dir pages/
  python scripts/split_pdf.py input.pdf --output-dir pages/ --ranges 1-3,4-6,7-
"""
from __future__ import annotations

import argparse
import os
import sys

try:
    from pypdf import PdfReader, PdfWriter
except ImportError:
    sys.exit('需要 pypdf:  pip install pypdf')


def parse_ranges(spec: str, total: int) -> list[tuple[int, int]]:
    out = []
    for part in spec.split(','):
        part = part.strip()
        if not part:
            continue
        if '-' in part:
            lo, hi = part.split('-', 1)
            lo_i = int(lo) - 1 if lo else 0
            hi_i = int(hi) if hi else total
            out.append((max(0, lo_i), min(total, hi_i)))
        else:
            n = int(part)
            out.append((n - 1, n))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description='PDF 拆分')
    ap.add_argument('pdf')
    ap.add_argument('--output-dir', '-o', required=True)
    ap.add_argument('--ranges', help='如 1-3,4-6,7-（缺省逐页拆）')
    a = ap.parse_args()

    reader = PdfReader(a.pdf)
    total = len(reader.pages)
    os.makedirs(a.output_dir, exist_ok=True)

    groups = parse_ranges(a.ranges, total) if a.ranges else [(i, i + 1) for i in range(total)]
    stem = os.path.splitext(os.path.basename(a.pdf))[0]
    for lo, hi in groups:
        w = PdfWriter()
        for i in range(lo, hi):
            w.add_page(reader.pages[i])
        name = '%s_p%03d-%03d.pdf' % (stem, lo + 1, hi) if hi - lo > 1 else '%s_p%03d.pdf' % (stem, lo + 1)
        p = os.path.join(a.output_dir, name)
        with open(p, 'wb') as f:
            w.write(f)
        print('  → %-52s %d 页' % (p, hi - lo))
    print('共 %d 个文件' % len(groups))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
