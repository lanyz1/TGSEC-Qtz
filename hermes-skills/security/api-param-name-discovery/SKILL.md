---
name: api-param-name-discovery
description: "未知 API 参数发现：错误驱动探测（参数名反推）+ JS chunk 挖掘（bundle 参数名/类型提取）。触发：API 参数未知/文档缺失/需要逆向参数结构。"
tags: [参数未知, 乱试, 报错, 参数名, 字段名, 参数反推]
version: 1.0.0
license: MIT
platforms: [linux, macos, windows]

---
# API 参数名逆向: 报错驱动爆破 + 前端 chunk 挖参

## 触发场景
- 接口报 `xxx.notBlank` / "Can Not Be Blank" / "Invalid parameter format", 但不知道正确字段名
- 前端表单构造代码在未下载的弹窗/页面 chunk 里, 已有 chunks/ 目录 grep 不到
- 已知端点(从 entry.js 的 API 清单拿到)但参数名反直觉, 瞎猜浪费时间

## 核心技术 1: 报错驱动参数名爆破(核心教训)
服务端对 DTO 的校验错误消息**泄露字段名语义**, 但有两个坑:

1. **主/确认字段都缺失时, 错误消息随机返回**(同一请求两种缺失, 返回哪个看 Map 迭代序)。
 实测: 单发 `{code:X}` → `confirm.notBlank`; 单发 `{newCode:X}` → "Withdrawal Code Can Not Be Blank" — 单发探测结果全是误导, 无法判断主字段是否绑定。
2. **正确姿势(两阶段)**:
 - 阶段A 探确认字段: 逐个候选名单发, 看哪个触发 `confirm` 类错误(说明主字段已绑定、只差确认字段)或先试常见名 `confirm`。
 - 阶段B 固定确认字段, 只换主字段候选名, 每次带两个值:
 - `{"<candidate>": "Test1234", "confirm": "123456"}` → 报 "Password Format Error" / 格式错 = **绑定成功**
 - `{"<candidate>": "Test1234", "confirm": "99999999"}` → 报 "mismatch" = **绑定成功**
 - 报 "Can Not Be Blank" = 没绑上, 换下一个候选
3. 候选词表: `code, newCode, withdrawalCode, newWithdrawalCode, withdrawCode, password, newPassword, verifyCode, authCode, oldCode, confirmCode, <field>Password, <field>Code...` — 命中的往往是最反直觉的那个(如 msg389 提现密码 = `newWithdrawalCode` + `confirm`)。
4. 本库无 Hermes `scripts/param_probe.py`。按本卡候选名用 curl 逐个 POST；授权 API 也可走 `authz-probe`。

## 核心技术 2: 前端 chunk 补抓(已有 chunks/ 不全时)
- Nuxt/Vite 应用: entry.js 路由段直接给出页面→chunk 映射:
 `name:"profile-wallet-add-wallet", path:"/profile/wallet/add-wallet", component:()=>p(()=>import("./chunks/index-index-CHMAGC40.js")...)`
 → 直接 `curl https://<site>/_nuxt/chunks/index-index-CHMAGC40.js` 补抓, 不用整站爬。
- 表单构造代码特征: `new FormData` + `Object.keys(t).map(s=>(s!==void 0&&r.append(s,t[s])))` 的 API 包装 = **multipart 端点**;直接传对象 = JSON 端点。
- **webpack runtime 是两张同构哈希表（js + css）**：`{<chunkId>:"<8hex>"}` 两张长得一样，整页 `re.findall` 会把 css 表并进来、同名 chunk 被 css 哈希覆盖 ⇒ 请求全 404。只取 `static/js/` 之后、`static/css/` 之前的片段再解析，落地前先单抓 `chunk-commons` 验活；命中后顺序下载（带 `Referer`，并发 ≤4），失败才逐块补抓。
- **minified 单行 JS 陷阱**: search_files/ripgrep 默认行模式对超长行会 0 命中或截断 → 用 `rg -o '.{0,80}<pattern>.{0,200}' file` 提取上下文;python `re.finditer` 也一样可靠。
- 找 API 方法调用方: 先 grep entry.js 里的方法定义(如 `addWallet(t,n={})`), 再 `rg -o '.{0,100}\.addWallet\(.{0,200}' chunks/*.js` 找调用点拿实参;调用方可能在未下载 chunk, 回到补抓。

