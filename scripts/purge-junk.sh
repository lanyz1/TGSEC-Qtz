#!/usr/bin/env bash
# TGSEC 垃圾清理（purge-junk）
#
# 用途：把「旧版仓库 + 旧版 ~/.hermes」上所有已知无用产物扫出来并删除。
# 默认 dry-run（只报告，不动手）。加 --yes 才真删。
#
# 用法：
#   bash scripts/purge-junk.sh                 # 扫当前目录当仓库根
#   bash scripts/purge-junk.sh /path/to/repo   # 指定仓库根
#   bash scripts/purge-junk.sh --yes           # 真删（保留最新一份备份）
#   bash scripts/purge-junk.sh --yes --keep-backups 3   # 备份保留 3 份
#
# 设计原则：
#   - 只删「已知旧产物」和「可再生文件」，不碰任何 SKILL.md 正文
#   - 备份类（skill-backups / *.db.bak-*）保留最新 N 份，其余删
#   - 私有卡、.archive/、.curator_state 一律不动
#   - 每一项都打印体积和原因，删完给总账
set -uo pipefail

ROOT="${PWD}"
DRY=1
KEEP_BACKUPS=1
for a in "$@"; do
  case "$a" in
    --yes|-y)        DRY=0 ;;
    --keep-backups)  shift; KEEP_BACKUPS="${1:-1}" ;;
    --keep-backups=*) KEEP_BACKUPS="${a#*=}" ;;
    -h|--help)       sed -n '2,25p' "$0"; exit 0 ;;
    -*)              echo "未知参数: $a"; exit 2 ;;
    *)               ROOT="$a" ;;
  esac
done

HERMES="${HERMES_HOME:-${HERMES_DIR:-$HOME/.hermes}}"
SKILLS="$HERMES/skills"
ARSENAL="$HERMES/arsenal"
[ -d "$ROOT/hermes-skills" ] || { echo "[!] $ROOT 不像 TGSEC 仓库根（缺 hermes-skills/）"; exit 2; }

say() { printf '%s\n' "$*"; }
head1() { say ""; say "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"; say "$*"; say "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"; }
hsize() { du -sh "$1" 2>/dev/null | awk '{print $1}'; }

DELETED=0          # 累计字节
DEL_ITEMS=0
KEPT_ITEMS=0

