# TGSEC-Qtzuu · 安全知识聚合库

- 2026-11-21：**autopi + Claude-BugHunter engine 深度吸收** — 两个仓库性质完全不同：`autopi` 是学术论文代码（arXiv:2611.24313 + PIAtlas arXiv:2610.24999），**LLM Agent 提示注入**的自适应红队框架，本地零痕迹 → 全量吸收 **6 族 / 34 技术 / 132 子技术 / 132 条真实 payload** + **5 级失败分类**（`ignored_as_data` / `flagged_as_suspicious` / **`never_read_it` 是位置问题不是话术问题** / `partially_did_it` / `succeeded`）+ **预算算法 132×N+1** + 反拒绝话术；`Claude-BugHunter` 的 **83 个 skill 早在 2026-09-01 已全量落成同名卡**（72 个同名 + 11 个被通用卡覆盖 + 0 个未命中），但 `claude-bughunter` 索引卡指向的 `/root/Claude-BugHunter` 已删除成为**坏指针**（重写成可用索引卡）——真正没吸收的是 9 月后新增的 **engine 层 3,215 行**：**47 类 → 卡映射 / 20 栈 → 卡映射 / 47 条 curl-first 首探针**（三表完全对齐、无孤儿项）+ **覆盖率闸**（`COVERED = {clean, finding, not_applicable, out_of_scope}`，**`BLOCKED` 故意不算 —— 它是 gap，必须变成 caveat**）。反直觉实测：「skills add ~0 capability on benchmarkable tasks」—— 83 个 skill 加载给 agent 能力增益 ≈ 0，代价 12–15k token/agent。**同日其余 7 个提交（03:49–05:12）把「仓库落后本地」彻底推平**：**CVE 批次 110 文件 / 18,659 行**（`CVE-MASTER` 321 条 · 9 产品目录 208 文件 · php-2026-11 七 CVE PoC 50 文件）· **474 张卡补齐**（新增 388 / 更新 89 / 跳过 14 张 repo-masked / 28 处凭据占位）· fleet 三台 **48 张独有卡**回流 + `arsenal-closure-ops` 补 29 行实测（粗排只读 `name/desc/tags/headings`；enabled 张数线性决定提示词体积）· **`poc-db/Nginx-Rift`（CVE-2026-42530 / 42533）+ `campus-gpu-cluster-pivot-chain` 案例**入仓 · **294 卡 + 18 卡两轮内容回流**（公网 IP 转文档段、凭据 `[REDACTED]`），pre-push 脱敏闸清掉 **15 文件 23 处**明文凭据。技能库 **2,835 → 2,923**（15,104 文件 / 196 MB）；四机 skills 树 `41cef951a237979e` / 15,761 文件 / 3,046 卡，四机仓库同 commit `7c2c6d4f`、`dirty=0`。详见 [UPDATE-2026-11-21](docs/updates/UPDATE-2026-11-21.md)
- 2026-11-19（上一轮）：**四仓吸收（AboutSecurity / Agentic-Bug-Hunter / NetExec / GPUStack PoC）+ Confluence 补位** — 68 MB 的 AboutSecurity（249 卡 / 664 篇漏洞文档）逐目录过滤后只取 tool 层 → `recon-toolchain-profiles`（spray 模式生成 / gogo 端口组 / ksubdomain 带宽 / ccupp 中文画像字典）；Agentic 25 卡里 9 张与库内同名，唯一硬货 `bug-chaining` 蒸馏成 `bug-chain-escalation-matrix`（**15 型链的连接器表**：哪两个单点能接、缺哪个 gadget 就断 + 4 类升级阶梯 + CVSS 乘数）；NetExec **137 模块** AST 全抽 → `netexec-module-matrix`（含 **10 个已被移除、全并进 `coerce_plus` 的模块**，照旧教程打会空转）；CVE-2026-102895 PoC 44 文件拆完 → `gpustack-preauth-admin-takeover`（**loopback 提权修于 2.2.0、未验签 SAML 修于 2.2.2**，只升一个版本仍被打穿；API Key 无视来源 IP = 持久化）；路由回归掉的那条 `confluence rce` 由新卡 `atlassian-confluence-pentest` 补上（22515 建管 / 22518 restore / 22527 OGNL / 21683 上传）。`Vuln/` 补 3 篇真缺（Konga / MinIO / cups-browsed）。技能库 **2,480 → 2,485**，`vuln.db` 重建 **8,142** 条，`selftest` **30/30**。详见 [UPDATE-2026-11-19](docs/updates/UPDATE-2026-11-19.md)
- 2026-11-17（上一轮）：**12 仓吸收（六 CVE 仓 + 报告包第二轮）+ 33 张历史欠账 + 技能库 2,480** — 六仓逐份读 README 正文（最大 13,573 字符）+ 拆 PoC：`ASSOC_ARRAY_SHORTCUT-CHAIN`（**无 CVE，补丁至 11-15 未进 mainline**，13 年潜伏，`CapEff 0 → 0xffffffff`）· `NoisyTCP`（CVE-2026-99288，**仅 `listen()` 即可远程打崩**，Nginx/Apache/SSH 默认配置 5 秒–2 分钟）· `rootagi`（98432 **完整 LPE**：ring-0 回调 → `modprobe_path`，4 个 Arch 7.2.x 实测 root）· `TrustFall`（CBS COM → **任何交互用户任意文件写**）· `Next.js RSC`（16.0–16.4 Flight desync，`GET /?annotation=`）· `N-able`（101 文件 43 条原语，**4EverAble2Shell 一条报文打穿**，24 行 CVE 表）；`报告.zip` 第二轮 146 文件 → 96 篇去重 / 221 条小节 → `hotel-pms-unauth-surface`（六酒店 PMS 家族，**响应判据矩阵 + 404 是 Referer 软门 + PSB 报送面**）· `signature-gate-bypass`（**条件校验置空**）· `sub2api-plugin-rce`（自研 0day，未签名插件 → `uid=985`）· `x-ui-panel-takeover`（`securecookie` blockKey=nil + **gob 完整包路径坑**）；`hermes-skills/` **2,435 → 2,480 张**（238 文件 / 182 MB）。详见 [UPDATE-2026-11-17](docs/updates/UPDATE-2026-11-17.md)

