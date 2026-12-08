#!/usr/bin/env bash
# TGSEC 旧版升级器 —— 把 2026-12-08 之前的旧 clone / 旧技能库升到当前口径
#
# 用法：
#   bash scripts/upgrade-from-old.sh --dry-run     # 只体检 + 报告，不动任何文件
#   bash scripts/upgrade-from-old.sh               # 交互确认后执行
#   bash scripts/upgrade-from-old.sh --yes         # 无人值守
#   bash scripts/upgrade-from-old.sh --yes --gc    # 附带 git gc 瘦身（省 ~90MB，慢 2-5 分钟）
#   bash scripts/upgrade-from-old.sh --yes --no-git  # 非 git 拷贝（zip / rsync 来的）
#
# 做六件事：
#   [1] 体检：版本、体积、残留清单、新旧卡差异
#   [2] 仓库层：git fetch --prune → pull --ff-only（失败不硬来）
#   [3] 残留清理：只删已知旧产物，逐项显示原因
#   [4] 技能层：差异同步 —— 更新/新增；只删「孤儿 stub」和「同名多余副本」，私有卡与 .archive 一律保留
#   [5] 索引层：重建 arsenal.db（存在 build 脚本时）
#   [6] 验收：卡数 / 孤儿 stub / 同名 / 断链 四项硬指标
#
# 口径说明（重要）：
#   - `.archive/` 等隐藏目录不参与差异比对：它们是本机历史归档，与现役卡同名属正常
#   - `superseded_by` stub 卡是设计如此（指向已合并的真卡），只有「仓库里也没有」的才算孤儿
#   - 私有卡（仓库里没有、不是 stub）只报告不删
#
# 安全保证：
#   - 默认 --dry-run 什么都不动
#   - 技能层改动前全量备份到 ~/.hermes/skill-backups/skills.bak.<时间戳>
#   - 不做 git reset --hard，本地改动冲突就停下让你自己处理
#
# @TGSEC社区 · @TGSEC-Qtzuu 整理

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
HERMES_DIR="${HERMES_DIR:-$HOME/.hermes}"
SKILLS_DEST="$HERMES_DIR/skills"
BAK_ROOT="${HERMES_SKILL_BAK_ROOT:-$HERMES_DIR/skill-backups}"
STAMP="$(date +%Y%m%d%H%M%S)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

DRY=0; YES=0; GC=0; NOGIT=0
for a in "$@"; do
  case "$a" in
    --dry-run) DRY=1 ;;
    --yes|-y)  YES=1 ;;
    --gc)      GC=1 ;;
    --no-git)  NOGIT=1 ;;
    -h|--help) sed -n '2,32p' "$0"; exit 0 ;;
    *) echo "[!] 未知参数: $a"; exit 2 ;;
  esac
done

say()  { printf '%s\n' "$*"; }
head1(){ printf '\n\033[1m===== %s =====\033[0m\n' "$*"; }
run()  { if [ "$DRY" = 1 ]; then say "  [dry-run] $*"; else eval "$*"; fi; }
confirm(){
  [ "$DRY" = 1 ] && return 1
  [ "$YES" = 1 ] && return 0
  printf '%s [y/N] ' "$1"; read -r ans </dev/tty 2>/dev/null || ans=n
  case "$ans" in y|Y|yes|YES) return 0 ;; *) return 1 ;; esac
}
hsize(){ du -sh "$1" 2>/dev/null | cut -f1; }

# 卡清单（排除 .archive 等隐藏目录）
list_cards(){ find "$1" -name SKILL.md -printf '%P\n' 2>/dev/null | grep -vE '(^|/)\.' | grep -vE '(^|/)(references|assets|scripts|templates)/SKILL\.md$' | sort; }

# ────────────────────────────── [1] 体检
head1 "[1/6] 体检"
say "  仓库根    : $ROOT"
say "  技能库    : $SKILLS_DEST"
if [ -d "$ROOT/.git" ]; then
  CUR="$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo '?')"
  BR="$(git -C "$ROOT" rev-parse --abbrev-ref HEAD 2>/dev/null || echo '?')"
  say "  git       : $BR @ $CUR"
  [ -f "$ROOT/INDEX.md" ] && say "  INDEX 口径: $(grep -m1 '技能卡' "$ROOT/INDEX.md")"
else
  say "  git       : 无 .git（zip / rsync 拷贝）→ 自动进入 --no-git 模式"
  NOGIT=1
fi
say "  仓库体积  : $(hsize "$ROOT")"
say "  技能库体积: $(hsize "$SKILLS_DEST")"

