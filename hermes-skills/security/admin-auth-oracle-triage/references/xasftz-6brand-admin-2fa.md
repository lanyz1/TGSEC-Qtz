# xasftz 六盘口后台 2FA 硬化实测（2026-10）

目标族：人民资产 / 供销社 / 共富基金会 / 国家追缴 / 华为资本 / 汇丰，6 品牌 15 域。

## 拓扑（别踩的两个坑）

- **六盘口共用同一个数据库**：拿主站账号能直接登进测试实例 `zc123` ⇒ 打穿任一实例等于全部。
- `123.xasftz.cn` CNAME → **`eo.dnse4.com` = 腾讯 EdgeOne**。之前扫的 `43.159.98.107/.99.102` 是**边缘节点，不是源站**；边缘上的 6379/9000 是 `Lego Server` 端口复用，不是真 Redis。
- `oslmini.xasftz.cn` → `159.75.57.7` 是 **COS 桶**（`/` 返 `AccessDenied` XML、任意路径返 `NoSuchKey` 也是 XML），不是应用服务器。看到 S3 风格 XML 就当对象存储处理。
- 源站至今未定位；CDN 后的 80/443 全部是边缘。

## 后台形态

- SPA：`https://<host>/admin/`，**单 bundle** `assets/index-<hash>.js`（本案 1.08 MB），内含 **46 个 chunk 名**。
- 登录 `POST /api/admin/login {username, password, googleCode}` → 顶层 `{"token":...}`；前端存 **localStorage `admin_token`**，请求头 `Authorization: Bearer`。
- JWT payload `{uid, role, iat}`，**HS256，无 `exp`**。
- 89 条 `/api/admin/*` 路由（从 bundle 正则提）。

## 2FA 判据实测

| 提交 | 返回 |
|---|---|
| 不传 `googleCode`（任意用户名，含 `admin'-- -` / 随机串） | 401 `请输入谷歌验证码` |
| 任意 6 位 + 错口令 | 401 `账号或密码错误` |
| `googleCode` 传 `null`/`0`/`[]`/`{}` | 400 `参数错误`（强类型绑定） |
| 第 4~5 次错口令 | 401 `登录失败次数过多，账号已锁定，请23分钟后再试` |
| 不存在的用户名连打 3 次 | 不锁，仍 `账号或密码错误` |

## 已验证无效（同族目标直接跳过，别再投）

- `alg:none` / 空密钥 → 401
- **合法用户 token 重放 89 条 admin 路由 → 全 401** ⇒ admin 与 app **独立签名密钥**，role 伪造无意义（扫后台要空票 + 持票两轮）
- rockyou 全量 14.3M（14s）+ 目标词变异 4.9k → 密钥未破
- 类型混淆、IP 头（XFF / X-Real-IP / True-Client-IP / Forwarded）、备用登录 8 条、登录口 SQLi 10 payload → 全灭
- 14 实例 × 89 路由 × GET+POST = **1246 发零未授权**
- `.env` / `.git/config` / `config.yaml` / sourcemap → 全 404
- `/api/app/upload/image` 对任何文件回 400「请选择图片文件」（含此前成功过的 PNG 配方）⇒ 该口已收紧

## 后台 chunk 挖掘产出（手法模板，非本目标专属）

| chunk | 产出 |
|---|---|
| `Login-*.js` | 登录契约、token 存储位置（localStorage） |
| `AssetRetireApplicationList-*.js` | 后台 `PUT` 可改 `realName/phone/idCard/status/expectedAmount` |
| `Hd10CustomerList-*.js` | 后台可向用户发消息（`msgType:1` 文本 / `2` 图片） |
| `UserList` / `RealNameVerificationList` | 全量用户、身份证正反面字段名（`idCardFront/Back`） |

**XSS sink 误报**：46 个 chunk 里只有 2 处 `innerHTML`，形态都是 `el.innerHTML = s; ... el.textContent` —— 这是**纯文本提取/消毒**，detached div 不执行脚本，**不是 sink**。真 sink 只看 `v-html` / Element Plus `raw-content` / `dangerouslyUseHTMLString` / `:href` 拼 `javascript:`。本案 0 处 ⇒ 同源偷 token 无落点。

## 同族平台旁路（未进后台也交付的）

- 实名**不走公安核验**：GB 11643 校验位合法的合成号 `310101198503151232` 直接通过；重复提交回「该证件号码已申请过」= 证件号存在性 oracle。
- 清退单状态 **15 分钟自动 4→5**（非人工审批）⇒ 公证员工作台自助开放（`GZY-2026-4782`，3 单/天）。
- 派单只给打码姓名 + 地区 + 金额；按 `orderNo` 取详情**全 404** ⇒ 打码数据不可用。
- 支付页纯手工转账（支付宝/微信/银行卡）⇒ **无网关、无回调**，伪造支付一条路不通。
