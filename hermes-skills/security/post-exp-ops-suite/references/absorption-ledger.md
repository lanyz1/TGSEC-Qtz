# post-exp-ops-suite 吸收台账（2026-11-22）

来源：`dsh-update-20261122.zip` → `update-kit/tgsec-kb/domains/post-exp-ops/`

**规模**：32 卡 / 27,012 行 / 1,575 代码块。

**落位**：全文 → `references/cards/<slug>.md`（本卡）+ `/root/TGSEC-Qtzuu/domains/post-exp-ops/`（仓库 canonical）；摘要 → SKILL.md 32 行路由表；脚本 → `scripts/`（12 文件，默认 dry-run）。


| # | 卡（原文） | 行 | 代码块 | 表格行 | 核心机制 / 硬数据 | slug | 检索验证词 |
|---|---|---|---|---|---|---|---|
| 1 | `anti-forensics/ANTI-FORENSICS-MANUAL.md` | 3165 | 102 | 221 | 30+ 清场项 / 事件 ID 对照 / Prefetch-Amcache-SRUM-USN / 可恢复性 | `anti-forensics` | wevtutil |
| 2 | `cloud-container/CLOUD-CONTAINER-OPS.md` | 2451 | 148 | 52 | IMDS / AWS IAM 提权 / Entra / K8s 逃逸 8 种 / 容器 CVE | `cloud-container` | 169.254.169.254 |
| 3 | `web-advanced/WEB-ADVANCED-TECHNIQUES.md` | 2299 | 125 | 151 | 走私 CL.TE-TE.CL / 缓存投毒 / 原型链 / 竞态 / 36 手法 | `web-advanced` | 请求走私 |
| 4 | `credential-lateral/CREDENTIAL-LATERAL-MANUAL.md` | 1509 | 106 | 44 | lsass 8 法 / DCSync / Kerberoast / ADCS ESC1-8 / 5 种横向 / hashcat | `credential-lateral` | lsass |
| 5 | `c2-covert/C2-COVERT-CHANNELS.md` | 1484 | 53 | 77 | 隧道 DNS-ICMP-DoH / 域前置 / chisel-ligolo / 规避 | `c2-covert` | chisel |
| 6 | `edge-social/EDGE-AND-SOCIAL.md` | 1057 | 71 | 29 | FortiGate-Citrix-Ivanti-F5-Exchange / 诱饵页 / 社工投递 | `edge-social` | FortiGate |
| 7 | `memory-shell/MEMORY-SHELL.md` | 914 | 41 | 49 | Java Filter-Servlet-Valve-Agent / .NET / PHP / 注入手法 | `memory-shell` | 内存马 |
| 8 | `exfil-impact/EXFIL-AND-IMPACT.md` | 795 | 29 | 75 | 10 种外带通道 / DLP-NDR 对抗 / 证据链 | `export-impact` | DNS 隧道 |
| 9 | `ad-chain/AD-ATTACK-CHAIN.md` | 770 | 51 | 25 | Kerberos 全套 / 委派 / ACL / ESC1-8 / 黄金票据 | `ad-chain` | ESC1 |
| 10 | `internal-protocol/INTERNAL-PROTOCOL-ATTACKS.md` | 642 | 38 | 91 | mitm6 / NTLM 中继 / coerce / RBCD / 三条链 | `internal-protocol` | ntlmrelayx |
| 11 | `ai-llm-attack/AI-LLM-ATTACKS.md` | 601 | 51 | 42 | 提示注入 / Agent 工具链 / MCP / 训练供应链 | `ai-llm-attack` | 提示注入 |
| 12 | `persistence/PERSISTENCE-WIN-LINUX.md` | 601 | 36 | 24 | Run-启动夹-计划任务-COM-lnk-Winlogon-WMI（用户层 8） | `persistence-win-user` | Run |
| 13 | `mobile-attack/MOBILE-ATTACKS.md` | 600 | 47 | 96 | Android 投放与攻击 / iOS / 证书固定绕过 / 跳板 | `mobile-attack` | Android |
| 14 | `protocol-attack/PROTOCOL-ATTACKS.md` | 600 | 42 | 49 | HTTP/2 Rapid Reset / gRPC / WebSocket / MQTT / RADIUS | `protocol-attack` | HTTP/2 |
| 15 | `vuln-hunting/VULN-HUNTING-METHODOLOGY.md` | 598 | 23 | 119 | 攻击面测绘 / 黑盒白盒 / 补丁对比 1day / fuzz | `vuln-hunting` | 补丁对比 |
| 16 | `database-attack/DATABASE-ATTACKS.md` | 597 | 51 | 52 | MySQL UDF / MSSQL xp_cmdshell / PG COPY PROGRAM / Redis-ES-Mongo | `database-attack` | xp_cmdshell |
| 17 | `client-app-attack/CLIENT-APP-ATTACKS.md` | 595 | 71 | 55 | Electron asar-RCE / 扩展 / Office 宏-OLE / PDF | `client-app-attack` | Electron |
| 18 | `osint-people/OSINT-PEOPLE.md` | 590 | 33 | 121 | 企业测绘 / 人员关联 / 画像 / 情报转攻击面 | `osint-people` | OSINT |
| 19 | `counter-ops/COUNTER-OPS.md` | 551 | 34 | 129 | 防御栈指纹 / 蜜罐识别 / 绕过矩阵 / SOC 节奏 | `counter-ops` | 蜜罐 |
| 20 | `voip-print-iot/VOIP-PRINT-IOT.md` | 551 | 36 | 121 | SIP svmap-svwar / PJL 9100 文件读写 / IoT CVE | `voip-print-iot` | PJL |
| 21 | `crypto-attack/CRYPTO-ATTACKS.md` | 549 | 24 | 46 | ECB-CBC 翻转 / padding oracle / 长度扩展 / TLS 降级 | `crypto-attack` | padding |
| 22 | `virtualization-escape/VIRTUALIZATION-ESCAPE.md` | 545 | 28 | 38 | VMware-HyperV-VBox-KVM 逃逸 / 六类入口 / 侧信道 | `virtualization-escape` | KVM |
| 23 | `rf-wireless/RF-WIRELESS.md` | 541 | 29 | 93 | SDR / WiFi WPA-PMKID-WPS / 蜂窝 / 硬件成本 | `rf-wireless` | PMKID |
| 24 | `engineering/ENGINEERING-OPS.md` | 500 | 29 | 84 | 台账字段+SQL / 自动追加 / 打分模型 / 1000→10 决策树 | `engineering` | 台账 |
| 25 | `identity-entry/IDENTITY-ATTACK-ENTRY.md` | 498 | 40 | 92 | 枚举 / 喷洒先看 lockout / 2FA-Evilginx / 选型 10 条 | `identity-entry` | kerbrute |
| 26 | `persistence/PERSISTENCE-LINUX.md` | 497 | 25 | 15 | cron-systemd-ld.so.preload-PAM-SSH-内核模块-rc.local | `persistence-linux` | ld.so.preload |
| 27 | `supply-chain/SUPPLY-CHAIN-ATTACKS.md` | 497 | 37 | 57 | 依赖混淆 / CI-CD 攻击 / 更新劫持 / 签名证书 | `supply-chain` | 依赖混淆 |
| 28 | `hardware-firmware/HARDWARE-FIRMWARE.md` | 494 | 38 | 90 | 固件解包 / UEFI / IPMI 623 / JTAG-串口 | `hardware-firmware` | IPMI |
| 29 | `persistence/PERSISTENCE-WIN-KERNEL.md` | 494 | 35 | 41 | sc create-ServiceDll-驱动 / IFEO-Winlogon Notify / 检测对照 | `persistence-win-kernel` | ServiceDll |
| 30 | `legacy-platform/LEGACY-PLATFORM.md` | 492 | 37 | 14 | 3270-x3270 / RACF / TSO-JCL / CICS / z-OS FTP | `legacy-platform` | 3270 |
| 31 | `ot-ics/OT-ICS-OPS.md` | 488 | 41 | 55 | Modbus 502 / DNP3 / S7 / OPC UA / OT 回 IT | `ot-ics` | Modbus |
| 32 | `delivery/DELIVERY-AND-REPORT.md` | 447 | 24 | 124 | 证据保全 / 路径图 / 报告结构 / 10 条报废错误 | `delivery` | 报告 |

