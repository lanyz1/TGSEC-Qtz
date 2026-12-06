---
name: evidence-index
aliases: ["报告里截图看不出哪台", "复现命令找不到了", "请求粘进burp打不通", "要交报告得有时间线"]
description: >-
  要交付、要写报告、客户要复核时用。触发：要出报告、截图被质疑"看不出是哪台"、成果只有结论没命令、
  原始请求粘进 Burp 打不通、复现脚本找不到、时间线与客户日志对不上。
  产出：时间线表（T+0 起算）+ 每条成果挂的命令与可重放原始请求 + 复现脚本索引。
group: postexp
chain_stage: ⑫ 交付
absorbed:
  - case-report（结构与九字段发现清单）
  - 截图与原始报文规范（四要素 / 头部块 / 不加工原则）
  - DELIVERY-AND-REPORT §一 证据保全 / §四 复现与验证 / §五 时间线
version: 1.0.0
---

# 证据索引与交付（每条成果都能被独立复核）

## 一、触发信号

- 要交报告 / 要汇报 / 客户说"这个截图看不出是哪台"。
- 手上是散件：`~/shot/` 一堆 png、`/tmp/*.log` 一堆输出、Burp 里几十条历史、五个自写脚本没名字。
- 缺口信号：成果只有结论没命令、有命令没输出、图里没主机名与时间、原始请求缺 `Host`（粘进 Repeater 直接 404）；链状态出现 `HASH MISMATCH` / `CHAIN BROKEN`。

## 二、判据

| 级别 | 判定 | 门槛 |
|---|---|---|
| `evid-confirmed` | 一条成果同时具备 EVID 编号 + 命令原文 + 输出原文 + 时间（UTC 与本地）+ 主机 + 账号；HTTP 类另有可重放原始请求 | 六要素齐 + 哈希入链 |
| `evid-unverified` | 有命令与输出，但缺时间 / 缺主机 / 原始请求缺关键头 | 进索引标 `partial`，不进正文 |
| `evid-hint` | 只有截图或只有口头描述 | 只作补充材料 |
| `false-positive` | 区域截图缺时间/主机；原始请求被"清洗"过（删了报错）；时间线与证据头部对不上 | 退回重采 |

硬门槛：**原始请求必须是完整可重放报文**（请求行 + `Host` + 必要头 + body）。粘进 Burp Repeater 打不通的一律按 `false-positive` 记。

## 三、命令

### 3.1 证据根（进场就建，离场就冻）

```bash
RUN=<ENG>-$(date -u +%Y%m%d); ENG_ROOT=~/engagements/$RUN; mkdir -p $ENG_ROOT/{00-scope,01-evid,02-shots,03-timeline,04-paths,05-repro,06-report,07-chain}
printf 'RUN=%s\nT0=%s\n' "$RUN" "$(date -u +%FT%TZ)" | tee $ENG_ROOT/00-scope/run.env   # 01-evid 只写一次
```

### 3.2 时间线表结构（T+0 起算，只读证据头部）

| 列 | 含义 | 示例 |
|---|---|---|
| `T_PLUS` | 距首条证据的相对时:分:秒 | `+00:42:11` |
| `UTC` / `LOCAL` | 双时间，LOCAL 带偏移 | `2026-03-11T02:42:11Z` / `2026-03-11T10:42:11+0800` |
| `HOST` / `ACCT` | 动作发生地与该步账号 | `fs01.corp.local` / `CORP\svc_backup` |
| `EVID` / `ACTION` / `RESULT` / `TURNING` | 证据号、做了什么、结果、是否转折点（1/0） | `EVID-014` / `ntlmrelayx -t smb://fs01` / `relay 成功` / `1` |

```bash
#!/usr/bin/env bash
# 03-timeline/mk-timeline.sh —— 只读证据头部时间，禁手改输出
set -Eeuo pipefail; cd "$(dirname "$0")/.."
T0E=$(date -u -d "$(awk -F': ' '/^# UTC/{print $2; exit}' "$(ls 01-evid/*.log | head -1)")" +%s)
printf 'T_PLUS,UTC,LOCAL,HOST,ACCT,EVID,ACTION,RESULT,TURNING\n' > 03-timeline/timeline.csv
for f in 01-evid/*.log; do
  utc=$(awk -F': ' '/^# UTC/{print $2; exit}' "$f"); loc=$(awk -F': ' '/^# LOCAL/{print $2; exit}' "$f")
  host=$(awk -F': ' '/^# HOST/{print $2; exit}' "$f"); acct=$(awk -F': ' '/^# ACCOUNT/{print $2; exit}' "$f")
  cmd=$(awk '/^# CMD/{sub(/^# CMD *: /,""); print; exit}' "$f"); d=$(( $(date -u -d "$utc" +%s) - T0E ))
  printf '+%02d:%02d:%02d,%s,%s,%s,%s,%s,%s,0\n' $((d/3600)) $((d%3600/60)) $((d%60)) "$utc" "$loc" "$host" "$acct" "$(basename "$f" .log)" "$cmd"
done | sort -t, -k2,2 >> 03-timeline/timeline.csv
```

