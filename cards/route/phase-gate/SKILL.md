---
name: phase-gate
aliases: ["准备换阶段了先停一下", "打了半天没进展要不要换方向", "子智能体说拿到了可信吗", "隧道显示通了但没实测", "得分还是0能不能收工"]
description: >-
  换阶段、换攻击面、给子智能体下发任务之前必须过的一道闸。触发：准备从信息收集转打点、
  从 Web 转内网、连续几轮没有新落库、子智能体回报「完成/拿到了」、得分还是 0 却想宣布某阶段结束、
  准备 acquire 执行名额、隧道显示 active 但没实测过。产出：过闸 / 半过 / 打回 三选一 + 缺什么补什么。
group: route
chain_stage: ⓪ 闸门（每阶段交界）
absorbed:
  - agent-evidence-gate（证据闸 + 近成功不准结案 + 收尾契约字段）
  - attack-surface-rotation（换面纪律 + 同法变体不算换面 + 换面清单）
version: 1.0.0
---

# 阶段门：不通过不进下一阶段

## 一、触发信号

- 你即将用 `subagent` 下发 `recon` / `assess` / `vuln-scan` / `exploit` / `internal` 任一执行角色。
- 阶段词要变：① 信息收集 → ② 互联网资产权限 → ③ 边界突破 → ④ 内网资产权限 → ⑤ 靶标系统权限 → ⑥ 交付。
- 攻击面要变：Web → 内网、后台 → 数据库、单站 → 同族站群。
- 连续多轮没有新落库：资产数、漏洞数、会话数三个计数都不变。
- 子智能体回来一句「完成」「拿到了」「打不动了」。
- 得分仍是 0，却想宣布某阶段收口。
- 资源侧信号：`redteam_agent_slot` 已占满 3 个；隧道 `entry_kind=self-only`；WebShell 只有状态没有客户端实测。

## 二、判据

判断的是**是否可进下一阶段**，不是某个漏洞真假（那是 `evidence-gate`）。

| 档 | 判定 | 门槛 |
|---|---|---|
| `gate-pass` | 过闸，允许进下一阶段 | 四条全满足：① 上一阶段产物已落库且有 id + 时间戳 ② 未测攻击面已登记进 `redteam_asset_test` 的 `surface` ③ 本阶段要用的卡已加载且关键命令在噪声预算内 ④ 停止条件未触发 |
| `gate-half` | 半过：只许侦察，不许利用 | 产物只在本机文件没进库、或本阶段卡只读了 frontmatter。补落库或补读卡后重过 |
| `gate-hint` | 只有口头进度 | 打回，先出数据再谈阶段 |
| `gate-block` | 不算过闸（假阳性） | 把旧数据当本轮产物、把本机 socks5 当边界突破、把 200 的拦截页当可用入口 |

「少一件就回上一阶段补」是硬规矩，四条门槛里缺一条即 `gate-half`，不许带缺口往下走。

### 每阶段强制检查项与必带卡

| 阶段 | 进门必查 | 必带卡 | 出门判据 |
|---|---|---|---|
| ① 信息收集 | 范围可解析、被动源跑过、`redteam_asset_stats` 有 live 计数 | `campaign-plan` → `asset-family-expansion` / `port-service-fingerprint` | 资产条数连续两轮 0 增长且新网段 0 发现 |
| ② 互联网资产权限 | 每条资产有 `assess` 与 `test` 状态，无 `untested` | `priority-triage` → 命中卡（`sqli` / `admin-panel-gate` / `vpn-edge-appliance` 等） | 至少一条 `confirmed` 漏洞，或该资产明确 `no_surface` 并写原因 |
| ③ 边界突破 | 有冰蝎/哥斯拉马且客户端实测能连；隧道有目标侧入口 | `upload-getshell` / `memory-shell-implant` → `tunnel-c2` | 隧道 `reach` 实测可达内网 IP，且 `entry_kind` ≠ `self-only` |
| ④ 内网资产权限 | 隧道实测通、内网段已登记进库 | `internal-pivot-scan` → 命中卡（`db-privesc` / `network-security-device` / `ad-domain-dominance`） | 内网资产落库（`scope=internal`）且至少一条权限 |
| ⑤ 靶标系统权限 | 集权/大数据系统已识别 | `ad-domain-dominance` / `central-system` 路径（`db-privesc`、`k8s-container-escape`） | 得分点命中且证据齐（转 `evidence-gate`） |
| ⑥ 交付 | 每条得分有原始报文与复现命令 | `evidence-gate` → `report-deliver` | 报告条目可被第三方照命令复现 |

## 三、命令

### 3.1 库内四查（真实工具调用，逐条跑，把输出抄进 gate 记录）

```
redteam_session_info   {}
redteam_attack_chain   {}
redteam_asset_stats    {}
redteam_sessions       {}
redteam_vuln_query     {status: "confirmed", limit: 50}
redteam_score_list     {}
redteam_agent_slot     {action: "status"}
```

判定口径：阶段分与累计分来自 `redteam_attack_chain`；入口可用性来自 `redteam_sessions`；并发名额来自 `redteam_agent_slot`。

### 3.2 本机实测（不认状态字段，只认打过一发）