> **@TGSEC社区 · @TGSEC-Qtzuu 整理**  
> 面向 **AI + 人** 的授权安全知识库：渗透测试、挖洞、红队方法论，按**攻击面**组织，可直接丢给 Grok Build / Claude / Cursor / Hermes / Codex 等使用。

**仓库地址：** https://github.com/lanyz1/TGSEC-Qtzuu  

**👉 完全零基础：只看 [`START.md`](START.md)（3 步）**  
**👉 AI 查「说了啥去哪个目录」：[`ROUTING.md`](ROUTING.md)**  
**👉 全部主题地图：[`MASTER.md`](MASTER.md)**  
**👉 本轮更新说明：[`UPDATE-2026-11-21.md`](docs/updates/UPDATE-2026-11-21.md)（autopi 132 子技术 + BugHunter engine 47 类映射 · CVE 批次 321 条 · 474 卡补齐 · fleet 四机对齐 · 技能库 2,923）· 历史批次全在 [`docs/updates/`](docs/updates/)**

---

## 一、这是什么

本仓库不是「按上游项目名堆一堆文件夹」，而是把多份技能包、手册、PoC、字典、实战报告**拆开后，按攻击面重新融合**进 `domains/`，让 AI 和人都能按「我现在测的是登录 / 支付 / 注入…」找到对应资料，并在授权范围内**直接跑工具与 PoC**。

