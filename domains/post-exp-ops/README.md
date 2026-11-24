# post-exp-ops · 渗透全链条实战域

**37 张卡 / 32,529 行 / 2.3 MB**。原库只在"破门"上厚（0day-exploits 313 产品、web-injection 1518 条 SQLi），凭据 0 条、横向 0 条、持久化 20%、反取证 0 条。本域补的是两端：**自己挖洞** + **进门之后**。

## 本域结构（全 43 张）

| 子目录 | 卡 | 行数 | 覆盖 |
|---|---|---|---|
| `vuln-hunting/` | VULN-HUNTING-METHODOLOGY.md | 597 | 五级漏斗测绘 · 11 类输入点 · 12 行危险汇点 · 五语言危险函数 · 污点分析（semgrep/CodeQL）· **补丁对比 CVE→PoC 8 步** · AFL++/libFuzzer · 崩溃分诊 · 可利用性判断 |
| `identity-entry/` | IDENTITY-ATTACK-ENTRY.md | 497 | 12 种邮箱模式 · kerbrute/o365creeper 枚举 · 30+ 默认口令 · **密码喷洒并发公式** · 撞库 · hydra/medusa/patator · hashcat 13 模式 · 会话固定 · JWT/OAuth/SAML/2FA/重置链 · 凭据复用 7 级 · Evilginx2 |
| `supply-chain/` | SUPPLY-CHAIN-ATTACKS.md | 496 | 依赖混淆抢注 · Typosquatting · 4 种恶意包载荷 · **GitHub Actions `pull_request_target`** · GitLab CI 注入 · Jenkins（9 条 CVE）· 构建缓存投毒 · **更新劫持（Electron/扩展/私有源）** · 签名绕过 5 点 · 外包入口 |
| `edge-social/` | EDGE-AND-SOCIAL.md | 1,056 | CitrixBleed 完整 PoC · 19781 · Ivanti 46805+21887 · FortiGate 13379·42475 · F5 1388·46747 · ASA 3187 · PAN-OS 3400 · **Exchange ProxyLogon/ProxyShell + EWP→DCSync** · Evilginx2 + phishlet · 社工四剧本 · BadUSB/RFID/无线 |
| `web-advanced/` | WEB-ADVANCED-TECHNIQUES.md | 2,298 | 请求走私（CL.TE/TE.CL/TE.TE/H2 + raw socket 脚本）· 缓存投毒（14 unkeyed 头/12 后缀/6 家 CDN 规则）· 原型链（11 条 RCE 链）· 竞态（单包多请求）· 逻辑越权 12 变体 · JWT 6/OAuth 6/SAML XSW1-8 · 36 行检测表 · 26 行指纹表 |
| `credential-lateral/` | CREDENTIAL-LATERAL-MANUAL.md | 1,508 | lsass 四法 · SAM/SECURITY/SYSTEM · DPAPI · cmdkey/vault · 浏览器/FileZilla/Xshell · 令牌窃取 · DCSync · NTDS · Kerberoast · AS-REP · GPP · LAPS · 委派 · ADCS · **五种横向** · RDP 劫持 · DCOM · PTH/PTT · Linux shadow · hashcat 43 处 |
| `ssh-attack/` | SSH-ATTACKS.md | 550 | **46 手法**：banner 指纹 11 型 · 锁定策略探测（`MaxAuthTries`/fail2ban）· hydra/medusa/patator/nxc 四工具 · **20 条 SSH 弱口令表** · 私钥泄露 6 落点 · ssh2john + hashcat `22931/22951/22941/22911` · key 复用批量 · `authorized_keys` 反查 · RSA-1024 分解/共享素数 · 配置错误 9 项（`AuthorizedKeysCommand`/`ForceCommand`/`GatewayPorts`/X11/`ProxyCommand`/sshd_config 12 指令）· 5 个 CVE（regreSSHion 含利用门槛）· `-L/-R/-D/-w` 矩阵 + sshuttle · SSH 持久化 5 路 · auth.log 字段表 · fail2ban 绕过 · **10 行决策表** |
| `ad-chain/` | AD-ATTACK-CHAIN.md | 769 | 侦察 6（BH 5 条 Cypher）· Kerberos 5 · 委派 4 · ACL 5（六权限 + 4 链）· **ADCS ESC1-8 全** · 域控 6（DCSync/NTDS 三通道/AdminSDHolder/SID History/DCShadow/Skeleton）· 横向 5 · 16 行检测表 · **3 条完整路径** |
| `cloud-container/` | CLOUD-CONTAINER-OPS.md | 1,554 | IMDS 四云 · AWS 提权 10 路径 + 持久化 6 · Azure/Entra · K8s **8 种逃逸** + 5 种持久化 · 镜像与 CI-CD · Serverless · 审计字段对照 |
| `ot-ics/` | OT-ICS-OPS.md | 487 | tcpdump 按功能码字节偏移抓包 · Zeek/Malcolm · **-sT/-sS 打死 PLC 四类机理** · **Modbus 读写 + DNP3 自拼链路帧（CRC 0xA6BC）+ snap7 plc_stop** · Profinet DCP · OPC UA · HMI 出厂口令 · OT→IT · 五级影响 · 厂商表 + 真 CVE · 3 条 Suricata 规则 |
| `persistence/` | PERSISTENCE-WIN-LINUX.md | 600 | Windows 用户层 8：Run/RunOnce · 启动文件夹 · Winlogon · AppInit · IFEO · COM · 屏保 · 文件关联 |
| `persistence/` | PERSISTENCE-WIN-KERNEL.md | 493 | 服务层 5 · 内核 4（驱动/BYOVD 3 样本/回调/bootkit 3 项目）· 其他 4 · 跨平台 3 · 16 行检测表 + Sysmon 配置 |
| `persistence/` | PERSISTENCE-LINUX.md | 496 | **Linux 12 种**：cron · systemd · ld.so.preload（完整 so 源码）· PAM · SSH 四路 · 内核模块（完整 .ko）· rc.local · shell 注入 5 落点 · xinetd · RPATH · udev · MOTD |
| `kernel-exploit/` | KERNEL-EXPLOIT.md | 593 | 值不值得打三笔账 · Win 入口 4（SeLoadDriver/设备 DACL/IOCTL fuzz/UAF 识别）· **6 个 CVE 全利用**（2024-21338 appid / 2023-29360 mskssrv / 2022-37969 CLFS / 2021-1732 win32k / 2020-0796 LPE / PrintNightmare 本地）· **BYOVD 三样本 + kdu + 关 PPL dump lsass** · Linux 7 CVE（DirtyPipe/PwnKit/Baron/DirtyCOW/overlayfs×2/eBPF）· KASLR/SMEP/SMAP 绕过 · 泄露源 · PatchGuard/HVCI · **Win 10 条 + Linux 8 条决策表** |
| `c2-covert/` | C2-COVERT-CHANNELS.md | 1,483 | Sliver/Havoc/CS profile · DNS/ICMP/chisel/frp/wstunnel/DoH · **域前置 + 6 CDN 表** · Telegram/Gist/Discord/S3 队列 · ligolo-ng 全流程 · JA3 伪装 · SysWhispers3/unhooking/ETW · LOLBAS 6 条 |
| `anti-forensics/` | ANTI-FORENSICS-MANUAL.md | 910 | Win 日志/Prefetch/Amcache/SRUM/USN/$MFT 双时间戳/RecentDocs/PSReadLine · Linux auth.log/wtmp/auditd/journal · 网络 JA3 · **30 项清场清单** · **10 项不可清除项** · 伪造误导 |
| `exfil-impact/` | EXFIL-AND-IMPACT.md | 794 | 三平台 + 四类库定位 · P0-P4 优先级 · 打包分卷 · **10 条通道**（命令+带宽+可检性）· DLP 6 层 + NDR 7 项 · 勒索/DoS/供应链"证明型"· 证据链 7 要素 · 1GB 四档耗时 |

