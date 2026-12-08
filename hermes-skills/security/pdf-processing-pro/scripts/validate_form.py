#!/usr/bin/env python3
"""表单数据校验 — 拿 analyze_form.py 产出的 schema 校验一份待填 JSON。

依赖: 无（纯 stdlib）

用法:
  python scripts/validate_form.py data.json schema.json
  python scripts/validate_form.py data.json schema.json --strict
"""
from __future__ import annotations

import argparse
import json
import sys


def main() -> int:
    ap = argparse.ArgumentParser(description='表单数据校验')
    ap.add_argument('data', help='待填数据 JSON')
    ap.add_argument('schema', help='analyze_form.py 产出的 schema JSON')
    ap.add_argument('--strict', action='store_true', help='有未知字段即失败')
    a = ap.parse_args()

    try:
        data = json.load(open(a.data, encoding='utf-8'))
        schema = json.load(open(a.schema, encoding='utf-8'))
    except Exception as e:  # noqa: BLE001
        print('读文件失败: %s' % e)
        return 2

    if not isinstance(data, dict):
        print('data 必须是对象 {字段名: 值}')
        return 2

    fields = {f['name']: f for f in schema.get('fields', []) if 'name' in f}
    errors: list[str] = []
    warns: list[str] = []

    # ① 未知字段
    for k in data:
        if k not in fields:
            msg = '未知字段: %s' % k
            (errors if a.strict else warns).append(msg)

    # ② 类型 / 枚举
    for name, f in fields.items():
        if name not in data:
            continue
        v = data[name]
        t = f.get('type', '')
        if t == 'text' and not isinstance(v, (str, int, float)):
            errors.append('%s: 期望文本，得到 %s' % (name, type(v).__name__))
        if t == 'button':
            states = f.get('states') or []
            if states and str(v) not in states:
                errors.append('%s: 值 %r 不在可选项 %s 中' % (name, v, states))
        if t == 'choice':
            states = f.get('states') or []
            if states and str(v) not in states:
                warns.append('%s: 值 %r 不在候选项 %s 中' % (name, v, states[:6]))

    # ③ 缺字段提示（有 schema 但没给值）
    missing = [n for n in fields if n not in data]
    if missing:
        warns.append('未提供 %d 个字段: %s' % (len(missing), ', '.join(missing[:10])))

    print('校验 %s  against  %s' % (a.data, a.schema))
    print('  字段: data %d / schema %d' % (len(data), len(fields)))
    for w in warns:
        print('  ! %s' % w)
    for e in errors:
        print('  X %s' % e)
    if errors:
        print('结果: FAIL (%d 错 / %d 警告)' % (len(errors), len(warns)))
        return 1
    print('结果: OK (%d 警告)' % len(warns))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
