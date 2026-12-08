#!/usr/bin/env bash
# 假旧环境 → 跑升级脚本 → 独立复核。验「删得对、不误删」。
# 用法: bash fake_old_env_upgrade_sim.sh [仓库路径] [临时HERMES目录]
# 默认: /root/TGSEC-Qtzuu  /tmp/fake_hermes
# exit 0 = 六项断言全过；exit 1 = 有断言失败（看 FAIL 行）
set -u
REPO="${1:-/root/TGSEC-Qtzuu}"
FAKE="${2:-/tmp/fake_hermes}"
SKILLS="$FAKE/skills"
SCRIPT="$REPO/scripts/upgrade-from-old.sh"

[ -f "$SCRIPT" ] || { echo "FATAL: $SCRIPT 不存在"; exit 2; }
[ -d "$REPO/hermes-skills" ] || { echo "FATAL: $REPO/hermes-skills 不存在"; exit 2; }

# 与升级脚本同源的卡计数口径
LIVE(){ ( cd "$1" && find . -name SKILL.md -printf '%P\n' 2>/dev/null \
        | grep -vE '(^|/)\.' \
        | grep -vE '(^|/)(references|assets|scripts|templates)/SKILL\.md$' ); }

# 孤儿 stub：<4 00B + 含 superseded_by + 仓库无同名
ORPHANS(){ ( cd "$1" && find . -name SKILL.md -size -400c -printf '%P\n' 2>/dev/null \
        | while IFS= read -r p; do
            grep -q 'superseded_by' "./$p" 2>/dev/null || continue
            n=$(basename "$(dirname "$p")")
            [ -d "$REPO/hermes-skills/$2/$n" ] || echo "$n"
          done ); }

DUPS(){ LIVE "$1" | awk -F/ '{print $(NF-1)}' | sort | uniq -d; }

fail=0
chk(){ [ "$2" = "$3" ] && echo "  [OK]   $1: $2" || { echo "  [FAIL] $1: 实得 $2 / 期望 $3"; fail=$((fail+1)); }; }

########## 1 造脏旧环境 ##########
echo "=== 1 造脏旧环境 ==="
rm -rf "$FAKE"; mkdir -p "$SKILLS"

# 8 张正常卡：从仓库动态取前 8 张（不硬编码卡名，换版本不坏）
mapfile -t PICK < <( ( cd "$REPO/hermes-skills" && LIVE . ) | head -8 )
if [ "${#PICK[@]}" -lt 3 ]; then echo "FATAL: 仓库里取不到卡"; exit 2; fi
for p in "${PICK[@]}"; do
  rel="${p%/SKILL.md}"
  mkdir -p "$SKILLS/$(dirname "$rel")"
  cp -a "$REPO/hermes-skills/$rel" "$SKILLS/$(dirname "$rel")/"
done
FIRST="${PICK[0]%/SKILL.md}"
echo "  真卡: ${#PICK[@]} 张（首张 $FIRST）"

# 3 个孤儿 stub（<400B + superseded_by 指向真卡，仓库无同名）
for n in old-card-a old-card-b old-card-c; do
  mkdir -p "$SKILLS/security/$n"
  printf -- '---\nname: %s\ndescription: stub\n---\n\n# %s\n\nsuperseded_by: %s\n' \
    "$n" "$n" "$FIRST" > "$SKILLS/security/$n/SKILL.md"
done

# 1 组同名副本（同一张卡放到另一个分类目录）
mkdir -p "$SKILLS/software-development"
cp -a "$REPO/hermes-skills/$FIRST" "$SKILLS/software-development/"

# cards/ 旧卡目录
mkdir -p "$SKILLS/cards"
cp "$REPO/hermes-skills/$FIRST/SKILL.md" "$SKILLS/cards/whatever.md"

echo "  旧环境卡数: $(LIVE "$SKILLS" | wc -l)"
echo "  旧环境空壳: $(ORPHANS "$SKILLS" security | wc -l)"
echo "  旧环境同名: $(DUPS "$SKILLS" | tr '\n' ' ')"
[ -d "$SKILLS/cards" ] && echo "  旧环境 cards/: 有"

########## 2 真跑 ##########
echo
echo "========== 2 真跑 --yes =========="
HERMES_DIR="$FAKE" bash "$SCRIPT" --yes 2>&1 | sed -n '/\[3\/6\]/,$p'
RC=$?
echo "  (脚本 exit=$RC)"

########## 3 独立复核（不 import 脚本任何函数）##########
echo
echo "========== 3 独立复核 =========="
LB=$(LIVE "$SKILLS" | wc -l)
LR=$(LIVE "$REPO/hermes-skills" | wc -l)
chk "卡数对齐"       "$LB" "$LR"
chk "孤儿 stub"      "$(ORPHANS "$SKILLS" security | wc -l)" "0"
chk "同名重复"       "$(DUPS "$SKILLS" | wc -l)" "0"
if [ -d "$SKILLS/cards" ]; then echo "  [FAIL] cards/: 仍在"; fail=$((fail+1)); else echo "  [OK]   cards/: 已删"; fi
if [ -f "$SKILLS/$FIRST/SKILL.md" ]; then echo "  [OK]   真卡 $FIRST: 在"; else echo "  [FAIL] 真卡 $FIRST 没了"; fail=$((fail+1)); fi
if [ -d "$SKILLS/software-development/$FIRST" ]; then echo "  [FAIL] 同名副本未删"; fail=$((fail+1)); else echo "  [OK]   同名副本: 已删"; fi
NB=$(find "$FAKE/skill-backups" -maxdepth 1 -mindepth 1 -type d 2>/dev/null | wc -l)
chk "备份份数" "$NB" "1"

########## 4 结论 ##########
echo
if [ "$fail" -eq 0 ]; then
  echo "VERDICT: PASS（7/7 断言全过）"
  exit 0
else
  echo "VERDICT: FAIL（$fail 项失败）"
  exit 1
fi
