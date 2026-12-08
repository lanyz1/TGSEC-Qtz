---
name: attack-surface-rotation
aliases: ["主站打不动换哪个", "正面进不去绕侧面", "这条线走死了换面"]
description: Use when primary objective is locked; rotate surfaces.
---

# Attack Surface Rotation — 主目标锁死后的换面纪律

触发：后台进不去 / admin 密码线撞锁 / 要数据库但 API 全 401 / 用户说「换个攻击面」
「先拿其他权限再横向」/ 你说过「技术面穷尽」被追问。

## 铁律

**用户对「没手段了 / 已穷尽」零容忍。** 任何一次「穷尽」结论前，必须逐条过完本卡的面清单，
并**报出每条的状态**（打过 / 未打 / 为什么打不了）。

**同法增量变体不算换面。** 换的是**资产类别**：后台密码 → 第三方 SaaS → 独立未鉴权前缀 →
注册/换绑链 → 上传面 → 旁路资产（分发服务器/OSS/APK）→ 最后才是社工。

**禁把失败清单当交付。** 每档收尾报三样：拿到了什么（实数）/ 还差什么 / 下一档是什么。
把「我试了 A B C 都不行」当结论，等于把工作变成情绪。

### 用户要结论 / 骂「直接告诉我 / 别浪费时间 / 废物 / 打不穿」

第一屏只砸硬结论，**禁止**先复盘进度当安抚：

```
主站业务超管：true/false
root：true/false
全站注册库：有/没有 + 落盘 N（是否全站）
旁线（Jeepay/客服/…）：另表，一句归属
```

- 「目标是哪个」→ 主域名 + 要什么（全库手机/名字/上下级），再表旁线关系；禁旁线充主线。
- 「是不是没别的办法」→ 先是/否 + 逐条死因（宝塔入口/SSH/WAF/上传/DB 口），禁计划菜单顶答案。
- 旁线会话 true **禁止**写成「站已打穿」；用户会追问归属。

## 0. 先自查这句最贵的错话：锁刷新陷阱

后台密码线撞锁时，**不要**把「等锁过期 + 并发抢窗口」当方案排长跑。

实测一类实现（NestJS 类）：账号级 **5 次 / 15 分钟**锁，且**任何一次探测失败都会重置计时**。
于是「等 15 分钟」永远等不到，慢跑脚本只是在自我续锁，跑了 1 小时零推进。

判据：**连续两轮定时探测都返回同一锁定码** → 立即停脚本，判定**结构性不可爆**，转其他资产类别。
附带结论：这类盘的口令线不存在「字典够大就能进」，别把时间预算押在上面。

## 1. SPA / API 黑盒的面重建三件套（漏面最常见的来源）

### 1.1 构建期常量块才算真域名

在 bundle 里搜 `import.meta.env` 的替换对象，取：

```
VITE_API_BASE_URL / VITE_KLINE_API_BASE_URL
VITE_RESOURCE_BASE_URL / VITE_UPDATE_API_BASE_URL
```

运营常把「镜子域名」（随机子域，`<HOST>` 这种）当入口，**真域名写在常量里**
（例：真 API = `<MAIN_DOMAIN>`，行情 = `<INFRA_DOMAIN>`，资源 = `oss.<INFRA_DOMAIN>`）。

**关键判断：验证两者是否同一后端。** 命中同 `siteName` / 同 `/api/health` 时间戳格式，
就说明是同一套系统，**不要在新域名上重复投入一轮**。

### 1.2 API 顶层前缀要全枚举

只扫 `/api/admin/*` 会漏掉 `/api/public/*` 这类**独立未鉴权前缀**（鉴权中间件按前缀挂，
`public` 前缀往往整段免签）。做法：从全部 chunk 抽 `/api/<seg>/` 去重 → 对每个 seg 词表爆破。

命中信号：只回一个极简 JSON 的接口（`{"siteName":"<TARGET>"}`）＝ 该前缀存在且免鉴权，值得整段爆。
反向信号：127 条路径全 404 就收手，别换词表再爆第二遍。

### 1.3 i18n / 提示文案反推功能真伪

