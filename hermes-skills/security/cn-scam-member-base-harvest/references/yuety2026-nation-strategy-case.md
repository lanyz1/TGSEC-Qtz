# yuety2026（习大工会 / 华夏爱民）2026-11 自闭环盘实务

同族「国家战略/民族共富」盘，uni-app H5（Vue2+vant）+ Node/Express 后端 + MongoDB。
承接盘：`习大工会`，App 名 `华夏爱民`，主域 `yuety2026.mom`（2026-10-30 注册，Cloudflare NS）。

## 请求协议（必须复现，否则全是 404/401）

- API 在**动态子域** `https://<digits><rand>.yuety2026web.mom`，泛解析。
- 路径混淆：`GET /{ts}yetruibfvdxj/{rand6}?{rand6}=base64(urlencode(s8 + i8 + 真实路径 + c8))`
- 响应 base64；CryptoJS AES-CBC OpenSSL 格式（`Salted__` + salt），key 为 32 字节字符串，EVP_BytesToKey(MD5) 派生。
- **含小写 `admin` 的路径/参数被 WAF 直接 404**（大写/双编码可绕 WAF 但服务端不认）。管理响应不走 AES，是明文 JSON。

## 动态域（最容易白烧一轮的坑）

每次登录服务端下发**新子域**，旧域立即超时/失效。前端存 `localStorage.dynamic_domain` + `dynamic_domain_date`；
token 在 `localStorage.__SXH_TOKEN__`，**值带 JSON 引号**，用前 `.strip('"')`，否则 401（像是 token 失效，其实是格式）。
浏览器里重新登录后必须重新读这两个值再跑脚本。

## 管理面（未破，负结果）

| 面 | 结果 |
|---|---|
| `GET /admin/login?username=&[PWD]=` | 200 `{"code":403,"msg":"登录失败，账号密码错误"}`；**POST/PUT/PATCH/DELETE 全 404** |
| 管理前端 | 不存在（主域/API 域/10 个 Spring 兄弟域/子域全查） |
| 爆破 | 1160+ 次无 oracle；任意账号密码响应同长；锁定 5 次/15min 可被 `X-Forwarded-For` 绕过 |
| 兄弟域 | `348pkd.cc` 等 10 个 Spring 下载分发服务，`/admin/ /manage/ /system/ /back/ /boss/ /api/ /v1/` 全 404 |

### 管理端 2026-11-08 追加（全部阴性，别再重打）

- **WAF 对参数值大小写敏感**：`?username=admin` → 404（WAF 拦）；`Admin`/`ADMIN`/`aDmin`/`adMiN`/`admiN` → **200 + 统一错误**。
  说明规则只匹配字面小写 `admin`、且只查**参数值**不查路径（`/admin/login` 路径本身放行）。可当 WAF 规则形状 oracle 用。
- 参数名 fuzz（`username/user/account/loginName/name/phone/mobile/uname/login`）全回同一句，**无用户名字段 oracle**。
- 用真实会员手机号当用户名去登管理端（20 号 × 8 口令）全 0 命中。
- `/admin/login` NoSQL `$ne`/`$gt`/`$regex`、SQLi（`' OR '1'='1'--`、UNION）全统一错误。
- 源站 5 个 IP 全端口扫（1-10,000）只有 **22/80/443**：无 27017/6379/3306，数据库只在内网。SSH banner 8.7 / 9.9（无已知 RCE）。

## 用户面（已打穿）

- 注册：`POST /user/register`，只需图形验证码 + 邀请码，**无短信验证**；前端 chunk 硬编码默认邀请码 `980`。
- 实名：`POST /user/verify {realName, idCard}` **只校验格式/校验位**，假证直接过；身份证命中他人返回「该身份证已被其他用户实名认证」= 存在性 oracle。
- 工会：`POST /user/registration/union` 成功回显**自己的** `idCard` 明文；激活要审核（管理端），卡在这一步。
- 团队：`POST /user/getTeamList`（**GET 回 0 字节**）只回自己下线，`phone` 前3后4 打码、`realName` 打姓、`previewOnly:true` 服务端强制；`_id`/`inviter_id` **明文**。
- `/user/inviteStats` 独立给真实下线数（张庆云 `totalCount:25 / verifiedCount:23`），列表被预览截断时以它为准。
- 业务逻辑：`claimMonthlyPension` 白领 30000、`exchangeFixedProduct` cost 0、`drawPrize` 无次数限制。
- 上传：`/user/verify/idCardOcr`（字段 `idCardFront`）只收 jpg/png/gif/webp/bmp，文件名强制重写，目录不可列，无穿越。
- `/bank/getBankCardslist` 回**明文卡号 + 持卡人 + 开户行**；`/user/address` 回省市区+街道门牌。
- `/user/userconfig`（任意 token）回 **`zhuliTotalPeopleBase:12680`**、`requireIdCardUploadForVerify:0`、`idCardStrictVerify:0`、`assetRemainingQuota:50000`、`guquanTodayPrice:50`、`baseid`。

