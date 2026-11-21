# 小白从这里开始（3 步）

- 2026-11-21：**全天 9 个提交——吸收 + 批次 + 对齐** — ①`autopi`（LLM Agent 提示注入红队框架）全量吸收 **132 子技术 / 132 条真实 payload** + 5 级失败分类（`never_read_it` 是位置问题不是话术问题）+ 预算算法 132×N+1；`Claude-BugHunter` 真正没吸收的是 **engine 层 3,215 行**（47 类映射 / 20 栈映射 / 47 条 curl 首探针 + 覆盖率闸）②**CVE 批次 110 文件 / 18,659 行**：`CVE-MASTER` 321 条总表、9 个产品目录 208 文件、php-2026-11 七 CVE PoC ③**474 张卡补齐**（新增 388 / 更新 89 / 跳过 14 张 repo-masked / 28 处凭据占位）④fleet 三台 **48 张独有卡**回流 ⑤`poc-db/Nginx-Rift`（CVE-2026-42530/42533）与 `campus-gpu-cluster-pivot-chain` 案例入仓 ⑥**294 + 18 卡两轮**内容回流，公网 IP 转文档段、pre-push 闸清 23 处明文凭据。技能库 **2,835 → 2,923**；四机 skills 树 `41cef951a237979e` / 15,761 文件 / 3,046 卡，四机仓库同 commit `7c2c6d4f`。详见 [UPDATE-2026-11-21.md](docs/updates/UPDATE-2026-11-21.md)
- 2026-11-19（上一轮）：**四仓吸收（AboutSecurity / Agentic-Bug-Hunter / NetExec / GPUStack PoC）+ Confluence 补位** — 68 MB AboutSecurity 249 卡 / 664 篇漏洞文档过滤后只取 tool 层（spray 模式生成 / gogo 端口组 / ccupp 中文画像）· Agentic 25 卡里 9 张同名，只收 `bug-chaining`（15 型链连接器 + 升级阶梯）· NetExec **137 模块** AST 全抽（含 **10 个已移除并进 `coerce_plus` 的模块**）· GPUStack PoC：**loopback 修于 2.2.0、SAML 修于 2.2.2**，只升一版仍被打穿 · `confluence rce` 缺卡补齐（22515/22518/22527/21683）。技能库 **2,480 → 2,485**。详见 [UPDATE-2026-11-19.md](docs/updates/UPDATE-2026-11-19.md)
- 2026-11-17：**12 仓吸收（六 CVE 仓 + 报告包第二轮）+ 33 张历史欠账** — 六仓逐份读正文拆 PoC：`ASSOC_ARRAY_SHORTCUT-CHAIN`（无 CVE，13 年潜伏，`CapEff 0 → 0xffffffff`）· `NoisyTCP`（CVE-2026-99288，仅 `listen()` 就崩，Nginx/Apache/SSH 默认配置 5 秒–2 分钟）· `rootagi`（98432 完整 LPE，4 个 Arch 7.2.x 实测 root）· `TrustFall`（CBS COM，任何交互用户任意文件写）· `Next.js RSC`（16.0–16.4 Flight desync）· `N-able`（4EverAble2Shell 一条报文打穿）；`报告.zip` 第二轮 146 文件 → 96 篇去重 → `hotel-pms-unauth-surface`（响应判据矩阵 + 404 是 Referer 软门 + PSB 报送面）· `signature-gate-bypass` · `sub2api-plugin-rce`（自研 0day）· `x-ui-panel-takeover`。技能库 **2,435 → 2,480**。详见 [UPDATE-2026-11-17.md](docs/updates/UPDATE-2026-11-17.md)
- 2026-11-07（上一轮）：**11 个外部仓库吸收 + 21 张历史欠账** — `J4ck3LSyN-Gen2`(59仓) / `Decepticon`(329 卡) / `deepteam`(57M) / `cloudflare/security-audit-skill` 等 11 仓先体检再蒸馏 → **12 张新卡 + 5 张补强 + 21 张本机有仓库缺的旧卡入仓**（Decepticon 架构 36 切片 · deepteam 24 攻击器×40 判据 · Cloudflare 覆盖台账+三态契约 · dirtyfrag 双 CVE page-cache LPE · CVE-2026-40369 内核任意地址自增写 · Claude Code awk 权限绕过）；技能库 **2,350 → 2,421**。详见 [UPDATE-2026-11-07.md](docs/updates/UPDATE-2026-11-07.md)
- 2026-11-05：**ExploitGrid 2025-2026 语料蒸馏** — 抓 1,510 条 PoC 全文（`r.jina.ai` 绕 IP 封）→ 761 个 2025–2026 CVE → **16 张新卡 + 4 张补强**（泛微 E-cology dubboApi 在野 RCE · SharePoint `/_trust` 反序列化含机器密钥 · Rails 四层解析混淆 · MariaDB `.frm` OOB · AIOWPM 窃 secret_key · ServiceNow KEV）；技能库 **2,334 → 2,350**。详见 [UPDATE-2026-11-05.md](docs/updates/UPDATE-2026-11-05.md)
- 2026-11-01：**报告包蒸馏（127 篇）+ threatwire 情报卡** — `报告.zip` 330 文件 → 127 篇去重 → 2,474 finding 归 29 技术族：**17 张新卡 + 41 张老卡补 45 处**（Tomcat/Node 运行时 CVE 包 · 独角数卡弱类型 0 元购 · 内部钱包 230 路由零鉴权 · FastAdmin 跨商户 54 万条 · 免密链接/固定 token/短信接管 · JS 沙箱逃逸 · KVM 越界读 · ETH RPC debug 面）；技能库 **2,206 → 2,330**。详见 [UPDATE-2026-11-01.md](docs/updates/UPDATE-2026-11-01.md)
- 2026-10-22（上一轮）：**报告包 156 份 + 同行作业机 + 技能库换代（C/F 批）** — 10 课 + 87 页 playbook + 157 脚本；技能库 **2178→2146→2204**（两台工作机独有卡 90 张筛留 58 张）+ 检索三通道 + 8 项门禁 + 自有 IP/目标密钥脱敏。详见 [UPDATE-2026-10-22.md](docs/updates/UPDATE-2026-10-22.md)
- 2026-10-17：**abraxas 增量批 — 外部 83 仓 + 工具/研究卡** — **83 新包**（pfSense CE×44 · OpenMeetings×10 · pfSense-API×9 · Spark×9 · OPNsense×7 · vsftpd×3 · tomcat+1）+ **研究卡×3**（Atlassian **21589** 9.3 · TG Desktop **107181** · WP **15826** 9.8）+ **nextjs 55182** + **工具/词表/靶场×26**（Web-Fuzzing-Box · ClatScope · HUNT · keyhunter · CloudRip · XNLDorker …）。**署名清理归零**。详见 [UPDATE-2026-10-17.md](docs/updates/UPDATE-2026-10-17.md)
- 2026-10-12（B）：**报告包 — 本地独有经验迁移** — 127 技能卡 + 7 新卡 + 14 案课（betmaster 终局 · 智慧中国 205k · 民族共富 314k · TSDD · cPanel 28 站 · 矿池 LuckyPool · NJU 跳板链 · ClickHouse …）+ GPU 域 05-07 扩编。技能库 → 1203。详见 [UPDATE-2026-10-12.md](docs/updates/UPDATE-2026-10-12.md)（B 批节）
- 2026-10-12：**0day 批 — 外部 158 仓差分吸收** — 145 包入库（SQLite×14 · WordPress×13 · phpMyAdmin×10 · CakePHP×9 · gitea×8 · mysql×6 · VFS×6 · joomla×5 …）+ AnyDesk AnyPwn（pre-auth root RCE）+ 工具/研究件 + 方法论提炼。**署名/来源全批清理**。详见 [UPDATE-2026-10-12.md](docs/updates/UPDATE-2026-10-12.md)
- 2026-10-06：**L 批 报告包（报告.zip）吸收** — 舰队 19 报告 → 14 案：r4z.lol 帝国 ROOT · GVA→AWS 账号级 · SUNNIC 杀猪盘 · kachiho 密码预言机 · PrimeTools · Coruna-Lab WAF 测穿 · 143 TG 农场 · MINER-HUNTER 对手解剖（22 课 + 18 报告目录）。详见 [UPDATE-2026-10-06.md](docs/updates/UPDATE-2026-10-06.md)
- 2026-10-06：**K 批 X 博主四账号吸收** — OOBdump FR30（objdump 零泄漏单发链）+ Mozilla VPN RCE($6k) + GraphQL→ES Painless($7k) + App Insights 连接串链 + CodeIgniter 空 where 绕过 + 盲 RCE sleep 预言机（6 卡+2 补强）。详见 [UPDATE-2026-10-06.md](docs/updates/UPDATE-2026-10-06.md)
- 2026-10-06：**J 批 @cvebird 全量复核+最优吸收** — 30 卡入库：WP 核心双链（Comment2Shell / Click2Shell，修于 7.1.1）+ 12 CVE harness + 16 工具卡。详见 [UPDATE-2026-10-06.md](docs/updates/UPDATE-2026-10-06.md)
- 2026-09-30：**H 批 EQSTLab PoC 蒸馏** — 13个新技能卡（Metabase CVSS10盲注 · Keycloak ATO · HTTP/2 Bomb · Math.js/Handlebars/simple-git RCE · Ghost SQLi · GiveWP反序列化 · pfSense XSS→RCE · ORM注入族 · n8n RCE · Gitea绕过 · LobeChat SSRF）+ LFI emoji/多阶段编码/截断绕过补强。**技能库→1041**
- 2026-09-28：**G 批 @ThreatWire_ CVE 差分** — Citrix NetScaler **88771** 预认证RCE在野 · Roundcube **48842** · AcyMailing **56292** · WAC **56197** · OpenAM **18新CVE**。A~F 批见下方

