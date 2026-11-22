#!/usr/bin/env bash
# ==============================================================================
# verify.sh — 持久化自检：找出"不属于基线"的自启动项与最近被动过的落点
#
# 只读。默认不改任何东西，只打印。
#
# ── Windows 版思路（对应 verify.ps1，逻辑同构，落点不同）──────────────────────
#  1) 基线化：把下面 6 类落点各导出一份"名字=值"的快照，存 JSON，作为基线：
#       HKCU/HKLM \Software\Microsoft\Windows\CurrentVersion\Run(Once)  + WOW6432Node 镜像
#       HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon -> Shell / Userinit
#       HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\*\Debugger
#       HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\SilentProcessExit\*\MonitorProcess
#       HKLM\SYSTEM\CurrentControlSet\Services\* -> ImagePath / ServiceDll / Start
#       \Windows\System32\Tasks\** 任务 XML；root\subscription 的 3 类对象
#  2) 比对：与基线做集合差。新增项 = 可疑；被改项 = 更可疑（尤其 Debugger / ServiceDll / ImagePath）。
#  3) 交叉验证，不靠单一信号：
#       签名  : Get-AuthenticodeSignature <ImagePath> —— 非 Microsoft 签名 + 位于用户可写目录 = 高置信
#       路径  : ImagePath 落在 %TEMP% / %APPDATA% / %ProgramData% / C:\Users\Public = 高置信
#       引号  : ImagePath 含空格且未加引号（unquoted service path）
#       父子链: 4688/Sysmon 1 里 services.exe -> 非 System32 子进程；explorer.exe -> 非 System32 子进程
#       注册表: Sysmon 12/13 的 TargetObject 落在上述键（历史事件里翻，不只看当前状态）
#       文件  : Sysmon 11 的 TargetFilename 落在 Tasks\ / Startup\ / Prefetch\
#  4) 只看"当前状态"会漏：RunOnce 跑完自删、WMI 订阅在常规视图里不可见（必须查 root\subscription）、
#     IFEO 是"按需触发"没有常驻进程。所以基线比对 + 事件日志回溯两条腿都要走。
#  5) 输出：按"新增/被改/无归属/签名异常"四类分组，每项给出落点 + 值 + 判定依据。
# ─────────────────────────────────────────────────────────────────────────────
#
# 对应作战卡：
#   domains/post-exp-ops/persistence/PERSISTENCE-LINUX.md  （12 条手法 + 检测总表）
#   domains/post-exp-ops/persistence/PERSISTENCE-WIN-LINUX.md / -WIN-KERNEL.md（Windows 侧检测点）
#   domains/post-exp-ops/anti-forensics/ANTI-FORENSICS-MANUAL.md
#
# 用法：
#   ./verify.sh                       # 默认看 7 天内被动过的落点
#   ./verify.sh --days 1 --all        # 1 天内 + 全量列出
#   ./verify.sh --save-baseline base.txt
#   ./verify.sh --baseline base.txt
# ==============================================================================

set -u
: "${USER:=$(id -un 2>/dev/null || echo unknown)}"

DAYS=7
BASELINE=""
SAVE=""
SHOW_ALL=0
HITF="$(mktemp -t verify-hit.XXXXXX 2>/dev/null || echo /tmp/verify-hit.$$)"
: > "$HITF" 2>/dev/null || true

usage() {
cat <<'EOF'
verify.sh — 持久化自检（只读）

用法:
  ./verify.sh [--days N] [--all] [--save-baseline FILE] [--baseline FILE]

  --days N            "最近修改"的窗口，默认 7 天
  --all               全量列出（不只列最近修改的）
  --save-baseline F   把当前落点清单存为基线文件 F
  --baseline F        与基线 F 比对，只报"不属于基线"的条目
  -h, --help          显示本帮助

退出码: 0 = 干净；3 = 有"不属于基线/可疑"条目（可接 CI）

检查项:
  cron       用户 crontab / /etc/cron.d / cron.hourly|daily|weekly|monthly / spool 直写痕迹
  systemd    enabled unit、/etc/systemd/system 与用户级 unit 的新增/修改、包归属
  ld.so.preload  存在性、内容、immutable 属性（Debian 默认无此文件，出现即异常）
  authorized_keys 所有用户，逐条指纹 + 行内 options（command=/from= 是强特征）
  profile.d  / ~/.bashrc / /etc/environment 的 LD_PRELOAD/BASH_ENV/反弹特征
  其他       rc.local / init.d / at 队列 / sshd AuthorizedKeysCommand / 计划任务残留
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --days)          DAYS="${2:-7}"; shift 2 ;;
    --all)           SHOW_ALL=1; shift ;;
    --save-baseline) SAVE="${2:-}"; shift 2 ;;
    --baseline)      BASELINE="${2:-}"; shift 2 ;;
    -h|--help)       usage; exit 0 ;;
    *) echo "未知参数: $1（--help 看用法）" >&2; exit 2 ;;
  esac