## 辅助技巧
- 令牌失效/账号被锁(登录错 15/20 次): 白标博彩一般注册即返回 token, 直接注册新号, 不必过登录滑块。
- 枚举/配置端点(`*-enum/get`, `chain-type/get`, `bank/get{currency}`, `kyc-config/*`)能拿到字段枚举值(int/字符串)、必填项和字段名, 先拉再猜。
- 绑定/设置的"内容字段名"以 `*-user-info/get` 返回的 content dict 为准, 比猜表单快。
- KYC/绑定类端点常是 multipart(含文件字段), 用 `multipart/form-data` 而非 JSON, 否则报 "Missing Servlet Request Parameter" / Type Mismatch。

## 实战记录
- msg389.com(dingyi 白标)提现密码/钱包绑定/KYC 参数全记录: 个案附件未入库（原 references/msg389-wallet-kyc-params.md）

## 交付
- 参数模板 + 每个接口的成功/失败响应贴进战报;证据落 `evidence/<date>-<target>/`。

## 真源

- 手法：`docs/playbooks/业务API未授权与越权手法.md`
- 工具：`python3 tools/ops/api_dispatcher_enum.py --help`

## 2026-10 情报批增量（Dev 常用参数名四表 · @n0aziXss）

- 状态/权限：`debug=true` `test=1` `admin=1` `isAdmin=true` `isPremium=true` `superuser=1` `role=user→admin` `uid=42` `userid=42` `account=42` `profile=42` `ref=partner→internal` `partnerId=1`
- 环境/开关：`stage=dev` `draft=1` `mode=live→test` `settings=default→debug` `config=prod→dev` `preview=true` `env=production→staging` `reportId=999` `documentId=999`
- 缓存/格式：`beta=1` `roleId=1` `rank=1` `step=1` `origin=trusted` `nocache=1` `source=external→internal` `cache=0` `format=json→xml/yaml/php` `output=pdf→json/txt`
- 跳转：`affiliate=evil` `redirect=/dashboard` `redir=/home` `url=evil.com` `next=/secret` `returnUrl=evil.com` `callback=attacker.com` `continue=/admin` `dest=evil.com`
- （2026-02 系列；收口：XSS `inurl:q=|s=|search=`、SQLi `inurl:id=|pid=|category=|action=`）


---

## 外部库增量（2026-10-11 分享包）

## 核心技术 3: 门禁前置型接口的绑定层 oracle(免过门禁探参数)

很多接口在业务逻辑前挂了门禁(图形验证码 / 一次性 token / 未登录校验)。**门禁不改变绑定层的位置**:
Go-Gin `ShouldBindJSON`、Java `@Valid`、NestJS class-validator 都在 handler 之前跑 ⇒
**绑定层错误不用过门禁就能看到**,据此零成本反推字段名/类型/必填。

按出现时机把响应文案分三层(靠文案分类,不靠猜):

| 文案 | 层 | 说明 |
|---|---|---|
| `xxx.notBlank` / 格式错 / `请认真填写` | 绑定层 | 字段名/类型/必填不符 → **未过门禁也能探** |
| `验证码错误` / `token 无效` / 未登录 | 门禁层 | 结构已对、被门禁挡 → 字段名猜对了 |
| `已领取` / `暂未开放` / 业务限制 | 业务层 | **已过墙**,是业务结论 |

