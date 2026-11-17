#!/bin/bash
# probe-auto-recall.sh — 探测远端自动调用四要件
# 用法: FLEET_PASS=... bash probe-auto-recall.sh <IP> [PORT]
set -u
IP="${1:?usage: $0 <ip> [port]}"
PORT="${2:-22}"
: "${FLEET_PASS:?export FLEET_PASS first}"

sshpass -p "$FLEET_PASS" ssh -p "$PORT" -o StrictHostKeyChecking=no -o ConnectTimeout=10 root@"$IP" '
echo "### host: $(hostname)  ip: $(hostname -I | awk "{print \$1}")"
echo "--- 1) 技能卡 ---"
find /root/.hermes/skills -name SKILL.md 2>/dev/null | wc -l
echo "--- 2) arsenal 目录 ---"
ls -la /root/.hermes/arsenal/ 2>/dev/null | grep -E "arsenal\.db|route\.py|routing\.json|test_route\.py|skill_find\.py" || echo "NO_ARSENAL_DIR"
echo "--- 3) 插件 ---"
ls /root/.hermes/plugins/ 2>/dev/null || echo "NO_PLUGINS_DIR"
echo "--- 4) plugins.enabled ---"
grep -A5 "^plugins:" /root/.hermes/config.yaml 2>/dev/null || echo "NO_PLUGINS_KEY"
echo "--- 5) 仓库副本 ---"
cd /root/TGSEC-Qtzuu 2>/dev/null && git rev-parse --short HEAD 2>/dev/null || echo "NO_REPO"
echo "--- 6) query.log 末行 ---"
tail -1 /root/.hermes/arsenal/query.log 2>/dev/null || echo "NO_QUERYLOG"
' 2>&1 | grep -v "Warning: Permanently added"
