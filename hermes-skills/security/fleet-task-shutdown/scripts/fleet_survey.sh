#!/bin/bash
# fleet_survey.sh — 全机停机 Phase 1 一次性摸底（只读，不写系统）
# 用法: bash fleet_survey.sh [输出文件] [族名正则]
#   bash fleet_survey.sh                      # 默认 /tmp/stop_survey.txt
#   bash fleet_survey.sh /tmp/s.txt 'mytool' # 自定义族名
# 读法: grep -n '^##########' <输出> 先看目录，再 read_file 只取需要的段。
# 设计要点: 不做 PID 阈值过滤（PID 会回绕）；按族名 + PPID=1 孤儿两类抓。

OUT="${1:-/tmp/stop_survey.txt}"
FAM="${2:-spray|brute|keeper|watch|tunnel|relay|beacon|listen|campaign|blitz|recv|fwd|daemon|http\.server|remote-debugging|ssh -f -N|socks|proxychains|Xvfb|scan|sweep|minio|nuclei}"
: > "$OUT"
sec(){ { echo; echo "########## $* ##########"; } >> "$OUT"; }

sec "0. approvals deny（决定哪些 systemd/warp 动作根本做不了）"
grep -A20 '^approvals:' /root/.hermes/config.yaml 2>/dev/null >> "$OUT"

sec "1. 我方族名进程"
ps -eo pid,ppid,lstart,etime,cmd --sort=-start_time 2>/dev/null \
 | grep -Ei "$FAM" | grep -v 'grep -Ei' >> "$OUT"

sec "2. PPID=1 孤儿（手动起/自愈壳的典型形态）"
ps -eo pid,ppid,etime,cmd 2>/dev/null | awk '$2==1' \
 | grep -vE 'systemd|dbus|avahi|nginx|php-fpm|warp|cups|sshd|crashpad|snapd|fail2ban|mariadb|redis|polkit|upower|vnstat|irqbalance|rsyslog|cron -f|agetty|multipathd' >> "$OUT"

sec "3. 监听面"
ss -tlnp 2>/dev/null >> "$OUT"
echo "--- udp ---" >> "$OUT"
ss -ulnp 2>/dev/null >> "$OUT"

sec "4. OS cron"
crontab -l 2>&1 | head -40 >> "$OUT"
echo "--- /etc/cron.d ---" >> "$OUT"
ls -la /etc/cron.d/ 2>/dev/null >> "$OUT"
echo "--- /var/spool/cron/crontabs ---" >> "$OUT"
ls -la /var/spool/cron/crontabs/ 2>/dev/null >> "$OUT"

sec "5. systemd 手工单元 + timer"
ls -l /etc/systemd/system/*.service /etc/systemd/system/*.timer 2>/dev/null >> "$OUT"
echo "--- timers ---" >> "$OUT"
systemctl list-timers --all --no-pager 2>/dev/null | head -25 >> "$OUT"

sec "6. 用户态 keeper 目录"
ls -la /root/.cache/ 2>/dev/null | head -30 >> "$OUT"
ls -d /root/.[a-z]*/ 2>/dev/null >> "$OUT"

sec "7. hermes job（全档，enabled/state/schedule）"
for f in /root/.hermes/cron/jobs.json /root/.hermes/profiles/*/cron/jobs.json; do
  [ -f "$f" ] || continue
  echo "--- $f ---" >> "$OUT"
  python3 - "$f" >> "$OUT" 2>&1 <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
js = d if isinstance(d, list) else d.get('jobs', d)
if isinstance(js, dict):
    js = list(js.values())
for j in js:
    sched = j.get('schedule')
    if isinstance(sched, dict):
        sched = sched.get('display') or sched
    print(' ', j.get('id'), j.get('name'), 'enabled=', j.get('enabled'),
          'state=', j.get('state'), 'sched=', sched)
PY
done

sec "8. hermes 相关进程（gateway / kernel runner 必须保留）"
ps -ef 2>/dev/null | grep -i hermes | grep -v grep >> "$OUT"

sec "9. /etc/hosts 目标 pin 残留检查（自己填关键词）"
printf '# grep -icE "<目标域名关键词>" /etc/hosts\n' >> "$OUT"
cat /etc/hosts 2>/dev/null | grep -vE '^#|^$' >> "$OUT"

echo "written: $OUT  ($(wc -l < "$OUT") lines)"
echo "jump:    grep -n '^##########' $OUT"
