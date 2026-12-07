---
name: campaign-plan
aliases: ["开始打这个站先干啥", "帮我把这站拿下来", "先写个作战计划", "定个时间盒和停止条件"]
description: >-
  新靶标开工前的第一张卡。触发：「开始打 XX」「这个站你看着办」「帮我把 XX 拿下来」、
  刚跑完 redteam_engagement_open、手上有一堆想法但没写时间盒、上一轮计划文件没有落款时间、
  目标突然不可达或被 WAF 403、账号被锁。产出：范围/时间盒/噪声预算/成功判据/停止条件/清理计划
  六件套落成 plan/PLAN.md，可当场开工。
group: route
chain_stage: ⓪ 开工前
absorbed:
  - case-triage（案卷 A/B/C 定级 + 复工条件 + 开案动作）
  - pentest-workflow（五阶段 MUST 输出与 checkpoint 闸）
  - 72stack-sec（Phase 0 scope 闸 + Phase 1 intake 四项）
version: 1.0.0
---

# 作战计划：开工前把六件事写死

## 一、触发信号

- 用户给出一个单位名，或一句「开工」，会话里还没跑过 `redteam_engagement_open`。
- `plan/PLAN.md` 不存在，或存在但落款日期不是今天、单位名与当前靶标不一致。
- 手上同时有三个以上阶段的想法（先摸底 / 打后台 / 找数据），但一个数字都没写下来。
- 上一轮留下的 scope 文件只有域名，没有 CIDR、没有时间、没有请求率。
- 现场症状：目标开始返回 403、登录口出现「尝试次数过多」、目标 IP 突然不可达——这些都是「没有噪声预算和停止条件」的直接表现。

## 二、判据

判断的是**计划是否可开工**，不是目标好不好打。六件套逐项要可判定：

| 档 | 判定 | 门槛 |
|---|---|---|
| `plan-confirmed` | 六件套齐全且每项可判真假，允许开工 | 见下方六项门槛，缺一条降档 |
| `plan-unverified` | 写了但不可判定（「尽快」「低噪声」「拿到权限」「多注意」） | 打回重写，改完再过闸 |
| `plan-hint` | 只有目标名，其余为空 | 只允许跑被动收集（`asset-family-expansion` 的被动支路） |
| `plan-false-positive` | 复用了别的靶标的计划（单位名/落款日期对不上） | 视为没有计划，重写 |

六项门槛（逐条打勾才算 `plan-confirmed`）：

1. **范围**：每个 in-scope 目标能解析出 IP（`getent hosts <目标>` 非空）；out-of-scope 至少一条明确写出（例：生产支付核心、第三方托管 SaaS）。
2. **时间盒**：数值 + UTC 起止（例：8h，`2026-12-05T01:00Z` → `2026-12-05T09:00Z`）。
3. **噪声预算**：并发数、每秒请求数、每天每账号的爆破次数上限三个数字（例：并发 ≤ 5、≤ 20 req/s、每账号 ≤ 20 次/天）。
4. **成功判据**：至少 3 个真实得分点 code（`server-host` / `web-app` / `db-credential` / `central-system` / `boundary-logical` 之类），写清到哪一档算达成。
5. **停止条件**：可观测信号（连续 3 次同指纹 403、出现账号锁定提示、目标 P95 延迟翻倍）。
6. **清理计划**：命令级动作（杀隧道 PID、删落地文件绝对路径、回收 OOB 子域、关监听端口）。

## 三、命令

### 3.1 生成六件套模板（bash / Git Bash / Kali）