仓库：https://github.com/lanyz1/TGSEC-Qtzuu

这是 **TGSEC 安全知识聚合库**：按攻击面整理的授权渗透 / 挖洞资料 + 伞形技能路由 + 工具/PoC/字典入口。  
给 **AI 和人**一起用（Grok / Claude / Cursor / Hermes / Codex…）。

**规模体感：** 30 个主题域目录 · `domains/` **31,753** 文件（其中 **1,153** 张真卡 + 15 伞形 = **1,168**）· **2,923** 张技能卡（`hermes-skills/`，15,104 文件 / 196 MB；四机 skills 树含本地独有卡共 **3,046**）· **34** 个路由族 · **149** 实战课 · 80+ 工具清单。

**本轮更新（2026-11-21，全天 9 提交）：**  
**① 吸收** — `autopi`（arXiv 论文代码，LLM Agent 提示注入自适应红队）全量落卡：**6 族 / 34 技术 / 132 子技术 / 132 条真实 payload** + **5 级失败分类**（`ignored_as_data` / `flagged_as_suspicious` / `never_read_it`（位置问题，不是话术问题）/ `partially_did_it` / `succeeded`）+ 预算算法 `132×N+1`；`Claude-BugHunter` 的 83 个 skill 早已同名落卡，真正缺的是 **engine 层 3,215 行** → **47 类 → 卡映射 / 20 栈映射 / 47 条 curl 首探针** + 覆盖率闸（`BLOCKED` 不算覆盖，是 gap 必须变 caveat）。**② CVE 批次**（`1113a29b`，110 文件 / 18,659 行）— `CVE-MASTER` **321 条**总表（csv+jsonl）、`DISTILL-FINAL` 321/321、`FAMILY-CVE-MATRIX` 277 行、**9 个产品目录 208 文件**（apache 56 / drupal 71 / grafana 30 / netscaler 25 / php 18 / vtiger 3 / ad 3 / etherpad 2）、`php-2026-11` 七 CVE PoC 50 文件。**③ 474 卡补齐**（`a847d8c7`，1,168 文件）— 新增 388（security 338 / security-ops 17 / devops 3 / 顶层 30）、更新 89、**跳过 14 张 repo-masked**（仓库侧是脱敏版，反向覆盖会把真实 IP 写回公开仓）、28 处凭据占位。**④ fleet 对齐** — 三台独有 **48 卡**回流（98 文件 / 9,088 行）；本机与 `.31`/`.60`/`.149` 四机 skills 树统一 `41cef951a237979e` / **15,761 文件 / 3,046 卡**，四机仓库同 commit `7c2c6d4f`、`dirty=0`。**⑤ PoC 与案例** — `poc-db/Nginx-Rift`（CVE-2026-42530 / 42533，含 docker env）+ `campus-gpu-cluster-pivot-chain`（原 `nju-jump`，采 `.45` 脱敏版）。**⑥ 内容回流** — 两轮 **294 + 18 卡**（1,138 + 293 文件）逐卡对齐仓库，公网 IP 转文档段、凭据 `[REDACTED]`；pre-push 脱敏闸清掉 **15 文件 23 处**明文凭据。`arsenal-closure-ops` 补 29 行实测（粗排只读 `name/desc/tags/headings`；enabled 张数线性决定提示词体积：986 张 = 76.5 KB / 560 张 = 43.0 KB）。技能库 **2,835 → 2,923**（15,104 文件 / 196 MB），`arsenal.db` **2,883**（启用 683 / 归档 2,200）。详见 [UPDATE-2026-11-21.md](docs/updates/UPDATE-2026-11-21.md)。  