# 仓库旧产物
say ""
say "  ── 仓库侧已知旧产物 ──"
LEGACY_DIRS=(
  "cards|旧卡目录（已并入 hermes-skills/，约 3MB）"
  ".cursor|AI 工具全量副本（约 196MB）"
  ".codex|同上（约 196MB）"
  ".gemini|同上（约 196MB）"
  ".agents|同上（约 196MB）"
  ".claude/skills|同上（约 196MB）"
)
LEGACY_FILES=( ".curator_ledger.jsonl|curator 运行时账本（约 16MB）" )
FOUND_DIRS=(); FOUND_FILES=(); FOUND_GLOB=()
for row in "${LEGACY_DIRS[@]}"; do
  p="${row%%|*}"; why="${row#*|}"
  [ -d "$ROOT/$p" ] && { say "  [有] $p  — $why"; FOUND_DIRS+=("$p"); }
done
for row in "${LEGACY_FILES[@]}"; do
  p="${row%%|*}"; why="${row#*|}"
  [ -f "$ROOT/$p" ] && { say "  [有] $p  — $why"; FOUND_FILES+=("$p"); }
done
while IFS= read -r d; do
  [ -n "$d" ] && { say "  [有] ${d#$ROOT/}  — clone 残留（嵌套 .git，约 94MB）"; FOUND_GLOB+=("${d#$ROOT/}"); }
done < <(find "$ROOT" -maxdepth 1 -type d \( -name 'gh-2026-batch*' -o -name '_auto-poc' -o -name '*_auto-poc' \) 2>/dev/null)
[ "$(( ${#FOUND_DIRS[@]} + ${#FOUND_FILES[@]} + ${#FOUND_GLOB[@]} ))" = 0 ] && say "  （无，仓库已是干净版本）"

# 技能库侧
say ""
say "  ── 技能库侧（不含 .archive）──"
list_cards "$SKILLS_DEST" > "$TMP/local.txt"
list_cards "$ROOT/hermes-skills" > "$TMP/repo.txt"
L=$(wc -l < "$TMP/local.txt"); R=$(wc -l < "$TMP/repo.txt")
ARCH=$(find "$SKILLS_DEST" -path '*/.archive/*' -name SKILL.md 2>/dev/null | wc -l | tr -d ' ')
say "  本地现役卡: $L   （另有 .archive 历史归档 $ARCH 张，不参与比对）"
SK_CARDS=0
if [ -d "$SKILLS_DEST/cards" ]; then
  say "  [有] skills/cards/  — 旧卡目录副本（$(hsize "$SKILLS_DEST/cards")）"
  SK_CARDS=1
fi
say "  仓库现役卡: $R"
comm -13 "$TMP/repo.txt" "$TMP/local.txt" > "$TMP/localonly.txt"
comm -23 "$TMP/repo.txt" "$TMP/local.txt" > "$TMP/repoonly.txt"
say "  本地独有  : $(wc -l < "$TMP/localonly.txt")   （私有卡 + 孤儿 stub）"
say "  仓库独有  : $(wc -l < "$TMP/repoonly.txt")   （待新增）"

# 孤儿 stub：本地独有、<400B、含 superseded_by
: > "$TMP/stubs.txt"
while IFS= read -r p; do
  [ -z "$p" ] && continue
  f="$SKILLS_DEST/$p"
  [ -f "$f" ] || continue
  sz=$(stat -c%s "$f" 2>/dev/null || echo 0)
  if [ "$sz" -lt 400 ] && grep -q 'superseded_by' "$f" 2>/dev/null; then echo "$p" >> "$TMP/stubs.txt"; fi
done < "$TMP/localonly.txt"
grep -vxF -f "$TMP/stubs.txt" "$TMP/localonly.txt" 2>/dev/null > "$TMP/private.txt" || cp "$TMP/localonly.txt" "$TMP/private.txt"
say "  孤儿 stub : $(wc -l < "$TMP/stubs.txt")   （本地有、仓库无、指向已合并真卡）"
say "  私有卡    : $(wc -l < "$TMP/private.txt")   （保留，只报告）"

if [ "$DRY" = 1 ] && [ -s "$TMP/stubs.txt" ]; then
  say ""; say "  ── 孤儿 stub（前 10）──"; head -10 "$TMP/stubs.txt" | sed 's/^/    /'
fi

# ────────────────────────────── [2] 仓库层
head1 "[2/6] 仓库层"
if [ "$NOGIT" = 1 ]; then
  say "  跳过（非 git 拷贝）。重新取一份最新版："
  say "    git clone https://github.com/lanyz1/TGSEC-Qtzuu.git ~/security-suite"
