---
name: api-error-oracle-mapping
aliases: ["报错信息能摸出接口", "改参数看报错猜字段", "黑盒接口靠回显试探", "400报错把参数结构吐出来"]
description: "Use when mapping a blackbox API by its error responses."
version: 1.0.0
tags: [api, oracle, recon, blackbox, laravel, thinkphp, sanctum, csrf, enumeration]
related_skills: [client-runtime-config-mining, api-contract-mining, blackbox-api-surface-recovery, rest-authz-validation-order]
---

# 错误响应即地图：黑盒 API 路由/方法/字段反推

没有文档、没有 debug、没有源码时，**框架自己吐的错误文案就是最诚实的接口文档**。
每个主流框架都有一套固定话术，互相区分度高到可以当指纹 + oracle 双用。

## 何时用

- 目标 API 无 OpenAPI/swagger，前端 bundle 只能抽出一半路径
- `APP_DEBUG=false`，异常只回一句话，Whoops/堆栈那条线全废
- 想在不触发业务副作用的前提下确认“这个路由到底存不存在、收什么方法、要哪些字段”

## 1. 状态码多态判读（先定层，再打洞）

| 响应 | 含义 | 下一步 |
|---|---|---|
| `404` + **纯文本/网关 HTML** | 请求没到应用层（CDN/WAF/nginx） | 换 Host/绕 CDN，别急着改 payload |
| `404` + **JSON 框架文案** | 路由不存在，但**已打到应用层** | 可放心发畸形 body；可当字典 oracle 批量跑 |
| `401` / `403` JSON | 路由**存在**，只是要认证 | 带 token/cookie 重打 |
| `405` + `Supported methods` | 路由存在且**只收列出的方法** | 换方法 —— 最常被漏的发现方式 |
| `422` + `errors{}` | 路由存在，参数不足 | **字段契约白送**，见 §3 |
| `419` | CSRF token 缺失/过期（Laravel） | 重取 token，**不是**被挡 |
| `429` | 限流 | 降速或换出口，oracle 暂时不可信 |

**铁则**：JSON 404 ≠ HTML 404。前者是应用路由层，后者是边缘层。判错层会把整轮探测打空。

## 2. 框架指纹话术表

| 回显 | 框架 | 可用的 oracle |
|---|---|---|
| `The route api/v1/x could not be found.` | Laravel 8+ | 路由存在性 |
| `The GET method is not supported for route ... Supported methods: POST.` | Laravel | **方法枚举** |
| `{"message":"CSRF token mismatch."}` 419 | Laravel (Sanctum) | 需重取 token |
| `{"message":"Server Error"}` 等长无堆栈 | Laravel `APP_DEBUG=false` | 可做同源比对 |
| `{"csrfToken":"...","authenticated":false}` | Laravel Sanctum SPA | 登录前必拉 |
| `controller not exists:app\api\controller\XxxController` | **ThinkPHP 6** | 控制器名神谕，见 §4 |
| `{"code":\d+,"msg":"获取成功","data":{"total":...}}` | FastAdmin 分页 | 看 `total` 估盘子大小 |

## 3. 空 body 打 422 = 字段契约导出器

```python
s.post(B + "/v3/partner-purchases", json={}, headers=h)   # → 422
```

```json
{"message":"plan id不能为空。 (and 3 more errors)",
 "errors":{"plan_id":[...],"expected_price":[...],"request_id":[...],"pin":["支付密码不能为空。"]}}
```

- **`pin`（二级支付密码）** 这种前端隐藏字段会直接暴露；拿到就去挖“设 pin 时要不要旧 pin”，不要旧的就是接管面。
- **`expected_price` / `amount` 由客户端传** = 价格篡改候选面。
- **`request_id`** 普遍用于幂等去重 → 固定同一值即测重放。
- 拿到字段后再做一轮**逐个删减法**：删掉某字段后报错消失 = 该字段有服务端默认值 = 可控制。

## 3b. 登录端点：枚举白名单 + 缺字段链 = 多端认证面地图

