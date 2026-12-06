#!/bin/bash
# 只列 active 卡名（排除 .archive），用于多机卡名差集/一致性核查。
# 用法：
#   bash fleet_active_names.sh /root/.hermes/skills
#   bash fleet_active_names.sh /root/.hermes/skills --names > /tmp/names.txt
root="${1:-/root/.hermes/skills}"
tmp=$(mktemp)
find "$root" -type f -name SKILL.md ! -path '*/.archive/*' 2>/dev/null \
  | awk -F/ '{print $(NF-1)}' | sort > "$tmp"
echo "ACTIVE_PATHS=$(wc -l < "$tmp")"
echo "ACTIVE_NAMES=$(sort -u "$tmp" | wc -l)"
dup=$(sort "$tmp" | uniq -d)
if [ -n "$dup" ]; then
  echo "DUP_NAMES:"
  printf '%s\n' "$dup" | sed 's/^/  /'
fi
if [ "${2:-}" = "--names" ]; then
  sort -u "$tmp"
fi
rm -f "$tmp"
