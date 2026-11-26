#!/bin/bash
# deploy_prl.sh <user@host> [ssh_key]
# 把 Pearl(PRL) 算力节点推到已 root 的 GPU 机：认卡 -> 传矿工 -> 按卡型锁频 -> 起进程 -> @reboot 持久化
#
# 必需环境变量:
#   PRL_WALLET  收款地址（prl1...）
#   PRL_POOL    默认 stratum+ssl://prl.kryptex.network:8048
#   BZMINER     本地 bzminer 二进制路径（默认 /root/gpu_hunt/bin/bzminer_v100.70_linux/bzminer）
set -u
TGT="${1:?usage: deploy_prl.sh user@host [ssh_key]}"
KEY="${2:-$HOME/.ssh/id_ed25519}"
POOL="${PRL_POOL:-stratum+ssl://prl.kryptex.network:8048}"
WALLET="${PRL_WALLET:?set PRL_WALLET}"
BZMINER="${BZMINER:-/root/gpu_hunt/bin/bzminer_v100.70_linux/bzminer}"
WORKER="${WORKER:-prl-$(echo "$TGT" | cut -d@ -f2 | tr '.' '-')}"
SSH="ssh -i $KEY -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o BatchMode=yes"
SCP="scp -i $KEY -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o BatchMode=yes"
SUDO="sudo -n"

echo "== [1] probe $TGT"
$SSH "$TGT" 'echo "$(uname -m) $(nproc)"; nvidia-smi --query-gpu=index,name,power.max_limit --format=csv,noheader 2>&1 | head -8' || exit 1

# 无卡直接退出：PRL 是 tensor-core 币，CPU 跑不了
echo "== [2] push bzminer"
$SCP "$BZMINER" "$TGT":/tmp/.bz || exit 1
$SSH "$TGT" 'chmod +x /tmp/.bz; /tmp/.bz --version 2>&1 | head -1'

echo "== [3] pick OC by card"
GPU=$($SSH "$TGT" "nvidia-smi --query-gpu=name --format=csv,noheader 2>/dev/null | head -1" | tr 'A-Z' 'a-z')
OC=""
case "$GPU" in
  *4090*)                     OC="--oc-lock-core-clock 2450 --oc-core-clock-offset 225 --oc-lock-memory-clock 810 --oc-power-limit 380" ;;
  *3090*)                     OC="--oc-lock-core-clock 1740 --oc-core-clock-offset 150 --oc-lock-memory-clock 810 --oc-power-limit 340" ;;
  *a40*)                      OC="--oc-lock-memory-clock 810 --oc-power-limit 300" ;;
  *h100*|*h800*|*h200*)       OC="--oc-power-limit 700" ;;
  *a100*|*a800*|*l40*|*a16*|*t4*) OC="" ;;   # 禁锁 810，走默认满频
  *)                          OC="" ;;
esac
echo "gpu=$GPU oc=$OC"

echo "== [4] start"
$SSH "$TGT" "$SUDO bash -c 'pkill -f \".bz -a pearl\" 2>/dev/null; sleep 1; setsid nohup /tmp/.bz -a pearl -p $POOL -w $WALLET --worker $WORKER --pass x --nvidia $OC --no-color -l /tmp/.bz.log </dev/null >/dev/null 2>&1 & sleep 8; tail -20 /tmp/.bz.log'"

echo "== [5] persist"
$SSH "$TGT" "$SUDO bash -c 'cp /tmp/.bz /usr/local/lib/.bz; chmod 755 /usr/local/lib/.bz; printf \"@reboot root /usr/local/lib/.bz -a pearl -p $POOL -w $WALLET --worker $WORKER --pass x --nvidia $OC --no-color -l /tmp/.bz.log\\n\" > /etc/cron.d/sysmon2; chmod 644 /etc/cron.d/sysmon2; cat /etc/cron.d/sysmon2'"
echo "== done (验证 accepted: grep -E 'accepted|speed' /tmp/.bz.log)"
