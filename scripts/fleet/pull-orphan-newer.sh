#!/bin/bash
# 孤儿机增量回收：把某台未同步机器的独有卡 + 净增型更新版拉回本机
#
# 用法: bash pull-orphan-newer.sh <jump-ip> <target-ip> [local-skills-dir]
# 前置: export FLEET_PASS=...  ; 目标可从 jump 机 SSH 直达
# 产出: /tmp/only_<tag>.txt /tmp/true_uniq_<tag>.txt /tmp/apply_<tag>.txt
set -u
JUMP=$1; TGT=$2; LOCAL=${3:-$HOME/.hermes/skills}
TAG=$(echo "$TGT" | tr '.' '_')
W=/tmp/orphan_$TAG; mkdir -p "$W"

echo "### 1. 远端清单"
ssh root@"$JUMP" "sshpass -p '$FLEET_PASS' ssh -o StrictHostKeyChecking=no root@$TGT \
  'cd $LOCAL && find . -name SKILL.md -print0 | xargs -0 md5sum | sed \"s|  \\./|  |\" | sort -k2'" \
  > "$W/remote.txt"
echo "remote: $(wc -l < "$W/remote.txt")"

echo "### 2. 本机清单"
( cd "$LOCAL" && find . -name SKILL.md -print0 | xargs -0 md5sum | sed 's|  \./|  |' | sort -k2 ) > "$W/local.txt"
echo "local : $(wc -l < "$W/local.txt")"

echo "### 3. 差集分类"
python3 - "$W" "$LOCAL" <<'PY'
import sys, os, difflib
W, LOCAL = sys.argv[1], sys.argv[2]

def load(p):
    d = {}
    for line in open(p, encoding='utf-8', errors='ignore'):
        line = line.rstrip('\n')
        if not line.strip(): continue
        md5, name = line.split('  ', 1)
        d[name] = md5
    return d

loc, rem = load(f'{W}/local.txt'), load(f'{W}/remote.txt')
loc_md5 = {}
for n, m in loc.items(): loc_md5.setdefault(m, []).append(n)

only = [n for n in rem if n not in loc]
dup  = [n for n in only if rem[n] in loc_md5]      # 内容本机已有，只是路径不同
uniq = [n for n in only if rem[n] not in loc_md5]  # 真独有内容
diff = [n for n in rem if n in loc and rem[n] != loc[n]]

open(f'{W}/dup.txt','w').write('\n'.join(dup))
open(f'{W}/true_uniq.txt','w').write('\n'.join(uniq))
open(f'{W}/diff.txt','w').write('\n'.join(diff))
print(f'  路径独有 {len(only)}  ├─ 内容已是副本 {len(dup)}  └─ 真独有 {len(uniq)}')
print(f'  共同但内容不同 {len(diff)}')
print('  真独有:', *uniq[:10], sep='\n    ')
PY

echo "### 4. 拉取候选目录"
{ cat "$W/true_uniq.txt" "$W/diff.txt"; } | sed 's|/SKILL.md$||' | sort -u > "$W/dirs.txt"
echo "dirs: $(wc -l < "$W/dirs.txt")"
ssh root@"$JUMP" "sshpass -p '$FLEET_PASS' ssh -o StrictHostKeyChecking=no root@$TGT \
  'cd $LOCAL && tar czf - -T /dev/stdin 2>/dev/null'" < "$W/dirs.txt" > "$W/pull.tgz"
rm -rf "$W/stage"; mkdir -p "$W/stage"; tar xzf "$W/pull.tgz" -C "$W/stage"
echo "staged SKILL.md: $(find "$W/stage" -name SKILL.md | wc -l)"

echo "### 5. 判净增型并应用"
python3 - "$W" "$LOCAL" <<'PY'
import sys, os, shutil, difflib
W, LOCAL = sys.argv[1], sys.argv[2]
apply = []
for p in open(f'{W}/true_uniq.txt').read().split():
    if not os.path.exists(f'{LOCAL}/{p}') and os.path.exists(f'{W}/stage/{p}'):
        apply.append((p, 'new'))
for p in open(f'{W}/diff.txt').read().split():
    a, b = f'{LOCAL}/{p}', f'{W}/stage/{p}'
    if not (os.path.exists(a) and os.path.exists(b)): continue
    ta = open(a, encoding='utf-8', errors='ignore').read()
    tb = open(b, encoding='utf-8', errors='ignore').read()
    if len(tb) <= len(ta) * 1.2: continue
    sm = difflib.SequenceMatcher(None, ta.splitlines(), tb.splitlines())
    removed = sum(i2 - i1 for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag in ('delete', 'replace'))
    if removed <= 2:                      # 净增型才取远端（否则本机是另一条分支）
        apply.append((p, 'replace'))
bak = f'{W}/backup'; os.makedirs(bak, exist_ok=True)
n_new = n_rep = 0
for p, kind in apply:
    dst = f'{LOCAL}/{p}'; os.makedirs(os.path.dirname(dst), exist_ok=True)
    if kind == 'replace':
        shutil.copy2(dst, f"{bak}/{p.replace('/', '_')}.bak"); n_rep += 1
    else:
        n_new += 1
    shutil.copy2(f'{W}/stage/{p}', dst)
open(f'{W}/applied.txt', 'w').write('\n'.join(f'{k}\t{p}' for p, k in apply))
print(f'  新增 {n_new} · 替换 {n_rep} · 备份在 {bak}')
PY

echo "### 6. 本机重建索引"
( cd "$(dirname "$LOCAL")/arsenal" && python3 arsenal_build.py 2>&1 | tail -2 )

echo "### 完成。下一步: 用 deploy-orphan-node.sh 推全量到 $TGT"
