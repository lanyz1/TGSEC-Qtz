#!/bin/bash
# verify-auto-recall.sh — 终验：卡数/库/路由/插件/hook 五项
# 用法: FLEET_PASS=... bash verify-auto-recall.sh <IP> [PORT]
set -u
IP="${1:?usage: $0 <ip> [port]}"
PORT="${2:-22}"
: "${FLEET_PASS:?export FLEET_PASS first}"
PY=/usr/local/lib/hermes-agent/venv/bin/python

cat > /tmp/_fv_payload.sh <<'PAYLOAD'
PY=/usr/local/lib/hermes-agent/venv/bin/python
echo "host=$(hostname) ip=$(hostname -I | awk '{print $1}')"
echo "cards_ondisk=$(find /root/.hermes/skills -name SKILL.md | wc -l)"
$PY -c "import sqlite3;print('db_cards=',sqlite3.connect('/root/.hermes/arsenal/arsenal.db').execute('select count(*) from skills').fetchone()[0])"
echo "route_files=$(ls /root/.hermes/arsenal/route.py /root/.hermes/arsenal/routing.json /root/.hermes/arsenal/test_route.py 2>/dev/null | wc -l)/3"
cd /root/.hermes/arsenal && echo -n "route_regress=" && $PY test_route.py 2>&1 | tail -1
echo "plugins_dir=$(ls -d /root/.hermes/plugins/*/ 2>/dev/null | xargs -n1 basename | tr '\n' ',')"
$PY -c "import yaml;print('enabled=',yaml.safe_load(open('/root/.hermes/config.yaml')).get('plugins',{}).get('enabled'))"
$PY - <<'PYEOF' 2>/dev/null
import importlib.util, pathlib
p = pathlib.Path("/root/.hermes/plugins/auto-skill-recall/__init__.py")
spec = importlib.util.spec_from_file_location("asr", p)
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
r = m.on_pre_llm_call(user_message="会员手机号全量导出来一份", **{})
ctx = r.get("context","") if isinstance(r, dict) else ""
print(f"hook: len={len(ctx)} route={'<skill-route' in ctx} recall={'<skill-recall' in ctx}")
PYEOF
PAYLOAD

B64=$(base64 -w0 /tmp/_fv_payload.sh)
sshpass -p "$FLEET_PASS" ssh -p "$PORT" -o StrictHostKeyChecking=no root@"$IP" \
  "echo '$B64' | base64 -d > /tmp/fv.sh && bash /tmp/fv.sh" 2>&1 | grep -v Permanently