done

say()  { printf '[*] %s\n' "$*"; }
hit()  { printf '  [HIT] %s\n' "$*"; printf 'x\n' >> "$HITF"; }
info() { printf '  %s\n' "$*"; }
okm()  { printf '  [OK ] %s\n' "$*"; }
warn() { printf '  [!!] %s\n' "$*"; }

# 包归属：dpkg -S / rpm -qf 查不到即有"无归属"嫌疑
owner_of() {
  local f="$1" r=""
  if command -v dpkg >/dev/null 2>&1; then r="$(dpkg -S "$f" 2>/dev/null | head -1)"
  elif command -v rpm >/dev/null 2>&1; then r="$(rpm -qf "$f" 2>/dev/null | head -1)"
  fi
  [ -n "$r" ] && printf '%s' "$r" || printf '%s' '(无包归属)'
}

# 最近 N 天被改过？
recent() {
  local f="$1"
  [ -e "$f" ] || return 1
  find "$f" -maxdepth 0 -mtime -"$DAYS" 2>/dev/null | grep -q . && return 0
  return 1
}

emit() { printf '%s\n' "$*" >> "$TMPBASE"; }

TMPBASE="$(mktemp -t verify-base.XXXXXX 2>/dev/null || echo /tmp/verify-base.$$)"
trap 'rm -f "$TMPBASE" "$HITF" "$TMPBASE.sorted"' EXIT
: > "$TMPBASE"

echo "== verify.sh ==  user=$USER  days=$DAYS  $([ -n "$BASELINE" ] && echo "baseline=$BASELINE" || echo 'mode=自检')"

# ------------------------------------------------------------------ cron
echo "--- cron ---"
if command -v crontab >/dev/null 2>&1; then
  ct="$(crontab -l 2>/dev/null)"
  if [ -n "$ct" ]; then
    printf '%s\n' "$ct" | grep -v '^\s*#' | grep -v '^\s*$' | while IFS= read -r l; do
      info "crontab($USER): $l"
    done
    printf '%s\n' "$ct" | grep -v '^\s*#' | grep -v '^\s*$' | sed 's/.*/cron.user:'"$USER"':&/' >> "$TMPBASE"
    # 强特征
    printf '%s\n' "$ct" | grep -qE 'curl|wget|/dev/tcp|base64|nc |nohup|setsid|/dev/shm' && \
      hit "用户 crontab 含网络下载/隐藏执行特征（curl|wget|/dev/tcp|base64|nohup|setsid|/dev/shm）"
  else
    okm "用户 crontab 为空"
  fi
else
  warn "无 crontab 命令"
fi

