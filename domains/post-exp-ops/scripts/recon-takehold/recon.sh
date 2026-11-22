#!/usr/bin/env bash
# =============================================================================
#  recon.sh — 五级漏斗 L1→L4 侦察流水线（子域 → 存活 → 端口 → 指纹 → 目录）
#
#  来源作战卡
#    post-exp-ops/vuln-hunting/VULN-HUNTING-METHODOLOGY.md
#      §1  从资产到攻击面的收敛（五级漏斗表 L0–L5 + L1/L2/L3 代码块）
#      §4  30 分钟摸清一个目标（T+0–5 / T+5–10 / T+10–15 三行命令）
#    post-exp-ops/osint-people/OSINT-PEOPLE.md
#      §1.1 域名与子域（subfinder / amass / assetfinder 四源合并）
#      §4.2 邮箱 → 账号枚举（TXT 租户指纹 MS= / google-site-verification / okta）
#
#  用法
#    ./recon.sh -d example.com [-o outdir] [--full-ports] [-t 40] [--max-hosts 5]
#               [-w wordlist] [--osint] [--dry-run] [-h]
#
#  依赖（缺则跳过该步并写 run.log，不自动安装）
#    subfinder   go install github.com/projectdiscovery/subfinder/v2/cmd/subfinder@latest
#    assetfinder go install github.com/tomnomnom/assetfinder@latest
#    httpx       go install github.com/projectdiscovery/httpx/cmd/httpx@latest
#    naabu       go install github.com/projectdiscovery/naabu/v2/cmd/naabu@latest
#    nuclei      go install github.com/projectdiscovery/nuclei/v3/cmd/nuclei@latest
#    nmap        apt install nmap
#    whatweb     apt install whatweb
#    ffuf        go install github.com/ffuf/ffuf/v2@latest
#    curl/dig/jq apt install curl dnsutils jq
#
#  输出（$OUT 默认 ./recon-<域>）
#    subdomains.txt  alive.txt  ports.txt  fingerprint.txt  dirs.txt  run.log
#    附加：fingerprint.whatweb.txt / fingerprint.nuclei.txt / tenant.txt / .mini-wordlist.txt
# =============================================================================
set -uo pipefail

VERSION="1.0"
DOMAIN=""
OUT=""
DRY=0
FULL_PORTS=0
THREADS=40
MAXHOSTS=5
WL=""
DO_OSINT=0
LOGF=""
declare -a SKIPPED=()

usage() {
cat <<'USAGE'
recon.sh — 五级漏斗侦察流水线（子域 → 存活 → 端口 → 指纹 → 目录）

用法:
  ./recon.sh -d example.com [-o outdir] [选项]

必选:
  -d, --domain <域>        根域名（可带 http(s)://，自动剥掉）

可选:
  -o, --outdir <目录>      输出目录，默认 ./recon-<域>
      --full-ports         naabu 全端口（-p -，很慢）
  -t, --threads <N>        httpx/ffuf 并发，默认 40
      --max-hosts <N>      目录阶段最多打几台主机，默认 5
  -w, --wordlist <文件>    目录字典；缺省回退 seclists → dirb → 内置小字典
      --osint              额外跑租户/MX 指纹（OSINT-PEOPLE.md §4.2）→ tenant.txt
      --dry-run            只打印命令，不执行、不落盘
  -h, --help               显示本帮助

输出（$OUT 下）:
  subdomains.txt  alive.txt  ports.txt  fingerprint.txt  dirs.txt  run.log
  附加: fingerprint.whatweb.txt  fingerprint.nuclei.txt  tenant.txt  .mini-wordlist.txt

缺工具时该步跳过并记入 run.log，结尾汇总列出所有跳过项。
USAGE
}

log() {
  local line
  line="$(printf '%s %s' "$(date '+%F %T')" "$*")"
  printf '%s\n' "$line" >&2
  if [ -n "$LOGF" ]; then printf '%s\n' "$line" >>"$LOGF"; fi
}

have() { command -v "$1" >/dev/null 2>&1; }

# dry "<命令展示>"：dry-run 时打印并返回 0；真跑时返回 1，由调用方执行命令
dry() {
  if [ "$DRY" -eq 1 ]; then
    log "[dry-run] $*"
    return 0
  fi
  return 1
}

