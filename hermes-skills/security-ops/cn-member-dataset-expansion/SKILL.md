---
name: cn-member-dataset-expansion
aliases: ["数据只出来一个团队", "想扩到全部团队数据", "只拿到种子那批人", "怎么把数据面扩开"]
description: "Use when a CN member dataset stops at the seed's team."
version: 1.0.0
tags: [pentest, member-api, team-feed, password-cohort, thinkphp, data-expansion]
---

# 会员盘数据面递归扩张（3 层上限 → 深层尾）

适用：中国白标会员/资金盘（ThinkPHP `/api/*` + `/adminapi/*`），已有种子账号，`/api/team/feed`（或同类 myTeam 接口）每个账号只回 3 层下线。目标是把名册从一条枝扩到深层尾，不把种子看到的几百条当全站。

## 0. 两个口径先分清

- **每账号 3 层 ≠ 平台 3 层。** `summary` 里 `tier1+tier2+tier3 == reg_total` 只证明"这个账号可见的 3 层加起来等于它自己的团队数"。边界成员（tier-1/2/3）自己的 feed 显示的是**它们下面**的 3 层 = 种子看不到的第 4-6 层。这是扩量的主通道。
- **口令按 cohort 分族。** 运营方批量建的早期号（连号 uid、nice 手机号 188xxxxxxxx）常用 `12345678`；后期批量灌进来的深层会员常用 `aa123456`。只测一族 = 整条支线漏掉。
- **「全站」的硬验收：用户自己注册的号必须在导出里。** 注册响应给 `data.user.id`；拿它和 CSV 的 uid 区间比对（`grep '<uid>' loot/all_members_final.csv`）。不在 = 这只是别人的枝，禁止说全站。平台量级用「最小真实 uid → 自己最新注册 uid」推（本类实测 5802300→5816456 ≈ 14,156 个注册），覆盖 % = 名册条数 ÷ 该区间。

## 1. 种子 → 首轮名册

1. 注册/接管代理号，`GET /api/team/feed?tab=team&page=N&per_page=60` 逐页拉 3 层，按 uid 去重落 CSV（`id,username,real_name,tier,balance,total_recharge,create_time`）。
2. `GET /api/team/summary` 记 `reg_total`/tier 计数，作为该枝的覆盖率分母（不是全站分母）。
3. 平台量级用 uid 段推（最小真实 uid → 自己注册时的 uid），标「推断」；不要拿自增 id 当注册数。

## 2. 口令族（按 cohort 分族，全部都要跑）

- 期权/早期投资人族：**`a123456`**、`aa123456`、`12345678`——实测 19 个期权投资人手机号里 `a123456` 命中 1 个，开出 129 人独立新枝。
- 早期代理/运营号族：`12345678`、`123456`、`666666`、`888888`、`998877`、`5201314`、手机后 6/8 位、全号。
- 深层批量会员族：**`aa123456`**、`Aa123456`、`aa12345678`、`admin888`、`123123`、`111111`、`000000`。
- 判据：同一口令在一批互不相关的号上连续命中 = 该 cohort 的批量默认口令，立刻把它提到剩余全部已注册号第一位重扫。
- 命中率随层数变化：tier-3 约 4-5%，深层尾（第 4-6 层）可到 30%+；命中率突然升高说明那批是同一时间批量创建。
- 限速键是 IP（登录 5-15 次/IP/15 分钟）。脚本必须吃起止下标并把游标落盘，进程被杀从断点续；不要每次重启重跑同一前缀。

## 3. 递归扩张（核心循环）

对边界层逐个登录 → dump 其 3 层 → 合并 → 把**新出现的会员**作为下一轮 worklist：

1. 先扫 tier-1（它的 3 层 = 种子第 2-4 层，团队最大）。
2. 再扫 tier-3（批量号最多，命中率最高）。
3. 每命中一个号，拉 `/api/team/feed` 全页，按 uid 并库；新增会员的手机号进队列。
4. 新会员再跑一遍口令族；team 为空或命中率 <1% 时这条枝到底。
5. BFS 终止条件：worklist 空，或新增会员全部已在库内。

实测一条 800 人的代理枝靠这条链再扩出 ~20% 的深层名册（859 → 1042）。

### 3.1 订单层 / 佣金层（和名册分开拉）