转折点（`TURNING=1`）只打五个：入口成立（首次拿到可用凭据）、提权成立（低权→管理员/SYSTEM）、分段失效（首次跨子网）、目标达成（首次触达目标数据/控制面）、蓝队发现（单列 `T_DETECT` 写"发现到阻断用时"）。

### 3.3 每条成果挂命令（EVID 头部块 + 不加工）

```bash
cat > ~/bin/ev <<'EOF'
#!/usr/bin/env bash
# 用法: ENG=~/engagements/<RUN> ev EVID-014 fs01 -- nxc smb 10.10.20.11 -u svc_backup -p '***' -x 'whoami /priv'
set -uo pipefail; id="$1"; host="$2"; shift 3
f="$ENG/01-evid/${id}_${host}.log"; prev=$(tail -1 "$ENG/07-chain/chain.txt" 2>/dev/null | awk '{print $1}')
{ printf '# ==== %s ====\n# UTC: %s\n# LOCAL: %s %s\n# HOST: %s\n# ACCOUNT: %s@%s\n# CMD: %s\n# EVID_PREV: %s\n# ==== OUTPUT (verbatim, no edits) ====\n' "$id" "$(date -u +%FT%TZ)" "$(TZ=Asia/Shanghai date +%FT%T%z)" "$(TZ=Asia/Shanghai date +%Z)" "$host" "$(whoami)" "$(hostname -s)" "$*" "${prev:-GENESIS}"
  "$@"; printf '# EXIT: %d\n' "$?"; } 2>&1 | tee -a "$f"
EOF
chmod +x ~/bin/ev
```

纪律：**输出原文不加工**——报错、乱码、超时、重复行全留；清洗版另存 `col -b < EVID-014.log > EVID-014.clean.log`，原件留原地。

### 3.4 每条成果挂原始请求（可粘进 Burp / Yakit 重放）

```http
POST /api/admin/users?page=1&per_page=100 HTTP/1.1
Host: <TARGET>
Cookie: <TOKEN_COOKIE>
Content-Type: application/json
Content-Length: <N>

{"status":1,"keyword":""}
```

必带四样：请求行 + `Host` + 认证头 + 完整 body；响应留状态码 + 关键头 + 首屏（大响应标截断位置与全文 sha256）；一成果一文件（`01-evid/EVID-021_admin-users-unauth.http`）。改写过的报文（补了当时没有的 Cookie、删掉 404 那条）一查就有痕迹：`grep -L '^Host:' 01-evid/*.http` 命中即退回重采。

### 3.5 复现脚本索引（一成果一脚本 + 一 env + 一张总表）

```bash
cat > 05-repro/F-03_ntlm-relay.sh <<'EOF'
#!/usr/bin/env bash
# 用法: DOM=corp.local ACCT=svc_backup PASS='***' ./F-03_ntlm-relay.sh [--dry-run]
set -Eeuo pipefail; : "${DOM:?}" "${ACCT:?}" "${PASS:?}"
TGT=<TARGET>; LOG="repro/F-03-$(date -u +%Y%m%dT%H%M%SZ).log"; DRY=0; [[ "${1:-}" == "--dry-run" ]] && DRY=1
step(){ printf '\n=== [%s] %s\n' "$(date -u +%FT%TZ)" "$*" | tee -a "$LOG"; }
run(){ step "$*"; (( DRY )) && return 0; "$@" 2>&1 | tee -a "$LOG"; return "${PIPESTATUS[0]}"; }
step "T+00:00 只读侦察"; run nxc smb "$TGT" -u "$ACCT" -p "$PASS" -d "$DOM" --gen-relay-list /tmp/pre.txt
step "T+00:05 执行";     run nxc smb "$TGT" -u "$ACCT" -p "$PASS" -d "$DOM" -x 'whoami /priv'
EOF
chmod +x 05-repro/F-03_ntlm-relay.sh
# env.yaml：版本/补丁/前置对不上就不算复现；nxc --version 输出贴进注释
printf 'target: {host: <HOST>, ip: <TARGET>, os: "<OS>", build: "<BUILD>", patch_level: "<YYYY-MM 累积更新>"}\nattacker: {os: "<DISTRO>", ip: <VPS>, tools: {netexec: "<VER>", impacket: "<VER>"}}\npreconditions: ["<VPS> ↔ <TARGET> 445/tcp 可达"]\nwindow: "<YYYY-MM-DD HH:MM-HH:MM UTC>"\nlimits: {max_duration: "25m", blast_radius: "<单台只读>"}\n' > 05-repro/F-03.env.yaml
# 06-report/INDEX.md —— 交付第一页；命令与原始请求至少有一个，复现脚本必须存在
printf '| # | 成果 | 判据 | EVID | 时间线 | 命令 | 原始请求 | 复现脚本 |\n|---|---|---|---|---|---|---|---|\n| F-01 | <一句话> | evid-confirmed | EVID-014 | +00:42:11 | 01-evid/EVID-014_fs01.log | — | 05-repro/F-01.sh |\n| F-02 | <未授权读用户列表> | evid-confirmed | EVID-021 | +01:10:03 | — | 01-evid/EVID-021_unauth.http | 05-repro/F-02.sh |\n' >> 06-report/INDEX.md
awk -F'|' 'NR>2 && $4 ~ /confirmed/ && $6 ~ /—/ && $7 ~ /—/ {print "缺证据链: "$3}' 06-report/INDEX.md
```