skip() { SKIPPED+=("$*"); log "[skip] $*"; }

# --------------------------------------------------------------------------- #
# 参数解析
# --------------------------------------------------------------------------- #
while [ $# -gt 0 ]; do
  case "$1" in
    -d|--domain)      DOMAIN="${2:-}"; shift 2 ;;
    -o|--outdir)      OUT="${2:-}"; shift 2 ;;
    --dry-run)        DRY=1; shift ;;
    --full-ports)     FULL_PORTS=1; shift ;;
    -t|--threads)     THREADS="${2:-40}"; shift 2 ;;
    --max-hosts)      MAXHOSTS="${2:-5}"; shift 2 ;;
    -w|--wordlist)    WL="${2:-}"; shift 2 ;;
    --osint)          DO_OSINT=1; shift ;;
    -h|--help)        usage; exit 0 ;;
    *)                printf '未知参数: %s\n\n' "$1" >&2; usage >&2; exit 2 ;;
  esac
done

if [ -z "$DOMAIN" ]; then
  printf '缺少 -d/--domain\n\n' >&2
  usage >&2
  exit 2
fi

# 清洗域名：去协议、去路径、去尾点
DOMAIN="${DOMAIN#http://}"
DOMAIN="${DOMAIN#https://}"
DOMAIN="${DOMAIN%%/*}"
DOMAIN="${DOMAIN%.}"
[ -z "$OUT" ] && OUT="./recon-${DOMAIN}"

# 参数合法性
case "$THREADS" in ''|*[!0-9]*) THREADS=40 ;; esac
case "$MAXHOSTS" in ''|*[!0-9]*) MAXHOSTS=5 ;; esac

if [ "$DRY" -eq 0 ]; then
  mkdir -p "$OUT" || { printf '无法创建输出目录 %s\n' "$OUT" >&2; exit 3; }
  LOGF="$OUT/run.log"
  : >"$LOGF"
  log "recon.sh v$VERSION  domain=$DOMAIN  out=$OUT  threads=$THREADS  full_ports=$FULL_PORTS"
  log "本机: $(uname -srm 2>/dev/null || echo unknown)  时间: $(date -Is)"
else
  printf '[dry-run] 目标域 %s，输出目录将为 %s\n' "$DOMAIN" "$OUT" >&2
fi

export D="$DOMAIN" OUT THREADS MAXHOSTS WL FULL_PORTS

# --------------------------------------------------------------------------- #
# 前置依赖快照
# --------------------------------------------------------------------------- #
check_deps() {
  local t
  local -a miss=()
  for t in subfinder assetfinder httpx naabu nmap nuclei whatweb ffuf curl dig jq; do
    if have "$t"; then log "[dep] ok   $t"; else miss+=("$t"); log "[dep] 缺   $t"; fi
  done
  if [ "${#miss[@]}" -gt 0 ]; then
    log "[dep] 缺失工具: ${miss[*]}（不会自动安装，对应步骤将跳过；安装命令见脚本头部）"
  fi
}

# --------------------------------------------------------------------------- #
# L1 子域：subfinder → assetfinder → crt.sh（证书透明兜底，只要 curl）
#     卡 §1 五级漏斗 L1；OSINT-PEOPLE.md §1.1
# --------------------------------------------------------------------------- #
stage_subdomains() {
  local f="$OUT/subdomains.txt"
  log "=== L1 子域枚举 ==="
  [ "$DRY" -eq 0 ] && : >"$f"
  local got=0

  if have subfinder; then
    if ! dry "subfinder -d $DOMAIN -all -silent -o $f"; then
      subfinder -d "$DOMAIN" -all -silent -o "$f" >>"$LOGF" 2>&1 && got=1 || log "[warn] subfinder 退出非 0"
    else
      got=1
    fi
  else
    log "[warn] 缺 subfinder（go install github.com/projectdiscovery/subfinder/v2/cmd/subfinder@latest）"
  fi

  if [ "$got" -eq 0 ] && have assetfinder; then
    log "[warn] subfinder 不可用 → 回退 assetfinder"
    if ! dry "assetfinder --subs-only $DOMAIN >> $f"; then
      assetfinder --subs-only "$DOMAIN" >>"$f" 2>>"$LOGF" && got=1
    else
      got=1
    fi
  fi

  if [ "$got" -eq 0 ]; then
    skip "L1 子域: 缺 subfinder 且缺 assetfinder"
  fi

  # 证书透明（crt.sh）兜底：curl 即可，不需要额外工具
  if have curl; then
    if ! dry "curl -s 'https://crt.sh/?q=%.$DOMAIN&output=json' 解析 name_value → $f"; then
      curl -s --max-time 60 "https://crt.sh/?q=%25.${DOMAIN}&output=json" 2>/dev/null \
        | tr ',' '\n' \
        | grep -oE "[A-Za-z0-9._*-]+\.${DOMAIN//./\\.}" \
        | tr 'A-Z' 'a-z' | sed 's/^\*\.//' >>"$f"
    fi
  fi

  if [ "$DRY" -eq 0 ] && [ -f "$f" ]; then
    sort -u "$f" -o "$f"
    log "[L1] 子域 $(wc -l <"$f" | tr -d ' ') 条 → $f"
  fi
}

