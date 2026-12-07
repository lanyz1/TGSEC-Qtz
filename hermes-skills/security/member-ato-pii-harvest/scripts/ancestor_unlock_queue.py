#!/usr/bin/env python3
"""缺失用户 -> 最近已解锁祖先 的队列计算器（只读，不登录）。

用法:
  python3 ancestor_unlock_queue.py --master plain_master.json \
      --rows newadd_rows.jsonl --out queue.json

输入:
  master: {id: {phone, realname, share_id, ...}}  —— 已解锁明文库
  rows  : jsonl，每行至少含 id / share_id（可含掩码 phone、md5）
输出:
  queue.json: {"missing": [...], "ancestors": {anc_id: [missing ids]}, "noanc": [...]}

判据见 SKILL.md §3o：只登录 ancestors 里的号，noanc 那批没有登录入口。
"""
import argparse, json, sys


def load_master(path):
    with open(path, encoding='utf-8') as f:
        return {str(k): v for k, v in json.load(f).items()}


def load_rows(path):
    rows = {}
    with open(path, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            rows[str(r['id'])] = r
    return rows


def nearest_ancestor(uid, rows, master, max_hop=8):
    cur = uid
    for _ in range(max_hop):
        src = master.get(cur) or rows.get(cur)
        if not src:
            return None
        parent = str(src.get('share_id') or '0')
        if parent in ('0', 'None', ''):
            return None
        if parent in master and master[parent].get('phone'):
            return parent
        cur = parent
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--master', default='plain_master.json')
    ap.add_argument('--rows', default='newadd_rows.jsonl')
    ap.add_argument('--out', default='queue.json')
    a = ap.parse_args()

    master = load_master(a.master)
    rows = load_rows(a.rows)

    missing = [i for i in rows if i not in master]
    anc, noanc = {}, []
    for i in missing:
        p = nearest_ancestor(i, rows, master)
        if p:
            anc.setdefault(p, []).append(i)
        else:
            noanc.append(i)

    q = {'missing': missing, 'ancestors': anc, 'noanc': noanc}
    with open(a.out, 'w', encoding='utf-8') as f:
        json.dump(q, f, ensure_ascii=False)

    print('missing %d  ancestors %d  covered %d  noanc %d  -> %s' % (
        len(missing), len(anc), sum(len(v) for v in anc.values()), len(noanc), a.out))
    top = sorted(anc.items(), key=lambda kv: -len(kv[1]))[:10]
    for k, v in top:
        print('  anc %s covers %d' % (k, len(v)))


if __name__ == '__main__':
    sys.exit(main())
