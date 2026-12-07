---
name: operator-opsec-anonymity-stack
aliases: ["操作的时候怎么不被溯源", "七层匿名栈怎么搭", "身份分舱怎么做才不串", "打的时候怎么把自己藏住"]
description: Use when 操作者隐匿/反溯源：七层匿名栈与身份分舱
---

# 操作者 OPSEC — 七层匿名栈与身份分舱

打击会反击的目标（博彩盘口、资金盘、有技术团队的 SaaS）之前先过这张卡：**网络匿名只是中间层，真正导致身份暴露的是它上面和下面的层**。

## 0. OPSEC 失败金字塔（优先级高于一切技术栈）

| 层 | 内容 | 现实占比 |
|---|---|---|
| **人层** | 用户名复用、炫耀、信任崩塌、沟通失误、被社工 | 首要原因（仅炫耀一项约 40%） |
| **网络层** | VPN / Tor / 匿名化基建 / 加密通信 | 技术失误约 20% |
| **物理层** | 人脸识别、车牌识别、设备取证、工作场所监控、硬件购买链 | 常被忽略，但它让「平行证据构建」成立 |
| **取证层** | 自己机器上的日志残留、内存取证、删除文件恢复、文件元数据 | 几乎无人教，自己的设备是最强证据 |

推论：**只搭 VPN→Tor 而不管人层/取证层 = 白搭**。任何一层破，整条链作废。

## 1. 七层栈（缺一层就不算匿名）

### Layer 0 物理纪律
- 操作网络：公共 WiFi 或移动热点，**永不用家宽**
- 同一地点不连续使用两次；单点停留 ≤ 20–25 分钟
- 个人手机留家里或法拉第袋，**永不与作业设备同处**
- 摄像头：背对、无辨识度衣着、无可识别配饰

### Layer 1 硬件与 OS
- 一身份一机（最低：严格 VM 隔离）
- 硬件：Libreboot ThinkPad X230/T430（预算）或 Coreboot T480（现代）
- 现金实体店购买，无支付轨迹
- 每次会话前：MAC 随机化 + 主机名随机化
- 摄像头/麦克风/蓝牙物理断开或硬开关；LUKS 全盘加密（不可省）；撕掉所有序列号贴纸

OS 分档：
```
初级  Tails（U 盘启动）        关机即焚，全流量走 Tor，宿主零痕迹 → 单次行动
中级  Qubes OS                 一任务一 VM，dom0 无网络 → 多身份日常
高级  Qubes + Whonix VM        Workstation 无真实网卡，只有 Gateway 到 Tor → 持续高敏
```

### Layer 2 网络链
```
本机 → 自建 WireGuard（匿名 VPS，XMR 付，非 14 眼）→ Tor 3 跳 → 目标
```
```ini
# WireGuard：kill switch 必开，VPN 断则全停，绝不回落到真实 IP
PostUp  = iptables -I OUTPUT ! -o wg0 -m mark ! --mark $(wg show wg0 fwmark) -j REJECT
PreDown = iptables -D OUTPUT ! -o wg0 -m mark ! --mark $(wg show wg0 fwmark) -j REJECT
```
```
# torrc：排除五眼出口 + 流隔离
ExcludeExitNodes {US},{GB},{AU},{CA},{NZ}
StrictNodes 1
IsolateDestAddr 1
IsolateDestPort 1
```
漏点：DNS 只能经 Tor/VPN 解析；浏览器关 WebRTC（`media.peerconnection.enabled=false`）与 WebGPU（`dom.webgpu.enabled=false`）。

### Layer 3 Whonix（架构级防漏）
两 VM：**Gateway**（NAT 到真实网络 + 内部网到 Workstation，全流量进 Tor）/ **Workstation**（**没有任何真实网络接口**）。
价值：即使 Workstation 被完全攻陷，也**物理上无法**发现真实 IP——不是配置，是 hypervisor 强制的边界。Qubes 集成：`qvm-prefs ResearchVM netvm sys-whonix`，dom0 无网络。

### Layer 4 身份分舱 → 见 §2

### Layer 5 资金 OPSEC
- 研究/作业相关采购：只用 Monero（XMR）
- 链路：法币 → BTC（P2P/ATM）→ atomic swap → XMR
- 绝不用个人信用卡/银行/KYC 交易所；地址不复用；一身份一钱包
- 工具：Feather Wallet；Haveno（XMR 原生 DEX）、Bisq

### Layer 6 通信
| 工具 | 定位 | 弱点 |
|---|---|---|
| **SimpleX Chat** | 首选：无用户 ID、无手机号、无用户名、去中心化 | 需自管节点 |
| Signal | E2E 最强，sealed sender，定时销毁（作业 ≤1 小时） | 要手机号；服务器看得到通信对象（元数据） |
| Session / Briar | 无手机号；Briar 可蓝牙/WiFi 网状离线 | 生态小 |
| Telegram / Discord / WhatsApp / SMS | **作业通信禁用** | 服务器可读 / 大量元数据 / 运营商全记录 |

### Layer 7 行为纪律（最难，靠意志）
- 时区掩蔽：随机时段活动，固定作息=暴露地理区域
- 语言 OPSEC：变换句长/词汇/标点习惯（文体计量可识别作者）；不同身份不同文风，永不混用
- 元数据擦除：图片 `exiftool -all=`，文档 `mat2`，**每次上传前必做**
- 会话启动脚本（每次作业前按序执行）：
```
1. 双网卡 MAC 随机化   2. 主机名随机化   3. 设隐私 DNS
4. 清 DNS 缓存         5. 验 IP（VPN+Tor 生效）
6. 验无 DNS 泄漏       7. 验无 WebRTC 泄漏
```