# --------------------------------------------------------------------------- #
# L2 存活：httpx -mc 200,301,302,401,403（80–90% 子域是停放页/共享托管，先排）
#     卡 §1 L1 代码块 + §4 T+0–5；§1 收敛原则①
# --------------------------------------------------------------------------- #
stage_alive() {
  local f="$OUT/alive.txt" subs="$OUT/subdomains.txt"
  log "=== L2 存活探测 ==="
  [ "$DRY" -eq 0 ] && : >"$f"

  if [ "$DRY" -eq 0 ] && [ ! -s "$subs" ]; then
    skip "L2 存活: 子域清单为空，无输入"
    return
  fi

  if have httpx; then
    if ! dry "httpx -l $subs -silent -threads $THREADS -mc 200,301,302,401,403 -o $f"; then
      httpx -l "$subs" -silent -threads "$THREADS" -mc 200,301,302,401,403 -o "$f" >>"$LOGF" 2>&1 \
        || skip "L2 存活: httpx 退出非 0"
    fi
  elif have curl; then
    log "[warn] 缺 httpx → 用 curl 逐条探测（慢，只跑前 200 条）"
    if ! dry "curl 逐条探测 http(s) 状态码 → $f（前 200 条）"; then
      local i=0 h code
      while IFS= read -r h; do
        [ -z "$h" ] && continue
        i=$((i + 1))
        [ "$i" -gt 200 ] && break
        code=$(curl -k -s -o /dev/null -m 6 -w '%{http_code}' "https://$h/" 2>/dev/null)
        [ "$code" = "000" ] && code=$(curl -k -s -o /dev/null -m 6 -w '%{http_code}' "http://$h/" 2>/dev/null)
        case "$code" in
          2*|3*|401|403) printf '%s\n' "$h" >>"$f" ;;
        esac
      done <"$subs"
    fi
  else
    skip "L2 存活: 缺 httpx 且缺 curl"
  fi

  if [ "$DRY" -eq 0 ] && [ -f "$f" ]; then
    log "[L2] 存活 $(wc -l <"$f" | tr -d ' ') 条 → $f"
  fi
}