**上一轮（2026-11-19）：**  
**四仓吸收** — `AboutSecurity` 68 MB（249 卡 / 664 篇漏洞文档）逐目录过滤：exploit 76 张与 `vuln.db` 同源、漏洞文档 660/664 已在库，只取 44 张 tool 卡 → `recon-toolchain-profiles`（`spray -w "/backup_{?d#4}.zip"` 模式生成、`gogo -p` 端口组、`ksubdomain -b 5m`、`ccupp` 中文画像字典）；`Agentic-Bug-Hunter` 25 卡中 9 张与库内同名，其余逐张查库后只收 `bug-chaining` → `bug-chain-escalation-matrix`（**15 型链的连接器表** + 4 类升级阶梯 + 不付钱清单）；`NetExec` **137 模块** AST 全抽 → `netexec-module-matrix`（LSASS 5 路 / 应用凭据 20+ / MSSQL 链 / NTDS，含 **`printerbug` `petitpotam` `efsr_spray` 等 10 个已移除模块全并进 `coerce_plus`**）；`CVE-2026-102895-POC` 44 文件（README 16,307 字符 + 9 份 evidence）→ `gpustack-preauth-admin-takeover`（**两条互不依赖的预认证链**：loopback 的 `X-GPUStack-Real-IP` 三种取法 / 未验签 SAML 回调；**2.2.0 只修前者、2.2.2 才修后者**；拿 admin 后 `POST /v2/api-keys` 铸的 key 不校验来源 IP）。另路由回归掉的 `confluence rce` 由 `atlassian-confluence-pentest` 补上（22515 setup 复位建管 / 22518 restore 未授权可达 / 22527 OGNL / 21683 上传）。`Vuln/` 补 3 篇真缺（Konga / MinIO / cups-browsed），`vuln.db` 重建 **8,142** 条，`selftest` **30/30**。技能库 **2,480 → 2,485**。详见 [UPDATE-2026-11-19.md](docs/updates/UPDATE-2026-11-19.md)。  