- `GET /api/team/feed?tab=orders&page=N&per_page=60`：该账号团队的投资订单，行内带 `member{id,username,...}` 与 `product{...}`，金额/份额/周期/起止时间齐全。`tab` 只认 `team` 与 `orders`，其他值回 `{"code":1,"msg":"参数错误"}`——不是接口坏了。
- **各代理枝的订单不相交**：两个代理号分别 `tab=orders` 拉到 940 与 432 笔，按 `order_no` 合并去重才 1019 笔。只拉一个代理 = 漏掉另一条枝的全部订单。逐代理登录、逐代理拉、最后合并。
- 订单行 `member.id` 回接名册补实名/手机，回接率可到 100%。
- `GET /api/member/vip_purchase_commission_list?page=N&per_page=60`：代理佣金流水（`from_member_id → to_member_id`、`level` 1/2/3、`amount`、`rate`、`ref_type=purchase`），资金画像第三层。
- `/api/wallet/recharges` 对后台调账的号常为空（`channel: admin`）——别把「无充值记录」当「没充钱」，真实入金看订单 + 收款账户 + 链上地址。

### 3.2 期权投资人 = 独立枝的种子（未鉴权订单接口泄露手机号）

- `GET /index.php/adminapi.Option/orders`（未鉴权，`Option` 控制器不调 AdminScope）返回订单列表，每行 **`username` = 完整手机号**；实测 85 条订单去重出 19 个期权投资人。
- 这些是根号下的早期号，团队与已接管代理枝**不相交**——逐个跑口令族，任一命中登录后 `team/feed` 全量拉，就能开出一条全新枝（实测 1 个号 → 129 人，全部不在原 1042 内）。
- **优先级：后台强口令爆破 18 小时级仍 0 命中时，回到本节找新种子，不要再扩字典**——一条新枝的产出（百人级名册+订单）高于 1 万次口令尝试。
- 同接口的 `positions`、`detail` 一并拉；订单行 `member.id` 回接名册补实名。

### 3.3 挂代理邀请码注册 = 反查上级链（会员端唯一能看见「上半棵树」的入口）

会员端不暴露上级，但**拿别人的邀请码注册时，新号自己的 relation 接口会吐出完整 path**：

1. 从名单/`invite/info` 拿到每个代理的 `inviteCode`。
2. 用该码注册一个新号（验证码走 OCR：ddddocr + cairosvg 把 SVG 转 PNG；`验证码错误` 重试 1-2 次即可，不是封号）。
3. 新号登录后 `POST /api/genTeamRelation/find` → `path` 形如 `root/agent/child`，**直接坐实该代理的父级**，补出会员端看不到的上半棵树。
4. 每个新号顺带把代理昵称里的中文名收进 supplemental 库——但**不得写进官方真名 CSV**（昵称不是实名）。

限流：注册按**出口 IP 限 5 个号**（`该 IP 已注册满 5 个账号`）。换出口继续；Tor `NEWNYM` 后要等 **8-12 秒**链路才真正换掉，2 秒内 `api.ipify.org` 往往还是旧出口——先打印 egress 验证再发注册请求，否则整批白撞上限。

### 3.4 分级团队接口（`POST /api/team/members`）：每行自带 realName，是名字的最富矿

另一族会员后端（NestJS/Prisma，`/api/gen*` 命名空间）不用 `team/feed`，而是按**层级**拉下线：

1. `GET /api/team/stats` → `{level1..level8}` 计数。全 0 = 这个号没有下线，立刻跳过（大多数号是叶子）。
2. `POST /api/team/members {page, pageSize, level}`，`level` 取 1..8，`pageSize` 可到 100。逐层分页到 `page*pageSize >= total`。
3. 返回行字段：`id/phone/nick/realName/inviteCode/device/registerIp/createTime/isAgent/grade`——**`realName` 覆盖率接近 100%**，比 KYC 接口高一个量级。每破一个号就带出一整串下级实名。
4. 一个号拉完立即落盘 `{ownerId, level, member...}`，进程被杀可按 ownerId 续跑。

**这条接口的 `userId`/`ownerId`/`uid` 参数被服务端完全忽略**：换任何 id 都只回当前 token 自己的团队（拿有几百下线的号去传根号 id，`total` 仍是自己的几十条）。这是会话绑定，不是 IDOR，别重复测。

### 3.5 自有档案接口里的额外真名源

同族后端还有三个「只回自己」的接口，但每个已破号都能各带一条真名/银行卡：

- `POST /api/genUserBank/find` → `{cardNo, bankName, name, phone}`，`name` 是实名。
- `POST /api/genUserAddress/find` → 收货人姓名 + 地址。
- `GET /api/user-verify/info` → KYC 的 `realName` + `idCardNo`（做过实名的才有）。