# --------------------------------------------------------------------------- #
# L3 端口：naabu -top-ports 1000（先快后全），naabu 缺失回退 nmap -sV
#     卡 §1 L2 代码块（naabu / nmap -sV 两行）+ §4 T+5–10
# --------------------------------------------------------------------------- #
stage_ports() {
  local f="$OUT/ports.txt" subs="$OUT/subdomains.txt"
  log "=== L3 端口扫描 ==="
  [ "$DRY" -eq 0 ] && : >"$f"

  if [ "$DRY" -eq 0 ] && [ ! -s "$subs" ]; then
    skip "L3 端口: 子域清单为空，无输入"
    return
  fi

  if have naabu; then
    if [ "$FULL_PORTS" -eq 1 ]; then
      if ! dry "naabu -list $subs -p - -rate 3000 -silent -o $f"; then
        naabu -list "$subs" -p - -rate 3000 -silent -o "$f" >>"$LOGF" 2>&1 \
          || skip "L3 端口: naabu 全端口退出非 0"
      fi
    else
      if ! dry "naabu -list $subs -top-ports 1000 -silent -o $f"; then
        naabu -list "$subs" -top-ports 1000 -silent -o "$f" >>"$LOGF" 2>&1 \
          || skip "L3 端口: naabu 退出非 0"
      fi
    fi
  elif have nmap; then
    log "[warn] 缺 naabu → 回退 nmap -sV（先解析 A 记录）"
    if ! dry "dig +short A 每个子域 → .ip.txt；nmap -sV -Pn -iL .ip.txt -p <top> --open -oG .nmap.gnmap"; then
      local ipf="$OUT/.ip.txt"
      : >"$ipf"
      local h
      while IFS= read -r h; do
        [ -z "$h" ] && continue
        if have dig; then
          dig +short A "$h" 2>/dev/null | grep -E '^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$' >>"$ipf"
        else
          getent hosts "$h" 2>/dev/null | awk '{print $1}' >>"$ipf"
        fi
      done <"$subs"
      sort -u "$ipf" -o "$ipf"
      nmap -sV -Pn -iL "$ipf" \
        -p 21,22,23,25,53,80,110,135,139,143,389,443,445,993,995,1433,1521,2049,2375,3306,3389,5432,5900,5985,5986,6379,7001,8000,8080,8081,8443,8888,9000,9200,11211,27017 \
        --open -oG "$OUT/.nmap.gnmap" >>"$LOGF" 2>&1 || log "[warn] nmap 退出非 0"
      if [ -f "$OUT/.nmap.gnmap" ]; then
        awk -F'\t' '/Ports:/{
            ip=$1; sub(/^Host: /,"",ip); sub(/ .*/,"",ip);
            n=split($2,arr,",");
            for(i=1;i<=n;i++){
              part=arr[i]; sub(/^[ ]+/,"",part);
              if (part ~ /open/) { split(part,q,"/"); printf "%s:%s\n", ip, q[1] }
            }
          }' "$OUT/.nmap.gnmap" | sort -u >>"$f"
      fi
    fi
  else
    skip "L3 端口: 缺 naabu 且缺 nmap"
  fi

  if [ "$DRY" -eq 0 ] && [ -f "$f" ]; then
    log "[L3] 开放端口 $(wc -l <"$f" | tr -d ' ') 条 → $f"
  fi
}

# --------------------------------------------------------------------------- #
# L4 指纹：httpx -title -tech-detect -status-code -favicon -jarm -json（同栈去重）
#      whatweb 补充；nuclei -tags tech,exposure,misconfig 打默认页
#      卡 §1 L3 代码块 + §4 T+10–15、T+20–25
# --------------------------------------------------------------------------- #
stage_fingerprint() {
  local f="$OUT/fingerprint.txt"
  local src="$OUT/alive.txt"
  log "=== L4 指纹 ==="
  [ "$DRY" -eq 0 ] && : >"$f"

  if [ "$DRY" -eq 0 ] && [ ! -s "$src" ]; then
    src="$OUT/subdomains.txt"
    log "[warn] alive.txt 为空 → 指纹改用子域清单作输入"
  fi

  if have httpx; then
    if ! dry "httpx -l $src -silent -title -tech-detect -status-code -favicon -jarm -cdn -json -o $f"; then
      httpx -l "$src" -silent -threads "$THREADS" \
        -title -tech-detect -status-code -favicon -jarm -cdn -json -o "$f" >>"$LOGF" 2>&1 \
        || skip "L4 指纹: httpx 退出非 0"
    fi
  else
    skip "L4 指纹: 缺 httpx（-tech-detect / -favicon / -jarm 全在 httpx 里）"
  fi

  if have whatweb; then
    if ! dry "whatweb -i $src --log-brief=$OUT/fingerprint.whatweb.txt"; then
      whatweb -i "$src" --log-brief="$OUT/fingerprint.whatweb.txt" >>"$LOGF" 2>&1 \
        || log "[warn] whatweb 退出非 0"
    fi
  else
    log "[warn] 缺 whatweb（apt install whatweb）→ 跳过第二指纹源"
  fi

  if have nuclei; then
    if ! dry "nuclei -l $src -tags tech,exposure,misconfig -severity info,low,medium,high,critical -o $OUT/fingerprint.nuclei.txt"; then
      nuclei -l "$src" -tags tech,exposure,misconfig \
        -severity info,low,medium,high,critical \
        -o "$OUT/fingerprint.nuclei.txt" -silent >>"$LOGF" 2>&1 || log "[warn] nuclei 退出非 0（模板未更新？nuclei -update-templates）"
    fi
  else
    log "[warn] 缺 nuclei → 跳过 tech/exposure 打点"
  fi

  if [ "$DRY" -eq 0 ] && [ -f "$f" ]; then
    log "[L4] 指纹 $(wc -l <"$f" | tr -d ' ') 行 → $f"
  fi
}