合计 **14,224 行 / 880 KB / 291+ 手法 / 677 代码块 / 581 检测表行**。

## 全链顺序

```
① 挖洞找入口   vuln-hunting · web-advanced · edge-social · supply-chain
② 拿账号       identity-entry
③ 立足/④提权横向  credential-lateral
⑤ 域/云/OT     ad-chain · cloud-container · ot-ics
⑥ 驻留         persistence ×3
⑦ 隐蔽回连     c2-covert
⑧ 达成         exfil-impact
⑨ 清场         anti-forensics
```

## 怎么用

```bash
grep -i '<关键词>' ~/.dsh/tgsec-kb/INDEX.md                  # 含 385 行章节目录
grep -rl '<关键词>' ~/.dsh/tgsec-kb/domains/post-exp-ops/   # 11→14 个文件，0.07 秒
```

## 与原有域的关系

| 问题 | 去哪 |
|---|---|
| 怎么打进去（产品/CVE） | `domains/0day-exploits/` + `domains/web-injection/` + `domains/web-attack/` |
| 怎么自己挖一个 | `domains/post-exp-ops/vuln-hunting/` |
| 进去之后怎么走 | **本域其余卡** |
| 方法论与流程 | `domains/redteam-framework/` |

## 补遗（第 15-18 张卡）

