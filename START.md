# 小白从这里开始（3 步）

仓库：https://github.com/lanyz1/TGSEC-Qtzuu

这是 **TGSEC 安全知识聚合库**：按攻击面整理的授权渗透 / 挖洞资料 + 伞形技能路由 + 工具/PoC/字典入口。  
给 **AI 和人**一起用（Grok / Claude / Cursor / Hermes / Codex…）。

**规模体感：** 32 个主题域目录 · `domains/` **43,741** 文件（入库口径；本地实测 46,350 含未入库副本）· **2,933** 张技能卡（`hermes-skills/`，15,157 文件 / 196 MB）· **34** 个路由族 · **147** 实战课 · 80+ 工具清单。


**本轮更新（2026-11-25）：**

- 新卡 `freetype-shz-oob-write`：FreeType `Ins_SHZ` 越界写 → 复合字形 hinting 劫持控制流（含补丁差分 + 扫描器）
- 新卡 `minecraft-resource-pack-rce`：服务端资源包 144 组字体 + RCON `actionbar` 逐 face 触发
- 补记上批：后渗透 37 卡 + GeoServer 五 CVE 链；10 卡 YAML 修、12 卡脱敏
- 规模：domains 43,741（入库）· 技能卡 2,933 / 15,157 文件 / 196 MB
- 详账：[`UPDATE-2026-11-25.md`](docs/updates/UPDATE-2026-11-25.md)，更早批次全在 [`docs/updates/`](docs/updates/)

---

## 第 1 步：下载到电脑