三个都按账号各拉一次，合并去重后是真名的第三来源；`/api/genUser/find` 则恒 `total=1`（只回自己），不要拿它当全站用户表。

### 3.6 `POST /api/genTeamRelation/find` 回的是「自己的祖先链」,不是下线列表

每行 `userId == 调用者本人`，返回 `{parentId, grandparentId, greatGrandparentId, path, level, createTime}`。

- 价值：**每个已破号跑一次 = 白拿 5-6 条祖孙边 + 自己的 `createTime`**；`path` 按 `/` 切开逐相邻对产出边。
- 返回行**不是下级**，按行数报「拉了多少下级」会虚增（自己 1 条被算成 1 个下线）。
- 采集顺序：`team/members`（每行带 realName，最富矿）→ `genTeamRelation`（补边+时间）→ `genUserBank`/`genUserAddress`/`user-verify`（补实名）。叶子号占多数，先 `team/stats` 判全 0 直接跳过。
- 配额对账与更多细节见 `full-dataset-export-ops` §4。

### 3.7 Node/Express 系会员盘：`group/statistics` 的 `pid` 子树 BFS

另一族（Express + `sub_users` 信封）不用 `team/feed`：`POST /api/group/statistics {}` 直接回 `self` + `sub_users[]`（`real_name`、完整 11 位 `mobile`、`pid`、`group_users`——这里手机号**不打码**），且 `pid=<子树内任意后代 id>` 都放行（int 传；字符串回 `err_param`，`pid=self`/上级/旁人回「超出查看限制」）。所以一个命中号的 token 就能纯 HTTP 把整棵子树 BFS 完，不需要逐层登录、不烧验证码；子号 token 只在要跳出本子树（拉上级/兄弟枝）时才有用。细节与现成脚本见 `member-api-account-harvest` §24 与 `scripts/member_team_tree_crawl.py`。

## 4. 命中后的取证

- `/api/auth/me`：uid、invite_code、parent_id、real_auth、余额、`has_withdraw_password`。
- `/api/team/feed` 全页 + `/api/wallet/*`、`/api/member_payout_account/list`（收款码 URL）。
- `GET /api/real_auth/info` 对**全部已接管 token** 批量跑：返回 `real_name` + 完整 18 位 `id_card` + status（1 已通过/0 待审）。实测 136 个 token → 122 条完整实名；该平台 `front_img`/`back_img`/`hand_img` 恒空（实名只收姓名+证件号，不存照片），别再找证件照。
- 报告分三行：名册条数 / 完整 PII 账号数 / 全表是否导出。不要把命中账号数写成全库。

## 注册枝边界：注册进去的那条枝，会员端永远看不到

拿别人的推广码（`?code=xxxxxx`）注册后，自己就是那棵树的叶子；那棵树的上半部分对会员端结构不可见：

- 注册响应只回 `data.user.parent_id`（上级 uid）；`/api/auth/me` 也只回 `parent_id`。**上级的手机号/用户名在会员端没有任何接口暴露。**
- `team/feed` 只回**下线**；`tab=all|inviter|parent|upline|up|superior|relation` 一律 `{"code":1,"msg":"参数错误"}`。
- 拿 uid 或邀请码当用户名去登录上级：回「手机号、区号或密码错误」——username 只能是手机号，不是接口 bug。
- 结论：**爬虫只覆盖你持有 token 的枝**；注册进去的枝哪怕上级 uid 就写在 `me` 里，没有上级手机号就到此为止。覆盖它只有三条路：上级手机号→弱口令、根号 token、后台 `lc_admin`。报告里写「结构性不可达」，不要写成「口令没破」。

## 5. 后台/根号：结构性边界，别当口令问题

- `/adminapi/*` 真路由的 Bearer 是三态判别：无头 `未登录`；格式错 `登录凭证格式错误`（要求 `Bearer` + 64 位小写 hex）；不在表 `登录已失效`（查 `lc_admin_token`）。
- 直连 `/index.php/adminapi.X/method` 绕过路由中间件，但控制器里的 `AdminScope::memberQuery($request)` 读中间件写入的 `$request->adminUser`；null 时退化成 `whereIn('id',[-1])`，恒 0 行——不是越权。
- 根号口令不在常见表时，转「凭据来源面」（配置泄露、日志、同运营方侧翼），不要在登录口堆字典。实测后台登录限速 **8 次/出口 IP/15 分钟**，`X-Forwarded-For`/`X-Real-IP`/`X-Client-IP` 伪造全部无效（按 TCP 源 IP 计）；多 Tor 实例（SocksPort 9060-9065 + 各自 ControlPort/CookieAuthentication，每出口 8 发后 NEWNYM）可把真实响应拉到 1.5-4/s，但强口令仍 0 命中——字典规模不是主要矛盾。
- 后台前端不在公网：`/admin/`、`/manage/`、`/backend/`、`/console/`、`/boss/`、`/kf/`、`/agent/`、`/adminapi/` 等 33 个路径全 404，只有 `adminapi` 后端暴露；管理员用私有/本地入口，别在路径爆破上耗轮次。

