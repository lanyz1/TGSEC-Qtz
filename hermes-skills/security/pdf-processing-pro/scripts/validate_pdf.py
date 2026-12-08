#!/usr/bin/env python3
"""PDF 结构校验 — 页数 / 加密 / 表单 / 元数据 / 可提取性。

依赖: pypdf   (pip install pypdf)

用法:
  python scripts/validate_pdf.py input.pdf
  python scripts/validate_pdf.py input.pdf --json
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
    ap = argparse.ArgumentParser(description='PDF 结构校验')
    ap.add_argument('pdf')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()

    info: dict = {'file': a.pdf, 'ok': True, 'errors': [], 'warnings': []}
    try:
        reader = PdfReader(a.pdf)
    except Exception as e:  # noqa: BLE001
        info['ok'] = False
        info['errors'].append('无法打开: %s' % e)
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return 2

    info['pages'] = len(reader.pages)
    info['encrypted'] = bool(reader.is_encrypted)
    try:
        info['meta'] = {k: str(v) for k, v in (reader.metadata or {}).items()}
    except Exception:  # noqa: BLE001
        info['meta'] = {}
        info['warnings'].append('元数据不可读')

    # 表单
    try:
        fields = reader.get_fields() or {}
        info['form_fields'] = sorted(fields.keys())
    except Exception:  # noqa: BLE001
        info['form_fields'] = []

    # 可提取性抽样（首页）
    if info['pages']:
        try:
            t = reader.pages[0].extract_text() or ''
            info['first_page_chars'] = len(t)
            if len(t.strip()) == 0:
                info['warnings'].append('首页无可提取文本（可能为扫描件，需 OCR）')
        except Exception as e:  # noqa: BLE001
            info['warnings'].append('首页提取失败: %s' % e)

    if info['pages'] == 0:
        info['ok'] = False
        info['errors'].append('0 页')

    if a.json:
        print(json.dumps(info, ensure_ascii=False, indent=2))
    else:
        print('文件     : %s' % info['file'])
        print('状态     : %s' % ('OK' if info['ok'] else 'FAIL'))
        print('页数     : %d' % info.get('pages', 0))
        print('加密     : %s' % ('是' if info.get('encrypted') else '否'))
        print('表单字段 : %d' % len(info.get('form_fields', [])))
        if info.get('form_fields'):
            print('           %s' % ', '.join(info['form_fields'][:12]))
        print('首页字符 : %s' % info.get('first_page_chars', '?'))
        for w in info['warnings']:
            print('  ! %s' % w)
        for e in info['errors']:
            print('  X %s' % e)
    return 0 if info['ok'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
