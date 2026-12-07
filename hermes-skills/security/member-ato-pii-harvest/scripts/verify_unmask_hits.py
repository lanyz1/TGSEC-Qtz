#!/usr/bin/env python3
"""校验 unmask hits：只放行 parentId == masked_id 且手机号 11 位的行。

用法:
    python3 verify_unmask_hits.py hits.jsonl [master.csv] [--col-id id] [--col-phone phone]

输出: verified / dup / bad_pid / bad_tel / prefix_suffix_match 统计 + 前若干条样本
"""
import csv, json, sys
from collections import Counter


def load_hits(path):
    rows = []
    for line in open(path, encoding='utf-8', errors='ignore'):
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def main():
    hits_path = sys.argv[1]
    master = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith('--') else None
    col_id, col_phone = 'id', 'phone'
    for i, a in enumerate(sys.argv):
        if a == '--col-id':
            col_id = sys.argv[i + 1]
        if a == '--col-phone':
            col_phone = sys.argv[i + 1]

    rows = load_hits(hits_path)
    seen, verified, dups = set(), [], 0
    bad_pid = bad_tel = 0
    for d in rows:
        mid = str(d.get('masked_id', d.get('id', '')))
        pid = str(d.get('parentId', ''))
        tel = str(d.get('parentUsername', d.get('phone', '')))
        if mid in seen:
            dups += 1
            continue
        seen.add(mid)
        if pid != mid:
            bad_pid += 1
            continue
        if len(tel) != 11 or not tel.isdigit():
            bad_tel += 1
            continue
        verified.append({'id': mid, 'phone': tel, 'name': d.get('parentRealName', d.get('realname', ''))})

    print(f'lines={len(rows)} unique={len(seen)} verified={len(verified)} dup={dups} bad_pid={bad_pid} bad_tel={bad_tel}')

    if master:
        csv.field_size_limit(10 ** 9)
        masks = {}
        for r in csv.DictReader(open(master, encoding='utf-8-sig', errors='ignore')):
            masks[str(r.get(col_id))] = str(r.get(col_phone) or '')
        pm = sm = checked = 0
        for v in verified:
            m = masks.get(v['id'])
            if not m or '*' not in m:
                continue
            digits = m.strip()
            checked += 1
            if digits[:3].isdigit() and v['phone'][:3] == digits[:3]:
                pm += 1
            if digits[-4:].isdigit() and v['phone'][-4:] == digits[-4:]:
                sm += 1
        print(f'masked_checked={checked} prefix3_match={pm} suffix4_match={sm}')
        if checked and pm < checked:
            print('!! 前3位未全对 -> 存在错位命中，按分段复标定偏移')

    for v in verified[:5]:
        print(' sample', v)


if __name__ == '__main__':
    main()