| 子目录 | 卡 | 行数 | 覆盖 |
|---|---|---|---|
| `counter-ops/` | COUNTER-OPS.md | 550 | EDR 指纹（13 行进程/驱动表 + `fltmc` Altitude + CodeIntegrity ELAM）· 蜜罐三数判据 · 绕过矩阵（Defender AMSI/ETW · CrowdStrike 避 CRT · SentinelOne 拆 Storyline · 国产重编译）· 七信号判定 · T+0→T+24h 处置 · 弃守五条 · SOC 节奏 · 靶场vs实网 10 行对照 |
| `engineering/` | ENGINEERING-OPS.md | 499 | 八张 SQLite 台账表 DDL · 四因子评分（域控 78.7 / 跳板 61.9 实算）· 1000→10 六级漏斗 · nxc 批量与速率公式 · 七阶段时间盒 · 三条流水线 · 复盘模板 · handoff |
| `memory-shell/` | MEMORY-SHELL.md | 913 | Java 七种（Filter/Servlet/Listener/Spring/Valve/Wrapper/Agent 完整类+注册代码）· 冰蝎/哥斯拉 + 流量特征 · .NET 三条路 · PHP 四条（`zend_execute_ex` 扩展全源码 + OPcache 投毒）· Node/Python · 检测（jcmd/arthas/actuator/MAT）· 判据：`FilterDef.getFilterClass()` ≠ 实例类名 |
| `delivery/` | DELIVERY-AND-REPORT.md | 446 | 证据保全（头部块模板 + `ev` 封装器 + 哈希链 + RFC3161 + 可复现归档）· 4 张 mermaid 路径图 · 报告结构（三段摘要 + 九字段发现清单）· 复现脚本 + 7 种检测语句 · 时间线脚本 · 三类交付差异 · 10 条报废级错误 |

**最终：37 张卡 / 32,529 行 / 1.1 MB**

## 第二轮补遗（第 19-22 张）