## 6. TP8 侦察锚点

- `GET /think`：TP8 骨架自带的 demo 路由（回 `hello,ThinkPHP8!`）。debug 开启时返回完整 trace：**SQL 标签页**打出启动 SQL（如 `SHOW FULL COLUMNS FROM lc_member`，直接确认表名/前缀），文件标签页给绝对路径 `/www/wwwroot/<ip>/` 和 TP 版本。
- 宝塔 WAF 的 403 是 ~1200B 的「网站防火墙」页；nginx 默认 403 是 146B——字节数不同可区分「WAF 拦」和「vhost 没配」。
- `/storage../../config/database.php` 被 nginx 的「当前目录禁止」（~1160B）拦；`....//` 只在 PHP filter 层有效，对 nginx 静态层无效。

## Pitfalls

- 只试一套默认口令 → 漏掉整条深层支线；必须 `12345678` 与 `aa123456` 两族。
- 把 `tier1+tier2+tier3==reg_total` 当「全树 3 层」→ 边界账号的 feed 还能再往下 3 层。
- 不落游标 → 小时级扫描被杀后重跑同一前缀，白跑。
- 把命中账号数当全库 → 报告分三行（见 §4）。
- 审核信标/凭证注入（`pay_proof`/收款码）只有在 collector 从管理员所在网络可达时才有效：境外 webhook 服务在大陆常不可达，0 命中不能当「管理员没开审核页」。`pay_proof` 本身**不做内容校验**（`javascript:`/`<svg onload>`/`<script>` 原样入库），配合 `application/x-json` 可绕过宝塔弱口令规则到达应用层（`application/json` 回 403）；最低充值 100（88.88 回「低于最低充值」）。
- 自己的注册号不在导出里还报「全站」→ 先跑 §0 的 uid 区间比对，这是用户的第一验收点。
- 只拉一个代理的 `tab=orders` → 各代理枝订单不相交，逐代理拉完按 `order_no` 去重再报数。
- 批量重登不换出口 → 登录口按 IP 限速（5-15 次/15 分钟）、token 约 2h 过期；重登循环必须每 ~8 次 `newnym`，把「频繁」当限速信号做「换出口+重试」，不要当密码错跳过——否则整批账号被静默漏掉。
- **存档 token 不可复用**：会员 API 普遍把 token 绑 device，缺 `device` 头回 `401 非法访问`；同号再登一次又让旧 token 变 `999 该账号已被其他设备登录`。批量脚本必须存 phone+password 现场重登，别指望历史 token 池。
- **平台自发的邀请码是本人码（自映射），不是上级码**：拿它反推 parent 全部落空。要 parent 只能靠 `genTeamRelation` 返回的 `path` 或本人登录后读；33 万条邀请码反查 0 命中就是这条。
- **真名必须分两列交付**：`name_verified`（来自 `realName`/KYC 字段）与 `name_from_nick`（昵称里的中文片段）。昵称是用户自填的团队名（「张三~某组织~某团队」），混进真名列等于把口号当实名，用户核数第一眼就能看出来。
- **先算 KYC 实名率再承诺名字覆盖率**：统计 `hasUpload/isApproved` 占比——平台实名率可能只有 20%，剩余 80% 无论怎么爬都不会有 `realName`，这是硬上限而不是抓取不足。
- **把 `genTeamRelation/find` 的返回当团队列表** → 实际只有调用者自己一条记录（`userId` 恒等于自己）；按行数报「拉了多少下级」会虚增。看 `userId` 是否等于调用者即可判定。
- **把 `genUser/find` 的 200 当管理接口** → `total=1`、传 `id`/`phone`/`realName` 全部被忽略，它只会回自己；管理端的 `generated/*` 全表接口对会员 token 一律拦死，别在上面报「疑似未授权」。
