#!/usr/bin/env bash
# verify_new_card.sh — 新卡落位后：查别名 → 重建索引 → 三路召回自证
#
# 用法:
#   bash verify_new_card.sh <skill-name> "<口语查询>" ["<术语查询>"] ["<切片关键词>"]
# 例:
#   bash verify_new_card.sh ai-swarm-command "军团指挥 并行渗透" "多agent 调度 派单" "commander-state 85%"
#
# 判据：每条查询里新卡必须出现在前 3 条；任一 MISS 就补 triggers.json 别名后重跑。
# 注意：改了 references/*.md 之后必须重跑本脚本（body_fts 是构建时快照）。
set -uo pipefail

SKILL="${1:?usage: verify_new_card.sh <skill-name> <query1> [query2] [query3]}"
shift
[ "$#" -ge 1 ] || { echo "need at least one query"; exit 2; }

ARS=/root/.hermes/arsenal
TRIG="$ARS/triggers.json"

echo "== 0. 卡体检查（注意是否误落顶层 skills/<name>/）=="
find /root/.hermes/skills -maxdepth 2 -type d -name "$SKILL" -print | sed 's/^/  dir: /'
find /root/.hermes/skills -maxdepth 3 -path "*/$SKILL/SKILL.md" -exec wc -c {} \;

echo "== 1. triggers 别名 =="
python3 -c "import json; d=json.load(open('$TRIG')); print('  alias:', d.get('$SKILL','<MISSING>'))"

echo "== 2. 重建索引（退出码为准，不管道 tail）=="
python3 "$ARS/arsenal_build.py" || { echo "BUILD FAILED"; exit 1; }

echo "== 3. 三路召回自证（要求前 3 命中）=="
fail=0
for q in "$@"; do
  top=$(python3 "$ARS/skill_find.py" "$q" --phase recon 2>&1 | sed -n '3,12p')
  if printf '%s\n' "$top" | grep -q "$SKILL"; then
    echo "  OK   [$q]"
  else
    echo "  MISS [$q]  -> 补 $TRIG 别名后重跑"
    fail=1
  fi
done

exit "$fail"
