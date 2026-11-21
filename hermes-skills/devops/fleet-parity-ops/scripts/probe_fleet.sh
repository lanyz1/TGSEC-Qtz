#!/bin/bash
# 多机技能库体检分发器。参数化，不写死 IP/口令。
#
# 用法:
#   FLEET_HOSTS="a.example 10.0.0.2" FLEET_PASS=xxx bash probe_fleet.sh
#   FLEET_HOSTS="..." FLEET_JUMP=10.0.0.9 bash probe_fleet.sh   # 两跳形态
#
# 关键纪律: 一律 base64 传脚本，绝不用 ssh "ssh 'python3 -c \"...\"'" 三层嵌套。
set -u

HERE=$(cd "$(dirname "$0")" && pwd)
PROBE="$HERE/fleet_probe.py"
[ -f "$PROBE" ] || { echo "missing $PROBE"; exit 1; }

: "${FLEET_HOSTS:?set FLEET_HOSTS=\"host1 host2\"}"
B64=$(base64 -w0 "$PROBE")

for h in $FLEET_HOSTS; do
  echo "======== $h ========"
  if [ -n "${FLEET_JUMP:-}" ]; then
    # 两跳：经 JUMP 中转，内层仍是 base64，外层单引号包 FLEET_PASS
    sshpass -p "${FLEET_PASS:-}" ssh -o StrictHostKeyChecking=no -o ConnectTimeout=15 root@"$FLEET_JUMP" \
      "sshpass -p '${FLEET_PASS:-}' ssh -o StrictHostKeyChecking=no -o ConnectTimeout=15 root@$h \"echo '$B64' | base64 -d | python3 -\"" 2>&1 | sed 's/^/  /'
  else
    sshpass -p "${FLEET_PASS:-}" ssh -o StrictHostKeyChecking=no -o ConnectTimeout=15 root@"$h" \
      "echo '$B64' | base64 -d | python3 -" 2>&1 | sed 's/^/  /'
  fi
  echo
done
