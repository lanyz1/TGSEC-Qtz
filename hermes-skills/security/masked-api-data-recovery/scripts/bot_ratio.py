#!/usr/bin/env python3
"""机器号 / 批量注册比例测算 —— 对已导出的用户表做真实性取证。

用法:
  python3 bot_ratio.py users.jsonl --id userId --time joinTime --name userName
  python3 bot_ratio.py users.csv   --id userId --time joinTime --name userName

判定(命中任一即视为 synthetic):
  1) 同一秒注册 >= 5 个
  2) 同一分钟内连续 userId >= 20 个 (间隔 <= 2)
  3) 同一掩码手机号(前3后4, 形如 138****6781) >= 50 个号
"""
import sys, json, csv, re, collections, datetime, argparse

MASKED_PHONE = re.compile(r'^(\d{3})\*+(\d{4})$')


def load(path, idf, tf, nf):
    rows = []
    if path.lower().endswith('.csv'):
        with open(path, encoding='utf-8-sig') as f:
            for r in csv.DictReader(f):
                rows.append({'id': r.get(idf), 't': r.get(tf), 'n': r.get(nf)})
    else:
        with open(path, encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    d = json.loads(line)
                except Exception:
                    continue
                rows.append({'id': d.get(idf), 't': d.get(tf), 'n': d.get(nf)})

    out = []
    for r in rows:
        try:
            r['id'] = int(r['id'])
        except Exception:
            continue
        try:
            r['t'] = int(r['t'])
        except Exception:
            r['t'] = None
        out.append(r)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('path')
    ap.add_argument('--id', dest='idf', default='userId')
    ap.add_argument('--time', dest='tf', default='joinTime')
    ap.add_argument('--name', dest='nf', default='userName')
    ap.add_argument('--ts-unit', choices=['ms', 's'], default='ms')
    args = ap.parse_args()

    rows = load(args.path, args.idf, args.tf, args.nf)
    if not rows:
        print('没有可用记录(检查字段名是否匹配)', file=sys.stderr)
        return 1

    div = 1000 if args.ts_unit == 'ms' else 1
    bot = set()
    evidence = []

    # 1) 同一秒 >= 5
    sec = collections.defaultdict(list)
    for r in rows:
        if r['t']:
            sec[r['t'] // div].append(r['id'])
    hot = {k: v for k, v in sec.items() if len(v) >= 5}
    n1 = set()
    for v in hot.values():
        n1 |= set(v)
    bot |= n1
    for ts, ids in sorted(hot.items(), key=lambda x: -len(x[1]))[:5]:
        t = datetime.datetime.utcfromtimestamp(ts)
        evidence.append(f"  同秒 {len(ids):>3} 个  {t:%Y-%m-%d %H:%M:%S} UTC  uid {min(ids)}-{max(ids)}")

    # 2) 同一分钟连续 userId >= 20
    by_min = collections.defaultdict(list)
    for r in rows:
        if r['t']:
            by_min[r['t'] // (div * 60)].append(r)
    runs = []
    for lst in by_min.values():
        lst.sort(key=lambda x: x['id'])
        cur = [lst[0]]
        for prev, item in zip(lst, lst[1:]):
            if item['id'] - prev['id'] <= 2:
                cur.append(item)
            else:
                if len(cur) >= 20:
                    runs.append(cur)
                cur = [item]
        if len(cur) >= 20:
            runs.append(cur)
    n2 = set()
    for r_ in runs:
        n2 |= {x['id'] for x in r_}
    bot |= n2
    runs.sort(key=lambda x: -len(x))
    for r_ in runs[:5]:
        t = datetime.datetime.utcfromtimestamp(r_[0]['t'] / div)
        evidence.append(f"  连续段 {len(r_):>4} 个  {t:%m-%d %H:%M} UTC  uid {r_[0]['id']}-{r_[-1]['id']}")

    # 3) 同一掩码手机号 >= 50
    cl = collections.defaultdict(list)
    for r in rows:
        m = MASKED_PHONE.match(str(r['n'] or ''))
        if m:
            cl[(m.group(1), m.group(2))].append(r['id'])
    n3 = set()
    for (pre, suf), ids in cl.items():
        if len(ids) >= 50:
            n3 |= set(ids)
            evidence.append(f"  掩码号 {pre}****{suf}: {len(ids):,} 个号")
    bot |= n3

    total = len(rows)
    print(f"总记录        {total:,}")
    print(f"机器人/批量   {len(bot):,}  ({len(bot)/total*100:.1f}%)")
    print(f"真实用户估算  {total-len(bot):,}")
    print(f"\n判定分项: 同秒簇 {len(n1):,} / 连续段 {len(n2):,} / 掩码聚簇 {len(n3):,}")
    if evidence:
        print("\n证据簇(可直接贴进报告):")
        for e in evidence[:15]:
            print(e)

    rd, bd = collections.Counter(), collections.Counter()
    for r in rows:
        if not r['t']:
            continue
        d = datetime.datetime.utcfromtimestamp(r['t'] / div).strftime('%Y-%m-%d')
        (bd if r['id'] in bot else rd)[d] += 1
    print("\n日期        真实      机器   机器占比")
    for d in sorted(set(list(rd) + list(bd))):
        a, b = rd.get(d, 0), bd.get(d, 0)
        if a + b < 100:
            continue
        print(f"{d}  {a:>7,}  {b:>7,}   {b/(a+b)*100:>5.0f}%")
    return 0


if __name__ == '__main__':
    sys.exit(main())