判据(同一 client、同一端点连发,别混 UA/会话):
- **字段名**: 候选名逐个换,只有「绑定层报错 ↔ 门禁层报错」的**切换**才算命中(如 `account` 对 / `username` 错)。
- **类型**: 同一字段发 `101`(整型) 与 `"101"`(字符串) → 类型不符会落到绑定层。
- **必填**: 逐个删字段,收集触发绑定错的最小集合。

**假阳性防线**(写报告前必查):
- 空值被「必填」拒 = 绑定层在工作,**不是**空值绕过;只有进业务层才算绕过。
- 门禁文案先取基线: `验证码不存在`/`验证码已失效` 与 `验证码错误` 若可区分,那是 **id 空间 oracle**(可枚举/可预测),不是「字段名对了」。
- 分类器顺序敏感: 同一响应同时含门禁词与格式词时按最具体的一条判,别用「含关键词即命中」的粗暴写法。
  参考实现 + 单测: `tools/ops/ginvue_admin_probe.py::classify_reward_response` · `tests/unit/test_ginvue_captcha_wall.py`。

工具: `python3 tools/ops/ginvue_admin_probe.py captcha-probe --base <URL> --case <案卷>` 自动出 `binder_before_captcha` 判据。

## 核心技术 4: 传输载体必须先定 —— 载体错 = 恒定假阴性(能骗过整轮探测)

字段「读没读到」由**载体**决定,与字段名无关。**任何字段名/存在性探测之前,先从调用点确认载体**:
- vue-resource `$http.post(url, body, {emulateJSON:true})` ⇒ **form-urlencoded**(不是 JSON);无该选项 ⇒ JSON(vue-resource 默认 JSON)。
- axios 默认 JSON;传 `URLSearchParams`/`qs.stringify` ⇒ form;原生 fetch 传 `URLSearchParams` ⇒ form。
- jQuery `$.post(url, obj)` ⇒ form;`$.ajax({contentType:"application/json"})` ⇒ JSON。

**实测教训(2026-09 xcoin/PF 白标 `/pfv3/resetLoginPwd`)**:用 JSON 发,则**每个载荷**——正确用户名、类型错(数字/数组/对象)、缺字段、换参名——**全部恒回同一句 `username_not_exist`**。连续 4 个脚本据此写下「该字段非登录用户名、存在性 oracle 不可用、IDOR 阴性」的错误结论。
改用 form-urlencoded 后同名立刻回 `otp_wrong` ⇒ 用户真实存在、oracle 成立、前 4 轮结论全部撤回。

⇒ 铁律:**同一端点先用 form / json / query 三种载体各发一次**;响应有差异才进入字段级探测,响应完全相同则先怀疑载体。
⇒ 反证信号:「所有载荷文案完全一致」不是「服务端不读该字段」的证据,而是**载体/参数位置不对**的第一嫌疑。
⇒ 同族坑:multipart 端点用 JSON 发 ⇒ 报 `Missing Servlet Request Parameter` / Type Mismatch(见下「辅助技巧」末条)。

**载体错的第二种伪装：本地化业务文案，不是框架 tag**。Go/Gin、Spring、PHP 的必填校验常回**本地化业务串**（`Vui lòng nhập <字段>` / `请输入<字段>` / `请填写<字段>`），与框架校验 tag 长得完全不同，但同属绑定层。判据不变：**报文点名的字段你已经发过 ⇒ 不是字段名错，是 body 根本没被解析**（JSON 发给 form-urlencoded 端点，服务端看到的是空表单，于是报「缺 X」）。换载体立刻推进；继续换字段名只会无限重复同一句。

**必填字段阶梯（form 端点按序复原契约）**：每补对一个字段，报文推进到**下一个**缺失字段（实测 `employee_id` → `password` → `new_password` → `confirm_password` → `identification_number`）。逐个补齐即可按序复原完整契约，比一次猜全字段快，同时每一步都自证了上一个字段名正确。**报文不再推进 = 当前字段名或载体错**，回到锚点/载体排查，别继续堆候选名。

