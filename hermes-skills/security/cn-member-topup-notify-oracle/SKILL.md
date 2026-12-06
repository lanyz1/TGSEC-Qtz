---
name: cn-member-topup-notify-oracle
aliases: ["充值回调能改金额吗", "KYC过了就被封", "充值通知不验签", "审核通过马上封号"]
description: Use when CN H5 topup notify or KYC approve-then-ban.
---

# CN 会员 H5：充值回调神谕 + KYC 过审即封

适用：白标/资金盘 H5，admin `payment-config` 写死 `NOTIFY_PATHS`（legacy POST form + hongtu/jeepay GET）；或会员 `POST /identity` 几分钟回 `approved` 随即 `USER_BANNED`。

成功口径：钱包入账 / 后台会话 / 库。`TOPUP_NOT_FOUND`、`PAYMENT_SIGNATURE`、假证 `approved` 都只是门闲，不算拿到。

## 0. 先停喷口

操作员说「其他方向」「除了爆破撞库」之后：当场 kill 邀请码/零填充/吉祥码遍历。`inviteOut-id` 差值打散 = 随机发号，继续填零不会出库。

同机 `/24` 上 Ops/Gitea/宝塔默认页 = colo 邻居，不当主目标。H5 写死的客服 IM 域没有 cookie/账号互通证据就不打。

## 1. 充值窗 → 真下单

1. `GET /api/v1/topups` （或 bootstrap 里的 `topup_start_hour`）。窗外 = `TOPUP_CLOSED`。时区头/`X-Forwarded-*` 打不开窗。
2. 用**还活可登**的号登录。`identityStatus=rejected/unsubmitted` **不阻止下单** — 不要等 KYC。
3. `POST /api/v1/topups` body 用列表里的 `id`（`legacy:555` / `hongtu:2007`）+ `amountCents` 落在 min/max 内 + 32B `requestKey`。
4. **整份 order JSON 落盘**（`orderNo`/`payUrl`/`status`/`issueCode`）。记录器 `body[:40]` 会把 `orderNo` 截断，截断后打 notify 必 `TOPUP_NOT_FOUND`。
5. `issueCode=PAYMENT_CASHIER_URL` 且 `payUrl=""` = 该通道没收银台，换返了 `https://` payUrl 的通道。

## 2. 回调字段神谕（必须真单号）

admin 前端固定：

```
legacy  → POST /api/v1/payments/notify     (application/x-www-form-urlencoded)
hongtu  → GET  /api/v1/payments/hongtu/notify
```

Nest/资金盘常见变体（路径参数 = channelType）：

```
POST /api/recharge/notifyUrl/{channelType}
```

先用空 JSON `{}` 扫 `channelType`：Nest `Cannot POST`/`404` = 路径错；业务串 `error`/`签名`/`参数` = **路由已命中**。`channel` 与 `channelType` 不是同一列——以订单 JSON 里的 `channelType` 为准。

| 回显 | 意思 | 下一刀 |
|---|---|---|
| `PAYMENT_FORM_REQUIRED` | JSON/XML 被拒 | 改 form-urlencoded |
| `API_NOT_FOUND` / `Cannot POST` | 方法/路径错 | hongtu 只 GET；legacy 只 POST；Nest 换 `notifyUrl/{channelType}` |
| `TOPUP_NOT_FOUND` / `订单不存在` | 查询键对不上 | 换字段名；别用截断的平台前缀 |
| `PAYMENT_SIGNATURE` / `签名` | **订单已命中**，签名严 | 停弱钥喷；去 admin/env/源站/通道配置拿 `key` |
| `error`（无具体码） | 路由命中但 body 不符契约 | 换 form/JSON、补 `innerOrderNo`/`thirdPartyOrderNo`/`amount` |
| `success` / 钱包增 | 入账 | dump wallets |

**hongtu 查询键 = `mchOrderNo`**（丢它就 `NOT_FOUND`，带真 `orderNo` 就 `SIGNATURE`）。`sign=true` / 空 / `0` / `123456`/`<目标>` 等弱 MD5 **全是 SIGNATURE** — 一轮即停，不要开字典。

**平台内单号 ≠ 上游收银台单号。** legacy/Nest POST 用平台 `innerOrderNo`/`QY…` 仍 `NOT_FOUND` = 它查的是网关 `tradeNo`/上游单。上游单从 payUrl HTML 抽（`#orderNo` / hidden `order_no`）；三方 H5（friendshubs / mingri-mobile）先拉 SPA 抽 `order/pay/info` 再用其 `orderId` 去打 notify。

## 3. 热收银台（payUrl 还活时打）

1. GET payUrl，落 HTML。抽 `fetch("../bankcard/<UPSTREAM_ID>")` 这类相对路径。
2. 相对路径按**收银台目录**解，不是会员域。例：页在 `https://pay.example/index/index/trace_to_the_source` 且 JS 跳到 `xmgpay…/cashier/quicks.Yufu/index2` → API 在 `https://xmgpay…/cashier/quicks.Yufu/bankcard/<ID>`。
3. 当场 POST 绑卡/确认。回 `{"code":400,"msg":"禁止下单"}` 或 `请重新拉单` = **这单已作废**，别锤；新拉一单赶热口。
4. 收银台金额可以比 `amountCents` 少几分（通道抽成），不是精度洞。

负金额 / 1 分钱 → `AMOUNT_INVALID` 且会把桩位说出来，不要重复。

## 4. KYC：独证过审 → 当秒 dump → 预期被封

