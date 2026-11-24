# ROUTING — 32 张作战卡路由表

> 用法：先看 A 表按"看到什么"定卡，再看 B 表按场景串全链，卡住时查 D 表，C 表用来看上下游。
> 所有小节号 = 卡内 `##` / `###` 标题原文（`§5.1` 指 `### 5.1`）；`附` 指卡末"附：一页速查 / 附录：一页速查"。
> 32 张卡清单见 README.md；本表别名与文件一一对应。

## 0. 别名表（A/B/C/D 与速查表通用）

| 别名 | 卡 | 文件（相对 `domains/post-exp-ops/`） |
|---|---|---|
| VH | 漏洞挖掘方法论 | `vuln-hunting/VULN-HUNTING-METHODOLOGY.md` |
| IE | 身份攻击入口 | `identity-entry/IDENTITY-ATTACK-ENTRY.md` |
| SC | 供应链攻击 | `supply-chain/SUPPLY-CHAIN-ATTACKS.md` |
| ES | 边界设备与社工 | `edge-social/EDGE-AND-SOCIAL.md` |
| WA | 高级 Web 手法 | `web-advanced/WEB-ADVANCED-TECHNIQUES.md` |
| CL | 凭据提取与横向 | `credential-lateral/CREDENTIAL-LATERAL-MANUAL.md` |
| AD | AD 攻击链 | `ad-chain/AD-ATTACK-CHAIN.md` |
| CC | 云与容器 | `cloud-container/CLOUD-CONTAINER-OPS.md` |
| OT | OT/工控 | `ot-ics/OT-ICS-OPS.md` |
| PW | 持久化·Win 用户层 | `persistence/PERSISTENCE-WIN-LINUX.md` |
| PK | 持久化·Win 服务/内核 | `persistence/PERSISTENCE-WIN-KERNEL.md` |
| KE | 内核提权与 exploit | `kernel-exploit/KERNEL-EXPLOIT.md` |
| PL | 持久化·Linux | `persistence/PERSISTENCE-LINUX.md` |
| C2 | C2 与隐蔽通道 | `c2-covert/C2-COVERT-CHANNELS.md` |
| AF | 反取证与清场 | `anti-forensics/ANTI-FORENSICS-MANUAL.md` |
| EX | 数据外带与影响 | `exfil-impact/EXFIL-AND-IMPACT.md` |
| CO | 反制对抗 | `counter-ops/COUNTER-OPS.md` |
| AS | 反沙箱与反自动化分析 | `anti-sandbox/ANTI-SANDBOX.md` |
| WE | webshell 免杀与落地 | `webshell-evasion/WEBSHELL-EVASION.md` |
| SA | SSH 攻击专项 | `ssh-attack/SSH-ATTACKS.md` |
| SL | 源码与备份泄露 | `source-leak/SOURCE-LEAK.md` |
| EN | 工程化编排 | `engineering/ENGINEERING-OPS.md` |
| MS | 内存马 | `memory-shell/MEMORY-SHELL.md` |
| DL | 交付与报告 | `delivery/DELIVERY-AND-REPORT.md` |
| IP | 内网协议投毒/中继 | `internal-protocol/INTERNAL-PROTOCOL-ATTACKS.md` |
| OS | 人员 OSINT | `osint-people/OSINT-PEOPLE.md` |
| VP | VoIP/打印/IoT | `voip-print-iot/VOIP-PRINT-IOT.md` |
| HF | 硬件与固件 | `hardware-firmware/HARDWARE-FIRMWARE.md` |
| DB | 数据库攻击 | `database-attack/DATABASE-ATTACKS.md` |
| AI | AI/LLM 攻击 | `ai-llm-attack/AI-LLM-ATTACKS.md` |
| MB | 移动端 | `mobile-attack/MOBILE-ATTACKS.md` |
| PA | 协议专项 | `protocol-attack/PROTOCOL-ATTACKS.md` |
| VE | 虚拟化逃逸 | `virtualization-escape/VIRTUALIZATION-ESCAPE.md` |
| CR | 密码学攻击 | `crypto-attack/CRYPTO-ATTACKS.md` |
| CA | 客户端与扩展 | `client-app-attack/CLIENT-APP-ATTACKS.md` |
| RF | 射频与无线 | `rf-wireless/RF-WIRELESS.md` |
| LP | 冷门平台（z/OS·IBM i） | `legacy-platform/LEGACY-PLATFORM.md` |

