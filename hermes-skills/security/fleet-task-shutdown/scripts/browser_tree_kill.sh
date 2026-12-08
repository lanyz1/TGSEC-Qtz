#!/bin/bash
# browser_tree_kill.sh — 清 browser_harness 托管的浏览器任务树(daemon + chrome + profile)
# 用途: 停机/收网时 browser 工具起的会话不占业务端口、不进族名正则,容易被漏清
# 用法:
#   DRY=1 bash browser_tree_kill.sh   # 只列清单,不动手
#   bash browser_tree_kill.sh         # 真跑: TERM -> 3s -> KILL -> 删 profile
# 设计要点:
#   - pkill pattern 用 [b] 括号技巧, 防匹配到脚本自身的命令行
#   - 顺序: daemon 与 chrome 树同时 TERM, 否则一边被另一边重拉
#   - 删的是 ~/.config/browser-harness/runtime (整棵, 实测百 M 级) 与 /tmp own-tab 目录
set -u
DRY=${DRY:-0}
PAT_DAEMON='[b]rowser_harness.daemon'
PAT_CHROME='[b]rowser-harness/runtime'
PROFILE_DIR="${HOME}/.config/browser-harness/runtime"

echo "===== daemons"
ps -eo pid,ppid,pcpu,etime,args | grep -E "$PAT_DAEMON" | grep -v grep | cut -c1-200
echo "===== chrome (harness runtime)"
ps -eo pid,ppid,pcpu,etime,args | grep -E "$PAT_CHROME" | grep -v grep | cut -c1-200
echo "===== cpu top5 (看有没有 rogue gpu-process)"
ps -eo pid,pcpu,etime,comm --sort=-pcpu | head -6
echo "===== local debug ports"
ss -tlnp 2>/dev/null | grep -E ':9[0-9]{3}|:34335' || echo none
echo "===== profile dir"
du -sh "$PROFILE_DIR" 2>/dev/null || echo "$PROFILE_DIR absent"

if [ "$DRY" = "1" ]; then
  echo "DRY: 未动手。确认后去掉 DRY=1 重跑。"
  exit 0
fi

echo "===== TERM"
pkill -TERM -f "$PAT_DAEMON" 2>/dev/null
pkill -TERM -f "$PAT_CHROME" 2>/dev/null
sleep 3
echo "===== KILL (survivors)"
pkill -KILL -f "$PAT_DAEMON" 2>/dev/null
pkill -KILL -f "$PAT_CHROME" 2>/dev/null
sleep 1

echo "===== delete profiles"
rm -rf "$PROFILE_DIR"
rm -rf /tmp/hermes-bu-owntab-0-*-0
if [ -d "$PROFILE_DIR" ]; then echo "profile removed: NO"; else echo "profile removed: YES"; fi

echo "===== verify (must be 0)"
ps -eo args | grep -ci "$PAT_CHROME"
ps -eo args | grep -ci "$PAT_DAEMON"