登录接口的多分支参数（`scene` / `type` / `clientType` / `terminal`）**会先把合法取值报给你**，再逐字段报缺：

```
POST /dologin  (空)                        → {"code":5100,"msg":"scene不能为空"}
POST /dologin  scene=index                 → {"code":5100,"msg":"scene必须在 account,mobile,oa,ba 范围内"}
POST /dologin  scene=ba                    → {"code":5000,"msg":"Undefined array key \"mobile\""}
POST /dologin  scene=ba  mobile=X          → {"code":5000,"msg":"Undefined array key \"code\""}
POST /dologin  scene=ba  mobile=X&code=1   → {"code":5500,"msg":"验证码错误"}    ← 字段名齐了
```

四发请求、零成本拿到：**全部合法分支** + 每条分支的**必填字段名** + 各分支的**验证码通道**。比 0-9 硬枚举便宜一百倍。

2026-11 实测（99内测分发 TP6，`/dologin` 单入口四端）：

| scene | 认证通道 | 对应面 |
|---|---|---|
| `account` | 账号 + 密码 + 图形码 | 前台会员 |
| `mobile` | 手机 + 短信码 | 前台会员 |
| `oa` | 微信 OAuth（`Failed to get access_token: appid missing` 直接把内部链路漏出来） | 企业微信 / 内部 |
| `ba` | 手机 + 短信 code | **后台管理** |

**这条最值钱的地方**：`/application/` 被 nginx 自定义 403 锁死、`backend` 应用被 denyAppList 硬匹配、几百条 admin 路由全 404，看起来「管理面公网不可达」—— 而后台登录口就挂在前台**同一个** `/dologin` 上，只换一个 scene 值。**先把登录口的 scene 穷尽，再下「后台进不去」的结论。**

判据：报「必须在 A,B,C 范围内」= 服务端按值分发到不同认证处理器（白名单枚举，不是布尔开关），每条分支都值得单独打。

## 3c. Go/Gin 三元错误差分：`invalid_json` / `invalid_captcha` / `invalid_credentials`

Go 系 SaaS（Gin/Echo + 手写 bind）不吐 422 errors 数组，每个失败面只回一句短文案。**这三句话是三道不同的门，报错前移一格就是突破一格**：

| body | 回显 | 含义 |
|---|---|---|
| `{}` | `invalid_captcha` | JSON 解析**通过**，字段名全不认但 body 合法 → 端点存在，且 captcha 是第一个门 |
| `{"email":"x"}` / `{"account":..}` / `{"name":..}` | `invalid_json` | **字段名不在 schema 里**，bind 直接失败（Go 对未知键也报 json 错） |
| `{"username":"x"}` | `invalid_captcha` | 字段名**命中** → 继续补 captcha |
| `{"username","password","captcha_id","captcha"}` | `invalid_credentials` | **captcha 已通过，已进凭据校验** → 端点完全破解，只剩账号名/口令 |
| 同上 | `invalid_captcha` | 码错或码过期（**不是字段错**）→ 取新码重打 |

**用法**：先发 `{}` 确认端点活着；再逐个替换字段名，**报错从 `invalid_json` 变成 `invalid_captcha` 的那一次就是字段名命中**；最后接 captcha 拿到 `invalid_credentials` 收工。

**这条最值钱的地方**：`invalid_json` 极易被误读成「路径不存在 / 端点没开」。实际是「路径对、方法对、schema 不对」。**看到 `invalid_json` 一律继续换字段名，别换路径。** 反向也成立：路由层真不存在时 Go 会回 `404 page not found`（纯文本）或 `{"error":"not_found"}`，跟 `invalid_json` 完全不同层。

魔鱼客服（魔鱼 SaaS，`www.my-a1.xyz`）实测：`/api/auth/agent/login` 与 `/api/auth/merchant/login` 两个口共用同一套字段 `username`/`password`/`captcha_id`/`captcha`，而 `email`/`account`/`name` 全部 `invalid_json`。详见 `references/moyu-kefu-saas-login-case.md`。

