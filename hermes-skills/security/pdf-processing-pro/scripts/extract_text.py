#!/usr/bin/env python3
"""PDF 文本提取 — 逐页抽文字，可选保留分页标记。

依赖: pypdf   (pip install pypdf)

用法:
  python scripts/extract_text.py input.pdf
  python scripts/extract_text.py input.pdf --output text.txt
  python scripts/extract_text.py input.pdf --preserve-formatting
"""
from __future__ import annotations

import argparse
import sys

try:
    from pypdf import PdfReader
except ImportError:
    sys.exit('需要 pypdf:  pip install pypdf')


def main() -> int:
    ap = argparse.ArgumentParser(description='PDF 文本提取')
    ap.add_argument('pdf')
    ap.add_argument('--output', '-o')
    ap.add_argument('--preserve-formatting', action='store_true',
                    help='每页之间插入 === Page N === 分隔')
    ap.add_argument('--pages', help='只抽指定页，如 1-5 或 1,3,7')
    a = ap.parse_args()

    reader = PdfReader(a.pdf)
    total = len(reader.pages)
    want = set(range(total))
    if a.pages:
        want = set()
        for part in a.pages.split(','):
            if '-' in part:
                lo, hi = part.split('-', 1)
                want.update(range(int(lo) - 1, int(hi)))
            else:
                want.add(int(part) - 1)

    chunks: list[str] = []
    for i, page in enumerate(reader.pages):
        if i not in want:
            continue
        try:
            txt = page.extract_text() or ''
        except Exception as e:  # noqa: BLE001
            txt = '[提取失败: %s]' % e
        if a.preserve_formatting:
            chunks.append('=== Page %d / %d ===\n%s' % (i + 1, total, txt.rstrip()))
        else:
            chunks.append(txt.rstrip())

    out = '\n\n'.join(chunks)
    if a.output:
        with open(a.output, 'w', encoding='utf-8') as f:
            f.write(out + '\n')
        print('已写 %s  (%d 页, %d 字符)' % (a.output, len(want), len(out)))
    else:
        print(out)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