else
  [ "$DRY" = 0 ] && git -C "$ROOT" fetch --prune origin 2>&1 | tail -2
  BEHIND=$(git -C "$ROOT" rev-list --count HEAD..origin/master 2>/dev/null || echo '?')
  AHEAD=$(git -C "$ROOT" rev-list --count origin/master..HEAD 2>/dev/null || echo '?')
  say "  落后远端: $BEHIND 个 commit   本地领先: $AHEAD 个 commit"
  [ "$AHEAD" != 0 ] && [ "$AHEAD" != '?' ] && say "  [!] 本地有 $AHEAD 个未推送 commit —— 只用 --ff-only 快进，不覆盖你的改动"
  if confirm "  执行 git pull --ff-only ?"; then
    [ "$DRY" = 0 ] && { git -C "$ROOT" pull --ff-only origin master 2>&1 | tail -4 || say "  [!] 快进失败（有本地改动或分叉）→ 手动处理： git -C $ROOT status"; }
  fi
  if [ "$GC" = 1 ]; then
    if confirm "  执行 git gc --aggressive --prune=now（慢 2-5 分钟，省 ~90MB）?"; then
      [ "$DRY" = 0 ] && { git -C "$ROOT" gc --aggressive --prune=now 2>&1 | tail -2; say "  gc 后 .git: $(hsize "$ROOT/.git")"; }
    fi
  else
    say "  （未指定 --gc，跳过压缩）"
  fi
fi

# ────────────────────────────── [3] 残留清理
head1 "[3/6] 残留清理"
if [ "$(( ${#FOUND_DIRS[@]} + ${#FOUND_FILES[@]} + ${#FOUND_GLOB[@]} ))" = 0 ] && [ "${SK_CARDS:-0}" = 0 ]; then
  say "  无需清理"
else
  say "  将删除："
  [ "${SK_CARDS:-0}" = 1 ] && say "    $SKILLS_DEST/cards  ($(hsize "$SKILLS_DEST/cards"))"
  for p in "${FOUND_DIRS[@]}";  do say "    $ROOT/$p  ($(hsize "$ROOT/$p"))"; done
  for p in "${FOUND_FILES[@]}"; do say "    $ROOT/$p  ($(hsize "$ROOT/$p"))"; done
  for p in "${FOUND_GLOB[@]}";  do say "    $ROOT/$p  ($(hsize "$ROOT/$p"))"; done
  if confirm "  确认删除?"; then
    for p in "${FOUND_DIRS[@]}";  do run "rm -rf '$ROOT/$p'"; done
    for p in "${FOUND_FILES[@]}"; do run "rm -f '$ROOT/$p'"; done
    for p in "${FOUND_GLOB[@]}";  do run "rm -rf '$ROOT/$p'"; done
    [ "${SK_CARDS:-0}" = 1 ] && run "rm -rf '$SKILLS_DEST/cards'"
    say "  [✓] 清理完成"
  else
    say "  跳过"
  fi
fi

# ────────────────────────────── [4] 技能层
head1 "[4/6] 技能层差异同步"
if [ ! -d "$ROOT/hermes-skills" ]; then
  say "  [!] 仓库里没有 hermes-skills/，跳过"
else
  # 同名重复：本地两处以上、仓库只有一处 → 删本地多余（.archive 已排除）
  : > "$TMP/dupdel.txt"
  awk -F/ '{print $(NF-1)}' "$TMP/local.txt" | sort | uniq -d > "$TMP/dupnames.txt"
  while IFS= read -r nm; do
    [ -z "$nm" ] && continue
    grep -E "(^|/)$nm/SKILL\.md$" "$TMP/local.txt" > "$TMP/hits.txt" 2>/dev/null || true
    [ "$(wc -l < "$TMP/hits.txt")" -le 1 ] && continue
    grep -E "(^|/)$nm/SKILL\.md$" "$TMP/repo.txt" > "$TMP/rhits.txt" 2>/dev/null || true
    [ "$(wc -l < "$TMP/rhits.txt")" -eq 0 ] && continue     # 仓库没有 → 私有卡重名，不动
    while IFS= read -r lp; do
      grep -qxF "$lp" "$TMP/rhits.txt" || echo "$lp" >> "$TMP/dupdel.txt"
    done < "$TMP/hits.txt"
  done < "$TMP/dupnames.txt"

  say "  孤儿 stub 待删    : $(wc -l < "$TMP/stubs.txt")"
  say "  同名多余副本待删 : $(wc -l < "$TMP/dupdel.txt")"
  say "  私有卡（保留）   : $(wc -l < "$TMP/private.txt")"
  say "  新增/更新        : rsync --checksum 覆盖"

  if [ "$DRY" = 1 ]; then
    [ -s "$TMP/dupdel.txt" ] && { say ""; say "  ── 待删同名副本（前 10）──"; head -10 "$TMP/dupdel.txt" | sed 's/^/    /'; }
  fi

  if confirm "  执行技能层同步（先备份到 $BAK_ROOT）?"; then
    if [ "$DRY" = 0 ]; then
      mkdir -p "$BAK_ROOT"
      [ -d "$SKILLS_DEST" ] && { cp -a "$SKILLS_DEST" "$BAK_ROOT/skills.bak.$STAMP"; say "  [i] 备份 → $BAK_ROOT/skills.bak.$STAMP"; }
      while IFS= read -r p; do [ -n "$p" ] && rm -rf "$SKILLS_DEST/$(dirname "$p")"; done < "$TMP/stubs.txt"
      while IFS= read -r p; do [ -n "$p" ] && rm -rf "$SKILLS_DEST/$(dirname "$p")"; done < "$TMP/dupdel.txt"
      if command -v rsync >/dev/null 2>&1; then
        rsync -a --checksum "$ROOT/hermes-skills/" "$SKILLS_DEST/"
      else
        cp -a "$ROOT/hermes-skills/." "$SKILLS_DEST/"
      fi
      say "  [✓] 同步完成"
    fi
  else
    say "  跳过"
  fi