## 3d. Laravel `validation.size.string` = 字段长度神谕

字段存在、类型对、但长度不符时 Laravel 只回一句 `validation.size.string`，**不告诉你要求几位**。
但它是**精确长度断言**——扫一遍长度，回显一变就命中：

```python
for n in [4, 8, 10, 16, 20, 24, 28, 36, 40, 48]:
    r = s.post(B + "/api/v1/v3/teams/join", json={"token": "a" * n}, headers=H)
    print(n, r.text[:80])
# 前 9 个全是 validation.size.string
# len=48 -> {"message":"团队不存在，请检查编号"}   <-- 长度对了，已进业务逻辑
```

**判据**：回显从 `validation.size.*` 变成**任何业务文案**（不存在 / 已满员 / 无权限）就是长度命中。
2026-11 实测目标会员盘 `/v3/teams/join` 的 `token` 精确 48 字符（每队 `inviteToken`）。

配套三条：

- **`validation.string (and 1 more error)`** = 同时触发类型+长度两条规则 → 该字段**必须字符串**，别传 int。
- **`errors{}` 的 key 就是真字段名**，直接抄，别读中文 message。
- **中文规则文案比英文更值钱**：`请输入六位数字团队编号` 把业务语义（六位、纯数字）直接写给你；
  而 `int 428` 会报这句，说明服务端要**六位字符串**，补零成 `"000428"` 才是对的形态。

## 3e. `typeof` 分流字段：payload 形状写在 bundle 里，不在猜测里

同一个端点收两种互斥载荷时，前端源码会明写：

```js
async function W(A) {
  const B = (await me("/v3/teams/join", typeof A == "number" ? {team_id: A} : {token: A})).data;
}
```

- **传错分支 = 服务端认为那个字段缺失**，于是转去校验另一个字段，报的错（`token` 长度不符）把你带偏几小时。
- 挖到 `typeof` / `Array.isArray` / `instanceof` 三元，先确定**手上这个值的类型**再决定发哪个 key。
- 同一个值两种形态都发一遍（`"000428"` 与 `428`）；只测一种就下「契约不对」的结论是最大的时间浪费。

## 3f. 终端打码反过来当长度探针

日志/平台层会把 ≥6 位连续数字抹成 `[PWD]`。**这层打码本身就是证据**：

- 某字段打印出来是 `[PWD]` ⇒ 它**至少 6 位纯数字** ⇒ 很可能正是那个「六位团队编号」。
- 要用真实值做判断时**别打印**：`json.load` 出来直接在 Python 里用，只打印 `len()` / `isdigit()` / 哈希。

## 3g. Go validator 结构体路径 = 字段名提示，不是 wire 名

缺参时 Gin/Go validator 直接把绑定结构体和字段名吐出来：

```
{"code":400,"message":"Key: 'myRequest.WarehouseID' Error:Field validation for 'WarehouseID' failed on the 'required' ..."}
```

- `myRequest` = 绑定结构体名，`WarehouseID` = **Go 字段名**。`?warehouse_id=` / `?id=` 全被忽略，`WarehouseID=` 一次命中——零字典定参。
- 反向不成立：结构体字段名和 JSON tag 可以完全不同。实测某改密端点报 `ComfirmPassword`（结构体名本身拼错），真 tag 是 `confirm_password`；照结构体名拼的 `comfirm_password` 与驼峰变体全吞。**先转 snake_case 再试原拼写，两跳都打完才下结论。**
- 类型也在文案里：`strconv.ParseInt` / `Atoi` 报错 = 该字段是整数，传 ObjectId/UUID 直接 400，别把它读成「对象不存在」。

**纪律**：validator 文案只证明「字段在结构体里」，不能证明「这是对外键名」；同理 `required` 只证明必填，不证明其余字段名收对了。

## 3h. `op` 多路复用端点：op 校验先于鉴权 = 整套接口面白送

单一路径 `POST /api/<name>`，body 里 `{"op":"..."}` 分发到几十个后端动作（运营/客服面板常见）。两道不同的错就是判据：