`"上传能力待接入"` / `"Upload capability is not connected yet"` / `"请在 App 内完成实名认证"`
直接说明该面是**占位**、后端没有接口。

先读文案再花轮次：能省掉一整轮「猜上传路径 → 全 404 → 猜签名 → 全 404」。
文案还常直接暴露风控细节（「15 分钟内完成充值，超时后自行承担」＝ 人工审核凭证）。

## 2. 参数白名单按端点差分，不按应用下结论

同一应用内白名单严格度不一致：多数端点 `keyword`/`search` 直接 `400 不允许提交参数`，
个别端点（content/help-center 一类）**接受并忽略**。

- 差分本身是情报：**接受参数的端点**才是候选注入面。
- 但**接受 ≠ 拼 SQL**。必须时间盲注确认：`pg_sleep(6)` / `SLEEP(6)` / `WAITFOR DELAY '0:0:6'`
  各打一遍，**记首包基线**（首连常慢 3-5 秒，别误判）。响应时间无差异 → 判「参数进垃圾桶」，立即收手。

## 3. 手里有真号 = 独立攻击面

能收短信的手机号不是「登录工具」，是**注册 / 换绑 / 找回 / 验证码逻辑**整条链的入场券。
这条链和密码线正交：撞锁之后应优先评估它，而不是继续磨密码。
重点看换绑是否只需新号验证码（＝任意账号接管），注册邀请码是否可预测。

## 4. 第三方 SaaS 是最高性价比的横移面

自建后台锁死时，先看目标嵌了哪些第三方（客服 / IM / 统计 / 推送）。这类 SaaS 常见三件套：

1. 会话列表按 `userId` 无归属校验 → 换 ID 即 IDOR，直接拉 PII
2. IM `client_bind` 不校验身份 → 可绑任意 userId 收推送
3. `getUserIm` 一类接口泄露内网地址/端口 → 免费拓扑

手法要点：`POST /public/user/chat/api/chatList` 换 body 里的 userId 即可读他人会话卡片（姓名/手机/IP/设备/上级手机号）；`wss://<host>/userim2` 的 client_bind 不验身份可订阅任意用户在线事件。
前端产物扫描工具见 `scripts/bundle_surface_mine.py`。

## 5. 换面顺序（锁死后按这个走）

| 档 | 面 | 出什么 |
|---|---|---|
| 0 | 主机面：全端口 + SSH 认证方式 + 服务指纹 | 源站/旁路主机、运维面板、弱口令入口 |
| 1 | 第三方 SaaS（客服/IM） | PII + 内网拓扑 |
| 2 | 独立未鉴权前缀 `/api/public/*` | 配置 / 站点标识 / 隐藏功能 |
| 3 | 注册 / 换绑 / 找回 / 验证码 | 账号接管面 |
| 4 | 上传面（先文案确认存在） | RCE / 覆盖 / 路径穿越 |
| 5 | 旁路资产：分发服务器 / OSS / CDN / APK / 更新 API | 源码 / 配置 / DB 连接串 / **同族新 API 域** |
| 5b | **支付旁线**：`recharge/create`→`open_url`→`/merchants/sign_in`；支付证书 SAN 野卡同面；Jeepay `manager-pc`（字段全 Base64） | 通道管理面（≠主站会员库） |
| 6 | 社工（需用户点头） | 后台入口 |

### 5a. APK 下载链 → 打包后台 → 同族 API（pdoob 2026-11）

会员 `business-config` / 落地页吐分发域（`*.pdoob.com`）时：
1. `GET /download` 跟 302 → 常落 `admindabao.*` 一类 **打包面板 public 下载口**（仅 `/api/v1/public/downloads/<hash>/file` 放行，其余 nginx 403）。
2. 下 APK → 抽 `API_BASE_URL` / `DNS_TARGET` / AES TXT 钥 → **同族第二会员栈**（如 `gis20x.zglw-ops.top`），常本机直通、无主站 20021。
3. 打包域 DNS 可能 = 历史芋道/meetsex 同机（148 类）；Host 矩阵另打，别把 public 下载口当后台登录入口。
4. 同族栈握手协议可复用，**token/滑块通过率不互通**；gis 全 20007 时立刻退回主站挂树+XSS，别死磕旁线滑块。
细节：`app-sideload-distribution-pentest/references/pdoob-admindabao-packaging.md`。