```bash
SLUG="$(date -u +%Y%m%d)-<TARGET>"
DIR="$HOME/.dsh/tgsec-kb/engagements/$SLUG"
mkdir -p "$DIR"/{plan,evidence,logs}
cat > "$DIR/plan/PLAN.md" <<'EOF'
# 作战计划 · <TARGET>
落款：<UTC 时间>    版本：v1

## 1 范围
in-scope（逐条，写 CIDR 或域名）：
  - <TARGET>
  - <CIDR>
out-of-scope（逐条，写原因归属方）：
  - <生产支付核心>
边界口径：主站链发现的中转域静默扩权，其余扩面先写一行进本节再动。

## 2 时间盒
起：<YYYY-MM-DDTHH:MM:SSZ>    止：<YYYY-MM-DDTHH:MM:SSZ>    总时长：<N> h
阶段预算：侦察 <N>h / 打点 <N>h / 拿权后 <N>h / 收尾 <N>h
跨过闸门要重写本节并记 CHANGELOG 一行。

## 3 噪声预算
并发 ≤ <5>    全局 ≤ <20> req/s    单资产 ≤ <5> req/s
爆破：每账号 ≤ <20> 次/天，字典 ≤ <3> 轮，命中锁定提示即停
扫描器参数上限：nmap `-T2 --max-rate 50`；nuclei `-rl 20 -c 5`
凌晨窗口（<00:00-06:00 本地>）允许把上限乘 2。

## 4 成功判据（对应得分点 code，到档算达成）
- `server-host`：拿到普通 shell 且能执行命令 → 达成；提到管理员档再记一条高档
- `web-app`：后台管理员实测能登录并交互 → 达成
- `central-system` / `bigdata-system`：控制面可读写配置 → 达成
- `boundary-logical`：隧道目标侧实测可达内网 IP → 达成
合计目标：<N> 分

## 5 停止条件（任一命中即停该面，写下一条观测再换面）
- 连续 3 次探测返回同一拦截页指纹
- 登录口出现锁定/验证码升级提示
- 目标响应 P95 超过基线 2 倍
- 时间盒余量 < 10%
- 命中 out-of-scope 资产

## 6 清理计划（命令级，收工逐条打勾）
- 杀隧道：`kill <PID>`；本机监听 `ss -lntp | grep <PORT>`
- 删落地文件：`/var/www/html/<SHELL>`、`/tmp/<FILE>`、`C:\Windows\Temp\<FILE>`
- 回收 OOB：删 <COLLAB> 上 <TARGET> 的专属子域记录
- 关监听：<VPS> 上 `ss -lntp` 复核 9000-9999 无残留
- 台账：凭据/证书/会话按 `evidence-index` 口径落库后再删本机副本
EOF
sed -n '1,8p' "$DIR/plan/PLAN.md"
```

```powershell
$SLUG = (Get-Date).ToUniversalTime().ToString('yyyyMMdd') + '-<TARGET>'
$DIR  = "$env:USERPROFILE\.dsh\tgsec-kb\engagements\$SLUG"
New-Item -ItemType Directory -Force -Path "$DIR\plan", "$DIR\evidence", "$DIR\logs" | Out-Null
Get-Content "$DIR\plan\PLAN.md" -TotalCount 8
```

### 3.2 六项门槛的当场校验

```bash
# 范围可解析
for h in <TARGET> <TARGET2>; do printf '%-40s %s\n' "$h" "$(getent hosts "$h" | awk '{print $1; exit}')"; done
# 时间盒余量（与 PLAN.md 的「止」对比）
date -u +%FT%TZ
# 噪声预算落到工具参数的真实写法
nmap -Pn -T2 --max-rate 50 -p- <TARGET>
nuclei -u "https://<TARGET>" -rl 20 -c 5 -etags dos,fuzz,intrusive
# 外部通道就绪（反弹/中转要用）
ssh -o BatchMode=yes -o ConnectTimeout=6 <VPS> 'uname -a; ss -lntp | head'
nc -vz -w5 <VPS> 4444
# OOB 协作域名可用
curl -s -o /dev/null -w '%{http_code}\n' --max-time 6 "http://<COLLAB>/probe"
```

### 3.3 靶标绑定与资源预检（真实工具调用，一次跑齐）

```
redteam_engagement_open  {target: "<TARGET>", scope: ["<CIDR>"]}
redteam_preflight        {}
redteam_session_info     {}
redteam_asset_stats      {}
```

### 补充：pentest-campaign-discipline 的可执行细节