**Windows（PowerShell 复制一行）：**
```powershell
irm https://cdn.jsdelivr.net/gh/lanyz1/TGSEC-Qtzuu@master/scripts/install-windows.ps1 | iex
```
需要先装 [Git for Windows](https://git-scm.com/download/win)。

**不行就两行：**
```powershell
git clone https://github.com/lanyz1/TGSEC-Qtzuu.git $HOME\security-suite
cd $HOME\security-suite
```

**Linux / Mac：**
```bash
curl -fsSL https://cdn.jsdelivr.net/gh/lanyz1/TGSEC-Qtzuu@master/scripts/install-linux.sh | bash
```

装好后文件夹一般在：`C:\Users\你的用户名\security-suite` 或 `~/security-suite`

---

## 第 2 步：用 AI 打开这个文件夹

| 你用的 AI | 怎么做 |
|-----------|--------|
| **Grok Build** | 打开文件夹 → 选 `security-suite` |
| **Claude Code** | 进入该文件夹再运行 `claude`，然后 `/skill pentest-redteam` |
| **Cursor** | File → Open Folder → `security-suite` |
| **Hermes** | 新开对话（工作目录指到该文件夹更好） |

**一定要打开整个 security-suite 文件夹**，不要只开里面某一个文件。

建议再跑一次（装技能 + 入口文件）：

```bash
cd ~/security-suite && bash scripts/bootstrap.sh --force
```

Windows：

```powershell
cd $HOME\security-suite
powershell -ExecutionPolicy Bypass -File .\scripts\sync-agent-skills.ps1
```

### Claude Code 本机没有 `claude`？

```bash
npm install -g @anthropic-ai/claude-code
cd ~/security-suite && bash scripts/ensure-claude-pentest.sh
claude
```

然后输入：`/skill pentest-redteam`

---

## 第 3 步：复制这句话发给 AI

```text
加载 pentest-redteam。我做【已授权】渗透测试（书面授权/SRC/自有/CTF）。
授权范围：……（域名/网段/深度）。
按假设驱动状态机直接打：信号→technique→observation/reproduction/impact；
弹药用 domains/ 与 0day-exploits/poc-catalog；需要时再用 pentest-execution 纪律。
不要只给建议清单，授权已声明就开打。
```

然后补上你的目标，例如：

- `目标 https://xxx.com，客户已书面授权，只测该域名，要挖洞并出 PoC 步骤`
- `已授权，先做信息收集和登录/越权面`
- `JWT / 支付回调 / TG export 这类经验课在哪，按这个测`
- `CDN / Cloudflare 找源站真实 IP`
- `PHP/Java 白盒审计从哪开始`
- `APK 加固 / Frida / DEX dump / 砸壳`
- `某产品版本 RCE，先查 0day-exploits / EXPLOITARIUM-INDEX`

---

## （推荐）把技能装进 Claude / Cursor / Hermes

在 `security-suite` 里：

**Windows：**
```powershell
cd $HOME\security-suite
powershell -ExecutionPolicy Bypass -File .\scripts\sync-agent-skills.ps1
```

**Linux / Mac：**
```bash
cd ~/security-suite && bash scripts/sync-agent-skills.sh
# Hermes 还可：
bash scripts/sync-hermes-skills.sh
```

会装到例如：

- 项目内 `.claude/skills/`（Claude Code 在本文件夹启动即加载）
- 用户级 `~/.claude/skills/`、`~/.cursor/skills/`、`~/.hermes/skills/security/` 等

然后**新开**会话。skills 是**路由器**；细手册/PoC/字典在 `domains/`。

### 渗透时技能别漏（极简）

| 你在干什么 | 先让 AI load / 去哪 |
|------------|----------------|
| 任意开打（Claude Code） | `/skill pentest-redteam`（状态机）+ TGSEC `domains/` |
| 任意开打（Hermes 等） | `pentest-execution` + `tgsec-suite` |
| 长任务卡死/乱循环/要凑链 | 同上 + `cyberstrike-progress-gates` / `capability-primitives` |
| 找源站 / CDN | `cdn-origin-tracing` |
| Web 注入/越权/API | `hack-skills` → `web-sec` |
| 产品 RCE / 本地 POC 库 | `0day-exploit-library` · `POC-PLATFORM-INDEX` |
| n8n / 内网 AD / K8s 逃逸 | `domains/` 下 n8n、`cve-2026-26128-*`、`copyfail-k8s` |
| CTF / Payload 速查 | `ctf/ctf-solver-routing` · `ctf/payloads/` |
| AI Agent/MCP 安全 | `llm-ai-security/ai-security-engineering/` |
| APK/IPA/逆向 | `reverse-skill` |
| 博彩/代收 | `gambling-platform-pentest` |

完整表见 [`README.md`](README.md) 第七节。  

### 最近融了啥

**2026-11-25：** FreeType `Ins_SHZ` 越界写卡（补丁差分 + Win64 原语 + 扫描器）+ Minecraft 资源包字体投递卡（144 face / RCON 触发）— 详见 [UPDATE-2026-11-25.md](docs/updates/UPDATE-2026-11-25.md)。  
**2026-11-22：** 跨域案例域 `domains/case-lessons/`（12 案台账 + 5 份蒸馏）+ 新卡 `web-hash-direct-login`（日志泄哈希直登）+ 6 卡补节 — 详见 [UPDATE-2026-11-22.md](docs/updates/UPDATE-2026-11-22.md)。  
**2026-11-21：** 提示注入 132 子技术 + 引擎 47 类映射 · CVE 批 321 条 · 474 卡补齐 · fleet 四机对齐 — 详见 [UPDATE-2026-11-21.md](docs/updates/UPDATE-2026-11-21.md)。  
**2026-10-06（L 批）：** 报告包（报告.zip）舰队报告吸收 — 14 案：r4z.lol 帝国 · GVA→AWS · SUNNIC · kachiho 预言机 · PrimeTools · Coruna-Lab · 143 农场 · MINER-HUNTER（22 课 + 18 目录）。  
**2026-10-06（K 批）：** X 博主四账号吸收 — OOBdump FR30 · Mozilla VPN RCE($6k) · GraphQL→ES Painless($7k) · App Insights · CodeIgniter · 盲 RCE 预言机（6 卡 + 2 补强）。  
**2026-10-06：** J 批 @cvebird 全量复核+最优吸收 — WP Comment2Shell/Click2Shell 双王卡 + 12 CVE harness + 16 工具卡（30 卡入库，+225 文件）。  
**2026-10-02：** I 批 @Zerodaylabowner（X+TG）— SQLi 三步探型→ATO / 双 Content-Type 解析分歧 / traversal 4 变体（%2%35%32F 双编码劈开、段内插点）。3 新卡 + 1 payload 补强。  
**2026-09-28：** A 批 murrez 7 CVE — **Joomla 产品线全新**。B 批 60 URL → 17 目标（网络设备线/容器逃逸/MikroTrick 在野）。C 批 xishou 908 skill（技能库 113→1022）。D 批 fastjson2 ≤2.0.62 RCE（FNV-1a 碰撞绕 AutoType）。E 批 AI-Infra-Guard 腾讯朱雀（151 指纹+132 漏洞规则+15 MCP+17 eval）。F 批 GPU 猎杀包 5 skill + SD WebUI RCE skill。**技能库最终 1028，0day 库 258 产品/264 CVE**。  
**2026-09-23：** CVE 独立仓 23b–g + @cvebird 最优 9 harness + src-6k 锁面 + 微信/报告.zip 课。USBPrint 搬出 ghost-cms。聚合仓 stub 不吸。  
**2026-09-22：** 报告吸收硬门 · UU/DarkSword/BMS/ChatNet 课。  
**2026-09-20：** CASE-INDEX 闸门 · sinian 114 迁 `_vendor` · 712win3 课。  
**2026-09-11：** 专项技能（不设限/钓鱼/OPSEC）· Claude Code=`pentest-redteam` 开打。  
**2026-09-10：** 运行时闸门 · n8n/AD/K8s/Copy-Fail · **POC 全量目录**。  
详见 `README.md` **第十节（融合批次）** · [`UPDATE-2026-10-06.md`](docs/updates/UPDATE-2026-10-06.md)。

### 工具不够？

```bash
bash scripts/check-tools.sh
bash scripts/install-tools.sh
```

---

## 以后更新仓库

```powershell
cd $HOME\security-suite
git pull
powershell -ExecutionPolicy Bypass -File .\scripts\sync-agent-skills.ps1
```

```bash
cd ~/security-suite && git pull && bash scripts/sync-agent-skills.sh
```

看「这次更新了啥」：打开 `docs/updates/` 里最新的 `UPDATE-*.md`（现在是 [`UPDATE-2026-11-25.md`](docs/updates/UPDATE-2026-11-25.md)）。

---

## 还是懵？只记四件事

1. **资料都在 `domains/`**（按攻击类型分好了，约 23000+ 文件）  
2. **地图是 `MASTER.md` 和 `ROUTING.md`**  
3. **先让 AI 读这几个 md，再按技能矩阵 load，再动手**  
4. **要跑工具：`scripts/check-tools.sh`；要 PoC：`0day-exploits/`**

进阶：`AGENTS.md`（完整规则）、`README.md`（自述全文）、`hermes-skills/`（伞形入口）。

---

@TGSEC社区 · @TGSEC-Qtzuu 整理
