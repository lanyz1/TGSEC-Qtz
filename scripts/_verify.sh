#!/bin/bash
set -e
cd /root/TGSEC-Qtzuu || exit 1
rm -f scripts/_commit.sh
git add -A
git -c user.name="TGSEC" -c user.email="tgsec@local" commit -q -m "chore: 清理临时脚本" || true
echo "=== local HEAD ==="
git --no-pager log --oneline -2
echo "=== remote ==="
git ls-remote origin refs/heads/master
echo "=== 远端 README 校验 ==="
git show origin/master:README.md | grep -c '2026-11-17'
git show origin/master:START.md | grep -c '2,480'
echo "=== 远端卡数 ==="
git ls-tree -r origin/master --name-only | grep -c 'hermes-skills/.*SKILL.md'