### 3.6 冻结与截图规范（缺一项就是废图）

```bash
: > 07-chain/chain.txt; prev=GENESIS
while IFS= read -r f; do h=$(sha256sum "$f" | awk '{print $1}'); printf '%s %s %s\n' "$h" "$prev" "$f" >> 07-chain/chain.txt; prev=$h; done < <(find 01-evid 02-shots -type f | sort)
sha256sum 07-chain/chain.txt > 07-chain/chain.head
awk '{want=$1; f=$3; "sha256sum \"" f "\"" | getline got; close("sha256sum \"" f "\""); split(got,a," "); if (a[1]!=want){print "HASH MISMATCH line " NR; exit 1} if (NR>1 && $2!=last){print "CHAIN BROKEN line " NR; exit 1} last=want} END{printf "chain OK: %d files\n", NR}' 07-chain/chain.txt
tar --sort=name --owner=0 --group=0 -cf - 01-evid 02-shots 07-chain | gzip -9 > 07-chain/evid-$RUN.tar.gz && gpg --detach-sign --armor 07-chain/evid-$RUN.tar.gz
```

```powershell
# [目标] Windows：标题带主机名与 UTC，截全屏（不是区域截图）
$host.UI.RawUI.WindowTitle = "$env:COMPUTERNAME | $([datetime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')) | $env:USERNAME"
Add-Type -AssemblyName System.Windows.Forms,System.Drawing; $b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$bmp=New-Object System.Drawing.Bitmap $b.Width,$b.Height; [System.Drawing.Graphics]::FromImage($bmp).CopyFromScreen($b.Location,[System.Drawing.Point]::Empty,$b.Size)
$out="C:\Temp\shots\EVID-014_$env:COMPUTERNAME`_$([datetime]::UtcNow.ToString('yyyyMMddTHHmmssZ')).png"; $bmp.Save($out)
"$out  $(Get-FileHash $out -Algorithm SHA256 | Select-Object -ExpandProperty Hash)" | Tee-Object -Append C:\Temp\shots.sha256
```

四要素 = 任务栏时间 + 主机名 + 终端内容（命令与输出同屏，不裁报错）+ 文件路径（`pwd` / 地址栏 / `ls -l --full-time`）；Linux 侧 `scrot -d 3 -q 100 "<EVID>_$(hostname -s)_$(date -u +%Y%m%dT%H%M%SZ).png"`。

## 四、升级路径

| 拿到什么 | 下一步 | 交给谁 |
|---|---|---|
| 索引表 + 时间线 + 哈希链 | 写报告正文（摘要/技术/发现清单） | `report-deliver` |
| 某条只有命令没输出 / 只有截图没原始请求 | 回目标补采、用 Burp 历史补齐并重放一次 | `evidence-gate` |
| 数据类成果缺分母 | 回四项校验 | `data-quality-verify` |
| 收工要清场 | 清落地物并留清场表 | `cleanup-verify` |

## 五、常见假阴性（这几条会让"有证据"变成"没证据"）

1. **区域截图**：只截了终端一块，没有任务栏时间与主机名 → 复核直接判废；底稿一律全屏。
2. **原始请求被"清洗"**：删掉 404 那条、改写 `User-Agent`、补了当时没有的 `Cookie`——粘进 Repeater 打不通，篡改痕迹一查就有。
3. **时间线用事后回忆**：CSV 时间与证据头部 `# UTC` 对不上，会上对客户日志必翻车；只读头部，禁手改。
4. **交付前重算哈希链**：旧链与客户手里副本立刻对不上；链条只在新增证据后追加，不做全量重建。
5. **复现脚本没标环境**：写死的内网 IP、工具版本、补丁级别没进 `env.yaml`，换环境必失败，被当成"复现不了"。

## 六、清理与留痕

- 证据只写一次：`chattr +i 01-evid/*.log`（交付前 `chattr -i` 解冻）；清洗版另存不改原件。
- 冻结包：`evid-<RUN>.tar.gz` + `gpg --detach-sign`；对象存储用 `--object-lock-mode COMPLIANCE`。
- 口令不落证据：头部块口令打 `***`，真值存 `00-scope/secrets.enc`（`gpg -c`），交付包不带 secrets。
- 清场表每行一个落地物（马、二进制、账号、计划任务、服务、映射）：何时建、谁建、怎么删、删没删。
- 交接前三遍自检：`chain OK`、索引无空缺、时间线与证据头部一致——三项全过才发。

## 七、与相邻卡的分工

本卡只管**证据的可复核性**（谁、何时、在哪、用什么命令、怎么重跑）；成果够不够格进报告归 `evidence-gate` 判，报告怎么写归 `report-deliver`。
