# 运营后台（console/admin）定位与打点

后台是「用户库 + 导出接口」的所在地，价值高于任何单点越权。找它有一套固定打法。

## 1. 别因为同站模块 404 就判「没有后台」

后台几乎总是**独立 vhost**：`console.` / `admin.` / `manage.` / `backend.` / `gm.` / `cms.`。
线索来源：CT 日志、前端 JS 里 axios 的 baseURL、ES 审计日志里出现的域名、老脚本里遗留的域名常量。
同 IP 不同 vhost 可能是同一套代码（**错误页字节数完全一致**就是线索），但路由前缀不同（常见 `/api/*`）。

**推论规则**：在**一个入口**上把 `admin/manage/console/gm/backend/system` 模块全打成 404，只能得出
「这个入口没挂后台模块」，推不出「平台没有后台」。这两件事被混为一谈，会直接丢掉整条最高价值链。

## 2. 401 是「路由存在」的铁证，404 才是不存在

对候选路由同时打 GET 和「带假 JSON 的 POST」，只看状态码分流：

| 响应 | 含义 |
|---|---|
| `401 {"code":401,"msg":"请登录后操作"}` | 路由真实存在且被鉴权中间件保护 ⇒ 后台就在这里 |
| `404` + 9 字节 `Not Found` | Express 默认页，该路径不存在 |
| `200` + HTML | 可能是 SPA 落地页 |

一次探完价值最高的几条：

```
/api/user/list   /api/user/page   /api/user/export   /api/user/info
/api/index/index /api/common/init /api/common/captcha /api/user/login
```

- `/api/common/captcha` 未授权出 PNG ⇒ 有验证码登录流（需 OCR + 会话 cookie）
- `/api/user/login` 返回「User center already closed」这类**固定文案** ⇒ 登录入口被关闭，别在爆破上耗时间
- `/api/common/init` 回「未知参数」⇒ 路由活着，参数名猜出来可能泄露站点配置

## 3. 鉴权绕过电池（跑完再判死）

路径变形（**必须与基线同 method**）：大小写、双斜杠、尾斜杠、`.json`/`.html`/`;.css` 后缀、`%2f`、`%00`、`/.`、加 `?page=1`。
鉴权槽位：`Authorization: Bearer`、`token:`、`access-token:`、`X-Token:`、`X-Access-Token:`、`Cookie: token=`、`Cookie: accessToken=`、query `?token=`。
把**自家游客 JWT**和**零凭据铸出的令牌**都塞一遍。

全 401 ⇒ 中间件是硬的。转去拿凭据，不要再变形——按路由注册的中间件基本不认路径花招。

## 4. 审计日志索引是后台情报金矿

先 `_cat/indices` 拉全量，再按名字过滤 `admin|gm|manage|console|back|sys|auth|staff|operator`。
`gamemanager` / `admin-log` 这类索引往往是后台自身的审计流，文档形如：

```json
{"context":{"username":"admin","ip":"<真实IP>","geoip":{...}},"message":"密码认证成功!"}
```

**能拿到**：管理员账号名、真实登录 IP/城市、内部模块 ID（`__console__` / `__gamemaster__`，含 `signal:list` / `action:reload`）、网关节点名（`gateway-9092`）、远程配置里的内网端点（`gameserver: ws://127.0.0.1:3100`、`payment: http://127.0.0.1:3361`）。
**拿不到**：令牌、明文密码、哈希 —— 日志只记「密码认证成功/失败」。搜 `token`/`password` 命中 0 就是 0，别反复搜同一组词。

## 5. 零凭据令牌机：先测 claims 可控性，一轮定生死

公网 `POST /login {"username":"任意"}` 就发 token 的服务：立刻 base64 解 JWT 看 claims。

- `username` 被原样回写 ⇒ 身份字段可控，但**只对签发它的服务有效**
- `scope` / `grand_type` 硬编码 ⇒ 升权无门；用 `scope`/`uid`/`grand_type`/`partner` 参数注入验证**一次**即可
- 拿它打其它消费者通常 audience 不匹配：游戏连接器 `410 invalid token`、后台 REST `401`

