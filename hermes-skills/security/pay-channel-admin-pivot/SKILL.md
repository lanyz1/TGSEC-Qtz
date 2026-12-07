---
name: pay-channel-admin-pivot
aliases: ["证书SAN里翻出支付后台", "支付后台怎么横向进去", "充值链接里藏了管理口"]
description: "Use when recharge open_url or cert SAN yields pay admin."
version: 1.0.0
metadata:
  hermes:
    tags: [payment, jeepay, merchants-sign-in, open_url, yunxinda, recharge, cert-san, base64-login]
    related_skills: [white-label-pay-admin, sibling-platform-pivot, chinese-fund-scam-platform-pentest, login-protocol-reversal, attack-surface-rotation]
tags: [支付旁线, Jeepay, 商户后台, open_url, 证书SAN, 云信达]
---

# 支付通道 / Jeepay 管理面枢轴

主站业务后台锁死、用户禁注册时：从**会员充值链**和**支付证书 SAN** 挖商户/通道管理登录面。

触发：`recharge/create` 回 `open_url`、收银台跳转第三方、证书 SAN 含 `*.xxxx.com` 野卡支付域、
`manager-pc|merchant-pc|agent-pc`、`/merchants/sign_in`、`/api/anon/auth/validate`、云信达/Jeepay。

**不是**：彩虹易支付（→ `epay-admin-pentest`）；worldpaypp/芋道（→ `white-label-pay-admin`）；
主站会员全库（支付后台 ≠ 主站注册表）。

## 1. open_url → Rails 商户登录

```
POST /api/recharge/create   # 任意可登会员 token
→ data.open_url
跟链 → 常落地：
  GET/POST /merchants/sign_in
  字段：merchant[login]
        merchant[password]
        merchant[google_passphase_or_transaction_password]
  标签：帐号或 email / 密码 / 谷歌验证码或支付密码
```

`/users/sign_in` 常空壳 SPA；`/admins/sign_in` 常 404。短试密未进：**登录页 true / 会话 false**。

## 2. 证书 SAN 野卡同面扩

```
openssl s_client -servername HOST -connect HOST:443 | openssl x509 -noout -text | grep DNS:
```

一串 `*.apex.com` → 对 `api.|www.|merchant.|admin.` + apex 探 `/merchants/sign_in`。
同表单 = **同面**（实测 zjrgne6gw / elrotkmg / zhaltrrema）。

## 3. Jeepay / 云信达登录契约

同族：`manager-pc.` `merchant-pc.` `agent-pc.` `ys.` + `*-uniapp.`

```
GET  /api/anon/auth/vercode → imageBase64Data + vercodeToken
POST /api/anon/auth/validate
  # 前端 gBase64.encode — 全字段 Base64：
  ia=username  ip=password  vc=captcha
  vt=vercodeToken  mc=googleCode(可"")  lt="WEB"
```

缺 `lt` → `参数有误[参数lt必填]`；商户/代理试 `MCH`/`AGENT`。
前端搜 `function login({username` 或 `/api/anon/auth/validate`。

| 回包 | 含义 |
|---|---|
| 验证码有误 | 密码未验 |
| 用户名/密码错误 | **真凭据 oracle** |
| code:0 + token | 命中 |

ddddocr/vision 不稳：循环刷 vercode，直到非验证码错误再计字典轮。

**默认口令必试（血泪）**：Jeepay 开源演示/OEM 常见超管用户名就是 `jeepay`，密码 `123456`。
短字典若只喷 `admin/manager/yunxinda` 会整表「用户名/密码错误」——**漏掉 `jeepay` 等于白跑**。
命中后头带 `iToken`，立刻拉 `/api/current/user` + 分页 `/api/sysUsers` `/api/mchInfo` `/api/agents`。
有「还可尝试 N 次…锁定 5 分钟」= 按账号锁，停喷保号。

## 4. 主站登录契约（挖 open_url 前置）

廉政/惠民 ThinkPHP 族：

```
POST /api/common/login {"mobile":"…","password":"…"}
→ data.token
Header: Access-Token: <token>
GET  /api/recharge/channelList
POST /api/recharge/create  → data.open_url
```

`/api/user/login` 常与假路由同形「网络繁忙」——先换 `common/login` 再判出口限速。

## 5. 收银页 vs 商户后台

| URL 形态 | 判定 |
|---|---|
| `/fx-collection/` `/orders/<uuid>` 标题收款台/收银台 | **收银**，不是运营后台 |
| `/merchants/sign_in` 帐号或 email + 谷歌/支付密码 | **商户管理** |
| `manager-pc.*` + `/api/anon/auth/vercode` | **Jeepay 管理端** |
| 外链 Matomo「Sign in」 | 统计面，单列 true/false |

## 6. 口径纪律

- 支付/Jeepay 会话 ≠ 主站会员注册全库；别充「全站用户」。
- 第三方后台先验归属（SAN/基建/品牌）；商务链 = 供应商非目标。
- 交付：命令 + 结果清单 + 登录页 true/false 表；骂「老注册」后禁同法增量注册。
- **用户问「是目标站的吗 / 你就交付了？」**：交付**第一句**写归属表——通道供应商 / 审核 Referer 疑似域 / 主站本体——禁止把 Jeepay 超管包装成主站会员后台。证据链：`recharge/create`→`open_url`→`pay.yunxinda`→`manager-pc`；ISV 名（如沧州科技）写进对账。
- **用户喊「打穿 / 拿到 root」**：先出 **主站超管 + root 的 true/false 表**，再报旁线。Jeepay 会话 true **禁止**写成 root=true。root 死因模板：宝塔入口未破 / SSH password 开但短名单未中 / TP WAF / 上传仅 CDN / 无 3306。
- 全量 `/api/payOrder` 后务必做 **mchOrderNo × 主站 members.id 交叉**；0 重叠就停「回挂会员」幻想，改旁线或信标域。

## References

- `references/qinglian-66-pay-jeepay-2026-11.md` — 66.203.144.80 字段级实证（jeepay 打穿、2.5 万单、信标 Referer、归属/root 对账）