for d in /etc/cron.d /etc/cron.hourly /etc/cron.daily /etc/cron.weekly /etc/cron.monthly; do
  [ -d "$d" ] || continue
  for f in "$d"/*; do
    [ -f "$f" ] || continue
    o="$(owner_of "$f")"
    emit "cron.file:$f"
    if [ "$SHOW_ALL" -eq 1 ] || recent "$f"; then
      if [ "$o" = '(无包归属)' ]; then
        hit "$f  ($(stat -c '%y' "$f" 2>/dev/null | cut -d. -f1))  包归属=无  <== 非基线嫌疑"
      else
        info "$f  ($(stat -c '%y' "$f" 2>/dev/null | cut -d. -f1))  包归属=$o"
      fi
    fi
  done
done

if [ -d /etc/crontab ]; then :; fi
[ -f /etc/crontab ] && { info "/etc/crontab 存在（$(stat -c '%y' /etc/crontab 2>/dev/null | cut -d. -f1)）"; emit "cron.file:/etc/crontab"; }

for s in /var/spool/cron /var/spool/cron/crontabs; do
  [ -d "$s" ] || continue
  for f in "$s"/*; do
    [ -f "$f" ] || continue
    emit "cron.spool:$f"
    info "spool: $f  属主=$(stat -c '%U:%G %a' "$f" 2>/dev/null)  mtime=$(stat -c '%y' "$f" 2>/dev/null | cut -d. -f1)"
    recent "$f" && hit "$f 最近 $DAYS 天被改（cron 正常不会手改 spool，直写痕迹）"
  done
done

# --------------------------------------------------------------- systemd
echo "--- systemd ---"
if command -v systemctl >/dev/null 2>&1; then
  systemctl list-unit-files --state=enabled --no-pager --no-legend 2>/dev/null | awk '{print $1}' | while read -r u; do
    [ -n "$u" ] && printf 'systemd.enabled:%s\n' "$u" >> "$TMPBASE"
  done
fi
for d in /etc/systemd/system /etc/systemd/user /usr/lib/systemd/system "$HOME/.config/systemd/user"; do
  [ -d "$d" ] || continue
  for f in "$d"/*.service "$d"/*.timer "$d"/*.path; do
    [ -f "$f" ] || continue
    emit "systemd.file:$f"
    if [ "$SHOW_ALL" -eq 1 ] || recent "$f"; then
      o="$(owner_of "$f")"
      if [ "$o" = '(无包归属)' ] && ! case "$d" in *"/etc/systemd/system"*) [ -L "$f" ] ;; *) false ;; esac; then
        hit "$f  ($(stat -c '%y' "$f" 2>/dev/null | cut -d. -f1))  包归属=无  <== 非基线嫌疑"
      else
        info "$f  ($(stat -c '%y' "$f" 2>/dev/null | cut -d. -f1))  包归属=$o"
      fi
      grep -nE 'ExecStart=.*(curl|wget|/dev/shm|/tmp/|bash -c|python -c|base64)' "$f" 2>/dev/null | \
        while IFS= read -r l; do hit "$f -> $l"; done
    fi
  done
done
# enable 产生的 wants 软链（新增软链是最直观的"被 enable 过"痕迹）
for l in /etc/systemd/system/*.wants/*.service /etc/systemd/system/*.wants/*.timer; do
  [ -L "$l" ] || continue
  emit "systemd.wants:$l"
  recent "$l" && info "wants 软链: $l -> $(readlink "$l") ($(stat -c '%y' "$l" 2>/dev/null | cut -d. -f1))"
done
[ -d /var/lib/systemd/linger ] && for u in /var/lib/systemd/linger/*; do
  [ -e "$u" ] || continue
  hit "linger 开启：$(basename "$u")（用户 manager 无登录会话也常驻）"
done

# --------------------------------------------------------- ld.so.preload
echo "--- ld.so.preload ---"
if [ -f /etc/ld.so.preload ]; then
  hit "/etc/ld.so.preload 存在（Debian/Ubuntu 默认无此文件，出现即异常）"
  info "内容："; sed 's/^/        /' /etc/ld.so.preload
  info "属性：$(lsattr /etc/ld.so.preload 2>/dev/null)"
  info "mtime：$(stat -c '%y' /etc/ld.so.preload 2>/dev/null | cut -d. -f1)  包归属=$(owner_of /etc/ld.so.preload)"
  grep -qE '\+i' <(lsattr /etc/ld.so.preload 2>/dev/null) && hit "/etc/ld.so.preload 带 immutable(+i) —— 典型加固痕迹，清场前要先 chattr -i"
  while IFS= read -r so; do
    [ -n "$so" ] || continue
    info "预加载目标：$so  存在=$([ -e "$so" ] && echo yes || echo no)  包归属=$(owner_of "$so")"
    [ -e "$so" ] && [ "$(owner_of "$so")" = '(无包归属)' ] && hit "$so 无包归属（自编译/手工投放的 .so）"
    emit "ldso:$so"
  done < /etc/ld.so.preload
else
  okm "/etc/ld.so.preload 不存在（正常基线状态）"
fi
grep -nE 'LD_PRELOAD|LD_LIBRARY_PATH' /etc/environment 2>/dev/null | while IFS= read -r l; do hit "/etc/environment -> $l"; done

# ------------------------------------------------------ authorized_keys
echo "--- authorized_keys ---"
AKS=""
for f in /root/.ssh/authorized_keys /home/*/.ssh/authorized_keys "$HOME/.ssh/authorized_keys"; do
  [ -f "$f" ] && AKS="$AKS $f"
done
if [ -z "$AKS" ]; then
  okm "未发现 authorized_keys"
else
  for f in $AKS; do
    n="$(grep -cvE '^\s*(#|$)' "$f" 2>/dev/null)"
    info "$f  条目=$n  mtime=$(stat -c '%y' "$f" 2>/dev/null | cut -d. -f1)  权限=$(stat -c '%a' "$f" 2>/dev/null)"
    recent "$f" && info "  (最近 $DAYS 天被改)"
    grep -vE '^\s*(#|$)' "$f" 2>/dev/null | while IFS= read -r line; do
      fp="$(printf '%s' "$line" | sha256sum | cut -c1-16)"
      emit "authkey:$f:$fp"
      case "$line" in
        command=*|*command=*) hit "$f 含 command= 强制命令：$line" ;;
        from=*|*from=*)       info "$f 含 from= 来源限制：$line" ;;
      esac
    done
  done
