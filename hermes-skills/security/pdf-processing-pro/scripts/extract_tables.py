#!/usr/bin/env python3
"""PDF 表格提取 — 优先用 pdfplumber（精确），退回 pypdf 文本分列（近似）。

依赖: pypdf（必装）；pdfplumber（可选，装了更准）
  pip install pypdf pdfplumber

用法:
  python scripts/extract_tables.py report.pdf
  python scripts/extract_tables.py report.pdf --output tables.csv
  python scripts/extract_tables.py report.pdf --engine pypdf
"""
from __future__ import annotations

import argparse
import csv
import io
import re
import sys

try:
    from pypdf import PdfReader
except ImportError:
    sys.exit('需要 pypdf:  pip install pypdf')

try:
    import pdfplumber  # type: ignore
    HAS_PLUMBER = True
except ImportError:
    HAS_PLUMBER = False


def via_plumber(path: str) -> list[list[list[str]]]:
    out = []
    with pdfplumber.open(path) as pdf:  # type: ignore
        for page in pdf.pages:
            for tbl in page.extract_tables() or []:
                rows = [[(c or '').strip() for c in row] for row in tbl]
                if rows:
                    out.append(rows)
    return out


def via_texte(path: str) -> list[list[list[str]]]:
    """退回方案：按行切，2+ 空格或 tab 当列分隔。"""
    reader = PdfReader(path)
    tables = []
    for page in reader.pages:
        txt = page.extract_text() or ''
        rows = []
        for line in txt.split('\n'):
            line = line.rstrip()
            if not line.strip():
                continue
            cells = [c.strip() for c in re.split(r'\t+|\s{2,}', line) if c.strip()]
            if len(cells) >= 2:
                rows.append(cells)
        if rows:
            tables.append(rows)
    return tables


def main() -> int:
    ap = argparse.ArgumentParser(description='PDF 表格提取')
    ap.add_argument('pdf')
    ap.add_argument('--output', '-o')
    ap.add_argument('--engine', choices=['auto', 'plumber', 'pypdf'], default='auto')
    ap.add_argument('--format', default='csv', choices=['csv', 'excel'])
    a = ap.parse_args()

    engine = a.engine
    if engine == 'auto':
        engine = 'plumber' if HAS_PLUMBER else 'pypdf'
    if engine == 'plumber' and not HAS_PLUMBER:
        print('[!] pdfplumber 未装，退回 pypdf 近似提取（pip install pdfplumber 提升精度）')
        engine = 'pypdf'

    try:
        tables = via_plumber(a.pdf) if engine == 'plumber' else via_texte(a.pdf)
    except Exception as e:  # noqa: BLE001
        print('提取失败: %s' % e)
        return 2

    n_rows = sum(len(t) for t in tables)
    print('[engine=%s] 表 %d 个 / 行 %d' % (engine, len(tables), n_rows))
    for i, t in enumerate(tables):
        print('  #%d  %d 行 x 最多 %d 列' % (i + 1, len(t), max((len(r) for r in t), default=0)))

    if not a.output:
        for t in tables[:3]:
            for r in t[:6]:
                print('    ' + ' | '.join(r))
            print('    ---')
        return 0

    if a.output.endswith('.csv') or a.format == 'csv':
        with open(a.output, 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            for i, t in enumerate(tables):
                if i:
                    w.writerow([])
                w.writerows(t)
        print('已写 %s' % a.output)
    else:
        try:
            from openpyxl import Workbook  # type: ignore
        except ImportError:
            print('需要 openpyxl: pip install openpyxl')
            return 2
        wb = Workbook()
        wb.remove(wb.active)
        for i, t in enumerate(tables):
            ws = wb.create_sheet('table%d' % (i + 1))
            for row in t:
                ws.append(row)
        wb.save(a.output)
        print('已写 %s' % a.output)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