---

## A. 目标指纹 → 卡

行 1–33 = 端口/协议；34–46 = 边界与账号入口；47–57 = Web 与中间件；58–71 = 终端/云/特殊平台。共 71 行。

| 看到什么 | 先查哪张卡 | 具体小节 |
|---|---|---|
| `445` 开放，SMB 签名 not required | IP | `§4.1` 批量判定 → `§2.3` 中继到 SMB |
| `445` 开放 + 已有一枚域账号 | CL | `§3.1`–`§3.5` 五种横向（按噪音升序） |
| `445` 只协商 SMBv1 | IP | `§4.2` SMBv1 遗留系统 |
| `139/135` 开放、无凭据 | IP | `§1.1`–`§1.4` 投毒 → `§2.8` 强制认证 |
| `3389` 开放 | CL | `§3.6` RDP 劫持 / 会话影子 |
| `5985/5986` 开放 | CL | `§3.5` evil-winrm |
| `88` Kerberos + 域名可解析 | AD | `§2.1` Kerberoast / `§2.2` AS-REP / `§2.4` 黄金票据 |
| `389/636` LDAP 可匿名绑定 | PA | `§24` 匿名绑定与信息泄露 |
| `389` 可读 + 普通域账号 | AD | `§1.1`–`§1.3` 采集 / `§4.1` 六权限对照 |
| `certsrv` 可达（200/401 + Negotiate） | AD | `§5.0` 枚举 → `§5.1`–`§5.7` ESC1–8；中继走 IP `§2.5` |
| `1433` MSSQL | DB | `§7` xp_cmdshell / `§11` 链接服务器 / `§12` xp_dirtree 抓 NTLM |
| `3306` MySQL/MariaDB | DB | `§1` UDF / `§2` OUTFILE 写马 / `§4` 日志写马 |
| `5432` PostgreSQL | DB | `§13` COPY…FROM PROGRAM / `§14` lo_import 摆渡 |
| `6379` Redis 无认证 | DB | `§23` 写 SSH/webshell/crontab + 主从复制 RCE |
| `27017` MongoDB | DB | `§24` 无认证导出 / `$where` |
| `9200` Elasticsearch | DB | `§25` 无认证读全索引 + `script_fields` RCE |
| `1521` Oracle | DB | `§19` DBMS_JAVA / `§21` USER$ 验证符 / `§22` TNS 监听器 |
| `11211` / `5984` / `9042` | DB | `§26` Memcached / `§27` CouchDB / `§28` Cassandra |
| `2379`(etcd) 或 `6443`/`10250` | CC | `§15` 侦察 → `§16` 容器内→集群 → `§17` 逃逸 8 种 |
| `169.254.169.254` 可达 | CC | `§1` AWS IMDSv1/v2 / `§2` Azure / `§3` GCP / `§4` 国内云 |
| `502` Modbus TCP | OT | `§2.1` 读写（pymodbus 完整块） |
| `102` S7comm | OT | `§2.3` DB 块读写 + `plc_stop` |
| `20000` DNP3 | OT | `§2.2` 完整性轮询 + 自拼链路帧 |
| `4840` OPC UA / `44818` ENIP / Profinet | OT | `§2.5` 匿名浏览 / `§2.7` cpppo / `§2.4` DCP 改名 |
| `5060/5061` SIP | VP | `§1` 发现 → `§2` 扩展枚举 → `§3` 爆破 → `§4` 呼叫劫持 |
| `9100/631/515` 打印机 | VP | `§10` 识别 → `§11` PJL/PS 注入 → `§15` 横向跳板 |
| `554/37777` 摄像头 NVR | VP | `§19` 摄像头/NVR；固件线 HF `§6.1` |
| `1883/8883` MQTT | PA | `§19` `#` 通配订阅；设备侧 VP `§21` |
| `5672/15672` AMQP | PA | `§20` guest/guest + 管理面板 |
| `3270/992`（VTAM） | LP | `§1` 识别 → `§3` 默认口令 → `§4` JCL 提权 → `§6` FTP `site filetype=jes` |
| `449/8471` DRDA、`23` 5250 | LP | `§8` 识别 → `§11` QCMDEXC → `§12` jt400 → `§13` IFS 读写 |
| `1414` IBM MQ | LP | `§23` 队列未授权（`MCAUSER('mqm')`） |
| `623/udp` IPMI/BMC | HF | `§3.1` 默认凭据 → `§3.2` 加账号 → `§3.3` SOL 串口跳板 |
| Citrix ADC/Netscaler banner | ES | `§1.1` CitrixBleed(4966) / 19781 |
| Pulse / Ivanti Connect Secure | ES | `§1.2` 46805 + 21887 |
| FortiGate banner（10443/SSL VPN） | ES | `§1.3` 42475 / 13379 |
| F5 BIG-IP（管理口 8443） | ES | `§1.4` 46747 / 1388 |
| Cisco ASA | ES | `§1.5` 3187 路径穿越 |
| PAN-OS GlobalProtect | ES | `§1.6` 3400 命令注入 |
| OWA 响应头（`x-owa-version` 等） | ES | `§2.9` 探测矩阵 → `§2.10` ProxyLogon/ProxyShell |
| Exchange EWS/autodiscover 暴露 | WA | `§29` autodiscover/EWS/OWA；客户端配置泄露 PA `§30` |
| 边界设备已拿下（配置/SNMP） | ES | `§1.8` 后渗透（配置里凭据、本地账号、SNMP、持久化） |
| 只有公司名/官网 | OS | `§1.1`–`§1.4` 测绘 → `§4.1` 名单→邮箱 |
| 只有邮箱列表 | IE | `§1.1` 邮箱格式 12 种 → `§1.2` 枚举 → `§2.2` 喷洒 |
| 有账号、口令策略未知 | AD | `§2.3` 先测锁定阈值，再喷洒 |
| 需要过 2FA / 拿会话 | IE | `§3.6` 2FA 绕过 / `§5.1` Evilginx2 反代 |
| Tomcat / WebLogic / Spring 中间件 | MS | `§4` Filter / `§7` Spring / `§8` Tomcat Valve·Wrapper |
| 前面有 CDN / 反代 / 负载均衡 | WA | `§1` 请求走私 / `§9` CDN key 规则 / `§6` 缓存投毒 |
| 请求里有 JWT | WA | `§23` JWT 六种；密码学视角 CR `§5.1` |
| OAuth / OIDC / SAML | WA | `§24` / `§25` XSW |
| 有文件上传点 | MS | `§21` 上传+包含 → `§5` Servlet 型落内存马 |
| 有反序列化入口 | MS | `§20` 反序列化链注入 |
| 有竞态/限额/优惠券场景 | WA | `§14` 单包多请求 → `§16` Race-The-Web → `§17` TOCTOU |
| Node 栈 + 原型链迹象 | WA | `§10` 注入点 / `§11` 原型链→RCE |
| 能拿到源码 | VH | `§9` 路由反推 → `§11` 污点三步 → `§23` 可利用性 |
| 有 GitHub Actions / GitLab / Jenkins | SC | `§6` / `§7` / `§8` |
| 有私有包源 / 内部包名可猜 | SC | `§2` 依赖混淆 → `§13` 私有源替换 |
| Windows 客户端（Office/PDF） | CA | `§17` VBA / `§18` 远程模板 / `§24` PDF 构造 / `§28` ISO 绕 MOTW |
| 有 Electron 客户端 | CA | `§2` asar 解包 → `§3` nodeIntegration RCE |
| 有浏览器扩展（自有或可投） | CA | `§11` 权限滥用 / `§12` externally_connectable 劫持 |
| 移动 App | MB | `§2.1` 证书固定绕过 / `§2.5` 数据提取 / `§1.1` 重签 |
| 有 WiFi 覆盖 | RF | `§12` PMKID / `§14` Evil Twin / `§15` 802.1X |
| BLE / 433 / LoRa / RFID | RF | `§8` BLE / `§4` 433 / `§5` LoRa / `§10` Proxmark |
| 物理可达（USB/门禁/网口） | ES | `§5.21` BadUSB / `§5.22` RFID；硬件侧 HF `§七` |
| 能碰固件/闪存/串口 | HF | `§1.1` SPI flash → `§1.3` 解包 → `§5.2` U-Boot 改 bootargs |
| 目标是 VM / 管理面（vCenter/ESXi） | VE | `§7` vmtoolsd / `§8` ESXi·vCenter CVE / `§14` vmcompute |
| 遗留系统 XP/2003/7 | LP | `§18` 三条 msf 链 |
| 医疗 PACS / 制造 MES | LP | `§20` PACS/HIS/LIS / `§21` MES/ERP 老版本 |
| 有 LLM/Agent 接口（11434/8000/7860） | AI | `§29` 本地部署无鉴权 / `§1` 直接注入 / `§30` 向量库 |
| 有 MCP / Agent 平台（Dify·n8n·Flowise） | AI | `§14` 工具描述投毒 / `§17` confused deputy / `§31` 平台 SSRF |
| 加密参数可疑（ECB/CBC/签名） | CR | `§1.1` ECB / `§1.3` Padding Oracle / `§5.2` HMAC 时序 |

