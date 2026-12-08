#!/usr/bin/env python3
"""PDF 表单填写 — 用 JSON 数据填 AcroForm，可选回读校验。

依赖: pypdf   (pip install pypdf)

用法:
  python scripts/fill_form.py template.pdf data.json out.pdf
  python scripts/fill_form.py template.pdf data.json out.pdf --validate
"""
from __future__ import annotations

import argparse
import json
import sys

try:
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import NameObject, TextStringObject, BooleanObject
except ImportError:
    sys.exit('需要 pypdf:  pip install pypdf')


def main() -> int:
    ap = argparse.ArgumentParser(description='PDF 表单填写')
    ap.add_argument('template')
    ap.add_argument('data', help='JSON：{字段名: 值}')
    ap.add_argument('output')
    ap.add_argument('--validate', action='store_true', help='填完回读确认字段值已写入')
    ap.add_argument('--flatten', action='store_true', help='尝试压平（部分阅读器支持）')
    a = ap.parse_args()

    with open(a.data, encoding='utf-8') as f:
        data = json.load(f)
    if not isinstance(data, dict):
        print('data.json 必须是对象 {字段名: 值}')
        return 2

    reader = PdfReader(a.template)
    writer = PdfWriter()
    writer.append(reader)

    avail = set((reader.get_fields() or {}).keys())
    used, unknown = [], []
    for k, v in data.items():
        if k not in avail:
            unknown.append(k)
            continue
        val = v
        if isinstance(v, bool):
            val = BooleanObject(v)
        else:
            val = TextStringObject(str(v))
        for page in writer.pages:
            try:
                writer.update_page_form_field_values(page, {k: val}|{}, auto_regenerate=False)
            except Exception:  # noqa: BLE001
                pass
        used.append(k)

    with open(a.output, 'wb') as f:
        writer.write(f)

    print('已写 %s' % a.output)
    print('  填入: %d 个字段 (%s)' % (len(used), ', '.join(used[:12])))
    if unknown:
        print('  ! 模板里没有这些字段，已跳过: %s' % ', '.join(unknown[:12]))

    if a.validate:
        back = PdfReader(a.output)
        got = back.get_fields() or {}
        ok = 0
        for k in used:
            try:
                if str(got.get(k, {}).get('/V', '')) == str(data[k]):
                    ok += 1
            except Exception:  # noqa: BLE001
                pass
        print('  回读校验: %d/%d 匹配' % (ok, len(used)))
        return 0 if ok == len(used) else 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
