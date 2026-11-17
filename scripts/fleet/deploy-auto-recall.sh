#!/bin/bash
# deploy-auto-recall.sh — 把路由层 + 插件装到远端，合并 plugins.enabled（保留原有）
# 用法: FLEET_PASS=... bash deploy-auto-recall.sh <IP> [PORT]
# 前置: 本机 ~/.hermes/arsenal/{route.py,routing.json,test_route.py}
#       本机 ~/.hermes/plugins/{auto-skill-recall,arsenal-load}
set -u
IP="${1:?usage: $0 <ip> [port]}"
PORT="${2:-22}"
: "${FLEET_PASS:?export FLEET_PASS first}"
AR="${ARSENAL_DIR:-/root/.hermes/arsenal}"
PL="${PLUGIN_DIR:-/root/.hermes/plugins}"
PY=/usr/local/lib/hermes-agent/venv/bin/python
SSH="sshpass -p $FLEET_PASS ssh -p $PORT -o StrictHostKeyChecking=no -o ConnectTimeout=10"
SCP="sshpass -p $FLEET_PASS scp -P $PORT -o StrictHostKeyChecking=no"

echo "[1] 传路由层"
$SCP "$AR/route.py" "$AR/routing.json" "$AR/test_route.py" "$AR/arsenal_build.py" "$AR/build_termdf.py" \
  root@"$IP":/root/.hermes/arsenal/ 2>&1 | grep -v Permanently | tail -1

echo "[2] 打包插件"
tar czf /tmp/plugins_mech.tgz -C "$PL" auto-skill-recall arsenal-load
$SCP /tmp/plugins_mech.tgz root@"$IP":/tmp/ 2>&1 | grep -v Permanently | tail -1

echo "[3] 落地 + 合并配置（保留远端已有插件）"
$SSH root@"$IP" "mkdir -p /root/.hermes/plugins && cd /root/.hermes/plugins && tar xzf /tmp/plugins_mech.tgz && echo \"plugins: \$(ls -d */ | tr '\n' ' ')\"" 2>&1 | grep -v Permanently

$SSH root@"$IP" "$PY - <<PY
import json, subprocess, yaml, pathlib
p = pathlib.Path('/root/.hermes/config.yaml')
cfg = yaml.safe_load(p.read_text()) or {}
cur = ((cfg.get('plugins') or {}).get('enabled') or [])
want = ['auto-skill-recall', 'arsenal-load']
merged = list(dict.fromkeys(list(cur) + want))
print('原有:', cur)
print('合并后:', merged)
subprocess.run(['$PY', '-m', 'hermes_cli.main', 'config', 'set', 'plugins.enabled', json.dumps(merged)], check=True)
PY" 2>&1 | grep -v Permanently

echo "[4] 校验"
$SSH root@"$IP" "grep -A6 '^plugins:' /root/.hermes/config.yaml; cd /root/.hermes/arsenal && $PY test_route.py 2>&1 | tail -1" 2>&1 | grep -v Permanently
echo "[5] done $IP  —— 插件代码/配置变更后需重启远端网关（见 README 坑 3）"