| 子目录 | 卡 | 行数 | 覆盖 |
|---|---|---|---|
| `internal-protocol/` | INTERNAL-PROTOCOL-ATTACKS.md | 641 | LLMNR/NBT-NS/mDNS/WPAD 投毒（Responder 真实参数）· **ADIDNS 默认 ACL 与 `*` 全域毒化** · mitm6 + DHCPv6 · **ntlmrelayx 中继到 SMB/LDAP/ADCS-ESC8/MSSQL** · 五种强制认证（PetitPotam/printerbug/DFSCoerce/ShadowCoerce/Coercer）· WebDAV `@80` · krbrelayx · 11 个工具 star 实测 · 15 行检测表 · 3 条完整链 |
| `osint-people/` | OSINT-PEOPLE.md | 589 | theHarvester/amass/ENScan_GO（天眼查企查查）· OpenCorporates officers · **12 种邮箱模式 + linkedin2username/CrossLinked** · sherlock/maigret · **holehe/GHunt/mosint** · HIBP/DeHashed/COMB · pyalex/scholarly/Google Patents · Gravatar pHash 扩散 · Neo4j 关系图谱 · **名单→邮箱→选角打分表** · 58 行工具表（110 处 GitHub 链接） |
| `voip-print-iot/` | VOIP-PRINT-IOT.md | 550 | **SIP**：svmap/svwar/svcrack（`-t` 限速）· sipdump+sipcrack+hashcat -m 11400 · SIPp 泛洪 · REGISTER 劫持 · AMI Originate · FreeSWITCH CVE · TFTP option 66 · **打印机**：PRET pjl/ps/pcl + `FSUPLOAD`/`FSDOWNLOAD` · 打印任务窃取 · Scan-to-SMB 凭据 · **IoT**：RTSP 路径表 · ONVIF · 大华 CVE-2021-36260 · MQTT `#` 订阅 · CoAP/UPnP · NVR getConfig · 38 行工具表 |
| `hardware-firmware/` | HARDWARE-FIRMWARE.md | 491 | SPI flash（`flashrom -p ch341a_spi`）· `binwalk -Me` / EMBA / FACT · squashfs/jffs2 改包 · **UEFI**：UEFITool / chipsec 写保护与 Secure Boot / DXE 植入点 / CosmicStrand·BlackLotus·ESPecter / flashrom 刷写 · **BMC/IPMI**：`ipmitool` 默认凭据 + 加账号 + SOL + cipher 0 绕过 · PCIe DMA（PCILeech）· UART/JTAG（JTAGulator + OpenOCD）· U-Boot 交互 |

**最终：37 张卡 / 32,529 行 / 1.3 MB**

## 第三轮补遗（第 23-28 张 · 手法级真空）

| 子目录 | 卡 | 行数 | 覆盖 |
|---|---|---|---|
| `database-attack/` | DATABASE-ATTACKS.md | 596 | MySQL（UDF/OUTFILE/general_log 写马/skip-grant）· MSSQL（xp_cmdshell/CLR/OLE/IMPERSONATE/linked server/xp_dirtree 抓 NTLM）· PG（**COPY PROGRAM**/lo_import/plpython/uuid）· Oracle（DBMS_JAVA/UTL_FILE/USER$ hash/TNS）· **Redis 四路（写 SSH/webshell/crontab + 主从复制 RCE）** · Mongo/ES（CVE-2014-3120/2015-1427）/Memcached/CouchDB/Cassandra · 32 行检测表 |
| `ai-llm-attack/` | AI-LLM-ATTACKS.md | 600 | 12 句式直注 + 模板 token 伪造（`<|im_start|>`/`[INST]`）· 间接注入（白字/PDF 白字层/代码注释/文件名）· **RAG 投毒**（Chroma/Qdrant upsert）· 多模态（PIL 低对比度/EXIF/SVG/ffmpeg -30dB）· 越狱 3 模板 + 8 编码 + 同形字 + Tag 区 · **GCG 对抗后缀**（`experiments.evaluate` 真参数）· **Agent：MCP 描述投毒 / 返回值注入 / confused deputy / 成本攻击 $432/min** · 训练数据后门 · 蒸馏采样 · logits 反推 · pickle/auto_map/chat_template 供应链 · 系统提示泄露 10 变体 · Ollama `/api/create` 持久化系统提示 · 向量库五家 dump + vec2text 反演 · garak/PyRIT/promptfoo |
| `mobile-attack/` | MOBILE-ATTACKS.md | 599 | 恶意 APK 最小结构 + apksigner 重签 · 无障碍服务/设备管理器/悬浮窗授权引导 · 权限组合（`RECEIVE_SMS` 拦验证码）· 前台服务/双进程保活 · **证书固定绕过**（frida-multiple-unpinning/objection）· Root/模拟器检测绕过 · `/data/data` 提取 + Keystore · **组件劫持**（`adb am start`）· WebView `addJavascriptInterface` RCE · Deeplink 劫持 · iOS 侧载（企业证书/描述文件/MDM）· 越狱检测绕过 · keychain dump · 移动端 MITM 环境搭建 |
| `protocol-attack/` | PROTOCOL-ATTACKS.md | 751 | **HTTP/2 Rapid Reset**（CVE-2023-44487）+ HPACK 炸弹 + H2.CL/TE · QUIC 0-RTT 重放 · **gRPC 反射枚举 + grpcurl** · **WebSocket CSWSH** · MQTT `#` 订阅/`$SYS` · AMQP guest/guest + 15672 · CoAP · **LDAP 注入 8 变体 + 匿名绑定** · SMTP/IMAP 注入 · RADIUS 弱加密 + **802.1X EAP 降级 + hostapd-wpe** |
| `virtualization-escape/` | VIRTUALIZATION-ESCAPE.md | 544 | 六类逃逸入口 · **VMware backdoor I/O port 0x5658 探测 C 代码** + vmtoolsd 插件注入 + vmdk/qcow2 离线改盘 + ESXi/vCenter 7 个 CVE · Hyper-V vmswitch/KVP/vmcompute · VBox `/dev/vboxuser` + 共享文件夹软链 · **KVM：VENOM `outb 0x3f5` 复现 / SLiRP ip_reass / 9p 软链写宿主 / 8 QMP `migrate "exec:sh"` / vsock CID 2** · 云侧信道 Mastik · 14 行工具表 |
| `crypto-attack/` | CRYPTO-ATTACKS.md | 548 | **ECB oracle / CBC 字节翻转 / CBC Padding Oracle（padbuster 4 命令 + 手写脚本含 0x01 假阳复核）** · CTR nonce 重用 · **长度扩展（hashpump/hash_extender）** · MD5 碰撞 · **TLS 降级（POODLE/FREAK/LOGJAM + testssl 输出行）** · CRIME/BREACH · 弱随机/硬编码密钥 · **HMAC 时序攻击** · RSA 小指数/共模/Wiener + **ECDSA nonce 重用恢复私钥** · 14 类业务缺陷 + 14 个嗅探点 |

