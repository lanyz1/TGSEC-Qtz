#!/usr/bin/env python3
"""PDF 合并 — 多文件按给定顺序拼成一个。

依赖: pypdf   (pip install pypdf)

用法:
  python scripts/merge_pdfs.py a.pdf b.pdf c.pdf --output merged.pdf
"""
from __future__ import annotations

import argparse
import sys

try:
    from pypdf import PdfReader, PdfWriter
except ImportError:
    sys.exit('需要 pypdf:  pip install pypdf')


def main() -> int:
    ap = argparse.ArgumentParser(description='PDF 合并')
    ap.add_argument('inputs', nargs='+', help='按顺序拼接的 PDF 列表')
    ap.add_argument('--output', '-o', required=True)
    ap.add_argument('--bookmarks', action='store_true', help='为每个源文件加书签')
    a = ap.parse_args()

    writer = PdfWriter()
    for idx, path in enumerate(a.inputs):
        reader = PdfReader(path)
        start = len(writer.pages)
        for page in reader.pages:
            writer.add_page(page)
        if a.bookmarks:
            writer.add_outline_item(path.rsplit('/', 1)[-1], start)
        print('  + %-50s %3d 页' % (path, len(reader.pages)))

    with open(a.output, 'wb') as f:
        writer.write(f)
    print('已写 %s  共 %d 页' % (a.output, len(writer.pages)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