**上一轮（2026-11-17）：**  
**12 仓吸收** — 六 CVE 仓逐份读 README 正文 + 拆 PoC（最大 13,573 字符）：`ASSOC_ARRAY_SHORTCUT-CHAIN`（内核 keyring 短路链，无 CVE，补丁至 11-15 未进 mainline；18 插入 / 1 删除 / 1 `add_key(2)` 复现，`fake_key->user` 落 `struct cred` 下方 8 字节把 per-UID 配额写进 `cap_effective`）· `NoisyTCP`（CVE-2026-99288 `request_sock` ABA，仅 `listen()` 即崩，2015 引入 2026-11-03 修复）· `rootagi` 98432 完整链（`ip_options_build()` 写 `shinfo->destructor_arg` → CPL0 → `modprobe_path`，57 字节关键常数）· `TrustFall` 88235（`ICbsSession10::CreateExternalTransformerExecutor` 不校验调用者）· Next.js RSC 126187（`GET /?annotation=`）· `N-Central N-Able`（101 文件 43 条原语，`4EverAble2Shell` 对 2026.4.1.26 HF2 一条报文 root）。`报告.zip` 第二轮 146 文件 → 96 篇去重 / 221 条小节：`hotel-pms-unauth-surface`（六酒店 PMS 家族，响应判据矩阵 / 404 是 Referer 软门 / 434 租户 oracle / PSB 报送面）· `signature-gate-bypass`（条件校验置空）· `sub2api-plugin-rce`（自研 0day，CVSS 9.1，`uid=985`）· `x-ui-panel-takeover`（`securecookie` blockKey=nil + gob 完整包路径坑）。另 **7 处补强**（`sqli-manual` 四问边界 + 列表页注入点 / `api-authz-idor-testing` uid 镜像钥匙 / `egress-proxy-pool` Tor 电路隔离 / `gpu-hunter` XDP+LKM 摘链矛盾 / 98432 卡 / nable 卡 / ibm-rmc 卡）+ **33 张历史欠账入仓**。技能库 **2,435 → 2,480**（238 文件 / 182 MB），路由 30 → 31 族（R31 行业 SaaS）。详见 [UPDATE-2026-11-17.md](docs/updates/UPDATE-2026-11-17.md)。  