**累计：37 张卡 / 32,529 行 / 1.6 MB**

## 第四轮补遗（第 29-31 张 · 最后三类空白）

| 子目录 | 卡 | 行数 | 覆盖 |
|---|---|---|---|
| `client-app-attack/` | CLIENT-APP-ATTACKS.md | 591 | **Electron**：asar 解包重打包 · `nodeIntegration:true` → 渲染进程 `require('child_process')` RCE · `contextIsolation:false` 的 preload 滥用 · 自定义协议注入 · **浏览器扩展**：CRX 解包/ID 固定（`key` 字段）/`externally_connectable` 劫持/`<all_urls>` 权限滥用 · **Office**：VBA `Document_Open`/远程模板 `attachedTemplate`/DDE/XLM/`.xll` · **PDF**：`/OpenAction`/`/AA`/`/JavaScript`/`/Launch` + qpdf/peepdf 构造 · LNK 结构 · ISO/IMG 绕 MOTW · MSI 自定义动作 · SFX · 34 类客户端凭据路径表 |
| `rf-wireless/` | RF-WIRELESS.md | 540 | **17 行 SDR 硬件对比表**（RTL-SDR/HackRF/LimeSDR/BladeRF/USRP/Flipper/Proxmark3）· 433 OOK（URH 解调 + 滚动码判据）· LoRa JoinAccept（`openssl aes-128-ecb` 自证）· **Zigbee KillerBee + Touchlink 拆网** · Z-Wave S0 全 `0xAA` 解出 Network Key（Python 块）· **BLE `btlejack -c` 劫持** · **GPS 欺骗全链**（星历 → `gps-sdr-sim` → `hackrf_transfer -f 1575420000` + HDOP/C/N0 识破）· **WPA3 分水岭**（transition 走 PMKID / SAE-only 只能 dragondrain）· WPS PixieDust · `hostapd-mana` 完整 conf · `hostapd-wpe`→asleap · **srsRAN 4G + Attach Reject #15 降级** · osmocom-bb 2G · `hf mf autopwn` 克隆 · 50 行工具表 |
| `legacy-platform/` | LEGACY-PLATFORM.md | 491 | **z/OS**：3270 指纹 · IBMUSER/SYS1 默认账号 · `RLIST SURROGAT`/`TESTAUTH`/APF 库写入/SYSPROC 劫持四板斧 · **内联 JCL 提权** · CECI `READNEXT` 拖库 + `SPOOLOPEN` 外带 · FTP `quote site filetype=jes` · **IBM i**：5250 + QSECOFR 15 组默认口令 · `CALL QSYS2.QCMDEXC` · jt400 CommandCall + 6 条侦察 SQL · `WRKLNK`/`CPYTOSTMF` + FTP `QUOTE RCMD` · **COBOL** 9 类缺陷 · **EBCDIC cp037 转码抓凭据** · MQ 1414 `MCAUSER('mqm')` 后门 · 医疗 DICOM/Orthanc/dcm4chee · SAP 默认密钥 · 工业 XP/2003 三条 msf 链 |

