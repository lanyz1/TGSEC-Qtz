#!/bin/bash
# residual_scan_bounded.sh — 收尾残留有界扫描（替代裸 grep -rl /root，后者 13G 必超时）
# 用法: bash residual_scan_bounded.sh <关键词> [关键词2 ...]
# 判据: count=0 且 每个关键词的 state.db strings 计数=0 且 find 无输出
set -u
if [ $# -lt 1 ]; then echo "usage: $0 <kw> [kw...]"; exit 2; fi
KW=("$@")
PAT=$(printf '%s|' "${KW[@]}"); PAT=${PAT%|}
SELF=$(basename "$0")
SCAN=(/root/.hermes /root/*.py /root/*.json /root/*.md /root/*.txt /root/*.sh /root/*.csv /tmp)

scan() { timeout 120 grep -rlE "$PAT" "${SCAN[@]}" 2>/dev/null | grep -v "$SELF"; }

echo "=== residual files (bounded, 120s) ==="
scan
echo "count=$(scan | wc -l)"

echo "=== state.db strings ==="
for k in "${KW[@]}"; do
  printf '%-24s %s\n' "$k" "$(strings /root/.hermes/state.db 2>/dev/null | grep -c -- "$k")"
done

echo "=== by name (/root /tmp, depth 3) ==="
for k in "${KW[@]}"; do
  find /root /tmp -maxdepth 3 -iname "*${k}*" 2>/dev/null | grep -v "$SELF" | head -5
done

echo "=== workdir ==="
for k in "${KW[@]}"; do [ -d "/root/$k" ] && echo "STILL EXISTS: /root/$k" || echo "/root/$k GONE"; done
