#!/bin/bash
# 孤儿机对齐：把本机卡库 + 路由层 + 插件推到一台未经同步的机器
#
# 用法: bash deploy-orphan-node.sh <jump-ip> <target-ip> [local-skills-dir]
# 前置: export FLEET_PASS=... ；目标只能从 jump 机 SSH 直达（源 IP 白名单）
# 说明: 先跑 pull-orphan-newer.sh 把孤儿机增量拉回本机，再跑本脚本推全量，顺序反了会冲掉它的独有卡
set -eu
JUMP=$1; TGT=$2; LOCAL=${3:-$HOME/.hermes/skills}
TAG=$(echo "$TGT" | tr '.' '_')
W=/tmp/deploy_$TAG; mkdir -p "$W"
ARS=$(dirname "$LOCAL")/arsenal

echo "### 1. 打包本机卡库"
if [ ! -f "$W/skills.tgz" ]; then
  tar -I 'gzip -1' -cf "$W/skills.tgz" -C "$(dirname "$LOCAL")" "$(basename "$LOCAL")" \
      --exclude='__pycache__' --exclude='*.pyc'
fi
ls -lh "$W/skills.tgz"

echo "### 2. 打包机制四要件"
tar czf "$W/mechanism.tgz" -C "$(dirname "$ARS")" \
  arsenal/route.py arsenal/routing.json arsenal/test_route.py arsenal/arsenal_build.py \
  arsenal/skill_find.py arsenal/vuln_find.py arsenal/repo_find.py \
  plugins/auto-skill-recall plugins/arsenal-load
ls -lh "$W/mechanism.tgz"

echo "### 3. 导出本机 disabled 名单"
python3 - "$W" <<'PY'
import sys, os, yaml, json
W = sys.argv[1]
cfg = yaml.safe_load(open(os.path.expanduser('~/.hermes/config.yaml')))
sd = (cfg.get('skills') or {}).get('disabled') or []
json.dump(sd, open(f'{W}/disabled.json', 'w'))
print('  skills.disabled =', len(sd))
PY

echo "### 4. 传大包（两跳）"
scp -q "$W/skills.tgz" root@"$JUMP":/tmp/skills_$TAG.tgz
ssh root@"$JUMP" "sshpass -p '$FLEET_PASS' scp -q -o StrictHostKeyChecking=no /tmp/skills_$TAG.tgz root@$TGT:/tmp/skills.tgz"
for f in mechanism.tgz disabled.json; do
  scp -q "$W/$f" root@"$JUMP":/tmp/$f
  ssh root@"$JUMP" "sshpass -p '$FLEET_PASS' scp -q -o StrictHostKeyChecking=no /tmp/$f root@$TGT:/tmp/$f"
done
echo "  OK"

echo "### 5. 远端执行对齐"
cat > "$W/apply.sh" <<'EOS'
#!/bin/bash
set -u
TS=$(date +%Y%m%d_%H%M%S); LOCAL="__LOCAL__"
exec > >(tee -a /root/parity_$TS.log) 2>&1
echo "=== 备份 ==="
tar -I 'gzip -1' -cf /root/skills_before_$TS.tgz -C "$(dirname "$LOCAL")" "$(basename "$LOCAL")"
echo "=== 解包 ==="
tar xzf /tmp/skills.tgz -C "$(dirname "$LOCAL")"
echo "SKILL.md: $(find "$LOCAL" -name SKILL.md | wc -l)"
echo "=== 机制 ==="
tar xzf /tmp/mechanism.tgz -C "$(dirname "$LOCAL")"
echo "=== config ==="
python3 - <<'PY'
import yaml, json, shutil, os
p = os.path.expanduser('~/.hermes/config.yaml')
shutil.copy2(p, p + '.bak_parity')
cfg = yaml.safe_load(open(p)) or {}
cfg.setdefault('skills', {})['disabled'] = json.load(open('/tmp/disabled.json'))
pl = cfg.setdefault('plugins', {})
en = pl.get('enabled') or []
if isinstance(en, str): en = [en]
for x in ('auto-skill-recall', 'arsenal-load'):
    if x not in en: en.append(x)
pl['enabled'] = en
yaml.safe_dump(cfg, open(p, 'w'), allow_unicode=True, sort_keys=False, default_flow_style=False)
print('plugins.enabled =', en)
PY
echo "=== 索引 ==="
cd "$(dirname "$LOCAL")/arsenal" && python3 arsenal_build.py 2>&1 | tail -2
echo "=== 回归 ==="
cd "$(dirname "$LOCAL")/arsenal" && python3 test_route.py 2>&1 | tail -2
echo "=== 重启（systemd user unit）==="
export XDG_RUNTIME_DIR=/run/user/0
systemctl --user reset-failed hermes-gateway 2>/dev/null || true
systemctl --user restart hermes-gateway 2>/dev/null || echo "no user unit; 手动重启"
sleep 12
systemctl --user show -p ActiveEnterTimestamp --value hermes-gateway 2>/dev/null
echo "=== 完成 $TS ==="
EOS
sed -i "s|__LOCAL__|$LOCAL|" "$W/apply.sh"
scp -q "$W/apply.sh" root@"$JUMP":/tmp/apply_$TAG.sh
ssh root@"$JUMP" "sshpass -p '$FLEET_PASS' scp -q -o StrictHostKeyChecking=no /tmp/apply_$TAG.sh root@$TGT:/tmp/apply.sh && sshpass -p '$FLEET_PASS' ssh -o StrictHostKeyChecking=no root@$TGT 'bash /tmp/apply.sh'"

echo "### 终验: bash scripts/fleet/verify-auto-recall.sh $TGT （经跳板）"