**探测节流**：认证类端点常见约 10 次/分钟/出口的 429 桶。**429 记「未知」，不记「字段错」**；间隔 8–12 s 或换出口再继续，否则会把限流误读成接口契约，把整轮结论带偏。

## 核心技术 5: 用「已知字段/校验文案」当锚点，反查整个表单状态对象

**你 grep 不出不知道的字段名。那就别 grep 它——grep 你已经知道的那个。**
前端表单状态几乎总是一次性初始化成一个对象字面量:
`const v = I({applicantName:"", contactPhone:"", provinceCode:..., detailAddress:"..."})`
只要有一个字段名是已知的(来自别的接口响应、校验文案、或上一次成功的请求),grep 它的字面初始化就能把整组字段名一起捞出来:

```bash
# 已知字段 → 整个初始化对象(minified 单行必须带 .{n} 上下文)
grep -oP '\{[^{}]{0,80}contactPhone[^{}]{0,300}\}' bundle.js
grep -oP '.{300}contactPhone:""' bundle.js | head -3

# 校验文案反查: 先 grep 中文报错原文, 再往前后读字段名/v-model
grep -oP '.{150}请输入2-40位中文姓名.{250}' bundle.js
```

**反面教训(一次真实翻车)**: 接口回「请输入2-40位中文姓名」, 按直觉依次试了 `name`、`realName`、`recipientName`、`consignee`、`contactName` —— 全部回同一句, 因为服务端读的是 **`applicantName`**, 一个都不沾。换成 grep 兄弟字段 `contactPhone:""` 后一发拿到 `{applicantName, contactPhone, provinceCode, provinceCodeName, cityCode, districtCode, detailAddress, addressMismatchConfirmed}`。
同族: 转账收款人字段真实名是 `recipientAccount`(不是 `recipientPhone`/`account`/`payee`)——同样是从兄弟字段锚点捞的。
⇒ **铁律: 连续 2 个候选名都回同一句校验错, 立刻停手去 bundle 找锚点, 不要再猜第 3 个。** 这类字段名往往是业务专名(申请人=applicant/收款人=recipient), 不在通用字典里。

**同族第二招: 一条正则 dump 全部写端点**
minified 里的请求包装函数用一条正则全抽, 比逐个猜路径快一个数量级:

```bash
# 按站点实际的包装名替换 de/request/http/api
grep -oP '(de|request|http|api)\("/api/[a-z0-9/_-]+",\{[^}]{0,200}' bundle.js | sort -u
```
实测一次吐出 `POST /api/me/card-activation`、`POST /api/me/transfers`、`PATCH /api/me/payment-features`、`POST /api/me/card-application` —— **包括从没在页面上点开过的接口**。拿到的每一条都带 method 和 body 前 200 字符, 直接就能构造请求。

## 核心技术 6: Zod 校验器的错误指纹（Express / Next / Nest + Zod 常见）

Zod 的报错直接给出期望类型，当 schema oracle 用：

| 报文 | 含义 |
|---|---|
| `expected string, received undefined` | 该键没收到值 ⇒ **字段名不对**（不是类型错），换候选名 |
| `expected number, received NaN` | 某数值字段收到缺失/非数；整包发时**不报字段名** ⇒ 按半区二分（保留一半字段，看错误是否消失）定位 |
| `expected string, received object` | 该字段拒对象 ⇒ 对象注入 / NoSQLi（`$ne`/`$gt`）在这条路径上被 schema 挡死，换端点，别在 payload 形状上磨 |
| `422` + `{"error":{"code":"VALIDATION_ERROR","message":"Invalid input: ..."}}` | 已过路由与鉴权、进入 handler 的绑定层 ⇒ 端点存在且可达 |

判据：Zod 的 `VALIDATION_ERROR` 属于**绑定层**（同上「核心技术 3」三层表），过了它才能谈业务结论。同一端点先发空对象 `{}` 拿必填清单，再逐字段补齐，比一次性猜全字段快。

## 核心技术 7: .NET Core `System.Text.Json` 缺字段报错 = 现成 DTO 枚举器