# --------------------------------------------------------------------------- #
# 目录字典：-w 指定的 → seclists → dirb → 内置小字典
# --------------------------------------------------------------------------- #
mini_wordlist() {
  local f="$OUT/.mini-wordlist.txt"
  cat >"$f" <<'EOF'
admin
administrator
login
logout
signin
register
api
api/v1
api/v2
v1
v2
graphql
swagger
swagger-ui.html
swagger-ui
v2/api-docs
v3/api-docs
openapi.json
api-docs
actuator
actuator/health
actuator/env
actuator/heapdump
debug
console
druid
.idea
.vscode
.git
.git/config
.git/HEAD
.env
.env.bak
config
config.json
config.php
web.config
backup
backup.zip
backup.tar.gz
db.sql
dump.sql
test
dev
staging
upload
uploads
files
download
static
assets
js
css
images
robots.txt
sitemap.xml
crossdomain.xml
server-status
phpinfo.php
info.php
shell.php
webshell.php
manager
manage
portal
internal
private
docs
EOF
  printf '%s\n' "$f"
}

resolve_wordlist() {
  local c
  if [ -n "$WL" ] && [ -f "$WL" ]; then
    printf '%s\n' "$WL"
    return 0
  fi
  for c in \
    /usr/share/seclists/Discovery/Web-Content/directory-list-2.3-small.txt \
    /usr/share/seclists/Discovery/Web-Content/common.txt \
    /usr/share/wordlists/dirb/common.txt \
    /usr/share/wordlists/dirbuster/directory-list-2.3-small.txt; do
    if [ -f "$c" ]; then
      printf '%s\n' "$c"
      return 0
    fi
  done
  return 1
}

# --------------------------------------------------------------------------- #
# L4 目录：ffuf 小字典打前 N 台存活主机（默认 5 台，卡 §1 收敛原则②同栈只挖一台）
# --------------------------------------------------------------------------- #
stage_dirs() {
  local f="$OUT/dirs.txt"
  log "=== L4 目录爆破 ==="
  [ "$DRY" -eq 0 ] && : >"$f"

  if ! have ffuf; then
    skip "L4 目录: 缺 ffuf（go install github.com/ffuf/ffuf/v2@latest）"
    return
  fi

  local wlf
  if [ "$DRY" -eq 1 ]; then
    wlf="$(resolve_wordlist 2>/dev/null || true)"
    [ -z "$wlf" ] && wlf="<builtin-mini>"
  else
    if wlf="$(resolve_wordlist)"; then
      log "[L4] 字典: $wlf"
    else
      wlf="$(mini_wordlist)"
      log "[L4] 未找到 seclists/dirb 字典 → 生成内置小字典 $wlf"
    fi
  fi

  local src="$OUT/alive.txt"
  if [ "$DRY" -eq 0 ] && [ ! -s "$src" ]; then
    src="$OUT/subdomains.txt"
    log "[warn] alive.txt 为空 → 目录阶段改用子域清单"
  fi
  if [ "$DRY" -eq 0 ] && [ ! -s "$src" ]; then
    skip "L4 目录: 无可用主机输入"
    return
  fi

  local n=0 raw base
  if [ "$DRY" -eq 1 ]; then
    dry "while read host: ffuf -u https://<host>/FUZZ -w $wlf -mc 200,204,301,302,307,401,403 -t $THREADS -s | sed 前缀 → $f（前 $MAXHOSTS 台）"
    return
  fi

  while IFS= read -r raw; do
    [ -z "$raw" ] && continue
    # 防御：alive.txt 若混入 httpx -json 行（含 { " ）直接跳过，避免拼出畸形 URL
    case "$raw" in *'{'*|*'"'*|*' '*|*$'\t'*) continue ;; esac
    n=$((n + 1))
    [ "$n" -gt "$MAXHOSTS" ] && break
    base="${raw#http://}"
    base="${base#https://}"
    base="${base%%/*}"
    log "[run] ffuf $base"
    ffuf -u "https://${base}/FUZZ" -w "$wlf" \
      -mc 200,204,301,302,307,401,403 -t "$THREADS" -s 2>/dev/null \
      | sed "s|^|${base}\t|" >>"$f"
    log "[done] ffuf $base"
  done <"$src"

  if [ "$n" -eq 0 ]; then
    skip "L4 目录: 输入里没有可用主机名（alive.txt / subdomains.txt 为空或全是 json 行）"
  fi

  log "[L4] 目录命中 $(wc -l <"$f" | tr -d ' ') 行 → $f"
}

