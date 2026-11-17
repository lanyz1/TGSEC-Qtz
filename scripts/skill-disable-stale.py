#!/usr/bin/env python3
"""skill-disable-stale.py — 把零使用且卡龄超阈值的卡移入 skills.disabled。

为什么这么做：enabled 卡会整份进系统提示词（常驻），disabled 卡只进 FTS 索引
（按需检索命中）。实战里"太多调不到"的机理不是检索查不出，而是常驻列表太长、
注意力被稀释。停用 = 从常驻挪到按需，**零能力损失**，仍能被 skill_find 命中。

判据（三条同时满足）：
  1. use_count 为空或 0
  2. SKILL.md mtime 距今 > --min-age 天（默认 7，新吸收的卡不立刻停用）
  3. 不在现有 skills.disabled 里

用法：
  python3 skill-disable-stale.py                 # 只报告
  python3 skill-disable-stale.py --execute       # 写入 config（自动备份旧列表）
  python3 skill-disable-stale.py --min-age 14 --execute

回滚：脚本会打印备份路径，用 `hermes config set skills.disabled "<旧 JSON>"` 还原。
"""
import argparse, json, os, subprocess, sys, time, yaml

AP = argparse.ArgumentParser()
AP.add_argument('--db', default=os.path.expanduser('~/.hermes/arsenal/arsenal.db'))
AP.add_argument('--config', default=os.path.expanduser('~/.hermes/config.yaml'))
AP.add_argument('--min-age', type=float, default=7.0)
AP.add_argument('--min-use', type=int, default=0, help='use_count <= 此值才算闲置')
AP.add_argument('--execute', action='store_true')
AP.add_argument('--out', default='/tmp/disable_candidates.json')
A = AP.parse_args()

import sqlite3
c = sqlite3.connect(A.db)
rows = c.execute("select name,use_count,path from skills where status='enabled'").fetchall()
now = time.time()
cand, young, used = [], [], 0
for n, u, p in rows:
    if (u or 0) > A.min_use:
        used += 1
        continue
    try:
        age = (now - os.path.getmtime(p)) / 86400
    except OSError:
        age = 999
    (cand if age > A.min_age else young).append((n, round(age, 1)))

print(f'enabled 共 {len(rows)} 张：在用 {used} / 闲置可停用 {len(cand)} / 新卡(<{A.min_age}天) {len(young)}')
print('\n可停用样例:')
for n, a in sorted(cand, key=lambda x: -x[1])[:12]:
    print(f'  {a:>7}天  {n}')
json.dump([n for n, _ in cand], open(A.out, 'w'), ensure_ascii=False)
print(f'\n清单 -> {A.out}')

if not A.execute:
    print('（只报告，加 --execute 才写 config）')
    sys.exit(0)

cfg = yaml.safe_load(open(A.config))
cur = list(cfg.get('skills', {}).get('disabled') or [])
ts = time.strftime('%Y%m%d_%H%M%S')
bak = f'/tmp/disabled_backup_{ts}.json'
json.dump(cur, open(bak, 'w'), ensure_ascii=False)
print(f'\n备份旧列表 -> {bak}  ({len(cur)} 条)')

merged = list(dict.fromkeys(cur + [n for n, _ in cand]))
payload = json.dumps(merged, ensure_ascii=False)
py = os.environ.get('HERMES_PY', '/usr/local/lib/hermes-agent/venv/bin/python')
r = subprocess.run([py, '-m', 'hermes_cli.main', 'config', 'set', 'skills.disabled', payload],
                   capture_output=True, text=True)
print('config set exit=', r.returncode, (r.stderr or '').strip()[:200])

cfg2 = yaml.safe_load(open(A.config))
cur2 = list(cfg2.get('skills', {}).get('disabled') or [])
miss = [x for x in cand if x[0] not in set(cur2)]
print(f'回读 {len(cur2)} 条，未落地 {len(miss)}')
if not miss:
    print('重建索引后 status 才会更新：python3 ~/.hermes/arsenal/arsenal_build.py')