**累计：37 张卡 / 32,529 行 / 1.8 MB**

## 第五轮：可执行化改造（脚本 + 路由表）

32 张卡里的 1,420 个代码块（bash 832 / PowerShell 143 / bat 62 / python 60）已抽成可运行包：

| 目录/文件 | 内容 | 行数 |
|---|---|---|
| `scripts/recon-takehold/recon.sh` | 五级漏斗流水线（subfinder→httpx→naabu→whatweb→ffuf），缺工具自动跳过，`--dry-run` | — |
| `scripts/recon-takehold/cred-dump.ps1` | Windows 凭据提取（Lsass/SAM/DPAPI 分组开关，前置权限检查，`-WhatIf`） | — |
| `scripts/recon-takehold/lateral.ps1` | 横向五法封装（wmiexec/psexec/smbexec/winrm/atexec，支持 hash） | — |
| `scripts/recon-takehold/responder-run.sh` | Responder 投毒 + ntlmrelayx 中继，限时自动停 | — |
| `scripts/persist-cleanup/win-persist.ps1` | 6 种植入（Run/Winlogon/IFEO/Schtask/WMI/Service），默认 dry-run，`-List`/`-Remove` 按 tag 管理 | — |
| `scripts/persist-cleanup/linux-persist.sh` | 5 种落点（cron/systemd/bashrc/ssh-key/ldpreload），默认 dry-run | — |
| `scripts/persist-cleanup/cleanup-win.ps1` | 清场（EventLog/Prefetch/Amcache/SRUM/USN/Persist），逐项开关 | — |
| `scripts/persist-cleanup/cleanup-linux.sh` | 清场（logs/history/tmp/persist） | — |
| `scripts/persist-cleanup/verify.sh` / `verify.ps1` | 持久化自检（列出不属于基线的项） | — |
| **`ROUTING.md`** | **目标指纹 → 卡 → 小节**（40+ 行）+ 8 个场景全链 + 依赖图 + 15 条"卡在哪→看哪张" | **254** |
| **`CHEATSHEET.md`** | 按阶段 80+ 条最常用命令，每条注明来源卡与小节 | **152** |
| **`INDEX-BY-TASK.md`** | 按"我要做什么"组织的任务索引 | **282** |

**脚本全部语法校验通过**：bash `-n` 5/5 OK，PowerShell Parser 5/5 OK（并补了 UTF-8 BOM）。

**累计：32 张卡 + 9 个脚本 + 3 张索引表 / 24,500+ 行**

## 第六轮补遗（第 33-34 张 · 全库审计出的最硬空白）

审计方法：全库 grep 具体手法命中的文件数。结果 `内核提权 23 文件`、`反沙箱 28 文件`、`鱼叉 7`、`BadUSB 17`、`水坑 22`、`域前置 28` —— 六个薄弱点，其余都厚（ETW 3,895 / shellcode 555 / 横向 458 / GPO 426 / AMSI 225 / ADCS 197）。