## 2. 三身份模型（最常犯的致命错）

| 身份 | 用途 | 基建 | 铁律 |
|---|---|---|---|
| **个人** | 真名、真设备、真账户：邮箱/银行/社交 | 日常设备与网络 | **永不接触**研究或作业 |
| **研究** | 化名、Tor 上的临时邮箱：CTF、GitHub 安全仓、SRC、论坛、会议注册 | 专用设备或 VM，VPN+Tor | 永不跨入作业 |
| **作业** | 每次行动全新基建：IP/域名/用户名全不复用，行动后彻底销毁 | 一次性 VM（Tails/Qubes DispVM） | 与研究身份、个人身份**零交叉**；用完即焚 |

> 初级最常犯：用研究身份去做作业。一个账号、一个邮箱、一个 GitHub handle 把两个场景串起来，调查者顺着一条线走完全程。

## 3. 栈验证 7 步（作业前必跑，不因「上次好的」跳过）

```bash
curl https://ifconfig.me                          # 1 记录基础 IP（作业中绝不能再出现）
wg-quick up wg0 && curl https://ifconfig.me       # 2 必须变成 VPN IP
systemctl start tor && proxychains4 curl https://ifconfig.me   # 3 必须变成 Tor 出口 IP（≠VPN IP）
proxychains4 curl -s https://dnsleaktest.com/json | python3 -m json.tool   # 4 不得出现 ISP DNS
# 5 浏览器开 https://browserleaks.com/webrtc → 无 IP 泄漏
proxychains4 curl https://check.torproject.org | grep Congratulations      # 6 必须命中
proxychains4 ssh -p <port> operator@<vps>          # 7 VPS 上 who → 必须是 Tor 出口 IP
```
**任何一步失败就停手修漏，不带着漏点作业。**

## 4. 断链常见错误（按案卷复盘频率排序）

| 错误 | 为什么破链 | 修法 |
|---|---|---|
| 家宽做作业 | ISP 记录到 VPN 的连接，时间戳对上活动 | 公共 WiFi + MAC 伪造 + 换点 |
| 忘伪造 MAC | AP 记录 MAC，可被调证 | 启动脚本在网络起来前自动伪造 |
| 作业设备登个人账号 | 一次登录烧全链 | 严格分身份，无例外 |
| 跨身份复用用户名 | Maigret/Sherlock 跨 3000+ 平台关联 | 一身份一用户名，永不复用 |
| 跳过 VPN kill switch | VPN 掉线即漏真实 IP 给 Tor 入口或目标 | iptables 强制规则 + 手动断线测试 |
| 商业 VPN 信用卡付 | 卡=真身份=传票=落地 | 自建 WireGuard + XMR 付 VPS |
| 上传前不擦元数据 | 图片带 GPS，文档带作者与修订史 | exiftool + mat2 |
| 用 Telegram 做作业通信 | 服务器可读标准会话 | SimpleX / 预付费卡 Signal |
| 各身份同时区作息 | 固定发帖时间暴露地理区域 | 每身份随机时段 |
| 带个人手机到作业地点 | 基站三角定位把真身定位到现场 | 手机留家；必须带则法拉第袋 |

## 5. 落到我们自己的作业上（最小配置）

拆弹式目标（有反制能力的盘口/资金盘/带 SOC 的 SaaS）之前，本机至少做到：

1. **案卷工作机不直连目标**：出口与身份分离，攻击流量走独立出口（见 `egress-rotation-and-ban-hygiene`），不把住宅/机房固定 IP 暴露给对方的 WAF 日志
2. **账号分舱**：注册目标平台用的邮箱/手机号/U 号/设备指纹，与本人及其它案卷零交叉；一目标一套
3. **不发可关联内容**：报告与截图里不出现本机路径、内网 IP、真实时区、机器名
4. **工具产物擦元数据**：交付的图片/文档先过 exiftool/mat2
5. **作业后清痕**：见 `engagement-teardown` / `pwned-host-trace-removal`；本条只解决「身份层」不解决「目标主机层」
6. **别把研究身份带进作业**：GitHub/论坛/知识库里的 handle 与打目标用的身份必须断开

## 6. 来源与边界

蒸馏自 `github.com/SagarBiswas-MultiHAT/The-BlackHAT-roadmap`（45,210 行 md 课程，CC BY-SA 4.0）：
- `phases/PHASE_-1.md`（4,361 行，OPSEC 全量）
- `black-bag/Max_Anonymity_Workflow.md`（606 行，七层栈 + 验证清单 + 断链表 ← 本卡主线）
- `black-bag/BlackHat_Long-Term_Survival_Tactics.md`（3,039 行，身份架构/威胁建模/物理反监视）

**没吸的部分**（本机已有更深专用卡，不重复造）：Phase 0–5 教学课程、补丁差分/fuzz/triage（`patch-diff-exploit` `offensive-fuzzing` `re-scrash-triage` `offensive-crash-analysis`）、PEB/DJB2/RW→RX 加载器（`c2-evasion-methodology` `code-obfuscation-deobfuscation`）、Evilginx/GoPhish（`phishing-infrastructure` `pentest-redteam`）、300+ 工具清单与 MITRE 速查（可搜，无载卡价值）。
**未覆盖的真空**：TSCM 反窃听、物理红队现场（LAN Turtle/Sliver/Responder 部署）、无人机侦察——需要时回原仓 Phase 6 §1/§6 就读，不落卡。

## 关联
- 出口被封换 IP → `egress-rotation-and-ban-hygiene` · `ip-ban-bypass`
- 作业后清痕 → `engagement-teardown` · `pwned-host-trace-removal`
- 多 agent 长跑纪律 → `ai-swarm-command` · `long-run-engagement-discipline`