**上一轮（2026-11-07）：**  
**11 个外部仓库吸收** — 全部先体检再决定粒度，不灌库：`J4ck3LSyN-Gen2` 59 仓里只有 3 张硬货（Windows 内核 class 253 任意地址自增写 / dirtyfrag 双 CVE page-cache LPE / React2Shell），`yaklang/hack-skills` 103 张有 102 张与本地同构只取 1 张，`Decepticon` 329 张按 22 类蒸馏成 36 切片，`crazyMarky` 11 张太浅合并成速查表。**12 张新卡**：`decepticon-skilltree`（tmux 持久会话 + 双网隔离 + 动态容器）· `llm-redteam-deepteam`（24 攻击器 × 40 判据 × 7 框架，含 OWASP ASI 2026）· `security-audit-method`（Cloudflare 官方：覆盖台账四元组 + 三态 finding 契约 + promotion 11 步 no-follow + 2 个校验器）· `dirtyfrag-linux-lpe` · `cve-2026-40369-win-kernel-increment` · `ai-security-gaarm` · `vuln-harness-dnr` · `threat-modeling-stride` · `ghsa-skill-builder` · `attack-surface-mapping` · `mobile-ssl-traffic-analysis` · `pentest-quickref-web`。**5 张补强**：`llm-security`（Claude Code v2.1.177 awk 权限绕过，`print >`/`system()` 对权限系统不可见，7 个 PoC）· `windows-av-evasion`（gh0stloader）· `internal-tunnel`（PSU ICMP 隧道）· `j4ck3lsyn-cve-pack` · `pentest-finding-verification`。另**补齐 21 张本机有、仓库缺的历史欠账**。技能库 **2,350 → 2,421**（472 文件 / +134,588 行）。详见 [UPDATE-2026-11-07.md](docs/updates/UPDATE-2026-11-07.md)。  

