#!/usr/bin/env python3
"""扫描技能库：找真正可精简的（重复族 / 桩卡 / 无用重资产）。只读，不删。"""
import os, re, json, sqlite3, collections, itertools, hashlib

DB = '/root/.hermes/arsenal/arsenal.db'
ROOT = '/root/.hermes/skills'

con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
rows = [dict(r) for r in con.execute(
    "select name,description,tags,category,status,path,body_path,use_count from skills")]

def dir_size(p):
    d = os.path.dirname(p); tot = 0; nf = 0
    for r, _, fs in os.walk(d):
        for f in fs:
            try:
                tot += os.path.getsize(os.path.join(r, f)); nf += 1
            except OSError:
                pass
    return tot, nf

CJK = re.compile(r'[\u4e00-\u9fff]')
WORD = re.compile(r'[a-z0-9][a-z0-9\.\-_/]{1,}')
STOP = set('security pentest test testing attack attacks target targets use used when 用于 使用 目标 测试 攻击 渗透 一份 以及 通过 可以 需要 进行 常见 完整 相关'.split())

def toks(s):
    s = (s or '').lower()
    t = set(WORD.findall(s))
    cj = ''.join(CJK.findall(s))
    t |= {cj[i:i+2] for i in range(len(cj)-1)}
    return {x for x in t if x not in STOP and len(x) > 1}

cards = []
for r in rows:
    try:
        body = open(r['body_path'], encoding='utf-8', errors='replace').read()
    except OSError:
        body = ''
    sz, nf = dir_size(r['path'])
    cards.append({**r, 'md_size': len(body.encode('utf-8')), 'dir_size': sz, 'files': nf,
                  'body': body, 'dtok': toks(r['description']), 'btok': toks(body[:4000])})

# ---------- 1. 近似重复（描述 Jaccard + 正文前4k Jaccard） ----------
inv = collections.defaultdict(list)
for i, c in enumerate(cards):
    for t in c['dtok']:
        inv[t].append(i)
pairs = collections.Counter()
for t, ids in inv.items():
    if len(ids) > 60:
        continue
    for a, b in itertools.combinations(sorted(ids), 2):
        pairs[(a, b)] += 1
cand = [(n, a, b) for (a, b), n in pairs.items() if n >= 3]
dups = []
for n, a, b in cand:
    A, B = cards[a], cards[b]
    jd = len(A['dtok'] & B['dtok']) / max(1, len(A['dtok'] | B['dtok']))
    jb = len(A['btok'] & B['btok']) / max(1, len(A['btok'] | B['btok']))
    score = 0.65 * jd + 0.35 * jb
    if score >= 0.45 and jd >= 0.30:
        dups.append((round(score, 3), round(jd, 3), round(jb, 3), A, B))
dups.sort(key=lambda x: -x[0])

# 并查集聚类
parent = {}
def find(x):
    parent.setdefault(x, x)
    while parent[x] != x:
        parent[x] = parent[parent[x]]; x = parent[x]
    return x
def union(a, b):
    ra, rb = find(a), find(b)
    if ra != rb: parent[rb] = ra
for s, jd, jb, A, B in dups:
    union(A['name'], B['name'])
clusters = collections.defaultdict(list)
for i, c in enumerate(cards):
    cl = find(c['name'])
    clusters[cl].append(c)
multi = [v for v in clusters.values() if len(v) > 1]
multi.sort(key=lambda v: -len(v))

# ---------- 2. 桩卡/空壳 ----------
stubs = [c for c in cards if c['md_size'] < 900 and len(c['description'] or '') < 90]
thin = [c for c in cards if c['md_size'] < 500]

# ---------- 3. 重资产但零使用 ----------
heavy_unused = sorted([c for c in cards if (c['use_count'] or 0) == 0],
                      key=lambda c: -c['dir_size'])[:15]

print(json.dumps({
    'total': len(cards),
    'enabled': sum(1 for c in cards if c['status'] == 'enabled'),
    'zero_use': sum(1 for c in cards if not (c['use_count'] or 0)),
    'md_bytes_total': sum(c['md_size'] for c in cards),
    'dir_bytes_total': sum(c['dir_size'] for c in cards),
    'dup_pairs': len(dups),
    'dup_clusters': len(multi),
    'cards_in_dup_clusters': sum(len(v) for v in multi),
}, ensure_ascii=False, indent=1))

print('\n=== 重复族 TOP20（可合并） ===')
for v in multi[:20]:
    saved = sum(c['md_size'] for c in v) - max(c['md_size'] for c in v)
    print(f"[{len(v)}张 省{saved//1024}KB] " + ' | '.join(f"{c['name']}({c['status'][:3]},{c['use_count'] or 0})" for c in v))

print('\n=== 高置信重复对 TOP30 ===')
for s, jd, jb, A, B in dups[:30]:
    print(f"{s:.2f} jd={jd:.2f} jb={jb:.2f}  {A['name']}({A['use_count'] or 0})  <->  {B['name']}({B['use_count'] or 0})")

print(f"\n=== 桩卡 md<900B 且 desc<90字: {len(stubs)} ===")
for c in stubs[:25]:
    print(f"{c['md_size']:5d}B {c['status'][:3]} use={c['use_count'] or 0} {c['name']}: {(c['description'] or '')[:70]}")

print(f"\n=== 空壳 md<500B: {len(thin)} ===")
for c in thin[:25]:
    print(f"{c['md_size']:5d}B {c['name']}")

print('\n=== 零使用但占盘最大 ===')
for c in heavy_unused:
    print(f"{c['dir_size']/1048576:6.2f}MB {c['files']:3d}files md={c['md_size']//1024:4d}KB {c['status'][:3]} {c['name']}")

json.dump({'clusters': [[{k: c[k] for k in ('name','status','use_count','md_size','dir_size','description')} for c in v] for v in multi],
           'pairs': [[s, jd, jb, A['name'], B['name']] for s, jd, jb, A, B in dups],
           'stubs': [c['name'] for c in stubs], 'thin': [c['name'] for c in thin]},
          open('/root/trim_scan.json', 'w'), ensure_ascii=False)
print('\nsaved /root/trim_scan.json')