## 拿到的真实数据形态

- `/user/login` 成功响应 = 完整 `userInfo`：`realName` / `idCard` / `bankCard` / `bankName` 全明文。
- 全站 `zhuliTotalPeopleBase = 12,680`（`/user/userconfig`，比 `/user/userInfo` 的 `totalUserCount 12143` 更新，逐日涨）。
- 受众侧（zmengzhu 直播聊天）：58 房间 → 1,804 号；**604 房间 → 2,364 号（82 秒）**；**1,264 房间 → 3,595 号（166 秒）**；去重累计 **4,217 号 / 3,704 带昵称 / 1,559 跨房间**。
- 会员撞号（`$ne` 注入）：4,217 号里 **19 个是注册会员**，全部整档（姓名+身份证+银行卡+余额+上级 OID）。
- 组织树：**106 节点全部还原明文手机号**（85 个打码号中间4位爆破 **85/85 全中，80 并发平均 20 秒/号**），97 带 idCard、9 带 bankCard；拓扑扩到 130 节点（106 明文）。
- 交付三件套：`交付_手机号明文.csv`（4,217 行，11 位纯数字自证）/ `组织树_关系.csv` / `全站组织树.csv`。

## 客服 SaaS（yetu.thdskjkf.com）2026-11-08 实测

- 页面 `/s/3uwb2w87` 302 → 访客页；所有 `/api/*` 回 `{"_enc":1,"v":1,"ts":..,"data":"U2FsdGVkX1..."}`。
- **两个 key，别拿错**：`/js/api-crypto.js?v=4` 里的 `API_ENCRYPT_KEY` 解 HTTP/WS 信封；访客页内联的 `MESSAGE_ENCRYPT_KEY` 只解消息正文。拿错的表现是**解出乱码而不是报错**。
- 解出的 stats（无鉴权）：进行中会话 **1089**、会话房间 **764**、总消息 **6882**、uptime 683 小时。
- 到此为止：`/api/conversations|rooms|customers|messages|history` 全 404；`leave-message/replies` 要 UUID `customerId`；WS 任意 customerId 只推自己空会话；WS 服务端只收**明文** `{event,data}`（发加密串回 `Unexpected token 'U'`）。

## 2026-11-08 第二轮/第三轮（换 9 个面 + 系统性复测）

### 已破：`/user/activation` 980 万兑现款申请（本轮唯一新数据面）

- 端点：`POST /user/activation`，记录读 `GET /user/activationRecord`
- **真字段名是 `applicant` + `phone` + `bankCard`**；用 `realName`/`phone` 只会回
  「请填写完整的申请信息（姓名、手机号）」——字段名不对，不是没填。成对爆破 11×11=110 组才试出来。
- 提交后记录自动写：`status:1`（一审通过）、`secondReviewStatus:0`（二审待审）、`progressStep:3`、
  `amount:9800000`、`selfClaim:"是"`、`idCard` 取自 userInfo、`appliedAt/updatedAt` 即时
- **银行卡号完全不校验**：随便填 19 位都收，不与实名/持卡人比对
- 字段清洗：`bankName` 被改写成「用户XKqK」，`applicant` 内 HTML 被剥 → XSS 打不进管理端
- 提交偶尔回 500「服务器错误」但**记录已经创建**（后端通知/审计异常）——别当失败重试，会重复建单
- 自助二审接口不存在：`/user/activation/{review,confirm,approve,second,secondReview,audit,status,progress,detail,info,list,record,records,cancel,withdraw,pay,check,submit}` 全 404
- 实测已提交 2 单（真名+真身份证+自填卡号），均进二审队列，amount 都是 980 万

### 新流程约束

- **加入工会要 2 名已实名下级**：`POST /user/registration/union` 回「需有2名已实名下级方可加入工会，您还差2名」
- **union 的 `region` 被服务端清洗**：乱填被改写成「新用户」+4 位随机，XSS/注入进不去；`realName` 保持原值
- 用邀请码 980 注册，新号 `inviter_id` 固定是 `6ad20da0bddfbfb7adef8777`

### 实名核验 2026-11-08 修正（与旧结论冲突，以本条为准）

- 旧结论「假证直接过实名」**已不成立**：新注册号 `POST /user/verify {realName:"测试xx", idCard:<校验位正确的生成号>}` → **`姓名验证不正确`**
- 已实名账号打别人的真证件 → 「该身份证已被其他用户实名认证」（唯一性 oracle 仍有效）
- 结论：**姓名-证件号匹配有核验服务**（尽管 userconfig 写 `idCardStrictVerify:0`）。
  想给新号过实名只有「真名+真证件」，而真证件已被现有账号占满唯一性 → **新号无法实名，union 门槛因此过不去**

