#!/usr/bin/env python3
"""PDF 表单分析 — 抽出全部 AcroForm 字段，生成可填写的 JSON schema。

依赖: pypdf   (pip install pypdf)

用法:
  python scripts/analyze_form.py input.pdf
  python scripts/analyze_form.py input.pdf --output fields.json
  python scripts/analyze_form.py input.pdf --verbose
"""
from __future__ import annotations

import argparse
import json
import sys

try:
    from pypdf import PdfReader
except ImportError:
    sys.exit('需要 pypdf:  pip install pypdf')


def main() -> int:
    ap = argparse.ArgumentParser(description='PDF 表单分析')
    ap.add_argument('pdf')
    ap.add_argument('--output', '-o')
    ap.add_argument('--verbose', '-v', action='store_true')
    a = ap.parse_args()

    reader = PdfReader(a.pdf)
    try:
        raw = reader.get_fields() or {}
    except Exception as e:  # noqa: BLE001
        print('读字段失败: %s' % e)
        return 2

    if not raw:
        print('该 PDF 无 AcroForm 字段')
        if a.output:
            with open(a.output, 'w', encoding='utf-8') as f:
                json.dump({'fields': [], 'count': 0}, f, ensure_ascii=False, indent=2)
        return 1

    schema: dict = {'fields': [], 'count': len(raw)}
    for name, f in raw.items():
        try:
            ft = f.get('/FT', '')
            val = f.get('/V', '')
            states = []
            if '/_States_' in f:
                states = [str(x) for x in f['/_States_']]
            entry = {
                'name': name,
                'type': {b'/Tx': 'text', b'/Btn': 'button', b'/Ch': 'choice',
                         b'/Sig': 'signature'}.get(ft, str(ft)),
                'current': str(val) if val else '',
                'states': states,
            }
            if a.verbose:
                entry['flags'] = str(f.get('/Ff', ''))
            schema['fields'].append(entry)
        except Exception as e:  # noqa: BLE001
            schema['fields'].append({'name': name, 'error': str(e)[:120]})

    # 按类型统计
    types: dict[str, int] = {}
    for f in schema['fields']:
        types[f.get('type', '?')] = types.get(f.get('type', '?'), 0) + 1
    schema['by_type'] = types
    print('字段 %d 个: %s' % (len(schema['fields']), json.dumps(types, ensure_ascii=False)))
    for f in schema['fields'][:20]:
        print('  %-40s %-10s %s' % (f['name'], f.get('type', '?'),
                                    ('= ' + f['current'][:30]) if f.get('current') else ''))

    if a.output:
        with open(a.output, 'w', encoding='utf-8') as fh:
            json.dump(schema, fh, ensure_ascii=False, indent=2)
        print('已写 %s' % a.output)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