**上一轮（2026-11-01）：**  
**报告包蒸馏（127 篇）** — `报告.zip` 330 文件 / 12 MB → 219 篇文本 → **127 篇去重** → 2,474 finding 归 **29 技术族**：`java-tomcat-2026-10-cve-pack`（JNDIRealm 错口令 / SpEL 绕护栏 / HTTP2 错配）· `node-runtime-2026-10-cve-pack`（dns NUL 绕 SSRF / Brotli 越界写）· `dujiaoka-yipay-notify-weaktype`（弱类型回调 0 元购）· `internal-wallet-transfer-unauth`（230 路由零鉴权 + `launch-url` 拿 ssid）· `fastadmin-filter-op-tenant-bypass`（`op={"shop_id":"GT"}` 跨商户 542,071 条）· `unauth-fixed-token-mint` / `login-scene-branch-bypass` / `magic-link-token-reuse` / `unauth-sms-send-chain`（四条接管线）· `js-sandbox-escape-rce` · `kvm-vhost-csum-host-read` · `eth-rpc-debug-exposure` · `cognito-anon-pool-s3-takeover` 等 **17 张新卡**，另 **41 张老卡补 45 处**（Thymeleaf 3.1 · 同源上传 XSS · NTLM 中继 · Grafana/Loki · 提款密码无旧密覆盖 …）。同批 threatwire **119 CVE 页 + 114 文章 → 45 篇** 落 `threatwire-cve-briefs-2026-11`；技能库 **2,206 → 2,330**。详见 [UPDATE-2026-11-01.md](docs/updates/UPDATE-2026-11-01.md)。  

**上一轮（2026-10-22）：**  
**技能库换代 + 跨机吸收（C/F 批）** — 2178→2146（删模板/重复卡、停 macOS 卡、回收 ≈325MB）→ **2204**（两台工作机独有 90 张筛留 58 张：鲸发卡 · NFS/rpcbind · SockJS/STOMP · noVNC · TokenPay · 包网白牌 · Cocos · 韩国 DART …），检索补 `headings` + `body_fts` 两条通道，8 项重建门禁上线，同批完成自有 IP / 目标密钥脱敏。详见 [UPDATE-2026-10-22.md](docs/updates/UPDATE-2026-10-22.md)。  
**abraxas 增量批（外部 83 仓 + 工具/研究卡）** — 241 仓对账 → **83 真新包全量入库**（pfSense CE×44 · OpenMeetings×10 · pfSense-API×9 · Spark×9 · OPNsense×7 · vsftpd×3 · tomcat+1；**CVE-2026-111228 已被 VulnCheck 收录**）+ **研究卡×3**（Atlassian **21589** 预认证任意文件读 9.3 · 8 产品 · PoC×4 · TG Desktop **107181** IPC 盗 tdata · WP Profile Builder **15826** 类型混淆 9.8 建超管 + 双靶场）+ **nextjs 55182**（React2Shell 扫描器+靶场）+ **工具/词表/靶场 ×26**（Web-Fuzzing-Box 102MB · ClatScope · HUNT · keyhunter · CloudRip · bypass-403 · ffufai · XNLDorker · JS-Analyser · recox · CerberusX · 7 靶场）。**署名清仓 344 文件 + 84 图 · 279 .py 编译 0 失败**。完整说明 → [UPDATE-2026-10-17.md](docs/updates/UPDATE-2026-10-17.md)。  

**上一轮（2026-10-12）：**  
**0day 批（外部 158 仓差分吸收）** — 全量对账后 **145 包入库**：SQLite×14（`sqlite3_rsync` 命令注入 RCE 8.8 · FTS5/rtree/CTE 系）· WordPress×13（JetFormBuilder 提权 **9.8** · SMS-OTP · Tickera · Gravity Forms · Elementor …）· phpMyAdmin×10 · CakePHP×9 · gitea×8 · mysql×6 · VFS for Git×6 · joomla×5 · Drupal/Moodle/Forgejo/Nextcloud 各×4 · 单包线（sudo 96512 · tomcat 86350 · strapi 22599 · linux-kernel 38502 · magento 48356 …）。另：**AnyDesk AnyPwn**（pre-auth 堆溢出 → root RCE）· 工具/研究件（veneficus 植入物审计 · ShieldCrash · Chrome ABE 解密器 · Atlas · GateX · mithril · Fortigate kit）· **方法论提炼**（闭环验证打分器 / 确定性 DAG 台账）。**署名/来源标识全批剥离归零**。完整说明 → [UPDATE-2026-10-12.md](docs/updates/UPDATE-2026-10-12.md)。  