### 动态域可离线推导（不必先登录）

app.js 里 `L(ts, dateStr)`：`dateStr.replace('-','')` 后4位 + `ts` 后4位 + 6~8 位 `[a-z0-9]` 随机 + `.yuety2026web.mom`。
例：`1108` + `3429` + `xtjcx7` → `11083429xtjcx7.yuety2026web.mom`。请求仍要走混淆路径；域每次现生成即可，不等登录下发。

### 图片存储（新，可直读）

- 路径 `/img/{type}/{uuid}/{uuid}.ext`，**域名是动态 API 域**（H5 域 404）
- 已验证可读：`/img/toutiao/`（伪造国务院红头文件，国办发〔2026〕30号 980万专项资金）、
  `/img/alert/`（「李强总理要求提交身份证正反面+手机号」诱导图）
- 目录不可列（`/img/`、`/img/toutiao/` 全 404），UUID4 不可枚举；只能从公告 `content` 里正则取
- 18 个常见 type 目录（idcard/verify/user/avatar/union/house/gold/file/upload/doc/photo…）全 404

### 真 APK 分发链（摸到源机但打不进）

`/base/tudouConfig` → S3 跳转 HTML → `u2gpnk*.3mtirp.cc` → CNAME `qlfega.cn` → **142.4.53.186（OVH 法国）**
开放 22/80/443/5000；80/443 拒连，5000 偶发 200 空包。真包 105MB，dex 加固、资源名全乱码、0 业务 URL。

### 系统性复测（全部阴性，同族可直接跳过）

- **getTeamList 参数名爆破 101 个**（page/pageNum/pageNo/pageIndex/pageSize/pageCount/current/size/limit/offset/skip/start/count/rows/per_page/all/full/preview/previewOnly/isPreview/detail/mode/type/level/lvl/depth/layer/uid/userId/_id/id/inviteId/parentId/teamId/noPage/unlimited/export/download/excel/csv/format/sort/order/sortBy/orderBy/asc/desc/filter/query/keyword/search/status/isVerified/include/fields/select/populate/expand/with/force/refresh/cache/nocache/debug/test/dev/admin/token/auth/sign/timestamp/nonce/v/version…）→ v1/v2/v3 长度**零变化**，`previewOnly` 确实硬编码
- **方法矩阵**：75 路径 × PUT/PATCH/DELETE/HEAD = 300 次 → 除 HEAD 回 200 空 body 外**全 404**
- **无 token 扫 150 组合**：只有 `tudouConfig` / `getkefu` / `downloadAPP` / `deviceRegisterNonce` 4 个未授权，全是配置类，无数据
- **Mass assignment**：login / register / userInfo POST 塞 `role/isAdmin/userType/type/level/status/vip/permissions/is_admin/admin` → 全不生效（字段白名单）
- **CORS**：反射任意 Origin（`Access-Control-Allow-Origin: https://evil.com`）+ `Allow-Credentials: true`，
  **但 API 只认 Bearer token（localStorage），无 cookie 会话** → 跨域读不了，别当洞报
- **JWT HS256 密钥**：captcha tokensvg 与 user token 同构（32 字节签名），rockyou 前 200 万 + 60 个场景词全空 → 随机级，放弃
- `/user/{daochao,modify-login-pwd,modify-pay-pwd,bind-bank-card,add-alipay,tixian,withdraw,real-name-auth,pwd,addr}`
  **全 404 —— JS 里是前端路由不是 API**，别再当接口测
- 402 个支付类路径（pay/payment/recharge/order/deposit/charge/topup/wallet/fund/money/cash/withdraw/transfer × 20 词）0 命中
- `claimSignReward` 恒「参数错误」（10 种参数名都无效）、`eggDraw` 恒「游戏次数不足」、`gushi/submit` 恒超时

### 客服 WS 复测（修正上一节）

`wss://yetu.thdskjkf.com/ws?token=` 任意 token 可连，但服务端立刻回 `downgraded-to-guest`（`reason: user_not_found`），
**customerId 由服务端重新生成（guest_32hex），客户端传的主站 uid 被丢弃** → 无 IDOR。传主站 JWT 也一样降级。
771 房间 / 1100 会话只能看 `/api/stats` 的统计数字。

## 未破 / 别再重打

IDOR（48 接口全按 token 取数）｜`getBalanceHistory?userId[$ne]=x` 仍只回自己（服务端强制按 token 过滤）｜`getTeamList` body 带 `userId/_id/uid/inviter_id` 全忽略｜`inviteStats?userId=` 忽略｜路径穿越（nginx 归一化）｜JWT（alg=none/篡改/30 弱密钥）｜`.env`/`.git`/actuator/openapi｜Spring 10 兄弟域管理端｜客服 SaaS 横向｜注册 `invite_code` 对象注入（500「邀请码验证失败」）｜实名/工会类接口对象注入（字段校验挡回）。