| 子目录 | 卡 | 行数 | 覆盖 |
|---|---|---|---|
| `kernel-exploit/` | KERNEL-EXPLOIT.md | 595 | **Windows**：CVE-2024-21338（appid.sys，IOCTL 0x22A018 + 完整 C harness）、29360、37969（CLFS）、1732（win32k）、SMBGhost 本地面、PrintNightmare 本地变体 · **BYOVD 全链**（RTCore64/gdrv/wsftprm + kdu 六用法 + 关 PPL → dump lsass）· **Linux**：Dirty Pipe、PwnKit、Baron Samedit、Dirty COW、overlayfs 2021-3493/2023-0386、eBPF 2021-3490 · KASLR/SMEP/SMAP 绕过 · PatchGuard/HVCI 拦截 · 10+8 条决策表 · **18 个真 CVE** |
| `anti-sandbox/` | ANTI-SANDBOX.md | 549 | 环境指纹（CPU/内存/MAC 前缀/沙箱进程/主机名/启动时间）· 交互检测（鼠标/窗口/空闲/分辨率）· **延迟触发**（`NtDelayExecution`、`GetTickCount` vs `QueryPerformanceCounter` 识别时间加速、多次运行计数）· 网络规避（**Any.Run/Joe/CAPE 出口 IP 段**、域龄、GeoIP、DNS 伪造）· 反调试（DR0-DR7 硬件断点、`rdtsc` 时序）· 分阶段载荷 · **speakeasy 自测 + 15 项检查表** |

**最终：37 张卡 / 32,529 行 / 2.2 MB**

## 第七轮补遗（第 35-37 张 · 「拿第一把钥匙」这条链）

审计方法：按"拿高价值权限"的六类产物逐个 grep —— webshell / ssh / 源码 / key / 用户信息 / 凭据 / 进内网。

| 手法 | 补前命中 | 判断 |
|---|---|---|
| webshell 免杀 | **4** | 真空，上传后被杀是最高频失败点 |
| SSH 配置错误 | **0** | 真空 |
| SSH 爆破 | 5 | 极薄 |
| 备份下载 | 9 | 薄 |
| .git 泄露 | 15 | 薄 |

| 子目录 | 卡 | 行数 | 覆盖 |
|---|---|---|---|
| `webshell-evasion/` | WEBSHELL-EVASION.md | 597 | 被杀原因对照表 · **PHP 8 项**（变量函数 / gzinflate+rot13 / 5 类回调 / 参数名派生 / `.user.ini` + `auto_prepend_file` 图片马 / 5 个可用样本）· **JSP/JSPX**（反射与 ProcessBuilder 双 exec / JSPX 无 `<%` / `defineClass` + JDK17 `MethodHandles.Lookup` / BCEL 失效边界 8u251）· **ASPX**（内联 / `Assembly.Load` / `.ashx` 三条后缀路 / XSLT `msxsl:script`）· **流量层**（冰蝎五特征改法 / 哥斯拉 XOR_BASE64 等价实现 / **AES-256-GCM PHP+Python 成对** / XFF·Referer·`_ga` 三通道 / offset 分片）· 云 WAF 绕法 · `MpCmdRun -DisableRemediation` 自测 · 11 项工具 |
| `ssh-attack/` | SSH-ATTACKS.md | 550 | 46 手法：banner 11 型对照 · **先探 fail2ban 再定 bantime** · hydra 4 形态 + medusa/patator/nxc · **hashcat 22931/22951/22941/22911 模式对照**（错模式直接 Token length exception）· key 复用双层循环 · **9 项配置错误**（PermitRootLogin / AuthorizedKeysCommand 接管 / ForceCommand 绕过 / GatewayPorts / X11 / ProxyCommand / host key MITM）· **regreSSHion 门槛表**（版本 8.5p1–9.7p1 + glibc + 10k 并发 + 6–12h，判据是 sshd 崩溃不是回显）· libssh CVE-2018-10933 · sshuttle/-J/-R/-D · **硬判据：`Accepted publickey` 指纹不在 authorized_keys = 取钥被接管** |
| `source-leak/` | SOURCE-LEAK.md | 550 | 41 手法：`.git` 三探针 + git-dumper + **手工 walk（`objects/<2>/<38>` zlib 验真、`pad==0` 补 8）** · `.svn` 两世代（`wc.db` → `pristine`）· 备份后缀矩阵 + **255 条字典 + 前 40 条** · 20 项配置文件（`.env` / `wp-config` / `.aws` / `.npmrc` / CI）· `.idea/dataSources.xml` / `.vscode/sftp.json` · **12 条密钥正则 + 国内 LTAI/AKID** · trufflehog 只信 `Verified==true` · JS bundle / APK / Docker 层取 key · 8 条验活命令 · **判据：首字节 + 与首页 sha256 比对，不看状态码** |

**最终：37 张卡 / 32,529 行 / 2.3 MB**