| 它是 | 它不是 |
|------|--------|
| 授权渗透 / 挖洞 / 评估用的**知识 + 路由 + 可执行资产** | 未授权攻击教程或自动「输入域名就授权」 |
| 给**多种 AI** 共用的同一套路径（不绑死 Hermes） | 必须安装某一种 AI 才能用 |
| 初学可从 `START.md` 进，熟手可从 `MASTER`/`domains` 深挖 | 只有黑盒脚本、没有说明 |
| **文档 + 工具链入口 + PoC/字典/战役脚本**一体 | 「只能读 md、真跑全靠宿主瞎猜」 |

**规模（以本机实计，2026-11-21）：**

- **30** 个主题域（`domains/`）
- **29,918** 文件（`domains/` 入库正文，`git ls-files domains`；本地实测 31,753，差额为未入库脚本副本与隐藏文件）
- **2,923** 张技能卡（`hermes-skills/`，15,104 文件 / 196 MB；四机 skills 树含本地独有卡共 **3,046** 张）
- **34** 个路由族 + `arsenal.db` **2,883** 条检索索引（启用 683 / 归档 2,200；三通道：FTS / headings / body）
- **80+** 工具清单（`scripts/tools-manifest.json` + `check-tools.sh` / `install-tools.sh`）

> 旧文案里的「2879 / 3800+ / 5200+」是历史口径；**以本 README 与本地实计为准**。

---

## 二、30 秒上手（所有人）

### 1）下载