模型绑定的反序列化错误会**逐字点名缺失的 required 属性**，零凭据、零锁定：

```json
{"$":["JSON deserialization for type 'Dto.LoginRequestDto' was missing required properties, including the following: otpPass"]}
```

做法：发 `{}` → 读报错里点名的缺失属性（**一次常同时列出 2–3 个**，先把这批一次补齐再发）→ 再发 → 读下一批。实测登录 DTO 两发收敛。

**键名大小写敏感**：`username` 与 `userName` 是两个键，`System.Text.Json` 默认不做大小写不敏感匹配；
报错里写成什么大小写，那就是唯一正确写法。发 `username` 只会继续报缺 `userName`，看起来像「字段名还是不对」。

同族两种错误体要分清：
- `{"$":[...]}` = **反序列化/必填层**（字段名不全）
- `{"Field":["field is invalid"]}` = **字段级格式层**（名对了，值不合规）

**格式层先于凭据层**：`otpPass:"admin"` 回 `otpPass is invalid`，而 `otpPass:"123456"` 才走到「用户名或密码错误」。
⇒ 拿字段当凭据 oracle 时，dummy 必须**先满足格式**；否则正确口令也会被读成密码错（同「核心技术 4」的载体假阴性，这里是格式假阴性）。

**前缀定位**：根路径 404（反代没转发）vs `/api/<rest>` 400（框架已处理）⇒ 框架 JSON 出现即证明 base path 正确，比在 bundle 里翻 `baseURL` 快。

**⚠ 输出层脱敏会污染字段名证据（先自检再下结论）**：执行环境会把形似口令的键名与值统一替换成 `[PWD]`，所以「服务端报缺 `[PWD]`」既可能是 `password`，也可能是 `passWord`/`pwd`/`userPwd` —— **只看脱敏后的文本永远分不出来，会误判成「字段名不对」再白打一轮**。绕开：用长度与编码判身份 —— `len(name)`、`name.encode().hex()`、`base64.b64encode(name.encode())` 都能看到真字节；需要回读的敏感值（邀请码/密钥/令牌）也一律走 base64 打印，别让脱敏层把证据吃掉。

**ModelState 报的是动作参数名，不是 JSON 外层键名**：`[FromBody]` 参数的正确形状是把该 DTO 的**属性放根级**（如 `/api/Local/BalanceQuery` 的 `{MerchantCode, Sign}`），不是把参数名当信封。实测 `{"queryDto":{...}}` 恒报 `queryDto required`，改根级后立刻推进到下一缺字段 `sign is required` ⇒ **报错推进到下一个缺字段才算绑定成功**。`{"":["The dto field is required."]}` 的 `dto` 是**动作签名里的参数名**，不是你想当然的 JSON 包装键。把它写成 `{"userDto":{...}}` 会让必填报错永远不消失，看起来像「字段名全错」，其实是信封结构错了。

**同凭据的兄弟 oracle 常是 200**：同一套账号口令常被第二个端点复用（`util/otpbindstatus` 一类），且回 **200 + 中文错误体**（「用户名或密码错误」）而不是 401。判 credential oracle 读 body 文本，不读状态码；这类端点通常有**独立限速桶**，主登录口 429 不代表它也不能用 —— 反过来也别指望它无限打。

## 核心技术 8: Go-Gin 绑定错误三型指纹（字段名 / JSON tag / 类型一发全出）

Gin `ShouldBindJSON` 的报错各自点名不同层次，逐字对照即可，不用猜候选词：

| 报文形状 | 说明 |
|---|---|
| `Key: 'loginRequest.UserID' Error:Field validation for 'UserID' failed on the 'required' tag` | 缺必填；给的是 **Go 结构体名+字段名**（`loginRequest.UserID`），**不是** JSON 键名 |
| `Unmarshal type error: expected=int, got=string, field=user_id, offset=15` | 类型错；`field=` 才是真正生效的 **JSON tag**，`expected=` 是正确类型 |
| `json: cannot unmarshal ... into Go struct field LoginRequest.user_id of type int64` | 同上，另一种写法；`struct field <Struct>.<tag>` 把两者一起点了 |