> 源卡 `hermes-skills/security/pentest-campaign-discipline/SKILL.md`（25887 B）已并入本卡；以下是从该卡命令面提炼的可执行细节。

**4. 长任务与后台进程卫生**

```sh
  # reset_runners.sh —— 关键词只出现在文件内容里，不出现在命令行上
  pkill -9 -f 'runner[.]py' 2>/dev/null
  sleep 4
  bash -c 'ulimit -n 65535; exec python3 -u runner.py …' &
```

### 补充：pentest-campaign-ops 的可执行细节

> 源卡 `hermes-skills/security/pentest-campaign-ops/SKILL.md`（17517 B）已并入本卡；以下是从该卡命令面提炼的可执行细节。

**4. 自检复盘模板（用户问「分析自己有什么问题」时）**

```bash
① ls MEMORY 登记的全部资产路径 → 存在/丢失分类
② vault 条目 vs MEMORY 条目 → 找失联凭据
③ ps 查值守进程 → 死活状态
④ 读幸存战报 → 抽「后续建议」节 = 未完成资产路径清单
⑤ 每条历史结论标注：仍在盘可用 / 已随环境重置失效
⑥ 病根用真实案例剖析（禁止假设性归因），修正动作当场写入 MEMORY + 技能库
```

## 四、升级路径表

| 拿到什么 | 下一步 | 交给谁 |
|---|---|---|
| 六件套过闸 | 开工侦察 | `asset-family-expansion` → `port-service-fingerprint` |
| 范围里有不清楚的归属 | 先问用户一次，列清缺哪条 | `engagement-handoff` |
| 命中拦截页、指纹固定 | 更新噪声预算并换面 | `waf-id-baseline` |
| 只有 CDN IP | 先溯源再谈打点 | `cdn-origin-trace` |
| 外部通道缺（无 VPS / 无 OOB 域名） | 先要通道，缺则降级为只做不需要落地的成果 | `tunnel-c2` |
| 多个假设要并行 | 建账本，按假设记账 | `hypothesis-ledger` |
| 阶段想往前走 | 过阶段门 | `phase-gate` |
| 时间盒到 | 收工清理 | `cleanup-verify` |
| 成果已达标 | 补证据与排版 | `evidence-gate` → `report-deliver` |

## 五、常见假阴性

1. **圈范围只圈主域名**：持牌子公司、海外站、边缘资产没进 in-scope，事后被追问「为什么 xx 没打」时判「范围已覆盖」就是假阴性。做法：域族被动扩一轮再定稿。
2. **时间盒按本地时区写、目标维护窗口按 UTC 算**：错位 8 小时，把「窗口没开」误判成「目标不可达」。
3. **噪声预算写「低」不写数字**：看着像设了预算，实际扫描器默认并发把目标打到 403，于是判「目标加固了」。
4. **成功判据写「拿到权限」不对应得分点 code**：事后记分失败，被判「没成果」。
5. **目标不可达就判「计划作废」**：多数是出口被过滤，换 `<VPS>` 中转或换出口 IP 复测再定。
6. **清理计划漏 VPS 上的监听与 OOB 子域**：收工检查判「已清理」，下轮一扫描发现残留监听还在。

## 六、清理与留痕

- `PLAN.md` 每次改动追加一行 CHANGELOG（时间 / 改哪一节 / 为什么），旧版留在 `plan/history/`。
- 时间盒计时器只用 UTC 一个时区记，`logs/timebudget.log` 每次换阶段打一行。
- 噪声台账 `logs/noise.log`：每次爆破/扫描前写一行（目标 / 工具 / 并发 / 次数），这是「没超预算」的唯一凭据。
- scope 变更历史单独一段，扩面先写进 `PLAN.md` 再动手，不靠记忆。
- 收工由 `cleanup-verify` 逐条核对第六节，勾完才算关账。

## 七、与相邻卡分工

`campaign-plan` 只写规则、不执行任何探测；`phase-gate` 按这份规则卡每一道阶段门，`priority-triage` 在同一阶段内排先打谁，`cleanup-verify` 收工逐条销账。