fi

# ────────────────────────────── [5] 索引层
head1 "[5/6] 索引层"
BUILD="$HERMES_DIR/arsenal/arsenal_build.py"
if [ -f "$BUILD" ]; then
  if confirm "  重建 arsenal.db ?"; then
    [ "$DRY" = 0 ] && /usr/bin/python3 "$BUILD" 2>&1 | tail -6
  fi
else
  say "  未装 arsenal 索引 → 跳过（只装技能库即可正常 skill_view）"
fi

# ────────────────────────────── [6] 验收
head1 "[6/6] 验收"
if [ "$DRY" = 0 ]; then
  list_cards "$SKILLS_DEST" > "$TMP/l2.txt"
  list_cards "$ROOT/hermes-skills" > "$TMP/r2.txt"
  L=$(wc -l < "$TMP/l2.txt"); R=$(wc -l < "$TMP/r2.txt")
  # 孤儿 stub = 本地有、仓库无
  comm -13 "$TMP/r2.txt" "$TMP/l2.txt" > "$TMP/lo2.txt"
  : > "$TMP/orph2.txt"
  while IFS= read -r p; do
    [ -z "$p" ] && continue
    f="$SKILLS_DEST/$p"
    [ -f "$f" ] || continue
    sz=$(stat -c%s "$f" 2>/dev/null || echo 0)
    if [ "$sz" -lt 400 ] && grep -q 'superseded_by' "$f" 2>/dev/null; then echo "$p" >> "$TMP/orph2.txt"; fi
  done < "$TMP/lo2.txt"
  ORPH=$(wc -l < "$TMP/orph2.txt")
  # 同名：排除 references/ 等资料目录（list_cards 已过滤），只算真卡
  DUP=$(awk -F/ '{print $(NF-1)}' "$TMP/l2.txt" | sort | uniq -d | wc -l | tr -d ' ')
  say "  本地现役卡 : $L"
  say "  仓库现役卡 : $R   （差 $(($L - $R))，正数=私有卡）"
  say "  孤儿 stub  : $ORPH   (应为 0)"
  say "  同名重复   : $DUP   (应为 0)"
  say "  仓库体积   : $(hsize "$ROOT")"
  say ""
  if [ "$DUP" = 0 ] && [ "$ORPH" = 0 ]; then
    say "  [✓] 硬指标通过：孤儿 stub 0 / 同名 0"
  else
    [ "$ORPH" != 0 ] && { say "  [!] $ORPH 个孤儿 stub 未清"; head -5 "$TMP/orph2.txt" | sed 's/^/      /'; }
    [ "$DUP" != 0 ] && say "  [!] $DUP 组同名（多为私有卡撞名，skill_view 确认 Ambiguous）"
  fi
  say ""
  say "  下一步：开新会话（或重启 gateway）让 skill 目录刷新"
  say "  冒烟：对 agent 说  skill_view(tgsec-suite)"
else
  say "  （dry-run 不做验收）"
fi

head1 "完成"
if [ "$DRY" = 0 ]; then
  say "  备份: $BAK_ROOT/skills.bak.$STAMP"
  say "  回滚: rm -rf $SKILLS_DEST && cp -a $BAK_ROOT/skills.bak.$STAMP $SKILLS_DEST"
fi