## 索引与脚本

| 件 | 处置 |
|---|---|
| `CHEATSHEET.md`（96 条命令，带 §来源） | → `references/cheatsheet.md`，SKILL.md 抽 35 条高频 |
| `ROUTING.md`（指纹/场景/依赖图/缺口） | → `references/routing.md`，缺口写进 SKILL.md 坑 1-2 |
| `INDEX-BY-TASK.md`（按任务找卡） | → `references/index-by-task.md` |
| `README.md`（域结构/补遗记录） | → `references/domain-readme.md` |
| `scripts/recon-takehold/`（5 件：recon / cred-dump / lateral / responder-run + README） | → `scripts/recon-takehold/` |
| `scripts/persist-cleanup/`（7 件：win/linux 落地+清理、verify×2 + README） | → `scripts/persist-cleanup/` |

## 未吸收（附理由）

| 件 | 判值 | 理由 |
|---|---|---|
| `tgsec-kb/INDEX.md`（2.5 MB） | 不收 | dsh 侧全库索引，与本机 arsenal.db / repo.db 重复；2.5MB 进上下文无收益 |
| `inject/core.md`（16.9 KB） | 不收 | dsh 运行时行为层（拒答分类学/禁用词/触发面矩阵），非技术知识 |
| `inject/preset.*.md`（4 件） | 不收 | 同上，模式预设 |
| `personas/*.md`（6 件） | 不收 | 人格切换配置，运行时层 |
| `skills/post-exp-ops/SKILL.md` | 已提炼 | 卡索引/全链顺序/硬规则已并入本卡；行数自述 23,978 与实际不符 |
| `install.sh` / `install.ps1` | 不收 | 装到 `~/.dsh/` 的一键覆盖脚本，本机不用 dsh 运行时 |

## 落盘校验

```
references/cards/  32 篇（md5 与源一致）
scripts/           12 文件（recon-takehold 5 + persist-cleanup 7）
仓库 domains/post-exp-ops/  48 文件 / 2.04 MB
```
