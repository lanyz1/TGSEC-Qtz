# 白标 IM `/v1` 后端：配置面、注册字段 oracle、短信死路

适用：Flutter/白标 IM（hexinda/tsdd 系）的 `libapp.so` 里出现 API 域；前端路由很多，但 API 前缀是 `/v1`。

## 1. 从 Dart 到 API base

- blutter `pp.txt` 里 grep **裸域名**（只 grep `https://` 会漏）：
  `grep -aoE '[a-zA-Z0-9.-]+\.(com|net|org|top|cc|vip|xyz|cn|io|app|space|site)' pp.txt | sort -u`
- 同时 grep `String: "/v1/`、`/user/`、`/wallet/`、`/config/`、`amazonaws.com|myqcloud.com`；白标 IM 的 API base 常是 `https://<api-host>/v1`。
- `GET /v1/config/all`、`/v1/common/appconfig` 常**未授权 200**，直接给 `register_mode`、`register_captcha_on`、`wallet_on`、`withdraw_on`、`customer_service_url`、`feature_toggles`。
- `GET /health` 回 `{"db":"up","redis":"up","status":"up"}` = 后端/DB/Redis 活着；不要拿它当“已攻破”。

## 2. 认证路由与字段 oracle

- `POST /v1/user/login` 的字段是 `username` + `password`；传 `phone` 会得到“用户名不能为空”。
- `POST /v1/user/register` 的字段是 `zone`（区号）+ `phone` + `password` + `username` + `code`；`country_code`/`area_code`/`countryCode`/`country` 都会被忽略，只有 `zone` 让错误从“区号不能为空”推进到“验证码不能为空” ⇒ **字段名 oracle：每次只换一个字段，看错误是否推进**。
- `POST /v1/user/sms/registercode` 是发码端点；回“发送短信验证码失败”= SMS 供应商/配置坏了，注册线到此为止，不要继续猜固定码（`123456`/`000000`/`888888` 都回“验证码无效”）。
- `/v1/admin/*`、`/v1/console/*`、`/v1/manage/*` 全 404 时，不要判断“没有后台”：后台可能在另一个 vhost / 另一个端口；但在这类白标 IM 里通常就是没有对外 admin。
- 登录无锁定时可以小矩阵试 `admin/admin123` 等默认口令，但不要长跑：登录接口在大量请求后会变慢/超时，先单发确认基线。

## 3. 判读

- `wallet_on=0` / `withdraw_on=false` 表示这个 IM 后端没有钱包面；别把 `/v1/wallet/txpwd/status` 的 401 当“钱包可打”。
- `customer_service_url=""` 表示该后端没有配置客服；真正的客服可能在另一个站（H5 的 `cs.<site>`）。
- 对象存储（`*.s3.*.amazonaws.com`、`*.cos.*.myqcloud.com`）常只放 `logo.png`；桶不可列、配置/APK 键 403 时，判“CDN 只读”，不要在桶上耗。
- SMS 坏掉时，注册/找回密码/短信登录全死；别再试万能码，转「已有账号登录」或「其他资产」。

## 4. Go/proto 资金盘/理财盘会员盘（`callingCodeId` / `inviteCode`）

- 注册字段：`username`/`phone`/`password`/`confirmPassword`/`callingCodeId`/`code`/`uuid`/`inviteCode`。错误阶梯逐个暴露：`REGISTER_CONFIRM_PASSWORD_EMPTY` → `CAPTCHA_EMPTY` → `CAPTCHA_ERROR` → `REGISTER_ACCOUNT_INVITE_CODE_ERROR`。
- 区号字段不是 `callingCode`/`areaCode`/`countryCode`（全被忽略），而是 **`callingCodeId`**；值从公开 `GET /v1/calling-code` 取（中国 = `id: "1"`）。
- `inviteCode` 必填且校验存在性（`邀请码不存在`）。先试平台默认码：`100001`（本案命中）、`10001`、`1000001`、`888888`、`666666`、`123456`、`000000`、`111111`；注册成功后再用同号注册会回 `REGISTER_ACCOUNT_ALREADY_EXITS`，可用来确认账号已建。
- 验证码 `GET /v1/captcha` 返回「随机前缀 + base64 JSON」时按 `encrypted-envelope-api-reversal.md` §2b 解；图片用 ddddocr，OCR 纠错表 `o/O→0 I/l→1 S→5 B→8 g→9 Z→2`（本案把 `8460` 读成 `846o`，纠错后过）。
- 注册成功响应 `data` 里**直接带 token**（decode 后 `{"expire","token"}`），不等登录；登录可能因客户端信封差异回 `LOGIN_PASSWORD_ERROR`，不要因登录失败判注册失败。
- 会员 API 的 `userId`/`memberId`/`parentId` 查询参数全部被忽略（`strconv.ParseInt` 严格校验）；JWT 是 RS256，`alg:none` 被拒；`type/uType/level` 批量赋值被忽略——这四条都试过再判「无 IDOR」。
- `/v1/admin/*` 404、`admin.*` 子域 dnsx 2 万字典 + CT 都不存在时，后台大概率在内网/独立域名；不要在随机防封域上继续爆 admin。