---

## B. 场景 → 全链

### 场景 1：外网打点到域控（标准红队）

| 步 | 动作 | 卡 · 小节 | 产物 |
|---|---|---|---|
| 1 | 资产→攻击面收敛，30 分钟清单 | VH `§1` `§4` | 入口候选 3–5 个 |
| 2 | 边界设备/邮件面判据 | ES `§2.9` `§2.10`；或 WA `§29` | 一个可用入口 |
| 3 | 若 Exchange 已控：EWP→WriteDacl→DCSync | ES `§2.11` | 域管等价权限 |
| 4 | 内网能力探测（签名/机器配额/CA/LDAP 通道绑定） | IP `§0.2` | 走投毒还是强制认证 |
| 5 | 投毒或强制认证取第一枚 NetNTLM | IP `§1.1`–`§1.5` / `§2.8` | NetNTLMv2 或中继落点 |
| 6 | 批量取本机凭据 / DCSync | CL `§1.5` `§2.1` | hash 集 |
| 7 | 画图 + 找最短路径 | AD `§1.1` `§1.6` | BH 路径 |
| 8 | ACL / 委派 / ADCS 三选一 | AD `§四` / `§三` / `§五` | 提权到 DA |
| 9 | 域控接管 | AD `§6.1`–`§6.3` | krbtgt / NTDS |
| 10 | 批量落地 + 隐蔽回连 | AD `§7.3`；C2 `§4.1` `§2.3` | GPO 级驻留 |
| 11 | 外带 + 清场 + 报告 | EX `§二` `§五`；AF `§1`–`§14`；DL `§三` | 证据链 |