- `{"ok":false,"error":"op không tồn tại"} / "unknown op"` → **op 白名单校验在鉴权之前**；
- `{"ok":false,"error":"Chưa đăng nhập"} / "not logged in"` → op 合法，卡在登录。

所以**零凭据就能把合法 op 全枚举**，再用「op 合法 + 未登录」确认存在性。op 清单不必在字符串表里——直接在页面内联 JS grep `op:'...'` / `op:"..."`（前端每调一个动作写一次），实测一次拿到 47 个。

拿到 op 表后按价值排序：读类（`sysmon`/`daylist`/`report`/`db`）> 出签名 URL 类（`uploadurl`）> 通知类（`announce`/`notify`，只验证存在，别真发）。全部 401 时它是**接口面地图**而非入口：记成「一个 session 打通后能做什么」的清单，回头集中打认证。

同族坑：`GET /api/db` 回 `410` +「页面是旧版，Ctrl+F5 重载」= **版本闸**，不是路由不存在；换 POST / 新版本参数再判。

## 4. ThinkPHP 6 控制器名神谕

TP6 路由不存在时会把**完整命名空间和控制类名**吐出来：

```
/api/admin → {"msg":"controller not exists:app\\api\\controller\\AdminController"}
```

一个 controller 名字典就能跑出**全部可用控制器**；每个控制器再用 `/api/<ctrl>/<action>`
枚举 action。比扫目录有效得多。

- TP5 的 RCE 全家桶（`?s=index/\think\app/invokefunction` 等）在 TP6 上**全 404**，别重复打。
- TP6 仍保留 `?s=captcha` 这类内置路由，用它验证“路由层活着”即可。

## 5. Laravel Sanctum SPA：CSRF 必须二次取

```python
s.get(B + "/api/v1/session")                  # → {"csrfToken":"...","authenticated":false}
s.headers["X-XSRF-TOKEN"] = csrf
s.post(B + "/login", json={"phone":..., "password":...})   # login 本身不验 CSRF

csrf2 = s.get(B + "/api/v1/session").json()["csrfToken"]     # 登录后 session rotate
s.headers["X-CSRF-TOKEN"] = csrf2                            # 不重取 = 后续 POST 全 419
```

- 两种头都发（`X-CSRF-TOKEN` + `X-XSRF-TOKEN`）兼容各版本。
- **常见误判**：把 419 当成“权限不够/被封”就放弃，实际只是漏了重取 token。

## 6. 同源判定（双域时顺手做）

两个 API 域名对**同一畸形输入**（如 `/content/999999999999999999999`）回**等长**的
`{"message":"Server Error"}` = 同一份代码；再用同组账密两边登录都成功 = 同一库同一打码策略。
孪生域不是两个目标，别重复投入。详见 `client-runtime-config-mining`。

## Pitfalls

