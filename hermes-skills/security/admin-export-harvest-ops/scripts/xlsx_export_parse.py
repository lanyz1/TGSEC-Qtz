#!/usr/bin/env python3
"""后台导出 xlsx 全量解析器 —— 绕开 openpyxl 的假 dimension,读完所有 sheet。

用法:
    python3 xlsx_export_parse.py <file.xlsx> [out.csv]

为什么不用 openpyxl:
    导出文件的 <dimension ref="A1"/> 常是假声明,openpyxl read_only=True
    会返回 0 行 0 列;实测 3 sheet / 147,814 行的短信导出被读成 1 行。

为什么必须读所有 sheet:
    导出按 65,536 行分 sheet(65537 行含表头),只读 sheet1 会漏掉后面几万个会员。

输出:合并后的 CSV + 三行统计(总行数 / 含 11 位手机号的行数 / 去重手机号数)。
"""
import sys, re, csv, zipfile
from xml.etree import ElementTree as ET

NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
PH = re.compile(r'^1[3-9]\d{9}$')


def col_of(ref):
    m = re.match(r'([A-Z]+)', ref or '')
    return m.group(1) if m else ''


def cell_text(c):
    if c.get('t') == 'inlineStr':
        isn = c.find(NS + 'is')
        return ''.join(x.text or '' for x in isn.iter(NS + 't')) if isn is not None else ''
    v = c.find(NS + 'v')
    return v.text if v is not None else ''


def parse_sheet(z, name):
    root = ET.fromstring(z.read(name))
    rows = []
    for row in root.iter(NS + 'row'):
        vals = {}
        for c in row.iter(NS + 'c'):
            vals[col_of(c.get('r'))] = cell_text(c)
        rows.append(vals)
    return rows


def main():
    src = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else src.rsplit('.', 1)[0] + '_ALL.csv'
    z = zipfile.ZipFile(src)
    sheets = sorted(n for n in z.namelist() if re.match(r'xl/worksheets/sheet\d+\.xml$', n))
    header, keys, body = None, None, []
    for s in sheets:
        rr = parse_sheet(z, s)
        if not rr:
            continue
        if header is None:
            keys = sorted(rr[0].keys(), key=lambda c: (len(c), c))
            header = [rr[0].get(k, '') for k in keys]
            rr = rr[1:]
        body.extend(rr)
    if header is None:
        print('EMPTY', src)
        return
    with open(out, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(header)
        for r in body:
            w.writerow([r.get(k, '') for k in keys])
    phones, hits = set(), 0
    for r in body:
        got = False
        for v in r.values():
            v = (v or '').strip()
            if PH.match(v):
                phones.add(v)
                got = True
        hits += got
    print('sheets=%d rows=%d cols=%d' % (len(sheets), len(body), len(header)))
    print('rows_with_plain_mobile=%d unique_mobile=%d' % (hits, len(phones)))
    print('written', out)


if __name__ == '__main__':
    main()