# 删除一项（文件或目录），累加体积
del() {
  local p="$1" why="$2"
  [ -e "$p" ] || return 0
  # 仓库内且被 git 跟踪 → 不动，交给 git pull / git clean 处理，
  # 否则 rm 会让工作树变 dirty（旧产物在 git 里说明上游还管着它）
  case "$p" in
    "$ROOT"/*)
      local rel="${p#$ROOT/}"
      if [ -n "$(git -C "$ROOT" ls-files -- "$rel" 2>/dev/null | head -1)" ]; then
        say "  [跳过] $p  — git 跟踪中，交给 git pull 处理（$why）"
        return 0
      fi
      ;;
  esac
  local kb
  kb=$(du -sk "$p" 2>/dev/null | awk '{print $1}')
  local sz
  sz=$(hsize "$p")
  if [ "$DRY" = 1 ]; then
    say "  [将删] $p  ($sz)  — $why"
  else
    rm -rf -- "$p" 2>/dev/null && say "  [已删] $p  ($sz)  — $why"
    DELETED=$((DELETED + kb)); DEL_ITEMS=$((DEL_ITEMS + 1))
  fi
  [ "$DRY" = 1 ] && { DELETED=$((DELETED + kb)); DEL_ITEMS=$((DEL_ITEMS + 1)); }
  return 0
}

# 保留最新 N 份，其余删
purge_old_backups() {
  local dir="$1" pattern="$2" label="$3"
  [ -d "$dir" ] || return 0
  local list
  list=$(find "$dir" -maxdepth 1 -name "$pattern" -printf '%T@ %p\n' 2>/dev/null | sort -rn | awk '{print $2}')
  [ -z "$list" ] && return 0
  local i=0
  while IFS= read -r p; do
    [ -z "$p" ] && continue
    i=$((i + 1))
    if [ "$i" -le "$KEEP_BACKUPS" ]; then
      say "  [保留] $p  ($(hsize "$p"))  — $label 最新第 $i 份"
      KEPT_ITEMS=$((KEPT_ITEMS + 1))
    else
      del "$p" "旧备份（$label 只留最新 $KEEP_BACKUPS 份）"
    fi
  done <<< "$list"
}

say "TGSEC 垃圾清理"
say "  仓库根    : $ROOT"
say "  HERMES_HOME: $HERMES"
say "  模式      : $([ "$DRY" = 1 ] && echo 'DRY-RUN（只报告）' || echo "真删（备份保留 $KEEP_BACKUPS 份）")"
say "  时间      : $(date -u '+%Y-%m-%d %H:%M:%S UTC')"

# ═══════════════════════ 一、仓库侧 ═══════════════════════
head1 "一、仓库侧旧产物"

# 1.1 五套 AI 工具的全量副本（2026-11-18 旧快照，已被 hermes-skills/ 取代）
for d in .cursor .codex .gemini .agents .claude/skills; do
  [ -e "$ROOT/$d" ] && del "$ROOT/$d" "AI 工具全量副本，内容已被 hermes-skills/ 取代"
done

# 1.2 旧卡目录
[ -e "$ROOT/cards" ] && del "$ROOT/cards" "旧卡目录，111 张已并入 hermes-skills/"

# 1.3 clone 残留（嵌套 .git，几十 MB）
while IFS= read -r d; do
  [ -n "$d" ] && del "$d" "clone 残留（含嵌套 .git）"
done < <(find "$ROOT" -maxdepth 1 -type d \( -name 'gh-2026-batch*' -o -name '_auto-poc' -o -name '*_auto-poc' \) 2>/dev/null)

# 1.4 curator 运行时账本
[ -e "$ROOT/.curator_ledger.jsonl" ] && del "$ROOT/.curator_ledger.jsonl" "curator 运行时账本，不属于仓库内容"

# 1.5 CTF 靶场测试数据
if [ -d "$ROOT/domains/ctf" ]; then
  while IFS= read -r f; do
    [ -n "$f" ] && del "$f" "CTF 靶场测试数据"
  done < <(find "$ROOT/domains/ctf" -name '1.txt' -o -name '2.txt' 2>/dev/null)
fi

# 1.6 awesome-poc-md 乱码文件名（真·非法 UTF-8，不是中文名）
if [ -d "$ROOT/domains/0day-exploits/poc-catalog/awesome-poc-md" ]; then
  BAD=$(/usr/bin/python3 - "$ROOT/domains/0day-exploits/poc-catalog/awesome-poc-md" <<'PYEOF'
import os, sys
base = sys.argv[1]
bad = 0
for dp, dns, fns in os.walk(base):
    for n in dns + fns:
        try:
            n.encode('utf-8').decode('utf-8')
        except Exception:
            bad += 1
    # 更严：检查字节序列是否合法 UTF-8（surrogateescape 会产生代理字符）
    for n in dns + fns:
        try:
            n.encode('utf-8', 'strict')
        except UnicodeEncodeError:
            bad += 1
print(bad)
PYEOF
)
  if [ "${BAD:-0}" -gt 30 ]; then
    del "$ROOT/domains/0day-exploits/poc-catalog/awesome-poc-md" "旧版乱码目录（$BAD 个非 UTF-8 文件名；新版已按正文标题归位）"
  elif [ "${BAD:-0}" -gt 0 ]; then
    say "  [提示] awesome-poc-md 还有 $BAD 个非 UTF-8 文件名，少于 30 不整体删，git pull 会自动覆盖"
  fi
fi

# 1.7 仓库内 __pycache__ / .DS_Store / *.pyc
while IFS= read -r d; do
  [ -n "$d" ] && del "$d" "Python 字节码缓存（可再生）"
done < <(find "$ROOT" -type d -name '__pycache__' -not -path '*/.git/*' 2>/dev/null)
while IFS= read -r f; do
  [ -n "$f" ] && del "$f" "macOS 元数据 / 字节码（可再生）"
done < <(find "$ROOT" \( -name '.DS_Store' -o -name '*.pyc' \) -not -path '*/.git/*' 2>/dev/null | head -200)

# ═══════════════════════ 二、技能库侧 ═══════════════════════
head1 "二、技能库侧（~/.hermes/skills）"

# 2.1 旧卡目录副本
[ -e "$SKILLS/cards" ] && del "$SKILLS/cards" "旧卡目录副本，内容已并入分类目录"

# 2.2 孤儿 stub（<400B 且含 superseded_by，仓库里也没有）
if [ -d "$SKILLS" ] && [ -d "$ROOT/hermes-skills" ]; then
  ORPHAN=0
  while IFS= read -r f; do
    [ -z "$f" ] && continue
    rel="${f#$SKILLS/}"
    [ -f "$ROOT/hermes-skills/$rel" ] && continue   # 仓库里有 = 不是孤儿
    sz=$(stat -c%s "$f" 2>/dev/null || echo 0)
    [ "$sz" -lt 400 ] || continue
    grep -q 'superseded_by' "$f" 2>/dev/null || continue
    del "$f" "孤儿 stub（指向已删卡）"
    ORPHAN=$((ORPHAN + 1))
  done < <(find "$SKILLS" -name SKILL.md -not -path '*/.archive/*' 2>/dev/null)
  [ "$ORPHAN" = 0 ] && say "  （无孤儿 stub）"
fi

# 2.3 同名多余副本（同名两处以上，只留仓库里有的那一处）
if [ -d "$SKILLS" ] && [ -d "$ROOT/hermes-skills" ]; then
  DUP=0
  # 只认「卡目录」：SKILL.md 的父目录，排除 references/assets/scripts/templates 这类转储层
  find "$SKILLS" -name SKILL.md -not -path '*/.archive/*' \
    -not -path '*/references/*' -not -path '*/assets/*' \
    -not -path '*/scripts/*' -not -path '*/templates/*' \
    -printf '%h\n' 2>/dev/null \
    | xargs -n1 basename 2>/dev/null \
    | grep -vxE 'references|assets|scripts|templates' \
    | sort | uniq -d > /tmp/.purge_dupnames.$$
  while IFS= read -r nm; do
    [ -z "$nm" ] && continue
    # 本地所有同名路径
    mapfile -t paths < <(find "$SKILLS" -type d -name "$nm" -not -path '*/.archive/*' 2>/dev/null)
    [ "${#paths[@]}" -le 1 ] && continue
    # 哪个在仓库里有
    keep=""
    for p in "${paths[@]}"; do
      rel="${p#$SKILLS/}"
      [ -f "$ROOT/hermes-skills/$rel/SKILL.md" ] && { keep="$p"; break; }
    done
    [ -z "$keep" ] && keep="${paths[0]}"
    for p in "${paths[@]}"; do
      [ "$p" = "$keep" ] && continue
      del "$p" "同名多余副本（保留 $keep）"
      DUP=$((DUP + 1))
    done
  done < /tmp/.purge_dupnames.$$
  rm -f /tmp/.purge_dupnames.$$
  [ "$DUP" = 0 ] && say "  （无同名多余副本）"
fi

# 2.4 __pycache__
while IFS= read -r d; do
  [ -n "$d" ] && del "$d" "Python 字节码缓存（可再生）"
done < <(find "$SKILLS" -type d -name '__pycache__' 2>/dev/null)

# 2.5 同名卡归档目录（已确认无需恢复）
[ -e "$HERMES/skills_dups_archive" ] && del "$HERMES/skills_dups_archive" "同名卡归档（内容已确认合并或过期）"

# ═══════════════════════ 三、arsenal 侧 ═══════════════════════
head1 "三、arsenal 侧（索引与漏洞库）"

# 3.1 db 备份（保留最新 N 份）
purge_old_backups "$ARSENAL" 'arsenal.db.bak-*' 'arsenal.db'
purge_old_backups "$ARSENAL" 'vuln.db.bak-*'    'vuln.db'
purge_old_backups "$ARSENAL" 'repo.db.bak-*'    'repo.db'

# 3.2 重建中间文件（撞车残留，必须删）
for f in "$ARSENAL"/arsenal.db.new "$ARSENAL"/arsenal.db.new-wal "$ARSENAL"/arsenal.db.new-shm \
         "$ARSENAL"/arsenal.db-wal "$ARSENAL"/arsenal.db-shm; do
  [ -e "$f" ] && del "$f" "索引重建中间文件（撞车残留）"
done

# 3.3 缓存
[ -e "$ARSENAL/findcache.pkl" ] && del "$ARSENAL/findcache.pkl" "检索缓存（可再生）"
[ -e "$ARSENAL/__pycache__" ] && del "$ARSENAL/__pycache__" "字节码缓存（可再生）"

# 3.4 query.log 超过 10MB 就清空
if [ -f "$ARSENAL/query.log" ]; then
  SZ=$(stat -c%s "$ARSENAL/query.log" 2>/dev/null || echo 0)
  if [ "$SZ" -gt 10485760 ]; then
    del "$ARSENAL/query.log" "检索日志（$(hsize "$ARSENAL/query.log")，超 10MB）"
  else
    say "  [保留] $ARSENAL/query.log  ($(hsize "$ARSENAL/query.log"))  — 未超 10MB"
  fi
fi

# ═══════════════════════ 四、备份目录 ═══════════════════════
head1 "四、备份目录（只留最新 $KEEP_BACKUPS 份）"

[ -d "$HERMES/skill-backups" ] && purge_old_backups "$HERMES/skill-backups" '*.bak.*' '技能库备份'
# Hermes 每日 state.db 快照（每份 ~128MB，只留最新 N 份）
[ -d "$HERMES/backups" ] && purge_old_backups "$HERMES/backups" 'state.db.*.gz' 'state.db 日快照'
# curator 周快照
if [ -d "$SKILLS/.curator_backups" ]; then
  purge_old_backups "$SKILLS/.curator_backups" '20*' 'curator 快照'
fi

# ═══════════════════════ 五、总账 ═══════════════════════
head1 "总账"
if [ "$DRY" = 1 ]; then
  say "  [DRY-RUN] 将删除 $DEL_ITEMS 项，合计约 $((DELETED / 1024))MB"
  say "  真删请重跑： bash scripts/purge-junk.sh --yes"
else
  say "  已删除 $DEL_ITEMS 项，合计约 $((DELETED / 1024))MB"
  say "  保留 $KEPT_ITEMS 份备份"
fi
say ""
say "  清理后体积："
say "    仓库    : $(hsize "$ROOT")"
say "    技能库  : $(hsize "$SKILLS")"
say "    arsenal : $(hsize "$ARSENAL")"
say "    ~/.hermes: $(hsize "$HERMES")"
say ""
say "  下一步："
say "    bash scripts/upgrade-from-old.sh --yes    # 拉最新 + 技能同步 + 索引重建"