### 场景 2：只有邮箱列表（社工起手）

OS `§1.5`（邮箱 12 种）→ OS `§4.1`（名单→邮箱列表）→ IE `§1.2`（kerbrute / o365creeper 枚举有效账号）→ IE `§2.1`（30+ 默认口令）→ AD `§2.3` 或 EN `§9`（先读锁定策略，再 `--continue-on-success -t 1`）→ IE `§5.1` + ES `§3.15`（Evilginx2 抓 cookie 过 2FA）→ IE `§3.6`（2FA 绕过清单）→ IE `§4.1`（一个口令按顺序试 7 个地方）→ CL `§三`（横向）。

判据：`svwar`/`o365creeper` 返回"存在/不存在"分化即为有效枚举；`nxc` 出现 `[+]` 且非 `STATUS_LOGON_FAILURE` 即命中。

### 场景 3：已有一台 Windows 无权限（立足提权）

CL `§0`（`whoami /priv` + nxc 三连）→ CO `§1`（EDR 四层指纹，先决定能不能动手）→ CL `§1.12`（SeImpersonate → PrintSpoofer/GodPotato 到 SYSTEM）→ CL `§1.1`–`§1.5`（lsass 四法 + lsassy 远程）→ CL `§1.6` `§1.7`（SAM/DPAPI 离线）→ CL `§5.1` `§5.3`（hashcat 模式 + 规则）→ CL `§3.8`（PTH）或 IP `§二`（中继）→ AD `§1.1`（BH 落地）→ PK `§1` `§3`（服务层持久化）+ PW `§1`（用户层备份）。用户层全堵死（PPL 开 + 无 SeDebug + EDR 过滤驱动在）时插 KE：KE `§1` `§2`（值不值得打 + 入口）→ KE `§9` `§11`（2024-21338 / CLFS）或 KE `§四`（BYOVD + kdu + 关 PPL dump lsass）。

