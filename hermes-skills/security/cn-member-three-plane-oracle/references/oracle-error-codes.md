# 三平面错误码神谔（侧渠证码）

侧渠：`captchaCode=0000` + 垃圾 `captchaToken`。分类看 `error.code`，不看 HTTP 状态。OCR 只在要真注册/登录时用。

## 注册邀请码 `POST /api/v1/auth/register`

| code | 含义 | 下一步 |
|---|---|---|
| `CAPTCHA_INVALID` | **邀请码有效**（先验邀请码） | 记码；OCR 真注册拿 `pid`/`path` |
| `INVITE_CODE_INVALID` | 码不存在 | 丢 |
| `VALIDATION_FAILED` + `邀请码必须是 6 位数字` | schema 在 SQL 前 | 别拿非数字当注入证据 |
| `PHONE_EXISTS` | 号已在库（若先验手机） | 存在性神谔 |
| `REGISTRATION_IP_LIMIT` | 同 IP 注册上限 | 换出口 |

随机 6 位命中率 × 10^6 ≈ 全站注册量级。

## 分后台 `POST /api/v1/branch/auth/login`（无验证码）

先验密码，再验 branch-access。登录页文案常是「客户端手机号和密码」。

| code | 含义 |
|---|---|
| `BRANCH_FORBIDDEN` | **密码对**，账号未开通分后台或已封。自注册农场号也走这码；**不是会话**，换出口再打自己的号仍 403 |
| `LOGIN_FAILED` | 密错 **或** 号不存在（同一码，不可分） |
| `BRANCH_UNAUTHENTICATED` | 无会话打 dashboard/users |
| `BRANCH_RATE_LIMITED` | 约 7 次/5 分钟/IP；文案常写「5 分钟后重试」 |
| `ADMIN_ORIGIN_INVALID` | 源站 IP + 错 Host 打写面 |
| `VALIDATION_FAILED` `请输入客户端手机号和密码` | 对象/`$ne`/数组被 schema 拒 |
| `JSON_REQUIRED` 415 | 非 JSON；form SQLi 到不了 handler |

`BRANCH_FORBIDDEN` 是密码神谔，不是死面。限速后换出口，别同 IP 死碰。

## 后台 `POST /api/v1/admin/auth/login`

`code` 按账号可选。登录页若写「未启用可留空」＝未开 2FA 的账号密码对即 200。

| code | 含义 |
|---|---|
| `ADMIN_LOGIN_INVALID` | 账或密错（用户名神谔通常合在一起） |
| `ADMIN_2FA_REQUIRED` | 账密对且已开 2FA |
| `ADMIN_2FA_INVALID` | 账密对、2FA 码错 |
| HTTP 200 + session | 账密对且 **未开 2FA** |
| `ADMIN_UNAUTHENTICATED` | 无后台票；会员票改 Cookie 名仍是这个 |

Cookie 名对、值废 → 文案变成「后台登录已失效，请重新登录」（区别于无名「请登录后台」）。改 Cookie 名 ≠ 升权。

## 忘记密码 `POST /api/v1/auth/forgot-password`

契约：`phone` + `idCard`（18 位） + `password`（新密 8–128） + 图码。空 body 的 `details` 直接吐字段名。

| code | 含义 |
|---|---|
| 200 success | 号已实名通过、证匹配、未封 → **直接改密** |
| `PASSWORD_RECOVERY_NOT_MATCHED` | 号不存在 **或** 证与已过审资料不符 |
| `PASSWORD_RECOVERY_REQUIRES_REVIEW` | 号存在但没有已通过的实名（含 pending/rejected） |
| `USER_BANNED` | 号已封（先验封禁，可能盖掉证匹配差分） |
| `VALIDATION_FAILED` | 缺字段或图码错；图码错会盖掉存在性差分 |

同证改别的号 → `PASSWORD_RECOVERY_REQUIRES_REVIEW`。过审号被封后，forgot 也走 `USER_BANNED`。

## 会员登录 / 其它

| code | 含义 |
|---|---|
| `CAPTCHA_INVALID` | 图码错；盖掉账密差分 |
| `LOGIN_FAILED` | 账密错（过了图码之后） |
| `USER_BANNED` | 已封 |
| `UNAUTHENTICATED` | 无会员票 |
| `IDENTITY_REQUIRED` | 资金写面要实名通过；pending 也挡 |
| `IDENTITY_NOT_MATCHED` | 上游三要素不过 |
| `IDENTITY_TOO_FREQUENT` | 实名提交间隔（常见 60s） |
| `CREDIT_NOT_ENOUGH` | 办卡档位信用分不够 |
| `TOPUP_NOT_FOUND` | 别人的充值单 / 错单号空间 |
| `PAYMENT_SIGNATURE` | 回调订单对上了，卡签名 |
| `JSON_REQUIRED` | 必须 JSON |
