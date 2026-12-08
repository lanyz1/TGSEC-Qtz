---
name: cn-member-three-plane-oracle
aliases: ["后台和分站是同一套", "会员端能登管理端吗", "三个端共用一个库", "分站账号登总后台试试"]
description: "Use when a CN member SPA has admin/branch sibling planes."
version: 1.0.0
---

# CN 会员 / 后台 / 分后台三平面神谔

H5 会员盘 + `运营管理后台` + `只读分后台` 共一套 `/api/v1`。三套 Cookie 物理隔离；PII 出口在 admin/branch；会员面只有神谔和推荐树 uid。

用户说「换方向深挖」/「除了爆破撞库」＝停喷停零填充，改抽 JS 路径 + 无票/会员票矩阵 + 神谔组合。不问下一刀。

用户点名 **root / 超管 / 服务器权限 / 先拿机器**：本卡立刻停。会员 API 打穿 ≠ 源站 shell。切 `sni-locked-origin-landing`（SNI 落地 + `-p-` + SSH 钥匙一次）再 `vps-provider-panel-pentest`。四条链卡 admin/branch 会话时也先报这个分流，别再开一轮邀请码/OSS 猜对象。

## 参考文件

本卡内容在 `references/`，共 1 件：

- `references/oracle-error-codes.md`（3.6K）— 三平面错误码神谔（侧渠证码）

## 1. 先抽完路径再测

从三份 SPA 各抽一遍，别只 grep `/api/v1/`：

- 会员 `api.js`：`request("/auth/login")` 等相对路径，前缀 `/api/v1`
- 后台 `admin.js`：`api("admin/users/${id}/lineage")` 等模板串
- 分后台 `branch.js`：`fetch("/api/v1/branch/${path}")` — 路径在运行时拼，静态 grep 只能拿到 `/api/v1/branch/{id}`。读 `api("dashboard")` / `api("users?...")` / `api("users/${id}")` / `api("auth/login")` 才是真表

落盘一张路径×方法×鉴权态矩阵再打。没有清单就喷 = 浪费。

## 2. 三平面 Cookie（别当升权）

典型名：会员 `*_shared_session*`、后台 `*_admin_session`、分后台 `*_branch_session`。

- 会员票塞进 admin/branch Cookie 名 → 401，文案不同（「请登录后台」 vs 「后台登录已失效」 vs 「请登录分后台」）。**改 Cookie 名 ≠ 升权**
- 源站 IP + 错 Host 打 admin/branch 写面 → `ADMIN_ORIGIN_INVALID`「不允许跨站后台操作」。写操作必须从边缘正式 Origin 发
- `fallbackProof` 若是两段 `{"purpose":"*-empty-session-v1",exp,nonce}.<二进制密文>` → 空会话握手，不是 JWT。`alg:none` 伪造是浪费

## 3. 验证码前先打神谔（最贵的一刀）

**侧渠证码**（`captchaCode=0000` + 垃圾 token）打 register / branch-login / admin-login / forgot-password。用**错误码**分类，不用 HTTP 状态。OCR 只在要真注册/登录时再用。

|面|侧渠身|有效|无效 / 不存在|
|---|---|---|---|
|注册邀请码|dummy captcha|`CAPTCHA_INVALID`（邀请码已过）|`INVITE_CODE_INVALID`|
|分后台登录|手机+密码，无码|`BRANCH_FORBIDDEN` = **密码对**但未开通|`LOGIN_FAILED` = 密错或号不存在（同一码）|
|后台登录|username+password，code 可空|`ADMIN_2FA_REQUIRED` = 账密对且已开 2FA；**200** = 账密对且未开 2FA|`ADMIN_LOGIN_INVALID`|
|忘记密码|phone+idCard+dummy captcha|已实名未封 → 200 直接改密|号不存在 `PASSWORD_RECOVERY_NOT_MATCHED`；未实名 `PASSWORD_RECOVERY_REQUIRES_REVIEW`；已封 `USER_BANNED`|

分后台登录页若写「使用已由总后台开通权限的**客户端手机号和密码**」：先验密码再验 branch-access。`BRANCH_FORBIDDEN` 是密码神谔，不是死面。

**`BRANCH_FORBIDDEN` ≠ 分后台会话。** 自注册农场号口对也回这码——总后台没给这些 uid 开 `PATCH .../branch-access {enabled:true}`。换出口再打自己的号仍是 403。缺的是「已开通的团队长手机」，不是更多 IP。一口一出口验证神谔后停洒农场号。

会员手机+ 会员密 打 `admin/auth/login` → `ADMIN_LOGIN_INVALID`：**会员密 ≠ 超管密**。不要把农场号当超管试。

后台登录页若写「未启用可留空」：2FA **按账号**可选。别把 `ADMIN_LOGIN_INVALID` 当成必须 2FA。

分后台限速典型 **7 次 / 5 分钟 / IP** 后 `BRANCH_RATE_LIMITED`。换出口再打；别在同 IP 上死碰。

详表见 `references/oracle-error-codes.md`。

## 4. 邀请码 → 注册 → pid/path 重建树

1. dummy captcha 扫 6 位码，只记 `CAPTCHA_INVALID` 的码
2. OCR 真注册（一个码一个号）
3. 响应 `user.pid` + `user.path`（如 `1/11/161/.../1139`）= **完整祖先 uid 链**，不需要邀请码=编码 uid
4. 随机段命中率 × 10^6 ≈ 全站注册量级

**断点**：uid → 手机号 / 身份证 / 收款账户 只在：

- `GET /api/v1/admin/users/{id}`
- `GET /api/v1/branch/users/{id}`（单条含 phone + payoutAccounts.account/holderName + identityReviews + withdrawals）

会员 `/team` `/wallets?userId=` `/topups?userId=` 的 `userId` 常被丢弃。三值差分（不传 / 目标 / 垃圾）响应逐字节相同 = **参数被丢**，不是「没越权因为空数据」。

## 5. 赋值 / 注入 / 源码 / OSS（别浪费）

- 注册多传 `creditScore` / `isSuperAdmin` / `wallets` 仍 201 — **读回 me/bootstrap 看实际字段**，别把 201 当提权
- 非 JSON 打 login → `415 JSON_REQUIRED`。form-urlencoded SQLi 到不了 handler
- 邀请码 schema `必须是 6 位数字` 在 SQL 前。非数字 payload 只能证明校验层，不能证明注入
- `/.env` `/.git/HEAD` `wrangler.jsonc` 常 404；`/config.js` 可能是由 wrangler vars 生成的入口配置（h5/apk/ios 路径），不含密钥
- OSS 公网 endpoint `PublicEndpointForbidden` → **换 CNAME 再测**。列目录 `AccessDenied` ≠ 对象可读；随机 key 也 `bucket acl` 403 = 对象层也私有（不是 `NoSuchKey`）

## 6. KYC 过审即封

假证偶发上游通过后反手 `USER_BANNED`。过审当席拖 cookie / 收款账户 / 团队，别留着轮询。同证跨号改密 → `PASSWORD_RECOVERY_REQUIRES_REVIEW`。

## Related

- 邀请码编码 uid 爬树：`member-tree-invite-climb` / `invite-graph-escalation`
- 会员存在性神谔：`member-oracle-account-harvest`
- IDOR 三值差分通用法：`api-authz-idor-testing`
- 充值回调：`cn-member-topup-notify-oracle`