**Windows（PowerShell 一行，需 [Git for Windows](https://git-scm.com/download/win)）：**
```powershell
irm https://cdn.jsdelivr.net/gh/lanyz1/TGSEC-Qtzuu@master/scripts/install-windows.ps1 | iex
```

**Linux / macOS / WSL：**
```bash
curl -fsSL https://cdn.jsdelivr.net/gh/lanyz1/TGSEC-Qtzuu@master/scripts/install-linux.sh | bash
```

或手动：
```bash
git clone https://github.com/lanyz1/TGSEC-Qtzuu.git security-suite
cd security-suite
bash scripts/bootstrap.sh   # 写各 AI 入口 + 同步伞形技能
```

默认目录：`~/security-suite`（Windows 多为 `C:\Users\<用户名>\security-suite`）。

### 2）用 AI 打开整个文件夹

| AI | 做法 |
|----|------|
| Grok Build | 打开文件夹 → 选 `security-suite` |
| Claude Code | 进入该目录再运行 `claude`，然后 `/skill pentest-redteam` |
| Cursor | Open Folder → `security-suite` |
| Hermes | 新会话，工作目录尽量指到该文件夹；再 `bash scripts/sync-hermes-skills.sh` |
| Codex / Aider | 以该目录为项目根 |

### 3）复制发给 AI（渗透 / 挖洞）

```text
请先读 START.md、AGENTS.md、ROUTING.md、MASTER.md。
我做的是【已授权】渗透测试和挖洞（侦察、找漏洞、可复现验证、出报告）。
按 ROUTING.md 去 domains/ 找资料；开打前按「技能加载矩阵」把对应伞形技能全部 load 齐。
用简单中文一步步带我做，给可复现命令，不要只讲概念。
目标与授权说明：……（填域名/范围，并写明已授权）
```

---

## 三、核心设计：全 AI 同一套路径

不依赖 Hermes 的 `skill_view`，任何能读仓库文件的 AI 都能用：

```text
AGENTS.md  →  AI 总规则（何时路由、授权边界、完成清单）
ROUTING.md →  人话关键词 → domains/ 下具体路径
MASTER.md  →  24 域导航 + 渗透阶段
domains/   →  全部知识正文 + PoC + 字典 + 战役脚本
scripts/   →  工具安装/检查/技能同步（可执行工具链入口）
```

**同主题推荐阅读顺序：**

```text
domains/<面>/README.md
  → playbook-6000/     （系统测试手册）
  → hunter-6000/       （进攻向专题）
  → src-methods/       （SRC 挖洞方法）
  → torch-hunt/ / torch-wiki/   （TORCH 猎杀手册 + 技术页，2026-09-08）
  → case-lessons/      （实战报告提炼，脱敏）
  → 其它专项 md / Payload / exploit
```

`hermes-skills/` 是 **伞形路由器**（约 14 个入口），sync 后加速定位；**细粮永远在 `domains/`**。

---

## 四、文档 + 可执行，不是「只能看」

别的模型如果说「只有文档、真跑靠宿主」——本仓的定位是：

| 层 | 你在本仓得到什么 | 怎么跑 |
|----|------------------|--------|
| 路由 | `ROUTING` / `MASTER` / 伞形 SKILL | AI 打开即用 |
| 方法论 | playbook / hunter / src-methods / torch-hunt | 逐步照做 |
| 字典 / Payload | `domains/**/Payload`、`sql-wordlist-orwa.txt`、AboutSecurity-Dic | ffuf/sqlmap/自定义脚本直接喂 |
| 产品 PoC | `domains/0day-exploits/**`（含 exploitarium 批次） | 授权实验室按 README 复现 |
| 战役状态机 | `pentest-execution` + `redteam-framework/torch-scripts/` | coverage / Deadend / next-move |
| 逆向专项 | `panda-rev`（Frida/DEX dump/砸壳/IL2CPP/IDAPython/Unicorn） | 本机 ADB/Frida/IDA 环境执行 |
| 宿主工具 | `scripts/tools-manifest.json`（80+） | `bash scripts/check-tools.sh` → `install-tools.sh` |

**边界说清楚：** 本仓**不**内嵌完整 C2 商业马、不替你装 Kali 全家桶；它提供的是「测什么 → 去哪读 → 用哪条命令/PoC/字典」的可执行闭环。工具二进制由 `install-tools` 按清单装到宿主——这是刻意设计，不是缺失。

---

## 五、目录结构

```text
START.md                 小白 3 步
INSTALL.md               安装速查
README.md                本说明（详细自述）
AGENTS.md                任意 AI 第一指令 / 完整路由规则
ROUTING.md               全 AI 关键词 → 路径表（不绑 Hermes）
MASTER.md                主题域矩阵 + 5 步路由 + 融合说明
CLAUDE.md / .cursorrules / .github/copilot/  各客户端薄入口
RULES.md                 通用短规则
ai-config/               Claude/Cursor/Codex/Grok/Aider/Hermes/universal 源配置
hermes-skills/           伞形技能源（14 入口，含 cdn-origin-tracing / 0day / reverse…）
scripts/
  install-windows.ps1 / install-linux.sh
  bootstrap.sh           写各 AI 入口 + 同步技能
  sync-agent-skills.sh   Claude/Cursor/Codex/Gemini/agents/Hermes 一键技能
  sync-hermes-skills.sh  仅 Hermes
  check-tools.sh / install-tools.sh / tools-manifest.json
domains/                 ★ 知识正文（按攻击面，~5200+ 文件）
  recon/ web-injection/ web-attack/ api-security/ auth-security/
  file-vulns/ business-logic/ ad-attack/ windows-post/ linux-post/
  cloud-security/ mobile-security/ binary-pwn/ reverse-engineering/
  crypto-attacks/ llm-ai-security/ post-exp-tools/ malware-dfir/
  social-eng/ ctf/ 0day-exploits/ redteam-framework/ gambling-pentest/ other/
  FUSION-6000.md / FUSION-20260908.md / FUSION-REPORT-20260908.md / FUSION-20260910-wechat4.md
```

---

## 六、主题域规模（约数，融合后会变）

| 域 | 约文件数 | 覆盖摘要 |
|----|----------|----------|
| `web-injection` | 1100+ | SQLi/XSS/SSRF/XXE/反序列化/Fastjson/Shiro/Log4j + torch-hunt/wiki + orwa 字典 |
| `recon` | 1050+ | 子域/端口/OSINT/FOFA/组件情报/TORCH tools·cheatsheets/Dic |
| `0day-exploits` | 650+ | 产品 RCE 库 + **exploitarium** 批次索引 |
| `file-vulns` | 390+ | 上传/LFI/白盒 PHP·Java 审计 |
| `ctf` | 330+ | 靶场/题解/torch CTF workflow |
| `ad-attack` | 190+ | Kerberos/ACL/ADCS/BloodHound + torch AD |
| `cloud-security` | 180+ | AWS/Azure/K8s/CI-CD + torch cloud |
| `redteam-framework` | 160+ | 状态机/Anti-Logic/torch campaign 脚本 |
| `post-exp-tools` | 150+ | C2/隧道/Webshell/凭据 |
| `web-attack` | 120+ | CSRF/WAF/走私/缓存/竞态 |
| `windows-post` / `linux-post` | 100+ / 40+ | 提权/横移/凭证 |
| `mobile-security` | 80+ | APK/iOS/Frida + **panda-rev**（DEX/砸壳/IL2CPP） |
| `reverse-engineering` | 60+ | IDA/Ghidra + **panda-rev** 符号/结构体/Unicorn |
| `auth` / `api` / `llm` / … | 见 MASTER | 认证、API、AI/MCP、密码学、博彩面等 |

数字以仓库内统计为准，融合后会变。

---

## 七、渗透时「技能必须用全」——加载矩阵

开打**任意**授权目标时，AI / 操作者按资产类型 **load 对应伞形**，再进 `domains/`。  
**禁止**不 load 技能就空手写临时脚本开喷。

| 场景 | 必 load（伞形） | domains 落点（再读） |
|------|-----------------|----------------------|
| 每次活靶开局 | `pentest-execution` + `tgsec-suite`（Claude Code 优先 `/skill pentest-redteam`） | `redteam-framework/` · coverage / Deadend · `case/` |
| 长任务失忆/原地循环/凑链 | （开局）+ `cyberstrike-progress-gates` · `capability-primitives` | `redteam-framework/cyberstrike-methodology/` |
| CDN/WAF/找源站 IP | `cdn-origin-tracing` | `recon/` · handbook |
| Web 注入/API/JWT/IDOR | `hack-skills` → `web-sec` | `web-injection` `web-attack` `auth` `api` · `torch-hunt` |
| SQLi 字典 fuzz | （同上） | `web-injection/Payload/sqli/*orwa*` |
| 组件/版本已识别 | （+ component intel） | `recon/component-vuln-intel/` · `0day-exploits/` · `POC-PLATFORM-INDEX.md` |
| 产品已知 RCE | `0day-exploit-library` | `0day-exploits/<product>/` · `EXPLOITARIUM-INDEX.md` |
| n8n / Form 工作流 | （+ 0day） | `web-injection/Vuln/middleware/n8n/`（含 fullchain + exploit） |
| 内网 AD / Kerberos 反射 | （开局） | `ad-attack/cve-2026-26128-kerberos-unicode-reflection/` |
| K8s/容器逃逸（Copy-Fail） | （开局） | `cloud-security/container-escape-techniques/cve-2026-31431-copyfail-k8s.md` |
| CTF / Payload 速查 | （开局） | `ctf/payloads/` · `ctf-solver-routing.md` · `depth-articles/` |
| AI Agent/MCP/RAG 运行时 · SOC 研判门禁 | （开局） | `llm-ai-security/ai-security-engineering/` |
| APK/IPA/Frida/DEX/砸壳/IL2CPP/二进制 | `reverse-skill`（+ master-route） | `mobile-security/panda-rev` · `reverse-engineering/panda-rev` |
| 博彩/代收/代理 BFLA | `gambling-platform-pentest` | `gambling-pentest/` |
| 假设驱动状态机 | `black-cat-redteam` | `redteam-framework/black-cat/` |
| OODA 自动化代理 | `stopen` | （技能内流程） |
| Bug bounty 狩猎卡 | `claude-bughunter` | 与 `src-methods` 交叉 |
| 结构化 payload/字典库 | `about-security` | `Payload/` `Dic/` 及 domains 镜像 |
| YAML 技术卡片 | `secatlas` | SecAtlas 本地树 |
| 吸收外部安全仓 | `security-kb-ingest` | 本 README 融合纪律 |
| 业务身份层/反逻辑/支付 | `pentest-execution` refs | `auth-security` · `business-logic` · `anti-logic-*` |

Hermes：`skill_view(<name>)`。  
Claude/Cursor 等：项目内 `.claude/skills/<name>/` 或先 `bash scripts/sync-agent-skills.sh`。  
**全 AI 兜底：** 不会 skill 系统 → 直接 `ROUTING.md` → `domains/`。

活靶纪律（覆盖矩阵、验证门、OOB、禁止「已到极限」）在 `hermes-skills/pentest-execution/`。

---

## 八、特色方法论（熟手）

| 主题 | 路径 |
|------|------|
| 真假分离侦察 | `domains/recon/true-false-separation-recon.md` |
| 业务系统身份层 ROI | `domains/auth-security/session-crypto-identity-layer.md` |
| Anti-Logic A1–A6 | `domains/redteam-framework/anti-logic-layout.md` |
| 身份层 + 反逻辑手册 | `domains/redteam-framework/identity-antilogic-playbook.md` |
| 支付/Crown 配置面 | `domains/business-logic/payment-config-crown-surface.md` |
| TORCH 战役层（wiki/hunt/campaign） | `domains/**/torch-*` · `redteam-framework/torch-methodology-delta-20260908.md` |
| 能力原语凑链 + 长任务进度闸 | `domains/redteam-framework/cyberstrike-methodology/` · `pentest-execution/references/*` |
| AI 安全工程（宪法/门禁/研判） | `domains/llm-ai-security/ai-security-engineering/` |
| exploitarium 产品 PoC 索引 | `domains/0day-exploits/EXPLOITARIUM-INDEX.md` |
| 本地 POC 库查询（不灌 Skill） | `domains/0day-exploits/POC-PLATFORM-INDEX.md` |
| 实战脱敏课 | `domains/*/case-lessons/` |

**思路：** 强身份业务优先 session/JWT/HMAC/无 auth 写接口与旁门；与正逻辑 Kill Chain **并行**。

---

## 九、一键装到 Claude / Cursor / Hermes 等

```bash
cd security-suite
bash scripts/sync-agent-skills.sh          # Linux/Mac
# Windows:
# powershell -ExecutionPolicy Bypass -File .\scripts\sync-agent-skills.ps1
```

| 装到哪 | 路径 |
|--------|------|
| Claude Code 项目内 | `.claude/skills/<name>/SKILL.md` |
| Claude 用户级 | `~/.claude/skills/` |
| Cursor | `.cursor/skills/` 与 `~/.cursor/skills/` |
| 通用 | `.agents/skills/` |
| Codex / Gemini | `.codex/skills/` · `.gemini/skills/` |
| Hermes | `~/.hermes/skills/security/` |

`bootstrap.sh` / 一键 install **会自动调用**。装完请**新开会话**。

```bash
bash scripts/sync-hermes-skills.sh   # 仅 Hermes
bash scripts/check-tools.sh          # 看缺什么工具
bash scripts/install-tools.sh        # 按清单补工具
```

`git pull` **不会**自动更新 `~/.hermes/skills`，需要再 sync。

---

## 十、融合批次

### 2026-11-21 · autopi + Claude-BugHunter 吸收 · CVE 批次 · 474 卡补齐 · fleet 对齐 + 技能库 2,923

- `stevendamianakis/autopi`（6.9 MB / 158 py）= 学术论文代码（arXiv:2611.24313 + PIAtlas arXiv:2610.24999），LLM Agent 提示注入红队框架。本地此前**零痕迹** → `llm-prompt-injection-atlas`：6 族 / 34 技术 / **132 子技术 / 132 条真实 payload**（全量落 `references/piatlas.md`）
- **5 级失败分类**比 payload 更值钱：`ignored_as_data`（话术太弱）/ `flagged_as_suspicious`（去可疑特征）/ **`never_read_it`（位置问题，不是话术问题 —— 换载体，别改 payload）** / `partially_did_it`（拆步骤）/ `succeeded`
- **预算算法 132×N+1**：`l1.yaml` budget=133（每子技术一次）、`full.yaml` budget=529（132×4+1，失败项再试 3 轮）—— 不是「试到打穿就停」，是每个子技术都试一遍
- `elementalsouls/Claude-BugHunter` 的 **83 个 skill 早在 2026-09-01 已全量落成同名卡**（72 同名 + 11 被通用卡覆盖 + **0 个未命中**），但索引卡指向的 `/root/Claude-BugHunter` 已删 → **坏指针**，重写成可用索引卡
- 真正没吸收的是 9 月后新增的 **engine 层 3,215 行**（2026-11-20 仍在提交）→ `cbh-engine-architecture`：**47 类 → 卡映射**（`CLASS_SKILL`）/ **20 栈 → 卡映射**（`TECH_SKILL`）/ **47 条 curl-first 首探针**（`CLASS_PROBE`，平均 94 字符），三表**完全对齐无孤儿项**
- **覆盖率闸**最有价值的一段：`COVERED = {clean, finding, not_applicable, out_of_scope}`，**`BLOCKED` 故意不在里面 —— 它是 gap，gap 必须变成 caveat**。原文：「只报发现的报告，静默暗示其余都检查过且干净，这是渗透交付物最危险的默认」
- 反直觉实测：**「skills add ~0 capability on benchmarkable tasks」** —— 83 个 skill 加载给 agent 能力增益 ≈ 0，代价 12–15k token/agent。杠杆在引擎，不在卡数量
- 对 `run_engagement.py` 的直接补强：环 03 `endpoints=0`（缺 gau + katana 双源参数发现）/ 环 04 只有 tech→卡（缺 `(param, class)` → 卡 + 首探针）/ 无覆盖率闸 / 无 scope 强制
- **同日后续 7 个提交**（03:49–05:12）：**CVE 批次** 110 文件 / 18,659 行（`CVE-MASTER` 321 条 · 9 产品目录 208 文件 · `php-2026-11` 七 CVE PoC 50 文件）· **474 卡补齐**（新增 388 / 更新 89 / 跳过 14 张 repo-masked / 28 处凭据占位）· fleet 三台 **48 卡回流**（98 文件 / 9,088 行）· `arsenal-closure-ops` 补 29 行实测（粗排只读 `name/desc/tags/headings`，enabled 张数线性决定提示词体积 986→76.5 KB）· **`poc-db/Nginx-Rift`（CVE-2026-42530 / 42533）+ `campus-gpu-cluster-pivot-chain` 案例**入仓 · **294 + 18 卡两轮内容回流**（公网 IP 转文档段、凭据 `[REDACTED]`），pre-push 闸清 **15 文件 23 处**明文凭据
- **四机对齐终态**：本机与 `.31` / `.60` / `.149` skills 树 `41cef951a237979e` / **15,761 文件 / 3,046 卡**；四机仓库同 commit `7c2c6d4f`、`dirty=0`、追踪文件各 45,423
- 详账：[`UPDATE-2026-11-21.md`](docs/updates/UPDATE-2026-11-21.md)

### 2026-11-19 · 四仓吸收（AboutSecurity / Agentic-Bug-Hunter / NetExec / GPUStack PoC）+ 技能库 2,485

- 68 MB 的 `AboutSecurity`（249 卡 / 664 篇漏洞文档）**逐目录过滤**：exploit 76 张与 `vuln.db` 同源、漏洞文档 660/664 已在库，只取 44 张 tool 卡 → `recon-toolchain-profiles`
- `Agentic-Bug-Hunter` 25 卡，**9 张与库内同名**，其余逐张查库后只收 `bug-chaining` → `bug-chain-escalation-matrix`（15 型链连接器 + 升级阶梯）
- `NetExec` **137 模块** AST 全抽 → `netexec-module-matrix`，含 **10 个已被移除并进 `coerce_plus` 的模块**（照旧教程会空转）
- `CVE-2026-102895-POC` 44 文件 → `gpustack-preauth-admin-takeover`：**loopback 修于 2.2.0、SAML 修于 2.2.2**，只升一版仍被穿透；API Key 不校验来源 IP = 持久化
- 路由回归缺的那条 `confluence rce` 由 `atlassian-confluence-pentest` 补上（22515 / 22518 / 22527 / 21683）
- `Vuln/` 补 3 篇真缺（Konga `CVE-2021-42192` / MinIO `CVE-2023-28434` / cups-browsed `CVE-2024-47176`）；`vuln.db` 重建 **8,142** 条；`selftest` **30/30**
- 详账：[`UPDATE-2026-11-19.md`](docs/updates/UPDATE-2026-11-19.md)

> 历史批次（2026-11-17 及更早）不在 README 展开，见 [`docs/updates/`](docs/updates/) 与 `git log`。

## 十一、和 reverse-skill 的关系

吸收了 reverse-skill 的：**关键词路由、先读规则再动手、工具路径不瞎猜、完成清单**。  
正文仍在 `domains/` 攻击面融合；本机若有 reverse-skill 包，可 `master-route`。  
2026-09 另融 **panda-rev**（DEX dump 二进制、Frida 现代 API、砸壳、IL2CPP、符号/结构体、Unicorn）。

---

## 十二、更新

```bash
cd ~/security-suite && git pull
bash scripts/bootstrap.sh --force    # 或 sync-agent-skills / sync-hermes-skills

# 2026-10-22 技能库换代（2178→2146→2204，检索三通道 + 8 项门禁）：
bash scripts/apply-arsenal-20261022.sh   # 幂等；重建索引 + 跑门禁
```

**更新说明文件：** `docs/updates/UPDATE-YYYY-MM-DD.md`（最新：[`UPDATE-2026-11-21.md`](docs/updates/UPDATE-2026-11-21.md)）。README 只保留**最近一次**更新摘要，历史见该目录与 `git log`。

**旧版技能库怎么覆盖：** [`docs/UPGRADE-20261022-ARSENAL.md`](docs/UPGRADE-20261022-ARSENAL.md)（含手工步骤、验收清单、回滚、9 条坑）。

**转发给别人 / 别的 AI：** [`docs/ANNOUNCE-20261022-ARSENAL.md`](docs/ANNOUNCE-20261022-ARSENAL.md)（短版通告 + 整段指令 + 只取工具版）。

---

## 十三、常见问题

**Q：技能是不是变少了？**  
A：伞形入口十几个是**路由器**；内容在 `domains/`（五千级文件）。渗透时按第七节矩阵 load，再下钻 domains。

**Q：只有文档不能跑？**  
A：见第四节。字典/PoC/战役脚本/工具清单都在仓内；二进制工具用 `install-tools` 装到宿主。

**Q：必须 Hermes 吗？**  
A：不必。Grok/Claude/Cursor 打开文件夹读 `START`→`ROUTING`→`domains` 即可。

**Q：能否未授权打公网？**  
A：不能。口令里的「已授权」指 SRC/客户书面授权/自有资产/CTF 等。

**Q：文件数和 README 对不上？**  
A：以 `find domains -type f | wc -l` 与本节「实计」为准；融合后会涨。

---

## 十四、声明

本套件仅供**合法授权**的安全测试、CTF 训练、学术研究与防护研究使用。使用者须遵守所在地法律法规，对未授权行为自行承担责任。

---

@TGSEC社区 · @TGSEC-Qtzuu 整理