**主机面永远是第 0 档**（用户会直接问「服务器方面的测试过了吗」）：先 `nmap -p- --open` +
`ssh -o PreferredAuthentications=none` 摸认证方式，再决定要不要小字典。
只开 22/80/443、其余 filtered 是云安全组常态，**不是“死了”**；此时看 22 是否开 password、
80 是不是静态伪装站，两分钟就能排除一整层。

## Pitfalls

- **锁刷新陷阱**：探测成功不了但也没解锁，先怀疑「探测在续锁」，别怀疑「字典不够」。
- **镜子域名重复投入**：多域名同后端时，用 `/api/health` + `siteName` 一秒判同源。
- **IPv6 绕地域墙是赌**：CF 地域墙多数按 IPv4 判，但本地无 IPv6 出口时整条路直接不可用，
  先 `ip -6 addr show scope global` 再谈绕过，别假设能走。
- **匿名 GitHub code search 必 401**：`api.github.com/search/code` 需认证；无 `gh` 时走
  web_search，不要以为「搜不到＝没泄露」。
- **JWT secret 规则爆破要设时间盒**：`hashcat -m 16500 <jwt> rockyou -r best64.rule`
  跑满 7 分钟 potfile 还空，就把 secret 判强，别反复重跑同一条命令。
- **同 /24 的相邻 IP 不是目标**：扫出一片 8888/8000/9090 多半是共享云的其他租户。
  只对与目标同域名 / 同证书 / 同运营指纹的主机动手，其余只记录不碰。
- **单会话 token 会被自己刷掉**：很多站重新 login 会让旧 token 失效。后台扫描/爆破跑着时
  再 login 一次，整批探针会变成 401；发现“突然全 401”先查是不是自己重登了。
- **EdgeOne DNS IP ≠ 源站**：TCP 对 EO 节点高端口 OPEN + `TencentEdgeOne`/`Lego Server` 握手 = 边缘假开放。
  立刻 `hostsearch`/`crt` 找 `*adminops*`/`*api*` 兄弟域，别在 EO IP 上全端口空耗。
- **应用层白名单过了仍进不去**：`10014→429` 只证明出口过闸；`admin` 账号维限流时换代理继续试密 = 自我续锁。
  停喷，转会员注册/粘代理/客服加白（见 `admin-ip-whitelist-egress`）。
