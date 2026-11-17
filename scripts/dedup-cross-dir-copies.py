#!/usr/bin/env python3
"""dedup-cross-dir-copies.py — 清理同一张卡在多个分类目录下的副本。

背景：卡被搬进 security/ 时原分类那份没删，磁盘上出现多份 md5 相同的 SKILL.md。
索引按 name 去重（arsenal_build 只收一条），所以这些副本不占检索位、只占磁盘，
删掉零能力损失。**删的是索引 path 指向之外的那几份。**

用法：
  python3 dedup-cross-dir-copies.py                 # 只扫描，出报告
  python3 dedup-cross-dir-copies.py --execute       # 备份 + 删除 + 重建索引
  python3 dedup-cross-dir-copies.py --execute --keep security   # 索引缺失时优先保留某目录

判据（三条同时满足才删）：
  1. SKILL.md 的 md5 完全相同
  2. .archive/ 之外至少两份（.archive 是归档副本，属正常设计）
  3. 删除目标不是索引 path 指向的那份；且目录内没有保留目录缺失的独特文件
"""
import argparse, collections, hashlib, json, os, shutil, subprocess, sys, tarfile, time

AP = argparse.ArgumentParser()
AP.add_argument('--root', default=os.path.expanduser('~/.hermes/skills'))
AP.add_argument('--db', default=os.path.expanduser('~/.hermes/arsenal/arsenal.db'))
AP.add_argument('--build', default=os.path.expanduser('~/.hermes/arsenal/arsenal_build.py'))
AP.add_argument('--execute', action='store_true')
AP.add_argument('--keep', default='security', help='索引里查不到该卡时，优先保留含此段路径的那份')
AP.add_argument('--out', default='/tmp/dup_kill.json')
A = AP.parse_args()

ROOT, DB = os.path.abspath(A.root), A.db

def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()

# 1) 扫全部 SKILL.md
buckets = collections.defaultdict(list)
for r, _, fs in os.walk(ROOT):
    if 'SKILL.md' in fs:
        p = os.path.join(r, 'SKILL.md')
        buckets[md5(p)].append(p)

# 2) 查索引 path
idx = {}
if os.path.exists(DB):
    import sqlite3
    c = sqlite3.connect(DB)
    idx = {r[0]: r[1] for r in c.execute('select name,path from skills')}

keep, kill, amb = [], [], []
for h, v in buckets.items():
    live = [x for x in v if '/.archive/' not in x]
    if len(live) < 2:
        continue
    name = os.path.basename(os.path.dirname(live[0]))
    ref = idx.get(name)
    if ref and os.path.abspath(ref) in [os.path.abspath(x) for x in live]:
        keep.append(os.path.abspath(ref))
        kill += [x for x in live if os.path.abspath(x) != os.path.abspath(ref)]
    else:
        pri = [x for x in live if f'/{A.keep}/' in x]
        if len(pri) == 1:
            keep.append(pri[0])
            kill += [x for x in live if x != pri[0]]
        else:
            amb.append((name, live))

# 3) 独特文件检查
final, blocked = [], []
for f in kill:
    d = os.path.dirname(f)
    name = os.path.basename(d)
    cands = [x for x in keep if os.path.basename(os.path.dirname(x)) == name]
    if not cands:
        blocked.append((d, 'no keep dir'))
        continue
    kd = os.path.dirname(cands[0])
    kf = {os.path.relpath(os.path.join(r, x), kd) for r, _, fs in os.walk(kd) for x in fs}
    df = {os.path.relpath(os.path.join(r, x), d) for r, _, fs in os.walk(d) for x in fs}
    if df - kf:
        blocked.append((d, sorted(df - kf)[:3]))
    else:
        final.append(d)

dirs = sorted(set(final))
print(f'md5 重复组: {len([1 for v in buckets.values() if len([x for x in v if "/.archive/" not in x]) > 1])}')
print(f'可安全删除目录: {len(dirs)}   保留: {len(set(keep))}   需人工: {len(amb)}   被独特文件挡住: {len(blocked)}')
for d, why in blocked[:10]:
    print('  BLOCK', d.replace(ROOT, ''), why)
for n, v in amb[:10]:
    print('  AMB', n, [x.replace(ROOT, '') for x in v])

json.dump(dirs, open(A.out, 'w'), ensure_ascii=False)
print(f'清单 -> {A.out}')

if not A.execute:
    print('（只扫描，加 --execute 才删）')
    sys.exit(0)

ts = time.strftime('%Y%m%d_%H%M%S')
bak = f'/tmp/dup_backup_{ts}.tar.gz'
with tarfile.open(bak, 'w:gz') as tf:
    for d in dirs:
        if os.path.isdir(d):
            tf.add(d, arcname=os.path.relpath(d, ROOT))
print(f'备份 {bak}  {os.path.getsize(bak)/1024:.0f} KB')

n = 0
for d in dirs:
    if os.path.isdir(d):
        shutil.rmtree(d)
        n += 1
print(f'已删 {n} 个目录')

cnt = subprocess.run(['find', ROOT, '-name', 'SKILL.md'], capture_output=True, text=True).stdout.strip().split('\n')
print(f'SKILL.md 剩余 {len(cnt)}')

if os.path.exists(A.build):
    r = subprocess.run([sys.executable, A.build], capture_output=True, text=True,
                       cwd=os.path.dirname(A.build))
    print('重建索引:', [l for l in (r.stdout + r.stderr).strip().split('\n') if l.startswith('{')][-2:])
print(f'[DONE] 还原: tar xzf {bak} -C {ROOT}')