**上一轮（2026-10-06）：**  
**L 批（报告包吸收 · `报告.zip`）** — 舰队 19 报告 → **14 案 + 22 课**：r4z.lol 犯罪帝国 ROOT（BillionMail Docker API→iptables→chroot host_root）· 包网 GVA→AWS 账号级接管（EC2 Instance Connect ×28 台）· SUNNIC 杀猪盘 SaaS（审核流 CSRF）· kachiho 密码预言机批量 ATO · PrimeTools（EIP-7702 Vault + 私钥 12 面搜查）· Coruna-Lab WAF 重放语义测穿 · 143 TG 农场（36-40 套）· skyscrm/TGAI/ty28/onechat/独角数卡/盗U链 … · GPU 对手 MINER-HUNTER 解剖。凭据文件/loot 原始数据不入库。  
**J 批（@cvebird 全量复核 + 最优吸收）** — 1.55 万仓复核；30 张卡：WP 核心双链 **Comment2Shell(93485)** / **Click2Shell**（修于 7.1.1）+ 12 CVE harness（RuoYi 57521 · sudo 32463 · 深信服 12916 · Oracle IAM 61757 · Tomcat 55752 · NeacSafe64 45737 · ColorOS 10184 · rtty 56708/9 · 安卓内核 43499 …）+ 16 工具卡（S-inject · av-evasion · Ruoyi-Scan · jsowl · 密探 · WAF双器 · crackws · SSLKit · Fridare · FirmAudit2 · PatchDLL · 卡密靶场 …）。Netlogon 41089 补第二 harness；wp2shell/XSS2Shell/87902 已在库。  
**K 批（X 博主四账号吸收）** — @luckyhacker43/@Zerodaylabowner/@ethical_h4ck3r_/@n0aziXss 评估 → **6 卡 + 2 补强**：OOBdump FR30（objdump 零泄漏单发穿 ASLR/PIE/堆硬化，官方 PoC 收录）· Mozilla VPN RCE（$6k）· GraphQL→ES Painless（$7k）· App Insights 连接串链 · CodeIgniter 空 where 绕过 · 盲 RCE sleep 预言机；补强：文件名绕过 V2（14 变体）/ Cuneiform payload。  
**I 批（@Zerodaylabowner X+TG 吸收）** — 3 新手法卡 + 1 payload 补强：SQLi 三步探型（200→500→200）→ATO（`web-injection/case-lessons/`）· 双 Content-Type 解析分歧（`api-security/case-lessons/`）· traversal 4 变体（`%2%35%32F` 双编码劈开 / `e../tc..` 段内插点 / `/./` 规范化差异 / 尾部自引用，补 `torch-wiki/payloads/lfi-path-traversal.md`）。抓取留痕 `cases/zerodaylab/DIGEST.md`（syndication 429，70 条未拿）。  
**0day C 批（xishou 全量技能蒸馏，908 个新 skill）** — 三波融合：Wave1 乱码测绘引擎 skills(673) + Wave2 Pentest-Skills-Merged 差量(235) + Wave3 72stack-sec(3192 文件/45MB/2836 H1 报告/88636 WooYun/19 playbook/305+176 payload)。**技能库 113→1022（security 类 958）**。新增 `hunt-*`(70+)·`offensive-*`(60+)·专项渗透(200+)·基础能力(150+)·侦察报告(40+)。  
**0day A 批（murrez 独立仓）** — 7 CVE 全 MISS 全融：Citrix NetScaler **88772**（DTLS 内存溢出，**已在野利用**）· Joomla UP **97163/97160/97161** · AcyMailing **94132** · WP Ultra Addons CF7 **82901** · WP Bookly **93399**。**Joomla 产品线全新**。  
**0day B 批（最优吸收，60 URL → 17 目标，全 MISS）** — **网络设备线全新**：F5 BIG-IP **94127** · Citrix NetScaler **8452 + 8451 + 19490**（19490 未授权 SAML 会话伪造，**厂商无 workaround**）· Check Point **50751** · Splunk **20253** · Ivanti Sentry **10520+10523** · Progress ShareFile **2699+2701**。**容器/VM 逃逸线**：`container-escape/` **52910+80521** · `kvm/` 补 arm64 **46316 ITScape**（三部曲齐全）。**MikroTrick 86060+67279+67277**（RouterOS 未授权完全接管，**2026-09-02 起在野**，IoC `login failure for user -2`）。另：Cisco IOS XE 20272 · Artifactory 82329 · WP Give-Tributes 19658 · macOS SMBFS 84543 · ZoneMinder 76060 · JWT 5430。错放修正：Ivanti 10520 从 `sharepoint/` 搬入 `ivanti-sentry/`。  
完整说明 → [`INGEST-20260928-INDEX.md`](domains/0day-exploits/INGEST-20260928-INDEX.md) · [`INGEST-20260928B-INDEX.md`](domains/0day-exploits/INGEST-20260928B-INDEX.md) · [`INGEST-20260928C-INDEX.md`](domains/0day-exploits/INGEST-20260928C-INDEX.md)