一轮验证不成立就收手。不要拿同一枚令牌去试第二十个服务——那是拿时间换零信息。

## 6. 这一层打不动时，把缺口说准

后台在、路由在、登录关、中间件无绕过 ⇒ 缺的是**一枚管理员会话**。
正确动作是去找会话（浏览器 localStorage 落盘日志、前端错误上报、ES 里可能存在的会话索引），而不是继续爆密码。
对外报结论时写清「门在哪、锁是什么、缺哪把钥匙」，不要写「到极限了」。

## 7. 自定义「安全验证」中间页：不是 404，也不是 SPA 兜底

国产站群/商城套件（ThinkPHP + Layui，页面带 `/hzw-system-security.html` 这种固定名字）会在登录前插一页
「安全验证」：`<form action="/hzw-system-security.html">` 提交 `security_code` + `_csrf_`，服务端校验后回
`{"code":1,"url":"/admin/login"}`。

- **这一页本身就是后台存在的铁证**，别记成「后台不存在」。它还免费送路由：同页里的 `$.get("/admin/index/order_info.html")`
  直接写出真实后台前缀与路径。
- 安全码由运营者设定，**不爆破**；正确动作是顺着页面里的 `$.get/$.post` 把路由表抠出来，逐条打一发。被安全中间件
  放行的路由会回业务 JSON：`{"code":0,"msg":"抱歉，需要登录获取访问权限！","url":"\/admin\/login.html"}` = 路由存在、只差会话；
  `404` = 模块名不对；`301 → /hzw-system-security.html` = 仍在安全验证后面。
- **要让浏览器带 JS 跑在源站而不是 CDN 上：** Chromium 起 `--host-resolver-rules=MAP <host> <origin_ip>` + `ignore_https_errors=True`；
  `curl --resolve` 只能拿静态响应，过不了 JS 挑战页，也跑不出标题/正文。

## 8. 马甲盘/品牌族：后台常从「资产主机」的证书里掉出来，且两套栈要分开判

同一运营者用一套模板铺多个域名（换皮盘）。找到一个之后，它的后台往往不在自己的 apex 下，而在**家族里某台资源主机**的证书上。

- **CT 要打在你从数据里拿到的每一台资产主机上，不只主域。** 商品图/文件/头像主机（`file.*`、`img.*`、`oss` 前置域）常与
  API、后台共用同一张或相邻证书：
  `https://api.certspotter.com/v1/issuances?domain=<asset_host>&include_subdomains=true&expand=dns_names`
  去重 `dns_names` 后常直接吐出 `admin-prod.<brand>` / `agent.<brand>`，以及**同模板其它品牌的同名后台**。
  拿到名字先 GET 根路径：回 SPA 壳（子路径全 404、hash 路由）就是独立应用，值得单独摸接口表；
  `nginx` 默认页/404 则记「占位无应用」。
- **客户端与管理端可以是两套框架。** 同一品牌下客户端回 `"Successful operation"`（Java/ThinkPHP 风格），管理端回
  `The password field is required.`（Laravel）——凭据、token、漏洞假设都不通用，必须各自指纹化、各自打一发默认口令即止。
- **低权 token 先在管理端打一发，再谈别的。** 回 `身份验证失效` / `没有登入` = 独立 token 存储，停止重放，
  转去找管理端自己的登录口与账号；上传口（`/api/file/upload`）同理是独立中间件，它回 `没有登入` 不代表登录后就放行。
- **接口数量本身就是「这是不是管理面」的判据。** 客户端只有十来个 `/api/*`（登录/充值/提现/商品），管理端 bundle 里
  是 `/api/(user|manager|agent|deposit|withdraw|file)/*` 几十个——按前缀分组抠出来，就是管理面的完整功能表。
- 后台的名字不是证据，**同模板复现才是**：同一套端点字面量出现在第三个、第四个域名上时，把它们记成一个产品族，
  一次打穿等于全族打穿；对全族只维护一张接口表，不要每台重写。