### 场景 4：已有一台 Linux root（横向+持久化）

CL `§4.1`（shadow 离线 + SSH key 复用）→ CL `§4.3`（配置文件明文凭据正则与判据）→ 内核落版本窗口时 KE `§五`（DirtyPipe/PwnKit/Baron/overlayfs/eBPF）→ PL `§1` cron / `§2` systemd / `§3` ld.so.preload / `§5.1` authorized_keys（至少两条互不依赖，见 PL `§13.4`）→ C2 `§4.1` ligolo 或 `§4.3` ssh -R 建隧道 → CC `§16`（若在容器里，先判 `§17` 逃逸）→ PL `§14` 检测对照（自查留了几条日志）→ 清理：CL `§4.1` 的 `sed -i` 反向删除 + PL `§13.1` 文件隐藏。

### 场景 5：云环境（AWS / K8s）

CC `§1`–`§4`（IMDS 四云取临时凭据）→ CC `§6`（6 个凭据落点）→ CC `§7`（get-caller-identity → enumerate-iam → Pacu）→ CC `§8`（10 条提权最短链）→ CC `§10`（AssumeRole 链）→ CC `§11`（持久化 6 种，优先 P2 改信任策略 + P6 改 Launch Template）。容器线：CC `§15`（`auth can-i --list`）→ `§16`（SA token 与挂载面）→ `§17`（8 种逃逸，按是否需要特权排序）；判断"我是不是在 VM 里"→ VE `§22`。Azure 线：CC `§12` → `§13` → `§14`。

### 场景 6：内网无出网（隧道+投毒）

C2 `§7.5`（出网条件→通道选型表）→ 有内网可达跳板：C2 `§4.1` ligolo-ng（`ip route add` 直连段）→ 只有 TCP 放行：C2 `§2.3` chisel `R:socks` → 只放 DNS：C2 `§2.1` iodine → 无出网但同一广播域：IP `§1.1`–`§1.4` 投毒（认证流量本身就是入口）→ IP `§2.2` 中继 → EN `§11` 多跳板分工 → EX `§2.9` SMB/FTP 中转（先跳到有出网权的机器）。

### 场景 7：OT 环境

OT `§1.1`（镜像流量按功能码字节偏移抓包）→ OT `§1.2` Zeek 解析（modbus/dnp3/s7comm/enip）→ OT `§1.6` 厂商识别（MAC OUI + 头字段）→ OT `§1.4` 主动扫描（只用 `-sT`，先读 `-sS` 打死 PLC 的四类机理）→ OT `§2.1`–`§2.7` 协议读写 → OT `§3.2` Web HMI 指纹 → OT `§4.2` HMI 凭据回 IT 域 → OT `§5.1` 三级影响对照（读/写/停机）→ OT `§7.2` 三条 Suricata 规则自检。

### 场景 8：拿到源码（挖洞）

VH `§2`（代码可得性判断）→ VH `§9`（从路由表反推可控点）→ VH `§10`（危险函数清单）→ VH `§11`（污点三步 semgrep/CodeQL）→ VH `§12`（工具链）→ VH `§13`（工具报不出的四处，人工优先）→ VH `§23` `§24`（可利用性 + 提权链组合）→ VH `§25`（PoC 最小化与稳定性）→ 回到 WA 验证：走私 `§1`、竞态 `§14`、JWT `§23`、上传/反序列化 → MS `§20` `§21`。

---

## C. 卡与卡的依赖关系图

实线 = 产物直接是下游的输入；边上文字 = 传过去的东西。

