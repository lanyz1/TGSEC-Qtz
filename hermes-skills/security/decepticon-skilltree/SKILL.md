---
name: decepticon-skilltree
aliases: ["战术卡按攻击阶段找", "decepticon的卡在哪", "按攻击链翻卡片", "329张卡怎么搜"]
description: "Use when 要 Decepticon 329 张战术卡：按 kill-chain 分类检索。"
---

# Decepticon 战术层（329 张 / 22 类 / 385KB 切片）

来源 `BitterSecurity/Decepticon` 的 `packages/decepticon/decepticon/skills/`，2026-11-07 版。
该框架在 **XBOW validation-benchmarks 102/104 = 98.08%**（L1 45/45、L2 50/51、L3 7/8）。

全文已蒸馏落到 `references/`，每节保留：触发词 → 章节骨架 → 首条可执行命令 → 原文件路径与字节数。要原文细节回源仓对应 path。

## 路由表

| 分类 | 张数 | 文件 | 内容 |
|---|---|---|---|
| exploit | 69 | `references/exploit_part1.md` `_part2` `_part3` | web/api/AD/云/二进制利用 |
| analyst | 35 | `references/analyst_part1.md` `_part2` | 链路编排、xss-to-takeover、跨阶段分析 |
| shared-adversary-emulation | 23 | `references/shared-adversary-emulation.md` | APT 组织模拟（Volt Typhoon 等） |
| reverser | 21 | `references/reverser.md` | 逆向、Windows internals、YARA |
| cloud | 20 | `references/cloud.md` | AWS/Azure/GCP/K8s |
| recon | 18 | `references/recon.md` | web/网络/WAF 识别 |
| soundwave | 17 | `references/soundwave.md` | 规划与讨论层 |
| plugin-llm-redteam | 16 | `references/plugin-llm-redteam.md` | LLM 红队 |
| post-exploit | 15 | `references/post-exploit.md` | 提权/横向/持久化 |
| misc | 14 | `references/misc.md` | 未分类杂项 |
| ad | 12 | `references/ad.md` | Active Directory |
| iot | 12 | `references/iot.md` | 固件/IoT 协议 |
| phisher | 11 | `references/phisher.md` | 钓鱼与社工 |
| contracts | 10 | `references/contracts.md` | 智能合约 |
| wireless | 8 | `references/wireless.md` | WPA2/WPA3/WPS/Zigbee/Z-Wave |
| mobile | 5 | `references/mobile.md` | Android/iOS |
| decepticon | 5 | `references/decepticon.md` | 框架自身流程 |
| plugin-verifier | 3 | `references/plugin-verifier.md` | 验证器 |
| dfir / osint / ics / supply-chain | 各 1-2 | `references/dfir.md` 等 | 取证/OSINT/工控/供应链 |
| finding_reporter / plugin-{detector,exploiter,patcher,scanner,vulnresearch} | 各 1 | 同名文件 | 流水线节点 |
| shared-opsec / stealth-infra / defense-evasion / finding-protocol / references | 各 1 | `references/shared-*.md` | 共享基线 |

## 架构要点（比卡更值钱，抄架构不抄卡）

### 1. tmux 持久会话 + 自动 prompt 检测
真实攻防工具都是交互式的（`msfconsole`、`sliver-client`、`evil-winrm`、`ssh`）。
Decepticon 把每条命令放进**持久 tmux 会话**，并检测输出尾部的提示符，检测到交互提示后
自动发后续命令，而不是靠超时或 workaround。
⇒ 打点脚本遇到 `msf >`、`sliver >`、`(Pwn3d!)` 这类提示时，应保会话而非重开进程。

### 2. 双网络隔离
- `decepticon-net`（管理面）：LiteLLM、PostgreSQL、Skillogy、LangGraph、Web 控制台
- `sandbox-net`（作战面）：Kali 沙箱、C2 server、靶机
- **Neo4j 双宿主**：管理面 agent 读得，沙箱内写的发现也进得去
⇒ 自己搭平台时，把「能上网的管理面」和「能打靶的作战面」物理隔开，只留知识图双向。

### 3. 动态容器生命周期
BloodHound CE / Sliver C2 / Ghidra / REA 等重载荷**不是常驻**，编排器调 `ops_start(...)` 才起。
⇒ 内存/磁盘有限时按需启停，不要把全部工具堆在一个镜像里。

### 4. OPPLAN + RoE 只读
每个 engagement 从 operator 批准的目标与 RoE 开始，RoE 只读；执行编排器独占 OPPLAN。
可选 Plan 模式产出 7 份规划文档。
⇒ 长跑战役把「目标/边界」冻结成只读文件，执行层的每次决策回引它。

### 5. 分级模型 fallback
`eco`（默认，按 agent 分级：编排/利用/补丁/分析 HIGH，执行 MID，侦察 LOW）/ `max` / `test`。

## 使用纪律

- 这批卡大半是 **CTF / 靶场向**（有 Cross 30/31/32 系列、XBOW 验证环境），用在生产前先判 Win Condition。
  例：`xss` 卡开头就分 Pattern A（bot/cookie 链）vs Pattern B（服务端 alert 触发，`/report` 返 404）——判错模式整套 payload 白打。
- 每节的 `<!-- src: ... -->` 是原仓路径，需要完整 payload 列表时回 `BitterSecurity/Decepticon` 拉原文。
- 与本库同主题卡并存：先用本库的实战卡（`xss-cross-site-scripting`、`active-directory-*`、`cloud-security-pentesting`），这批补的是**分类骨架与命令样例**。

## 本地全量副本
`/root/j4ck_absorb/repos/Decepticon/`（15M sparse，329 张原文）