- **419 ≠ 无权限**，是 CSRF；登录后必须重取 `/session` 再发 POST。
- **旧 cookie jar 会让服务端挂住，而不是报 401**：复用几天前的 session 文件打 `/api/v1/session` 会 60s 读超时，而同一刻 `curl` 打同一 URL 是 200/1.6s。判据是**裸会话能否通**——`requests.get` 不带任何 cookie 通 ⇒ 是票的问题不是网络的问题，重新登录换新 jar。多域（`x.foo.com` + `v1.bar.xyz`）的 cookie 灌进同一个 jar 还会抛 `CookieConflictError: multiple cookies with name XSRF-TOKEN`，先 `s.cookies.clear()` 再灌，取 token 用 `[c.value for c in s.cookies if c.name=="XSRF-TOKEN"][-1]`。
- **405 比 200 更值钱**：直接告诉你“路径存在，只是方法不对”。GET 字典扫一百遍也发现不了 POST-only 接口。
- **422 只读 `errors` 的 key**，不要读中文 message（文案会被本地化/截断）。
- **限流会污染 oracle**：429 之后所有探测都不可信，先停手降速。
- **同一路径的 404 与 401 可能来自不同层**（CDN 对 `/admin` 直接 404，对 `/api/admin` 才透传到应用）——逐路径确认，不要拿一个结论套全站。
- **会话过期会把整批端点变成 401 假阴性**：旧 cookie jar 过期后所有接口回同一句「请先登录」，很容易被读成「端点不存在 / 无数据」。探测前先打一发 `/me`（或已知正向接口）验票；401 一律先归因为「票问题」，再谈「没有这条路」。
- **登录页的 GET 与提交端点常不是同一个**：`GET /login` 只回页面，真提交在 `/dologin` 或 `/api/login/login`。前端抓不到就用缺参法把提交端点试出来。
- **「验证码错误」不等于「分支不可用」**：`account` 常是图形码（ddddocr 可解），`mobile`/`ba` 是短信码，`oa` 是微信 code —— 通道不同，先按 §3b 把字段名和通道对清楚再下结论。
- 打 500 做同源比对时用**明显非法的超长 ID**，不要用可能真实存在的 ID（避免触到业务逻辑）。
- **captcha 一次性绑定 session，每次尝试必须重取**：同一个 `captcha_id` 复用第二次必回 `invalid_captcha`，很容易被读成「OCR 不行 / 字段错」。ddddocr 在 4 位字母数字混合码上 **9/12 ≈ 76%** 是正常水位；`984e`/`79ee`/`66e8` 这类结果是 OCR 把字母认成数字，重取重认即可。
- **限流键可能含 username 而不只是 IP**：实测同 username 连打 12 次不触发 429，换 username 后第 5 次就 429 → 限流键是 (IP, 账号) 或按账号窗口累计。爆破按账号分桶，别拿一个号试到死。
- **bundle 里的 API base 常是运行时拼接的**：看到 `fetch("/api"+e)` 就说明真 API 在**同源** `/api/`，独立 API 子域（`xxx-api.target.com`）可能是空壳/旧版，全 404 不代表接口没了。先按同源路径打一遍。
- **oracle 的信噪比由号池来源决定，不由判据决定**：先用已知真号自证判据（实测 3/3 命中「已存在」），再上批量。报单截图 / 聊天附件 OCR 出来的号码跟平台注册库可以**完全无交集**——实测 19,835 条批量存在性查询命中 **0**，不是判据坏了，是这批号码属于客户/推荐人/陌生人而不是会员。批量前先用 20-50 条可人工核对的号跑一轮，命中率为 0 就**停下来换号池来源**，别把 5 万条跑完才发现白扫。

- **`Token:` / `Authorization:` / query 三载体做差分**：同一枚 token 分别放三个位置，报错从 `Token is required!` 变成 `Token is invalid` 的那个载体才是服务端真读的；三者都回 `required` ⇒ 值根本没被解析（头名大小写、前置层或字段名错），别急着判「token 无效」。
- **限流阈值实测，不从「打了几十次没锁」外推**：某员工登录口第 7 发即 429（约 6 次/窗口，按 IP）。测阈值只用不存在的账号，拿真账号探阈值会顺手把真账号锁掉。
- **改密/重置类端点常把「账号不存在」和「口令错」合并成一句**（`USERNAME_OR_PASSWORD_WRONG` 一类）⇒ 它不能当账号存在性神谕，也不能证明「改密成功」。这类端点只用不存在的 ID 做字段契约探测，禁止对真实账号发。

## support files

- `references/zq-sanctum-thinkphp-case.md` — 目标会员盘（Laravel Sanctum）+ 99内测（ThinkPHP 6）实测：419 修复、405 发现 POST-only 资金接口、422 导出 pin/expected_price 契约、TP6 控制器神谕。
- `references/moyu-kefu-saas-login-case.md` — 魔鱼客服（Chatwoot 风格 Go SaaS）实测：从主 bundle 的 `fetch("/api"+e)` 定位同源 API、`/api/auth/agent|merchant/login` 三元差分定字段、ddddocr 76%、visitor token 跨租户越权判定（`tenant_id` 参数被忽略 = 硬隔离）。