**D 批（fastjson2 ≤2.0.62 RCE）** — FNV-1a 哈希碰撞绕 AutoType 白名单 → `jar:http://` 远程类加载 → RCE。默认配置可利用，全 JDK。修复 2.0.63。exploit.py + collision_finder(C/Python) + Docker lab + 27 条多层检测规则。落位 `fastjson2/CVE-2026-fastjson2-PR7695/`。  
**E 批（AI-Infra-Guard 腾讯朱雀实验室）** — 151 AI 产品指纹 + 132 产品漏洞规则库 + 15 MCP 安全规则 + 17 Prompt 安全评测集 + Research（SkillJack/RogueHandoff20/forge_bench）。27MB/4971 文件。落位 `domains/ai-infra-security/AI-Infra-Guard-Tencent/`。  
**F 批（GPU 猎杀包 + SD WebUI RCE）** — 5 GPU 猎杀 skill（gpu-hunter/venom-root/venom-hydra/immortal-pact/undying-persist）+ stable-diffusion-webui-rce skill → `.hermes/skills/security/`。思路文档 → `domains/gpu-ai-security/`。**技能库最终 1028**。  

**上一轮（2026-09-23，commit `1d12151c` 起）：**  
**0day** — V8 可跑 harness；独立仓 23b–e（WP Core / Zabbix / RustyTux / Forminator / macOS LPE / copyfail-rs PAM…）；**@cvebird 对照 1.3 万仓后只融 9 条真缺口**（Solr / Netlogon / ActiveMQ / vBulletin / cPanel parking / Next-Win / OpenClaw / Docker 2375 / XWiki）。SecureWithUmer stub **整仓不吸**。  
**锁面（禁止自动打同网段不相干站）** — 点名 URL 的 **A 记录 IP** 才算同机；同 /24 另一 IP **不是同机**，不能当主线。旁端口同 IP 可以打。用户没说「打邻机 / 横向」禁止自己切站。写在 `pentest-execution` §0。  
**微信 / 报告.zip** — 2FA+glob 补旧卡；82vip / Kylin 课。loot 不入库。  
完整说明 → [`UPDATE-2026-09-23.md`](docs/updates/UPDATE-2026-09-23.md) · 融合批次见 README **第十节**。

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

**2026-10-12：** 0day 批 145 包（SQLite×14 / WordPress×13 / phpMyAdmin×10 / CakePHP×9 / gitea×8 …）+ AnyDesk AnyPwn + 工具/方法论提炼（署名清仓）— 详见 [UPDATE-2026-10-12.md](docs/updates/UPDATE-2026-10-12.md)。  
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

看「这次更新了啥」：打开 `docs/updates/` 里最新的 `UPDATE-*.md`（现在是 [`UPDATE-2026-11-21.md`](docs/updates/UPDATE-2026-11-21.md)）。

---

## 还是懵？只记四件事

1. **资料都在 `domains/`**（按攻击类型分好了，约 23000+ 文件）  
2. **地图是 `MASTER.md` 和 `ROUTING.md`**  
3. **先让 AI 读这几个 md，再按技能矩阵 load，再动手**  
4. **要跑工具：`scripts/check-tools.sh`；要 PoC：`0day-exploits/`**

进阶：`AGENTS.md`（完整规则）、`README.md`（自述全文）、`hermes-skills/`（伞形入口）。

---

@TGSEC社区 · @TGSEC-Qtzuu 整理
