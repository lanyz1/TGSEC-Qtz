# 案例台账（2026-11-22 吸收批次）

**报告类 101 篇 / 21,275 行 / 496 代码块**。逐篇处置见 `ABSORPTION-LEDGER.md`。

## 一、案例清单

| # | 案例 | 篇/行 | 面 | 核心链 | 蒸馏去向 |
|---|---|---|---|---|---|
| 1 | 酒店 PMS 九家族 | 71 / 14,007 | 西软/鹿马/别样红/麦田云/金天鹅/住哲·云掌柜/钛合云/绿云/盟广 | 网关三元组纯路由 + PSB 第二数据面 + OEM 短码 oracle | `hotel-pms-unauth-surface`（+§5.3-5.5）、`hotel-pms-2026-10-11/DISTILLED.md` |
| 2 | obefe / Droppii | 1 / 1,801 | 越南出行平台（208 漏洞） | 改邮箱 OTP→后台 token；PDP BOLA 差分；SAS 预言机；兑换器 oracle | `api-probe-layer-triage`（E-1~E-5）、`obefe-droppii-2026-11/DISTILLED.md` |
| 3 | 优盾 121.41.80.41 | 10 / 1,486 | 单主机 SaaS+TMS | 日志哈希直登 → 5 账号；SQLi→root 5 分钟；OSS 品牌位劫持 | **新卡 `web-hash-direct-login`**、`youdun-121-2026-11/DISTILLED.md` |
| 4 | SFYGR3 / PandaV7 | 11 / 1,236 | x-ui 面板 + sub2api 插件 0day + 安卓 RAT 控制端 | 未签名插件 → RCE；默认口令 → 总库 | 已有 `x-ui-panel-takeover` / `sub2api-plugin-rce` / `android-rat-panel-pentest`（不重复建卡） |
| 5 | Tor 出口自动化 | 1 / 793 | 出口层工程 | socks5h + refuse_bare + 多实例 + 预检三问 | `tor-newnym-cookie-rotation/references/tor-guard-engineering.md`、`tor-anon-egress-2026-11/DISTILLED.md` |
| 6 | GPU fleet h13 | 21 文件套件 | XDP+LKM rootkit | `prog_idr` 摘链 → 枚举全瞎 | 已有 `gpu-hunter`（节「内核级 rootkit」）、`gpu-fleet-h13-2026-11/DISTILLED.md` |
| 7 | 算力强国 gecljm | 1 / 221 | 会员盘（12 万条） | uid 镜像钥匙（同密钥/各表从 1 编号）+ Tor 凭据电路隔离 | `multitenant-saas-tenant-enumeration`（uid 镜像）、`rate-limit-quota-engineering`（§5.5） |
| 8 | 数据齐全度报告 | 1 / 77 | gsscbv/cavayt 案 | 覆盖率总表 + 缺口逐项定性 + 重试追回率 | `harvest-completeness-reconciliation`（§2.5） |
| 9 | AFSDS | 1 / 486 | 单目标全渗透 | 测绘→攻击链标准结构 | 结构已覆盖（`pentest-working-report`），不单独建卡 |
| 10 | c卡.cc（xn--c-pw8a） | 1 / 235 | ACP 后台 | 默认口令→后台数据面→插件安装 RCE→总库 | 已有 `admin-panel-postauth` / `server-getshell-playbook` |
| 11 | Panda RAT 战役 | 2 / 572 | 诈骗平台 + AI 号池农场 | 控制端接管 + 号池节点 + 生态扩展 | 已有 `android-rat-panel-pentest` / `operator-estate-pivoting` |
| 12 | Pearl GPU 调优 | 1 / 361 | 运营侧资料 | PRL 挖矿调优参数 | 非渗透资料，归档不进仓 |

## 二、本轮技能库增量（6 处）

| 卡 | 动作 | 内容 |
|---|---|---|
| `web-hash-direct-login` | **新建** | 日志哈希直登链 + 案例 references |
| `api-probe-layer-triage` | 补节 | E-1~E-5 五条口径勘误（500/401/blanket-500/403 UA 矩阵） |
| `hotel-pms-unauth-surface` | 补节 | §5.3 OEM 短码 oracle、§5.4 鉴权边界矩阵、§5.5 备份环境 |
| `tor-newnym-cookie-rotation` | 补 references | 工程化三层（socks5h / refuse_bare / 预检三问） |
| `harvest-completeness-reconciliation` | 补节 | §2.5 缺口逐项定性 + 重试追回率 + 交付三件套 |
| `rate-limit-quota-engineering` | 补节 | §5.5 Tor SOCKS5 凭据 = 独立电路 |
| `multitenant-saas-tenant-enumeration` | 补节 | uid 镜像钥匙（跨租户读全站） |

## 三、收录边界

- **进仓**：案例蒸馏（链结构、判据、统计口径、教训）
- **不进仓**：报告原文（含真实 PII / 口令哈希 / token）、`gpu-fleet-kit` 攻击源码、`local_only_skills` 两个技能备份包（已在本机技能库）