1. 每号独立 18 位校验位身份证 + 独立姓名。同证给第二个 uid 会一直 `pending`。
2. `POST /identity` 后 30s 轮询，预算 4–10 分钟。别把 8 分钟 sleep 塞进一条 terminal（会 420s 超时丢结果）。
3. `status=approved` **当秒** `GET me/identity/wallets/payout-accounts/bootstrap` 并绑卡。cookie 几分钟就 `SESSION_EXPIRED`；过审号随后 `USER_BANNED`，挂在它名下的农场下线常一起死。
4. 忘记密码：已绑定的本人手机+该证 = `success`；换号同证 = `PASSWORD_RECOVERY_REQUIRES_REVIEW`，不是 ATO。
5. 注册 mass-assign `role/creditScore/identityStatus=approved` 回 201 但登录后字段丢弃。办卡最低档要信用分（常 1500）；推荐分要**下线实名审过**才给。
6. 下一批：换证、换出口、过审立刻 dump，别留着登。

OCR：4 位字母数字用 ddddocr；`0000` 不过。验证码冷却期间只打无码面。

## 5. payUrl 落到易支付/牛牛支付时

收银台域（`pay.*` / `xmgpay.*` / 标题「牛牛支付」）常是彩虹二开。**不当主目标**；只从这抽回主站 notify 要的 `pid`+KEY。详细后台攻击面走 `epay-admin-pentest`。

1. 先拉 **`/doc_old.html`**（V1 完整字段）和 `/doc/index.html` 的 `catalogList`。V1：`sign=md5(升序串+KEY)`，`sign`/`sign_type`/空值不参与。`GET /api.php?act=query&pid=N&key=0`：**`商户密钥错误` = pid 活**；**`商户ID不存在` = 跳**。从文档示例 `1001` 左右小段扫，**不要从 pid=1 开溜**。
2. `submit.php` 带坏 sign 回 **`MD5签名校验失败`** = 契约对了差 KEY。文档示例 KEY（`89unJUB8…`）和 `md5(123456)` 等 32 位常见值**从不中活密**，一轮即停。
3. 商户登录：`/user/login.php` `type=1` 邮箱/手机+5bc6码；**`/user/login.php?m=key`** `type=0` 商户ID+32 位 KEY，仍 POST `ajax.php?act=login`（**没有 `keylogin` act**）。极验 `gt==md5("123456")` + `success:0` = **不验验证码**。`act=reg` 「未开放商户申请」 = 注册关了。
4. `act=qrcode` 无鉴权吐 `openid.php?sid=` — 微信绑定入口，**不是登录会话**。`findpwd.php` 字段是 `account`+`code`+`pwd`+`pwd2`。
5. payUrl 主机的 `certspotter` 东弜域是支付标签群，不当主目标。反查源站 IP 拿到的 CF 站（与会员盘无 cookie 互通）不打。

## 6. 源站 SNI 锁 + 后台真登录口

1. 源站 **SNI 必须是 origin 主机名**（证书/CNAME 上的 `relay-origin.*` 一类）。对 IP 加 `Host` 而 SNI 不对 = `TLSV1_UNRECOGNIZED_NAME`。SNI=源站名但 `Host` 换成 `admin.`/`pay.`/`api.` = **默认 nginx Welcome**（常 615B）— 这不是新 vhost。只有 SNI+Host 双中 origin 名才出 H5/后台/API。
2. 后台登录从 JS 抽：`api("admin/auth/login")` → `POST /api/v1/admin/auth/login` JSON `{username,password,code}`。**`/api/v1/admin/login` 是 404**，别在错路径上喷。
3. Origin 错 = `ADMIN_ORIGIN_INVALID`（换成允许的兄弟域 Origin 只绕这一码，**不绕 IP 限流**）。口令错 = `ADMIN_LOGIN_INVALID`。cookie 名从 JS `removeItem`/登录成功 Set-Cookie 钉；有值但废 = 「已失效」，缺名 = 「请登录后台」 — **不透明会话，不是 JWT**。旧 `admin_api_key` 通道常已删。
4. origin `:22` banner `OpenSSH_*` + `Permission denied (publickey)` = **只认公钥**，不要开口令喷。

## 7. 汇报

操作员问「能不能拿到」时第一句：钱包/后台/库 拿到没。没拿到 = 卡在 `SIGNATURE` / `USER_BANNED` / `TOPUP_CLOSED` / `ADMIN_2FA` 哪一扇。死掉的 SQLi/IDOR/mass-assign/走私不写进进度。

terminal 常只回 1 行；真结果在 `loot/*.json`。脚本自己 `print` 关键码 + 落盘。

## Pitfalls

- 用假 `orderNo` 打 notify 得 `NOT_FOUND` 就说回调死——路由活着，等窗真下单。
- hongtu POST = `API_NOT_FOUND`；只 GET。legacy GET = `API_NOT_FOUND`；只 POST form。
- 把 `fallbackProof` / 空会话 handshake 当登录票 — `/me` 仍 UNAUTH。
- XSS collector 里 Censys/curl 自命中 ≠ 运营打开。
- `返自己的 /me` + `x-*-account-id` ≠ IDOR（`ACCOUNT_CHANGED` 是绑定）。
- 轮询中 `SESSION_EXPIRED` 先 OCR 重登，别当 KYC 被拒。

## Related

- 收银台落到易支付/牛牛 → `epay-admin-pentest`（本卡只抽 pid/KEY 回主站 notify）
- 空会话 `fallbackProof` → `shared-origin-session-sync`
- 代付/出金门梯 → `payment-gate-ladder-probing`
- KYC 墙在 `_initialize` → `member-kyc-wall-triage`
- 后台 2FA → `admin-ga-gate-pentest` / `totp-gate-bypass`