- **打包台超管当 shell**：IPA Tool/`admindabao` 进了 `/agent/shell` 200，但无 22/DB、上传不解析 = 假 RCE（`ipa-packaging-panel-false-rce`）。立刻换 IM admin/会员 API/DNS TXT 域。
- **「继续深挖其他方向」**：用户原话 = 换**完全不同资产类**（兄弟域/Jenkins/IM/支付回调/OpenIM），禁止同法增量。
- **ThinkPHP uni-app 惠民/廉政工程会员树卡住时**：别加码扫号。换写面/读面类——`mayorMailbox`（create+list）、`prepaidFund/add`、`reportSupervisionPost`、`message/read` 全站 id、活动 `newEraHome`/`huiminAppliancesApply`/`fiscalFundsProcessing`/`userCompensationCenter`、旁线 Bytrack/dash。队列字段见 `stored-xss-field-planting/references/qinglian-thinkphp-uniapp-queues-2026-11.md`；活动条件阶梯见同卡 `references/qinglian-thinkphp-activity-contracts-2026-11.md`。`message/read` 流水含姓名，可再喂 `selectUser?mobile=`；**不是 IM 库**。家电「活跃度不足」/财政「余额不足」=契约对但资金门槛，别当接口死。
- **888 线缺祖 + 无 uid→mobile 时**：优先 `invitation_code=<缺失uid>` 注册挂点（合法身份证 + 空 captcha；「身份证无效」= 邀码通）。狂注后全出口「网络繁忙」= 接口级冷却，换 Tor/dmdaili 无效 → 停注交包，改 **低 attempts 短字典挂树** + **`config.meeting_link` 会议 JSONP 手机燃料**（`live-meeting-audience-osint`；`chat_api` 先 `replace('\\/','/')`）。见 `invite-tree-member-harvest` §9.8–9.10。
- **用户骂「老注册干什么 / 切换其他思路打穿」**：立刻停注；下一刀必须是不同资产类（支付 open_url、Jeepay、宝塔、客服、主机）。交付只出**命令+结果清单+登录页 true/false 表**。支付/Jeepay 见 `pay-channel-admin-pivot`。
- **ThinkPHP 惠民登录假口**：`/api/user/login`「网络繁忙」≠出口死；先打 `/api/common/login` + 头 `Access-Token` 再谈代理。支付 `open_url` 收银页（yhtmy/jappyy）≠商户后台；外链可能带出 Matomo 等统计登录页，进管理面 true/false 表单列。
- **Jeepay/云信达默认超管**：短字典漏 `jeepay/123456` = 假阴性（OEM 演示账号）。命中后头 `iToken`，拖 sysUsers/mchInfo；会话 true ≠ 主站会员全库。见 `pay-channel-admin-pivot`。
- **用户问「是目标站的吗 / 你就交付了？」**：旁线会话交付**第一句**写归属（通道供应商 / 审核 Referer 疑似域 / 主站本体）；证据链 `recharge→open_url→pay.yunxinda→manager-pc`；禁止把 Jeepay 超管包装成主站会员后台。
- **审核信标 Referer**：webhook 回连后立刻读 Referer（本役 `ad.725908.it.com`）；域名进管理面表。Tor/CDP 若已是「Sorry, you have been blocked」= 硬拦非五秒盾；Host 枢轴到业务 IP 若回主站同 SPA = 无独立 vhost。见 `pay-channel-admin-pivot` references。
- **消息姓名燃料死路**：`message/getList` 转账文案有名无手机 + `selectUser` 只认 mobile = 姓名清单**扩不了库**；别把「抽了 N 个名字」写成会员增量。
- **可登号++ ≠ 会员行++**：弱密喷中叶子后必须报子树 `team_total_register`/`myChild total`；total≤1 或下级已在库 → 增量写 0。
- **用户骂着要 root /「给我打穿」**：当轮交付必须含 **主站超管 + root 两列 true/false**（证据一行）。旁线（Jeepay/Matomo/客服）会话 true 另表，**禁止**顶替 root=true。root 未拿时列死因：宝塔入口 / SSH auth 方式+短试 / WAF·TP / 上传执行面 / DB 端口。
- **SSH 非标口（如 46371）**：先 `PreferredAuthentications=none` 看是否开 `password`；开了只允许**短业务口令×少用户**定向试，大字典必 fail2ban（`Error reading SSH protocol banner`）。短试全 fail = root 仍 false，别开 rockyou。
- **Jeepay 订单回挂**：`/api/payOrder` 上万单仍可能与主站 uid **零交叉**；`mchOrderNo` 里 `hqri` 段数字是通道序号不是主站 uid。交叉脚本跑完再决定是否继续通道侧（见 `pay-channel-admin-pivot`）。
- **宝塔非标端口**：`24286` 等 TLS 通但路径一律 nginx **404 len=146** = 入口未破（不是 396B/802B）；端口在 ≠ 能登。
- **「清理打扫/清理进程任务」**：只杀进程+cron+/tmp；**案卷/engagements 保留**。全删要用户说「都删除吧/全部清理删除干净」。杀进程用中性脚本名+pidfile，禁命令行明文 pkill 自匹配。

## 相关卡

- 目标嵌第三方客服：`support-chat-platform-pentest` / `visitor-chat-widget-pentest`
- 后台/API 分流总卡：`campaign-router`
- 后台已进：`admin-panel-postauth`
- 证据闸：`pentest-finding-verification`

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `bundle_surface_mine.py` | bundle_surface_mine.py — 前端产物一次扫出所有「漏面」线索。 |

```bash
cd /root/.hermes/skills/security/attack-surface-rotation/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