fi
[ -f /etc/ssh/sshd_config ] && grep -nE '^\s*AuthorizedKeysCommand|^\s*AuthorizedKeysFile' /etc/ssh/sshd_config | while IFS= read -r l; do
  case "$l" in *AuthorizedKeysCommand*) hit "sshd_config -> $l" ;; *) info "sshd_config -> $l" ;; esac
done

# ---------------------------------------------- profile.d / bashrc / 环境
echo "--- profile.d / shell rc ---"
for f in /etc/profile /etc/bash.bashrc /etc/environment /etc/profile.d/*.sh \
         "$HOME/.bashrc" "$HOME/.bash_profile" "$HOME/.profile" "$HOME/.ssh/rc" /etc/rc.local; do
  [ -f "$f" ] || continue
  emit "rc:$f"
  if [ "$SHOW_ALL" -eq 1 ] || recent "$f"; then
    info "$f  mtime=$(stat -c '%y' "$f" 2>/dev/null | cut -d. -f1)  包归属=$(owner_of "$f")"
  fi
  grep -nE '(curl|wget)[^|]*\|[^|]*(bash|sh)|/dev/tcp|BASH_ENV|nohup|setsid|base64 -d|/dev/shm|LD_PRELOAD' "$f" 2>/dev/null | \
    while IFS= read -r l; do hit "$f -> $l"; done
done
for d in /etc/update-motd.d; do
  [ -d "$d" ] || continue
  for f in "$d"/*; do
    [ -f "$f" ] || continue
    emit "motd:$f"
    recent "$f" && info "motd: $f  ($(stat -c '%y' "$f" 2>/dev/null | cut -d. -f1))"
  done
done

# ------------------------------------------------------------------ 其他
echo "--- 其他常见落点 ---"
[ -f /etc/rc.local ] && { info "/etc/rc.local 存在"; emit "rc.local:/etc/rc.local"; }
for f in /etc/init.d/*; do
  [ -f "$f" ] || continue
  emit "initd:$f"
  [ "$(owner_of "$f")" = '(无包归属)' ] && hit "$f 无包归属（SysV 自建启动脚本）"
done
command -v atq >/dev/null 2>&1 && { atq 2>/dev/null | head -20 | sed 's/^/  at: /'; [ -n "$(atq 2>/dev/null)" ] && hit "at 队列非空"; }
command -v systemd-analyze >/dev/null 2>&1 && systemd-analyze verify /etc/systemd/system/*.service 2>&1 | grep -iE 'error|failed' | head -5 | sed 's/^/  analyze: /'
[ -f /etc/ld.so.conf ] && grep -vE '^\s*(#|$)' /etc/ld.so.conf | while IFS= read -r l; do info "ld.so.conf: $l"; done

# --------------------------------------------------------------- 基线比对
echo "--- 基线 ---"
if [ -n "$SAVE" ]; then
  sort -u "$TMPBASE" > "$SAVE"
  okm "已写入基线：$SAVE（$(wc -l < "$SAVE") 条）"
elif [ -n "$BASELINE" ]; then
  if [ -f "$BASELINE" ]; then
    sort -u "$TMPBASE" > "$TMPBASE.sorted"
    add="$(comm -23 "$TMPBASE.sorted" <(sort -u "$BASELINE"))"
    del="$(comm -13 "$TMPBASE.sorted" <(sort -u "$BASELINE"))"
    if [ -n "$add" ]; then
      echo "$add" | while IFS= read -r l; do [ -n "$l" ] && hit "不在基线：$l"; done
    else
      okm "无非基线新增项"
    fi
    [ -n "$del" ] && { echo "  [--] 基线里有但当前不存在（可能已被清理）："; echo "$del" | sed 's/^/        /'; }
    rm -f "$TMPBASE.sorted"
  else
    warn "基线文件不存在：$BASELINE（先跑 --save-baseline）"
  fi
else
  info "未指定 --save-baseline / --baseline：本次只做启发式判断（无包归属 / 最近修改 / 强特征）"
fi

FINDINGS="$(wc -l < "$HITF" 2>/dev/null | tr -d ' ')"
[ -z "$FINDINGS" ] && FINDINGS=0
echo "== 汇总 =="
echo "  findings=$FINDINGS  （[HIT] 计数）"
if [ "$FINDINGS" -gt 0 ]; then
  echo "  结论：发现 $FINDINGS 处需要人工核对（无包归属 / 最近被改 / 命中持久化手法特征）"
  exit 3
fi
echo "  结论：未命中启发式规则。注意 RunOnce 跑完自删、WMI 订阅、IFEO 按需触发都不在「当前状态」里留常驻项 —— 基线比对 + 事件日志回溯两条腿都要走。"
exit 0