```bash
# 隧道：经代理打一发内网目标，200/302 才算通
curl -s --socks5-hostname 127.0.0.1:<PORT> -o /dev/null -w '%{http_code} %{time_total}\n' --max-time 8 "http://<INTERNAL_IP>/"

# WebShell：存在不代表可交付，看响应体大小与特征
curl -sk -o /dev/null -w '%{http_code} %{size_download}\n' --max-time 8 "https://<TARGET>/<SHELL_PATH>"

# 反弹通道：从目标侧回到 <VPS> 的端口要有监听
ssh -o BatchMode=yes -o ConnectTimeout=6 <VPS> 'ss -lntp | grep -E ":(4[0-9]{3}|9[0-9]{3})"'

# OOB 协作域名是否还有上一轮残留（收口要清）
curl -s --max-time 6 "http://<COLLAB>/log" | tail -5
```

```powershell
curl.exe -s --socks5-hostname 127.0.0.1:<PORT> -o NUL -w "%{http_code} %{time_total}`n" "http://<INTERNAL_IP>/"
curl.exe -sk -o NUL -w "%{http_code} %{size_download}`n" "https://<TARGET>/<SHELL_PATH>"
```

### 3.3 上一阶段产物到底落没落库（本机侧佐证）

```bash
SLUG="$(date -u +%Y%m%d)-<TARGET>"
# 近 24h 有没有新证据文件
find "$HOME/.dsh/tgsec-kb/engagements/$SLUG/evidence" -type f -newermt '-24 hours' | wc -l
# 计划里的停止条件与噪声预算原文（过闸时逐条对）
grep -nE '^## (2|3|5)' -A6 "$HOME/.dsh/tgsec-kb/engagements/$SLUG/plan/PLAN.md"
# 时间盒余量
date -u +%FT%TZ
```

### 3.4 过闸留痕（一个阶段一次，别攒到最后）

```
redteam_chain_add {
  stage: "other",
  stage_code: "<recon|internet|boundary|internal|target>",
  title: "阶段门通过：<上一阶段> → <本阶段>",
  detail: "四条门槛逐条:产物落库 N 条 / 未测面 M 项已登记 / 已加载 <卡名> / 停止条件未触发",
  tool: "<本条过闸实际跑的校验命令原文>",
  result: "<实测回显摘要，例如隧道 200 或 verified=1>"
}
```

## 四、升级路径表

| 拿到什么 | 下一步 | 交给谁 |
|---|---|---|
| 资产连续两轮 0 增长 | 收口侦察，进排序 | `priority-triage` |
| 有序资产表但无一条权限 | 按排序打点 | 命中卡（`sqli` / `admin-panel-gate` / `vpn-edge-appliance`） |
| 有 200 的 WebShell 但客户端连不上 | 换马重传，别拿它当入口 | `memory-shell-implant` → `upload-getshell` |
| 隧道起来了但 `entry_kind=self-only` | 换目标侧出口重建 | `tunnel-c2` |
| 隧道实测可达内网 | 内网铺面 | `internal-pivot-scan` |
| 内网出现域控/集权 | 走域与集权路径 | `ad-domain-dominance` |
| 子智能体报完成但库里 0 条 | 打回补落库，不许进下一阶段 | `engagement-handoff` |
| 某面判「穷尽」 | 逐条过换面清单再下结论 | `attack-surface-rotation` 并入本卡，直接按上表换面 |
| 阶段结束但证据散 | 逐条过证据闸 | `evidence-gate` |

## 五、常见假阴性

1. **隧道 `status=active` 就判「已突破」**：本机 socks5 在听、目标侧那一端根本没连上，`entry_kind=self-only` 不算跨越任何边界。判据只认实测 `200` + 目标侧入口说明。
2. **子智能体报「拿到 shell」就判阶段完成**：库内 WebShell 表 0 条、攻击链 0 步，等于没发生。没落库的成果一律按未完成。
3. **资产 `state=dead` 就判「该段无资产」**：多为上一轮扫描超时的结果，换出口（`<VPS>` 中转）或换探测协议复测再定性。
4. **403 判「该面无入口」**：多数是 WAF 拦截，转 `waf-id-baseline` 后重排这一面，不是阴性。
5. **内网用外网那套逐台 nmap**：被 ACL 挡住后判「内网很空」。内网必须先 `internal-pivot-scan`（gogo 铺面 + fscan 打点）走隧道，再谈有没有东西。
6. **靠记忆判阶段**：上一轮记得「资产收得差不多」，本轮换会话后没有任何计数支撑，会重复打同一批。

## 六、清理与留痕

- 每次过闸写一条 `redteam_chain_add`（`stage_code` 五选一，另四个值会被忽略并退回兜底），`tool` 填实际校验命令原文，`result` 填回显摘要。
- 打回的理由写进 `redteam_asset_test` 的 `test` 参数（追加式），下次同资产重测时能读到上次为什么停。
- 派活前后各跑一次 `redteam_agent_slot`：`acquire` 占位、结束 `release`，避免名额泄漏把下一阶段卡住。
- 换面时把「打过 / 未打 / 打不动的原因」三列写进 gate 记录，收工由 `cleanup-verify` 逐条销账。
- 阶段收口清理：删本阶段临时脚本与扫描原始输出，只留 `evidence/` 下可复现的最小集。

## 七、与相邻卡分工

`phase-gate` 只管「是否可进下一阶段、下一阶段该带哪张卡」；某一条成果够不够格写「已确认」归 `evidence-gate`，同一阶段内先打谁归 `priority-triage`，规则本身由 `campaign-plan` 写定。
