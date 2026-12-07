#!/bin/bash
# 目标侧痕迹自证。改下面三个变量后 scp 上去跑：
#   bash verify_host_clean.sh 2>&1 | tee /tmp/_v.txt; rm -f /tmp/_v.txt
# 注意：本脚本自身含标记字面量，查完必须删，否则 grep 复查永远非 0。
set -u

MARK='HGPWN'                    # 我方 webshell / 文件标记
SINCE='2026-10-26 00:00'        # 开打日期
WEBUSER='hengongbet88'          # 站点账户（cPanel 就是 /home/<acct>）

EXEMPT='/usr/local/games/.heal.sh /usr/local/games/.nssc.bak /etc/cron.d/sysstat-cache /usr/lib64/.libnss_cache.so /root/.ssh'

pass=0; fail=0
chk(){ # chk <名字> <期望0的数>
  if [ "$2" -eq 0 ]; then printf '  [OK ] %-34s %s\n' "$1" "$2"; pass=$((pass+1));
  else printf '  [!! ] %-34s %s  <<< 未清\n' "$1" "$2"; fail=$((fail+1)); fi
}

echo '=== 1. 六项判据（全要 0）==='
chk 'docroot 新增 php'   "$(find /home -name '*.php' -newermt "$SINCE" 2>/dev/null | wc -l)"
chk '/dev/shm 站点账户归属' "$(find /dev/shm -user "$WEBUSER" 2>/dev/null | wc -l)"
chk "标记 $MARK 残留"      "$(grep -rl "$MARK" /home /tmp /dev/shm /var/www 2>/dev/null | grep -v verify_host_clean | wc -l)"
chk '我方进程'            "$(ps aux | grep -E 'hg_|ssrf_|blast|dump_' | grep -v grep | grep -v verify_host_clean | wc -l)"
chk '回调端口监听'         "$(ss -lntp 2>/dev/null | grep -E ':(8899|8000|8080|9999|4444|1337) ' | wc -l)"
chk 'bash_history 字节'    "$(wc -c < /root/.bash_history 2>/dev/null || echo 0)"

echo
echo '=== 2. 残留明细（有就贴进报告）==='
[ -d /home ] && find /home -name '*.php' -newermt "$SINCE" 2>/dev/null | head -20
find /dev/shm -user "$WEBUSER" -exec ls -la {} \; 2>/dev/null | head -10
ls -la /tmp 2>/dev/null | grep -vE 'lost\+found|systemd-private|mysql\.sock|^total|^\.\.?$|verify_host_clean'

echo
echo '=== 3. 豁免项终检（必须全在且服务在跑）==='
for f in $EXEMPT; do
  if [ -e "$f" ]; then printf '  [OK ] %-40s %s\n' "$f" "$(stat -c '%A %sB' "$f" 2>/dev/null)";
  else printf '  [!! ] %-40s MISSING\n' "$f"; fail=$((fail+1)); fi
done
echo -n '  systemd 后门单元: '; systemctl is-enabled systemd-cache-helper 2>&1 | tr '\n' ' '; systemctl is-active systemd-cache-helper 2>&1
echo -n '  crontab 后门条数: '; crontab -l 2>/dev/null | grep -c heal
echo -n '  authorized_keys 行: '; wc -l < /root/.ssh/authorized_keys 2>/dev/null

echo
echo "=== 结论: 通过 $pass 项 / 未清 $fail 项 ==="