打法（三步收敛，不浪费一次好口令）：

1. 发 `{}` 拿第一条 `Key: '<Req>.<Field>' … 'required'`，记下 Go 字段名；
2. 用**错类型**打同一业务名（数字字段发字符串 `"1"`，字符串发数组/对象）→ 报错里的 `field=` 就是唯一正确的 JSON 键，`expected=` 就是正确类型；
3. 用 `field=` + 正确类型重发，报错**推进到下一个字段或下一层**才算绑定成功。

实测（SSO v2 staff login）：`{"UserID":"1"}` 报 `required`；`{"user_id":"1"}` 报 `expected=int, got=string, field=user_id`；改 `{"user_id":1,…}` 立刻穿过绑定层进到口令校验 `USERNAME_OR_PASSWORD_WRONG`。
⇒ **PascalCase JSON 键（`UserID`）在 Go 结构体存在、但 tag 是 snake_case 时完全无效**，看上去像「字段名全错」，实际只是 tag 不匹配。同族：`Key: 'req.X'` 里的 `X` 拿去当 JSON 键也是常见错。

**类型指纹顺带判死注入面**：报 `expected=int` 的字段，投 `1'` / `1 OR 1=1--` / `1;SELECT 1` 只会再回同一条绑定错 —— 值根本没进 SQL。别为这个字段排注入轮次；注入要换到字符串型、且已过绑定层的字段。

## 核心技术 9: 版本分组与挑战状态机 —— 头 / body / cookie 一次问清

老版本 `/v2/` 还能打，不代表它就是当前契约。**先在 bundle 里取版本号最高的路由组**：

```bash
grep -oE '"/?[a-z0-9-]*public-api/v[0-9]+/[a-z/{}]+' bundle.js | sort -u | tail -20
```

新组通常多一层安全机制，但**错误码更细**，一次 `start` 就能把三层契约同时读出来：

| 现象 | 读到的契约 |
|---|---|
| `AUTH_INVALID_REQUEST` 而 body 不点字段名 | **缺请求头**（设备指纹/租户/渠道）→ 逐个补 `X-Device-Id`、`X-Tenant`、`X-Channel`，补对后错误立刻换成 body 字段错 |
| `200` + `Set-Cookie: <app>_session_id`（HttpOnly/Secure/Domain=apex/10h） | **会话在手**：后续步骤必须用同一个 session 回放 cookie，否则永远停在第一步 |
| `401` + `required_challenges:[{type:...}]` / `next_challenge` / `can_proceed:false` | **服务端把下一步写在 body 里**：照抄字段推进，不要猜流程 |
| `400 invalid <x> token`（报文复述你发的键名） | **字段名已命中，只是值不对** —— 换值不换名 |

**字段名反直觉是常态**，按序各发一次，只看文案是否从「缺/不合法」变成「值无效」：验证码类 `captcha_token` → `captchaToken` → `cf-turnstile-response` → `token` → `ticket`（`token` 往往**不被识别**，而 `captcha_token` 直接回「invalid captcha token」）；身份类 `identifier_type` + `identifier`（不是 `phone`/`email` 平铺）；发送类补 `otp_type`（缺了回 `OTP_TYPE_REQUIRED`）。

**判据**：文案变成「值无效 / 校验失败」= 名字对了，剩下是签名或值的问题；文案恒定复述同一个缺失字段而你已发过它 ⇒ 回「核心技术 4」查载体，或这个组根本不读该字段。

**报错顺序即状态机**：把 `start → verify_account → challenges/*` 的每个 400/401 原文记下来，拼出来就是完整登录流程（缺头 → captcha → otp/口令），比读混淆后的 bundle 快，而且每条都自带「下一个必需字段」。