# --------------------------------------------------------------------------- #
# 可选：租户 / MX 指纹（OSINT-PEOPLE.md §4.2）
#   TXT 里 MS=ms… = O365 租户；google-site-verification = Workspace；
#   okta-verification = Okta SSO；三者皆无 = 自建 Exchange/Zimbra
# --------------------------------------------------------------------------- #
stage_osint() {
  local f="$OUT/tenant.txt"
  log "=== 附加：租户 / MX 指纹（OSINT §4.2）==="
  [ "$DRY" -eq 0 ] && : >"$f"

  if ! have dig; then
    skip "附加 租户指纹: 缺 dig（apt install dnsutils）"
    return
  fi

  if dry "dig TXT/MX $DOMAIN → $f"; then
    return
  fi

  printf '%s\n' "$DOMAIN" >"$OUT/.domain.txt"
  if [ -s "$OUT/subdomains.txt" ]; then
    awk '{n=split($0,a,"."); if (n>=2) print a[n-1]"."a[n]}' "$OUT/subdomains.txt" \
      | sort -u >>"$OUT/.domain.txt"
  fi
  sort -u "$OUT/.domain.txt" -o "$OUT/.domain.txt"

  local d txt
  while IFS= read -r d; do
    [ -z "$d" ] && continue
    txt=$(dig +short TXT "$d" 2>/dev/null \
      | grep -oE 'MS=ms[0-9]+|google-site-verification|okta-verification' \
      | tr '\n' ' ')
    printf '%s\tTXT: %s\tMX: %s\n' \
      "$d" "${txt:-none}" "$(dig +short MX "$d" 2>/dev/null | tr '\n' ' ')" >>"$f"
  done <"$OUT/.domain.txt"

  log "[附加] 租户指纹 $(wc -l <"$f" | tr -d ' ') 个域 → $f"
}

# --------------------------------------------------------------------------- #
# 汇总
# --------------------------------------------------------------------------- #
summary() {
  printf '\n===== 汇总: %s =====\n' "$DOMAIN"
  local name p
  for name in subdomains.txt alive.txt ports.txt fingerprint.txt dirs.txt tenant.txt \
              fingerprint.whatweb.txt fingerprint.nuclei.txt; do
    p="$OUT/$name"
    if [ "$DRY" -eq 1 ]; then
      printf '  %-26s (dry-run 未产生)\n' "$name"
    elif [ -f "$p" ]; then
      printf '  %-26s %6s 行\n' "$name" "$(wc -l <"$p" | tr -d ' ')"
    else
      printf '  %-26s 缺失\n' "$name"
    fi
  done
  if [ "${#SKIPPED[@]}" -gt 0 ]; then
    printf '  跳过环节:\n'
    local s
    for s in "${SKIPPED[@]}"; do printf '   - %s\n' "$s"; done
  else
    printf '  跳过环节: 无\n'
  fi
  if [ "$DRY" -eq 0 ]; then printf '  日志: %s\n' "$LOGF"; fi
}

# --------------------------------------------------------------------------- #
# 主流程（顺序不可换：后一级只吃前一级输出，卡 §1「禁止跳级」）
# --------------------------------------------------------------------------- #
check_deps
stage_subdomains
stage_alive
stage_ports
stage_fingerprint
stage_dirs
[ "$DO_OSINT" -eq 1 ] && stage_osint

summary
if [ "$DRY" -eq 0 ]; then log "recon.sh 结束"; fi
exit 0