```mermaid
graph LR
  OS["OS 人员OSINT"] -->|"邮箱列表/选角"| IE["IE 身份入口"]
  IE -->|"有效账号·口令·会话"| CL["CL 凭据与横向"]
  ES["ES 边界与社工"] -->|"边界设备权限·cookie·邮箱"| CL
  WA["WA 高级Web"] -->|"上传点·反序列化·RCE"| MS["MS 内存马"]
  VH["VH 漏洞挖掘"] -->|"源码级洞·PoC"| WA
  SC["SC 供应链"] -->|"CI token·签名包"| CA["CA 客户端与扩展"]
  CL -->|"NT hash·票据·本地管理员"| AD["AD 攻击链"]
  IP["IP 投毒中继"] -->|"NetNTLMv2·机器账号"| AD
  AD -->|"DA/krbtgt/NTDS"| CL
  ES -->|"Exchange EWP"| AD
  CL -->|"SSH key·root"| PL["PL 持久化Linux"]
  CL -->|"本地管理员"| PK["PK 持久化服务内核"]
  CL -->|"用户态权限"| PW["PW 持久化用户层"]
  MS -->|"常驻内存马"| AF["AF 反取证"]
  PK --> AF
  PW --> AF
  PL --> AF
  CO["CO 反制对抗"] -->|"EDR 结论·噪音预算"| C2["C2 隐蔽通道"]
  C2 -->|"隧道·代理链"| EX["EX 外带"]
  CL -->|"凭据"| CC["CC 云与容器"]
  CC -->|"云凭据·K8s token"| EN["EN 工程化编排"]
  EN -->|"台账·漏斗"| DL["DL 交付报告"]
  EX -->|"达成证明·证据链"| DL
  AF -->|"清场记录/残余项"| DL
  DL -->|"复盘结论"| VH
  OT["OT 工控"] -->|"HMI 凭据"| CL
  LP["LP 冷门平台"] -->|"主机凭据·数据集"| EX
  VP["VP VoIP/打印/IoT"] -->|"设备凭据·文件"| CL
  MB["MB 移动端"] -->|"App 会话·Keystore"| IE
  RF["RF 无线"] -->|"PSK·802.1X 凭据"| CL
  HF["HF 硬件固件"] -->|"固件账号·BMC"| VP
  VE["VE 虚拟化逃逸"] -->|"宿主机权限"| CC
  AI["AI/LLM"] -->|"Agent 工具权限"| CC
  DB["DB 数据库"] -->|"OS 命令·凭据"| CL
  PA["PA 协议专项"] -->|"LDAP/MQTT/gRPC 面"| WA
  CR["CR 密码学"] -->|"伪造令牌·解密"| IE
```

---

## D. 常见错误 → 卡

| 你卡在哪 | 看哪张卡 · 哪一节 |
|---|---|
| 打进去了但没有权限 | CL `§0`（`whoami /priv` + nxc 三连）→ `§1.12`（令牌窃取 Potato 家族） |
| 拿到 hash 但破不出来 | CL `§5.1`（13 个模式对照）→ `§5.3`（规则与掩码），别直接上 rockyou |
| 域内找不到路径 | AD `§1.6`（BloodHound 五条 Cypher 直接贴）→ `§4.1`（六权限读写命令） |
| 有域账号但登不上任何机器 | AD `§3.3`（RBCD）或 `§4.3`（GenericAll on User 改密接管） |
| 投毒收不到流量 | IP `§0.2`（先只观察 5 分钟）→ `§1.5`（ADIDNS 写 `*`） |
| 中继总失败 | IP `§3.1`（签名/通道绑定被挡的四条替代）→ `§3.2`（krbrelayx 中继 Kerberos） |
| 拿不到 lsass（PPL/EDR 拦） | CL `§1.4`（nanodump）→ `§1.5`（lsassy 远程批量，工具不落地） |
| 横向命令回显空/超时 | CL `§3.2`（wmiexec 换 `-share C$`）→ `§3.3` smbexec → `§3.4` atexec |
| 免杀一上机就被杀 | CO `§1`（四层指纹先认 EDR）→ `§9` `§12`（矩阵选型）→ C2 `§5.4`–`§5.6`（间接系统调用/unhooking/ETW） |
| 内存马重启就没了 | MS `§27`（存活条件）→ PL `§2`/`§3` 或 PK `§1` `§3`（给它一条自启） |
| 清场清不干净（1102 拦不住） | AF `§4.3`（必须接受的矛盾）→ `§9`（USN 里删了也留痕）→ `§14`（可恢复性判定） |
| 出网被封、隧道连不上 | C2 `§7.5`（出网条件→通道选型表）→ `§2.1` DNS / `§2.3` chisel |
| 数据太大带不走 | EX `§1.3`（加密+分卷+校验）→ `§6.2`（1 GB 各带宽耗时）→ `§3.4` 摊平 |
| 容器里出不去 | CC `§17`（8 种逃逸排序）→ VE `§22`（先判断"我在容器还是 VM 里"） |
| 云上不知道自己是哪个身份 | CC `§7`（get-caller-identity → enumerate-iam → Pacu） |
| OT 一扫 PLC 就掉线 | OT `§1.4`（`-sT`/`-sS` 与四类掉线机理） |
| 老系统连上了不知道敲什么 | LP `§4`（TSO/ISPF 与内联 JCL）→ `§11`（`CALL QSYS2.QCMDEXC`） |
| 报告被退回/证据不可复现 | DL `§3.3`（九字段）→ `§1.4`（截图四要素）→ `§4.1` `§4.2`（复现脚本+版本） |
| 打了一堆但没人知道进展 | EN `§15`（进度同步模板）→ `§7` `§13`（时间盒与阶段划分） |
| 不确定"是被发现还是在被测" | CO `§13`（七信号）→ `§16`（识别钓鱼执法）→ `§15`（弃守五条） |

