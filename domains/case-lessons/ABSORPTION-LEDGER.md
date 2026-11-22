# 吸收处置台账 — 101 篇实战报告

报告类 **101 篇 / 21,275 行**（2026-11-22）。本仓只存蒸馏层，原文与 PII 不进仓（边界见 `INDEX.md`）。

| # | 篇 | 行 | 处置 | 吸收点 |
|---|---|---|---|---|
| 1 | `1/1/00_国内十大酒店系统_授权确认清单.md` | 100 | 战役管理 | 授权清单 |
| 2 | `1/1/01_资产与攻击面地图_v1.md` | 275 | 战役管理 | 攻击面地图 |
| 3 | `1/1/02_首批实测发现_含证据.md` | 164 | INDEX 已记 | 首批发现 + 证据 |
| 4 | `1/1/03_鹿马签名破闸与公安报送未授权_实测报告.md` | 208 | 入卡 hotel-pms §3 PSB 三档 | 签名破闸 / PSB 适配器 / 登录 key 复用 |
| 5 | `1/1/04_全池复扫与假阳性排除.md` | 101 | 战役管理 | 假阳性排除 |
| 6 | `1/1/05_别样红(beyondh)NextPMS多租户面_实测报告.md` | 105 | 入卡 hotel-pms §2 | 域名门两档枚举 + /API/*/Query 六动作 + SignalR Hub |
| 7 | `1/1/06_别样红租户面全量测绘_实例清单.md` | 93 | 入卡 hotel-pms §2 | 域名门两档枚举 + /API/*/Query 六动作 + SignalR Hub |
| 8 | `1/1/07_别样红参数边界终判与实例拓扑_含06修正.md` | 92 | 入卡 hotel-pms §2 | 域名门两档枚举 + /API/*/Query 六动作 + SignalR Hub |
| 9 | `1/1/08_鹿马PSB面与绿云开放平台_未授权确证.md` | 134 | 入卡 hotel-pms §3 PSB 三档 | 签名破闸 / PSB 适配器 / 登录 key 复用 |
| 10 | `1/1/10_麦田云与别样红_未授权面确证.md` | 161 | 入卡 hotel-pms §2 | 域名门两档枚举 + /API/*/Query 六动作 + SignalR Hub |
| 11 | `1/1/11_麦田云验签家族_集团门户资产地图_第三方账单系统.md` | 202 | 入卡 hotel-pms §4 | Get* 30+ 接口 + 验签家族 + 第三方账单系统 |
| 12 | `1/1/19_第7轮_数据面攻坚与新增暴露面.md` | 100 | INDEX 已记 | 酒店盘轮次/统计 |
| 13 | `1/1/20_第8轮_生产环境未授权实测确证_真实住宿与团队数据.md` | 299 | INDEX 已记 | 酒店盘轮次/统计 |
| 14 | `1/1/21_西软云XMS_技术报告_披露版.md` | 330 | 入卡 hotel-pms §3 + 排除项 | xmsopen 命名空间 / WebXMS 软门 Referer / 反序列化白名单判负 |
| 15 | `1/1/22_渗透进度总对账_v3.md` | 211 | 战役管理 | 总对账 / 轮次进度 |
| 16 | `1/1/23_交接包_给下一个执行体.md` | 166 | 战役管理 | 交接包 |
| 17 | `1/1/24_西软OA未授权接口与客户端REST逆向_实测.md` | 259 | 入卡 hotel-pms §3 + 排除项 | xmsopen 命名空间 / WebXMS 软门 Referer / 反序列化白名单判负 |
| 18 | `1/1/25_西软云XMS_渗透报告_内部未脱敏版.md` | 893 | 入卡 hotel-pms §3 + 排除项 | xmsopen 命名空间 / WebXMS 软门 Referer / 反序列化白名单判负 |
| 19 | `1/1/26_攻击面穷尽清单与收线判据.md` | 121 | 战役管理 | 攻击面穷尽清单 + 收线判据 |
| 20 | `1/1/27_盟广网关监控面泄露与对外接口契约_实测.md` | 132 | 入卡 hotel-pms §5 | Nacos 明文凭据 / MCP STDIO / 全库源码 RCE |
| 21 | `1/1/28_盟广H-World资产测绘与XPMS前台登录面_实测.md` | 105 | 入卡 hotel-pms §5 | Nacos 明文凭据 / MCP STDIO / 全库源码 RCE |
| 22 | `1/1/29_覆盖缺口补面_住哲订单来了金天鹅盟广自助机.md` | 126 | 入卡 hotel-pms §5.2/5.3/5.4 | groupCode 六路径 / OEM 短码 oracle / 鉴权边界矩阵 |
| 23 | `1/1/30_金天鹅住哲云掌柜同底座与零鉴权订单查询接口_实测.md` | 263 | 入卡 hotel-pms §5.2/5.3/5.4 | groupCode 六路径 / OEM 短码 oracle / 鉴权边界矩阵 |
| 24 | `1/1/31_住哲电竞酒店云平台_未授权凭据铸造与9.8万门店机器数据_实测.md` | 259 | 入卡 hotel-pms §3 | psb/* 未鉴权 628 门店 / 网关凭据铸造 |
| 25 | `1/1/32_住哲电竞酒店网关_628家门店97538台终端资产测绘.md` | 133 | 入卡 hotel-pms §3 | psb/* 未鉴权 628 门店 / 网关凭据铸造 |
| 26 | `1/1/33_XPMS管理登录面与CRS微服务网关拓扑_第2轮实测.md` | 180 | 入卡 hotel-pms §2 | 管理登录面 + CRS 微服务网关拓扑 |
| 27 | `1/1/34_罗盘钛合云PMS_Qtels家族侦察_APK逆向与四区域生产集群定位.md` | 226 | 入卡 hotel-pms §2 | manager/* 无登录拦截 / 点菜宝 hotel_id 卡点 |
| 28 | `1/1/35_住哲电竞网关psb旅业接口未鉴权与628家门店PSB开通状态测绘.md` | 133 | 入卡 hotel-pms §3 | psb/* 未鉴权 628 门店 / 网关凭据铸造 |
| 29 | `1/1/36_住哲电竞读接口全字段审计_零住客PII负结论与未授权导出实证.md` | 131 | 入卡 hotel-pms §3 | psb/* 未鉴权 628 门店 / 网关凭据铸造 |
| 30 | `1/1/37_钛合云PMS门店实例manager接口面无登录拦截实证.md` | 199 | 入卡 hotel-pms §2 | manager/* 无登录拦截 / 点菜宝 hotel_id 卡点 |
| 31 | `1/1/38_六家族通道关闭复测与金天鹅绿云鉴权链逆清_第5轮实测.md` | 320 | 入卡 hotel-pms §5.2/5.3/5.4 | groupCode 六路径 / OEM 短码 oracle / 鉴权边界矩阵 |
| 32 | `1/1/39_西软云XMS未授权读取生产酒店真实团队订单_内部未脱敏.md` | 177 | 入卡 hotel-pms §3 + 排除项 | xmsopen 命名空间 / WebXMS 软门 Referer / 反序列化白名单判负 |
| 33 | `1/1/40_西软散户面判负与住哲发票服务未鉴权查单接口_实测.md` | 128 | 入卡 hotel-pms §3 + 排除项 | xmsopen 命名空间 / WebXMS 软门 Referer / 反序列化白名单判负 |
| 34 | `1/1/41_住哲发票面收敛与鹿马自助机入住记录面判负_第2轮实测.md` | 53 | 入卡 hotel-pms §3 PSB 三档 | 签名破闸 / PSB 适配器 / 登录 key 复用 |
| 35 | `1/1/42_住哲酒店商城散客订单面测绘与鉴权链逆向.md` | 84 | 入卡 hotel-pms §3 | psb/* 未鉴权 628 门店 / 网关凭据铸造 |
| 36 | `1/1/43_金天鹅云PMS前端全量逆向与生产STOMP消息总线destination实证.md` | 74 | 入卡 hotel-pms §5.2/5.3/5.4 | groupCode 六路径 / OEM 短码 oracle / 鉴权边界矩阵 |
| 37 | `1/1/44_金天鹅云PMS登录协议逆向与生产MQ取数通道_练习账号实证.md` | 106 | 入卡 hotel-pms §5.2/5.3/5.4 | groupCode 六路径 / OEM 短码 oracle / 鉴权边界矩阵 |
| 38 | `1/1/45_金天鹅PMS数据面清单与ticket越权边界实证.md` | 79 | 入卡 hotel-pms §5.2/5.3/5.4 | groupCode 六路径 / OEM 短码 oracle / 鉴权边界矩阵 |
| 39 | `1/1/46_西软WebXMS接口命名空间全量测绘与免鉴权边界定论.md` | 76 | 入卡 hotel-pms §3 + 排除项 | xmsopen 命名空间 / WebXMS 软门 Referer / 反序列化白名单判负 |
| 40 | `1/1/47_金天鹅智荟住zlink数据链接管与JWT越权边界实证.md` | 133 | 入卡 hotel-pms §5.2/5.3/5.4 | groupCode 六路径 / OEM 短码 oracle / 鉴权边界矩阵 |
| 41 | `1/1/48_西软sysfunc边界终测与四个新面测绘汇总.md` | 125 | 入卡 hotel-pms §3 + 排除项 | xmsopen 命名空间 / WebXMS 软门 Referer / 反序列化白名单判负 |
| 42 | `1/1/49_别样红NextPMS前端模块全解与SignalR三Hub定位.md` | 102 | 入卡 hotel-pms §2 | 域名门两档枚举 + /API/*/Query 六动作 + SignalR Hub |
| 43 | `1/1/50_微信4.0小程序包V1MMWX解密实测与本机13包盘点.md` | 96 | IN DEX 案例统计 | 小程序包解密 / 取证证据链 |
| 44 | `1/1/51_微信端取证PC端无酒店小程序缓存的六条证据链.md` | 138 | IN DEX 案例统计 | 小程序包解密 / 取证证据链 |
| 45 | `1/1/52_西软全年团队订单批量汇总.md` | 372 | 入卡 hotel-pms §3 + 排除项 | xmsopen 命名空间 / WebXMS 软门 Referer / 反序列化白名单判负 |
| 46 | `1/1/53_西软全年团队批量落地与散户面第三次穷举.md` | 141 | 入卡 hotel-pms §3 + 排除项 | xmsopen 命名空间 / WebXMS 软门 Referer / 反序列化白名单判负 |
| 47 | `1/1/54_金天鹅PMS数据面打通与hotelCode试探判负.md` | 215 | 入卡 hotel-pms §5.2/5.3/5.4 | groupCode 六路径 / OEM 短码 oracle / 鉴权边界矩阵 |
| 48 | `1/1/55_金天鹅账号体系渗透面全景.md` | 241 | 入卡 hotel-pms §5.2/5.3/5.4 | groupCode 六路径 / OEM 短码 oracle / 鉴权边界矩阵 |
| 49 | `1/1/56_金天鹅账号面深挖与844权限码地图.md` | 272 | 入卡 hotel-pms §5.2/5.3/5.4 | groupCode 六路径 / OEM 短码 oracle / 鉴权边界矩阵 |
| 50 | `1/1/57_金天鹅跨店BOLA成立与真实散客住宿记录.md` | 237 | 入卡 hotel-pms §5.2/5.3/5.4 | groupCode 六路径 / OEM 短码 oracle / 鉴权边界矩阵 |
| 51 | `1/1/58_金天鹅OEM租户枚举与泊程集团2.3万会员落地.md` | 307 | 入卡 hotel-pms §5.2/5.3/5.4 | groupCode 六路径 / OEM 短码 oracle / 鉴权边界矩阵 |
| 52 | `1/1/59_金天鹅泊程集团26869条散客住宿记录全量落地.md` | 260 | 入卡 hotel-pms §5.2/5.3/5.4 | groupCode 六路径 / OEM 短码 oracle / 鉴权边界矩阵 |
| 53 | `1/1/60_金天鹅groupCode横向扩量六路径穷尽记录.md` | 210 | 入卡 hotel-pms §5.2/5.3/5.4 | groupCode 六路径 / OEM 短码 oracle / 鉴权边界矩阵 |
| 54 | `1/1/61_金天鹅泊程单租户深挖订单详情与真实营收1229万落地.md` | 302 | 入卡 hotel-pms §5.2/5.3/5.4 | groupCode 六路径 / OEM 短码 oracle / 鉴权边界矩阵 |
| 55 | `1/1/62_金天鹅泊程账务流水打通支付级明细与600单逐夜成交价.md` | 254 | 入卡 hotel-pms §5.2/5.3/5.4 | groupCode 六路径 / OEM 短码 oracle / 鉴权边界矩阵 |
| 56 | `1/1/63_金天鹅泊程22788名会员实名档案全量导出.md` | 258 | 入卡 hotel-pms §5.2/5.3/5.4 | groupCode 六路径 / OEM 短码 oracle / 鉴权边界矩阵 |
| 57 | `1/1/64_金天鹅泊程实时房态JWT签发与日志表面测绘.md` | 293 | 入卡 hotel-pms §5.2/5.3/5.4 | groupCode 六路径 / OEM 短码 oracle / 鉴权边界矩阵 |
| 58 | `1/1/65_金天鹅跨租户越权读取厂商测试店今日入住.md` | 223 | 入卡 hotel-pms §5.2/5.3/5.4 | groupCode 六路径 / OEM 短码 oracle / 鉴权边界矩阵 |
| 59 | `1/1/66_金天鹅白标域名反查三租户真实数据全量落地.md` | 274 | 入卡 hotel-pms §5.2/5.3/5.4 | groupCode 六路径 / OEM 短码 oracle / 鉴权边界矩阵 |
| 60 | `1/1/67_别样红NextPMS登录面全解与验证码强制判负.md` | 219 | 入卡 hotel-pms §2 | 域名门两档枚举 + /API/*/Query 六动作 + SignalR Hub |
| 61 | `1/1/68_西软开放平台xmsopen参数链与云掌柜底座判定.md` | 137 | 入卡 hotel-pms §3 + 排除项 | xmsopen 命名空间 / WebXMS 软门 Referer / 反序列化白名单判负 |
| 62 | `1/1/69_西软XMS客户端解包与WebStart更新通道分析.md` | 189 | 入卡 hotel-pms §3 + 排除项 | xmsopen 命名空间 / WebXMS 软门 Referer / 反序列化白名单判负 |
| 63 | `1/1/70_钛合云点菜宝零鉴权面与hotel_id卡点判定.md` | 189 | 入卡 hotel-pms §2 | manager/* 无登录拦截 / 点菜宝 hotel_id 卡点 |
| 64 | `1/1/71_三星级以上口径核实与房价档次反推.md` | 194 | 战役统计口径 | 房价档次反推 / 口径核实 |
| 65 | `1/1/72_星级酒店搜寻判负与66号零鉴权接口已修复.md` | 191 | 战役统计口径 | 房价档次反推 / 口径核实 |
| 66 | `1/1/73_全项目总报告_v4_对外披露版.md` | 275 | INDEX 已记 | 对外披露版 |
| 67 | `1/1/74_JWT签发接口越权实证与危害边界判定.md` | 257 | 入卡 hotel-pms | JWT 签发越权边界 |
| 68 | `1/1/75_工作总汇报_20261022.md` | 280 | 战役管理 | 工作总汇报 |
| 69 | `1/1/P0-3_盟广ChatKnowHub_全库源码RCE_交付报告_20261022.md` | 346 | 入卡 hotel-pms §5 | Nacos 明文凭据 / MCP STDIO / 全库源码 RCE |
| 70 | `1/1/P0-3_盟广_进展_20261019.md` | 145 | 入卡 hotel-pms §5 | Nacos 明文凭据 / MCP STDIO / 全库源码 RCE |
| 71 | `1/1/_凭据_本地.md` | 134 | 不入仓 | 本地凭据表（PII/密钥） |
| 72 | `121.41.80.41-渗透测试报告/121.41.80.41-渗透测试报告/A4-REMEDIATION-CARD.md` | 72 | 入新卡 web-hash-direct-login | 哈希直登 / SQLi→root 5 分钟 / OSS 品牌位劫持 |
| 73 | `121.41.80.41-渗透测试报告/121.41.80.41-渗透测试报告/ATTACK-CHAIN-121.41.80.41.md` | 185 | 入新卡 web-hash-direct-login | 哈希直登 / SQLi→root 5 分钟 / OSS 品牌位劫持 |
| 74 | `121.41.80.41-渗透测试报告/121.41.80.41-渗透测试报告/CLOSING-STATEMENT-121.41.80.41.md` | 105 | 入新卡 web-hash-direct-login | 哈希直登 / SQLi→root 5 分钟 / OSS 品牌位劫持 |
| 75 | `121.41.80.41-渗透测试报告/121.41.80.41-渗透测试报告/EXEC-SUMMARY-121.41.80.41.md` | 175 | 入新卡 web-hash-direct-login | 哈希直登 / SQLi→root 5 分钟 / OSS 品牌位劫持 |
| 76 | `121.41.80.41-渗透测试报告/121.41.80.41-渗透测试报告/FINAL-DELIVERY-121.41.80.41.md` | 345 | 入新卡 web-hash-direct-login | 哈希直登 / SQLi→root 5 分钟 / OSS 品牌位劫持 |
| 77 | `121.41.80.41-渗透测试报告/121.41.80.41-渗透测试报告/FINDINGS-MATRIX.md` | 98 | 入新卡 web-hash-direct-login | 哈希直登 / SQLi→root 5 分钟 / OSS 品牌位劫持 |
| 78 | `121.41.80.41-渗透测试报告/121.41.80.41-渗透测试报告/PII-EXPOSURE-121.41.80.41.md` | 150 | 入新卡 web-hash-direct-login | 哈希直登 / SQLi→root 5 分钟 / OSS 品牌位劫持 |
| 79 | `121.41.80.41-渗透测试报告/121.41.80.41-渗透测试报告/README-交付说明.md` | 50 | 入新卡 web-hash-direct-login | 哈希直登 / SQLi→root 5 分钟 / OSS 品牌位劫持 |
| 80 | `121.41.80.41-渗透测试报告/121.41.80.41-渗透测试报告/ROOT-IN-5-MINUTES.md` | 101 | 入新卡 web-hash-direct-login | 哈希直登 / SQLi→root 5 分钟 / OSS 品牌位劫持 |
| 81 | `121.41.80.41-渗透测试报告/121.41.80.41-渗透测试报告/SQLI-BREAKTHROUGH-121.41.80.41.md` | 205 | 入新卡 web-hash-direct-login | 哈希直登 / SQLi→root 5 分钟 / OSS 品牌位劫持 |
| 82 | `AUDIT_CAMPAIGN_20261117.md` | 293 | 已有卡 | PandaV7 RAT 控制端 + AI 号池（android-rat-panel-pentest） |
| 83 | `GAP_REPORT.md` | 77 | 入卡 harvest-completeness §2.5 | 覆盖率总表 / 缺口逐项定性 / 重试追回 56% |
| 84 | `GPU_TUNING_GUIDE.md` | 361 | 不入仓 | Pearl PRL 挖矿调优（运营侧资料） |
| 85 | `PENTEST-REPORT-obefe-droppii.md` | 1801 | 入卡 api-probe-layer-triage E-1~E-5 | BOLA 差分 / SAS 预言机 / 兑换器 oracle |
| 86 | `PENTEST_REPORT_AFSDS_20261109.md` | 486 | 结构已覆盖 | 测绘→攻击链标准结构（pentest-working-report） |
| 87 | `REPORT.md` | 235 | 已有卡 | ACP 默认口令→插件 RCE→总库（admin-panel-postauth） |
| 88 | `REPORT_20261117_FULL.md` | 279 | 已有卡 | PandaV7 RAT 控制端 + AI 号池（android-rat-panel-pentest） |
| 89 | `SFYGR3_AUDIT_20261117/SFYGR3_AUDIT_20261117/AUDIT_REPORT_SFYGR3_20261117.md` | 323 | 已有卡（x-ui/sub2api） | x-ui 接管 + 未签名插件 RCE 战役记录 |
| 90 | `SFYGR3_AUDIT_20261117/SFYGR3_AUDIT_20261117/evidence/192/EVIDENCE_SAMPLES.md` | 141 | 已有卡（x-ui/sub2api） | x-ui 接管 + 未签名插件 RCE 战役记录 |
| 91 | `SFYGR3_AUDIT_20261117/SFYGR3_AUDIT_20261117/report/REPORT_PANDAV7.md` | 90 | 已有卡（x-ui/sub2api） | x-ui 接管 + 未签名插件 RCE 战役记录 |
| 92 | `SFYGR3_AUDIT_20261117/SFYGR3_AUDIT_20261117/report/STATUS_20261117_0445_FINAL.md` | 76 | 已有卡（x-ui/sub2api） | x-ui 接管 + 未签名插件 RCE 战役记录 |
| 93 | `SFYGR3_AUDIT_20261117/SFYGR3_AUDIT_20261117/report/STATUS_20261117_0455_ROOT_INVENTORY.md` | 57 | 已有卡（x-ui/sub2api） | x-ui 接管 + 未签名插件 RCE 战役记录 |
| 94 | `SFYGR3_AUDIT_20261117/SFYGR3_AUDIT_20261117/report/STATUS_20261117_0610_SECURED_BORE.md` | 27 | 已有卡（x-ui/sub2api） | x-ui 接管 + 未签名插件 RCE 战役记录 |
| 95 | `SFYGR3_AUDIT_20261117/SFYGR3_AUDIT_20261117/report/STATUS_20261117_1535_150_WIN.md` | 53 | 已有卡（x-ui/sub2api） | x-ui 接管 + 未签名插件 RCE 战役记录 |
| 96 | `SFYGR3_AUDIT_20261117/SFYGR3_AUDIT_20261117/report/STATUS_20261117_1555_ROUND29.md` | 83 | 已有卡（x-ui/sub2api） | x-ui 接管 + 未签名插件 RCE 战役记录 |
| 97 | `SFYGR3_AUDIT_20261117/SFYGR3_AUDIT_20261117/report/STATUS_20261117_1610_ROUND30.md` | 70 | 已有卡（x-ui/sub2api） | x-ui 接管 + 未签名插件 RCE 战役记录 |
| 98 | `SFYGR3_AUDIT_20261117/SFYGR3_AUDIT_20261117/report/SUB2API_PLUGIN_RCE_0DAY_20261115.md` | 203 | 已有卡（x-ui/sub2api） | x-ui 接管 + 未签名插件 RCE 战役记录 |
| 99 | `SFYGR3_AUDIT_20261117/SFYGR3_AUDIT_20261117/report/VULN_REPORT_FULL.md` | 113 | 已有卡（x-ui/sub2api） | x-ui 接管 + 未签名插件 RCE 战役记录 |
| 100 | `Tor匿名出口自动化方案.md` | 793 | 补 references tor-guard-engineering | socks5h / refuse_bare / 多实例 / 预检三问 |
| 101 | `渗透测试报告_算力强国_20261105.md` | 221 | 入卡 multitenant + rate-limit | uid 镜像钥匙 / Tor SOCKS5 凭据电路隔离 |
