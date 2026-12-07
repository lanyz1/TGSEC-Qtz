#!/usr/bin/env python3
"""Dump any xlsx (inlineStr / sharedStrings / numeric) into CSV + row stats.

Usage: python3 xlsx_dump.py <file.xlsx> [out.csv]

Handles the Java-export case where sharedStrings.xml is EMPTY and all text lives in
<c t="inlineStr"><is><t>...</t></is></c> — the reason a real 1,120-row export looks empty.
"""
import sys, csv, zipfile
from xml.etree import ElementTree as ET
from datetime import datetime, timedelta

NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'


def load_shared(z):
    out = []
    if 'xl/sharedStrings.xml' not in z.namelist():
        return out
    root = ET.fromstring(z.read('xl/sharedStrings.xml'))
    for si in root:
        out.append(''.join(t.text or '' for t in si.iter(NS + 't')))
    return out


def cell_value(c, shared):
    t = c.get('t')
    if t == 'inlineStr':
        node = c.find(NS + 'is')
        return ''.join(x.text or '' for x in node.iter(NS + 't')) if node is not None else ''
    v = c.find(NS + 'v')
    if v is None:
        return ''
    if t == 's':
        try:
            return shared[int(v.text)]
        except Exception:
            return v.text or ''
    return v.text or ''


def excel_date(v):
    try:
        f = float(v)
    except Exception:
        return None
    if 20000 < f < 60000:  # plausible Excel serial
        return (datetime(1899, 12, 30) + timedelta(days=f)).strftime('%Y-%m-%d %H:%M:%S')
    return None


def parse(path):
    z = zipfile.ZipFile(path)
    shared = load_shared(z)
    sheets = [n for n in z.namelist() if n.startswith('xl/worksheets/sheet') and n.endswith('.xml')]
    rows = []
    sheet = sheets[0]
    root = ET.fromstring(z.read(sheet))
    for rw in root.findall('.//' + NS + 'row'):
        vals = [cell_value(c, shared) for c in rw.findall(NS + 'c')]
        rows.append(vals)
    return shared, sheet, rows


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    path = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else path.rsplit('.', 1)[0] + '.csv'
    shared, sheet, rows = parse(path)
    print(f'file      {path}')
    print(f'sheet     {sheet}')
    print(f'sharedStrings entries: {len(shared)}   <- 0 does NOT mean empty')
    print(f'rows      {len(rows)}')
    if not rows:
        print('EMPTY: no <row> elements at all')
        return
    width = max(len(r) for r in rows)
    header_idx = 0
    best = -1
    for i, r in enumerate(rows[:5]):
        filled = sum(1 for x in r if x.strip())
        if filled > best:
            best, header_idx = filled, i
    print(f'header row index {header_idx} (0-based), width {width}')
    print('header    ', rows[header_idx][:12])
    for r in rows[header_idx + 1:header_idx + 4]:
        print('row       ', r[:12])
    with open(out, 'w', newline='', encoding='utf-8') as f:
        csv.writer(f).writerows(rows)
    print(f'csv       {out}')
    # quick date-serial hint on the last few columns
    sample = rows[header_idx + 1] if len(rows) > header_idx + 1 else []
    for i, v in enumerate(sample):
        d = excel_date(v)
        if d:
            print(f'note      col {i} looks like Excel date serial -> {d}')


if __name__ == '__main__':
    main()