---

## 附：本域两处内容缺口（引用时避开）

| 卡 | 卡内目录声明 | 实际止于 | 替代引用 |
|---|---|---|---|
| AF | 目录列 36 节（含 `15–21` Linux 痕迹、`31–32` 清场清单、`33` 不可清除项） | `§14.2` | Windows 清场用 AF `§1`–`§14`；Linux 侧清理走 CL `§4.1`、PL `§13`；不可清除项用 AF `§4.3` + `§14` 可恢复性段 |
| CC | 目录列 `15–19`（含提权到 cluster-admin、K8s 持久化） | `§17` | K8s 提权/持久化暂走 CC `§15` `§16` `§17` + PK `§16`（包管理器 hook 落 CI）；等补齐后改引第 18、19 节 |

## E. 与老域的分工（避免"搜出来一堆不知看哪个"）

全库同一主题会命中多处：老域多是**点状技巧**（10–120 行），本域是**面状作战卡**（550–2,450 行）。内容零重复（实测跨域重复段落 0），但要知道什么时候用哪个。

| 你要的 | 去哪 | 实例 |
|---|---|---|
| 某个具体 CVE 的 PoC | `0day-exploits/<产品>/CVE-xxxx/` | 中位 73 KB，含 PoC 代码 |
| 一条小技巧 / 绕过 | `web-attack`、`post-exp-tools`（10–50 行） | `php-webshell-stealth-trio` 46 行、`PEN-ssh` 112 行 |
| **完整攻击链 + 判据 + 检测点** | **本域**（550–2,450 行） | `ssh-attack` 550 行、`webshell-evasion` 597 行 |
| 方法论 / 流程 | `redteam-framework` | — |
| 某个产品的利用 | `0day-exploits` 优先，本域 `edge-social` 补判据 | — |

**同主题实测对比**

| 主题 | 老域最深 | 本域 | 关系 |
|---|---|---|---|
| SSH | `linux-post/PEN-ssh.md` 112 行 | `ssh-attack` 550 行 | 互补（老域单点，本域全链） |
| webshell | `web-attack/php-webshell-stealth-trio.md` 46 行 | `webshell-evasion` 597 行 | 互补 |
| K8s | `cloud-security/cloud/k8s-*` 数目录 | `cloud-container` 2,450 行 | 老域偏场景，本域偏全流程 |
| 数据库 | `post-exp-tools` 数文件 | `database-attack` 596 行 | 互补 |
| 钓鱼 | `social-eng`（偏防御/调查） | `edge-social`（偏实施） | 互补 |

**规则**：先用 `grep -i '<关键词>' ~/.dsh/tgsec-kb/INDEX.md` 看命中的路径，**路径在 `post-exp-ops/` 下就读本域**，在其它域下就是单点技巧。
