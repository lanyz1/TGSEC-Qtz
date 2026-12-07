# t-io「炎聊」/ mytio IM 部署实测（2026-10 梦联 / 红船）

一套基于 t-io 的商业 IM（前端 `yliao_new_web`，服务端 API 前缀 `/mytio`）。
本次是博彩盘「梦联 APP」的内置聊天系统，架在独立 IP（非 CDN）上。

## 指纹

- SPA `<title>yliao_new_web</title>`；`/static/js/client-*.js` 里 `apiBaseUrl:"/mytio"`
- 任意响应下发 `set-cookie: tio_session=s00100...`（t-io 会话名）；`/mytio/config/viewmodel` 回 `session_cookie_name:"tio_session"`、`api_ctx:"/mytio"`
- 裸端口谱：主 API :80、Web SPA :82 / :443、t-io socket **:9325/:9326**（非 HTTP：GET 无响应/超时，别当 Web 扫）
- 证书 CN 常是轮换域之一（本例 `wb50u.cn`）——用证书把同 IP 上多域归并
- `POST /mytio/config/base` 直接 gzip 且**不带 Content-Encoding**，按 magic `1f 8b` 自己解

## 最关键的一条：只吃 form 表单

所有 POST 用 `application/x-www-form-urlencoded`。发 JSON 一律：

```
{"msg":"无效参数","ok":false}
```

换 form 后同一参数立刻出业务语义 —— 整条线唯一的解锁点，卡在「无效参数」时先换格式再怀疑参数名。

## 免鉴权端点

1. `POST /mytio/config/base`、`/mytio/config/viewmodel`
   → 整份客户端配置（gzip）：`sitename`、`alirtc.app.id`、`trtc.sdk.appid`、`bsResUrl`（资源域）、
   `group.qr.url`（群二维码 base URL）、`withdrawRate`、`app.one.key.login.is.open.flag`、`secret.chat.*`
2. `POST /mytio/config/query` `configName=<精确名>`
   → 完整配置记录 `{id,name,value,title,remark,createtime}`（sitename id=3、group.qr.url id=159）
   限制：只认精确名；无 list 接口；`configName=<id>` 无效；配置表 159+ 条；`configName=sitename'` 无 SQLi（参数化）
3. `POST /mytio/sms/beforeCheck` `biztype=2&mobile=<手机号>`
   → 已注册 `{"msg":"手机号已注册"}`；未注册 `{"ok":true}`
   = **全站手机号存在性 oracle**（未鉴权、无明显限速）
   ⚠ 实证：**主站注册的手机号在 IM 直接算已注册 → IM 用户表与主站共用**，拿到 IM 会话 ≈ 拿到用户库
4. `POST /mytio/anjiCaptcha/get` `captchaType=blockPuzzle`（form）→ gzip 验证码 JSON（AJ-Captcha 滑块：originalImageBase64/jigsawImageBase64/token/secretKey）
   `POST /mytio/sms/send {biztype,mobile,captchaVerification}` 缺二次校验 → 「二次校验参数不能为空」= 发码必须先过滑块
5. `POST /mytio/register/1` → 「仅支持手机验证码注册」；`/register/2` 载荷：
   `{code, agreement:"on", loginname, pwd:_(密码), nick:"梦联用户"+尾5位, inviteCode, inviteUid, email, superpwd, tradepwd, paypwd}`
   注册成功后前端只 `push('/login')`，**不自动发会话**

## 登录墙：IP 白名单（硬）

`POST /mytio/login` → `{"msg":"当前IP不在登录白名单中","ok":false}`（JSON/form 同结果）

实测无效的绕过（别重复）：

- 头：X-Forwarded-For / X-Real-IP / X-Client-IP / True-Client-IP / CF-Connecting-IP / Forwarded（后端读 nginx `proxy_set_header` 覆盖后的值或 socket IP）
- 参数：`type=app`、`client=app`、`from=app`、`platform=android`、`isApp=1`、`p_is_safari=1` → 不改结果
- 路径：`/login2`、`/app/login`、`/pc/login`、`/web/login`、`/admin/login`、`/sys/login` → 全 404
- 配置名猜了 110+ 变体（login.white.ip / loginIpWhitelist / whiteIpList …）全未中 → 白名单大概率写在 application.yml，不在 config 表

结论：要么拿到白名单内的 IP（办公网/VPS/跳板），要么在**受信主机上**找 SSRF 从 localhost 打。

## 关联：同产品分发层的两个泄漏点

- 下载站 `GET /api/download/urls`（免鉴权）→ 实时域名池 + `androidDownloadUrl`(APK 直链) + 轮换 iOS 落地域
- 该站任意响应 `set-cookie: ...; Domain=<IP>` 会**直接把后端真实 IP 喷出来**（本例 `Domain=18.167.105.217`）——看到 `Domain=` 是 IP 立刻扫那个 IP
- 官方群二维码（`/v1/official-group.qrcodeUrl`，EdgeOne 地域墙）→ 中国住宅代理取图 + `cv2.QRCodeDetector` 解码 → `http://<裸IP>/?g=<群ID>&applyuid=&invitecode=` = 裸 IP 分发站

## 未完成

- t-io socket(9325/9326) 二进制协议未逆：App 侧登录可能走 socket，或可绕开 HTTP 白名单（待验）
- 管理员会话 / 后台前端未定位
