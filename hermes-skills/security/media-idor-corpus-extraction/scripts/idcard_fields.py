#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""证件 OCR 文本 -> 结构化字段（GB11643 校验 + 姓名黑名单 + 分类统计）

用法:
    python3 idcard_fields.py in.csv out.csv [--raw-col raw]

in.csv 至少含一列原始 OCR 文本（默认列名 raw），可另带 cor_id/url。
输出: name, id_number, gender, birth, province, address, issue_org, validity, cor_id, url
"""
import csv, io, re, sys, json, collections

ID_RE   = re.compile(r'[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx]')
NAME_RE = re.compile(r'姓\s*[名各]?\s*[:：]?\s*([\u4e00-\u9fa5]{2,4})')
ADDR_RE = re.compile(r'住\s*址\s*[:：]?\s*([\u4e00-\u9fa5A-Za-z0-9()（）#\-—·\s]{6,60})')
ORG_RE  = re.compile(r'签发机关\s*[:：]?\s*([\u4e00-\u9fa5]{2,20})')
VAL_RE  = re.compile(r'有效期限\s*[:：]?\s*([0-9.\-]{4,30})')

BAD_WORDS = ("居民", "中华", "人民", "公安", "公民", "身份", "签发", "机关", "有效期",
             "住址", "民族", "性别", "姓名", "出生", "委员会", "公司", "中心",
             "银行", "医院", "学校", "政府")

PROV = {"11":"北京","12":"天津","13":"河北","14":"山西","15":"内蒙古",
        "21":"辽宁","22":"吉林","23":"黑龙江","31":"上海","32":"江苏",
        "33":"浙江","34":"安徽","35":"福建","36":"江西","37":"山东",
        "41":"河南","42":"湖北","43":"湖南","44":"广东","45":"广西",
        "46":"海南","50":"重庆","51":"四川","52":"贵州","53":"云南",
        "54":"西藏","61":"陕西","62":"甘肃","63":"青海","64":"宁夏",
        "65":"新疆","71":"台湾","81":"香港","82":"澳门","91":"国外"}


def clean(s):
    return re.sub(r'\s+', ' ', s or '').strip()


def valid_id(s):
    s = (s or '').strip().upper()
    if len(s) != 18 or not re.fullmatch(r'[1-9]\d{16}[\dX]', s):
        return None
    w = [7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2]
    m = '10X98765432'
    try:
        if m[sum(int(s[i]) * w[i] for i in range(17)) % 11] != s[17]:
            return None
    except Exception:
        return None
    return s


def ok_name(n):
    if not (2 <= len(n) <= 4):
        return False
    if any(w in n for w in BAD_WORDS):
        return False
    if any(ch in n for ch in '0123456789()（）'):
        return False
    return True


def parse(text):
    text = text or ''
    m = ID_RE.search(text)
    vid = valid_id(m.group(0)) if m else None
    nm = NAME_RE.search(text)
    name = clean(nm.group(1)) if nm and ok_name(nm.group(1)) else ''
    addr = ADDR_RE.search(text)
    org = ORG_RE.search(text)
    val = VAL_RE.search(text)
    return {
        'name': name,
        'id_number': vid or (m.group(0) if m else ''),
        'id_valid': bool(vid),
        'gender': ('男' if int(vid[16]) % 2 else '女') if vid else '',
        'birth': vid[6:14] if vid else '',
        'province': PROV.get(vid[:2], '') if vid else '',
        'address': clean(addr.group(1)) if addr else '',
        'issue_org': clean(org.group(1)) if org else '',
        'validity': clean(val.group(1)) if val else '',
    }


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    src, dst = sys.argv[1], sys.argv[2]
    raw_col = 'raw'
    if '--raw-col' in sys.argv:
        raw_col = sys.argv[sys.argv.index('--raw-col') + 1]

    out, seen = [], {}
    for r in csv.DictReader(io.open(src, encoding='utf-8')):
        row = parse(r.get(raw_col, ''))
        row['cor_id'] = r.get('cor_id', '')
        row['url'] = r.get('url', '')
        key = row['id_number'] if row['id_valid'] else (
            ('N:' + row['name'] + '|' + row['address'][:16]) if row['name'] else '')
        if not key or key in seen:
            continue
        seen[key] = row
        out.append(row)

    fields = ['name', 'id_number', 'gender', 'birth', 'province', 'address',
              'issue_org', 'validity', 'cor_id', 'url']
    with open(dst, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for row in sorted(out, key=lambda x: x['id_number']):
            w.writerow({k: row.get(k, '') for k in fields})

    ids = [r for r in out if r['id_valid']]
    stats = {
        'people': len(out),
        'valid_id': len(ids),
        'named': sum(1 for r in out if r['name']),
        'age55plus': sum(1 for r in ids if r['birth'][:4].isdigit() and int(r['birth'][:4]) <= 1969),
        'gender': dict(collections.Counter(r['gender'] for r in ids)),
        'province_top10': dict(collections.Counter(r['province'] for r in ids).most_common(10)),
    }
    print(json.dumps(stats, ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
