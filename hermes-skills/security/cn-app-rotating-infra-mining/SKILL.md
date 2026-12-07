---
name: cn-app-rotating-infra-mining
aliases: ["域名轮换从TXT挖", "解析记录里找真域名", "资产一直在换怎么盯", "DNS记录能挖出后端吗"]
description: "Use when a CN app hides rotating domains via DNS TXT."
version: 1.0.0
license: MIT
author: hermes-curator
metadata:
  hermes:
    tags: [apk, dns-txt, doh, openim, rotating-domain, cos, qr, identity-reconciliation]
---

# CN App 轮换域名与 IM 基础设施挖掘

## 何时用

- APK 里写死的业务域名已经死掉（A 记录为空），但 App 还能正常登录
- 需要从客户端反推「当前业务域名 / 当前 IM 域名」
- 目标客服/聊天系统是 OpenIM 二次开发（错误体 `errCode/errMsg/errDlt`）

## 1. APK → DoH TXT 拉当前域名（最有效的一刀）

Flutter/uni-app 包里搜 `type=TXT`，会看到同一域名被多个 DoH 提供方并行解析
（`cloudflare-dns.com/dns-query`、`dns.alidns.com/resolve`、`doh.pub`、`doh.360.cn`、`dns.google`）。
**这个域名本身 A 记录常常是死的，TXT 才是活配置：**

```bash
curl -s 'https://dns.google/resolve?name=<domain>&type=TXT' -H 'accept: application/dns-json'
curl -s 'https://dns.alidns.com/resolve?name=<domain>&type=TXT' -H 'accept: application/dns-json'
```

TXT data 常是 base64，解出来是逗号分隔的**当前**域名列表（业务 + IM）。
实测：`dnstongxin.com` A=空，TXT=`Z2J1d2tlLmVnbHN3LmNvbSxjaGF0LnRvbmd4aW5saWFvLmNvbQ==`
→ `gbuwke.eglsw.com,chat.tongxinliao.com`。

## 2. OpenIM 指纹表

| 探针 | 返回 | 含义 |
|---|---|---|
| `POST /api/auth/user_token {}` | `{"errCode":1001,"errDlt":"userID is empty"}` | 路由存在，需 secret + userID |
| `POST /api/auth/user_token {secret,...}` | `errCode 1002 secret invalid` | secret 不对 |
| `POST /api/conversation/get_all_conversations {}` | `header must have token: 1001` | 有 token 就能读会话 |
| `GET/POST /api/auth/get_admin_token` | `404 page not found` | 未暴露 |

- 默认 secret（`openIM123` / `tuoyun123` / 品牌词 × 数字）实测 **571 个候选全灭** ⇒ secret 是随机生成的。
  它只能从服务端配置/泄露里拿，**不要在 secret 上无限烧预算**。
- OpenIM 的 token 与业务平台 JWT **不通用**：平台 JWT 打 `/api/user/get_users_info` 回 `1505 TokenUnknownError`。

## 3. 业务端与 IM 端前缀不同

- `/api/*` = OpenIM 网关（auth/user_token、conversation/*、user/*、friend/*）
- `/account/*` = 业务端（注册/登录/密保/短信），实测常见：
  `/account/register/precheck`、`/account/register`、`/account/login`、
  `/account/captcha/slide/challenge`、`/account/captcha/slide/verify`、
  `/account/code/sendp`、`/account/security/questions/options`
- 判据：`/api/account/*` 全 404 而 `/account/*` 回业务 JSON ⇒ 两套前缀。
- 注册开关也可从错误体读出：用户名注册被关时回 `20033 RegisterMethodDisabled`；
  手机号注册回 `slide captcha required`。

## 4. 二维码 = 运营方群入口

- 会员端 `cms/contact/list` 的 `qrImage` 存在 COS：桶不能列，但**对象可直接 GET**。
- `zbarimg -q qr.png` 解码；实测得 `io.openim.app/joinGroup/<gid>`（官方交流群），
  另一张是 `example.com` 占位（假的，不要当情报）。
- 价值：进群 = 运营方公告/用户名单/收款信息；前提是先在该 IM 有账号（token）。

## 5. 身份体系对账（必做，回答“IM 和目标是同一个库吗”）

用 token 交叉验证，不靠推测：

```
平台会员 JWT  → OpenIM /api/user/get_users_info   = 1505 TokenUnknownError
IM 访客 token → 平台会员 API /api/client/user/info = 20015 缺少安全请求头
```

结论口径：**IM 库 ≠ 主库**。IM 只有聊天里用户自报的信息（手机/姓名/卡号），
没有实名、身份证、银行卡全量；主库（注册用户表）只存在于平台后台/DB。
访客体系的 id（visitorId）与会员 uid 也不对应——注册 uid 35803 后 IM 仍是 visitorId 776。

## Pitfalls

- **OOB 信标被互联网测绘命中不要当战果**：UA `Mozilla/5.0 zgrab/0.x`、`path=/`、`ref=""`、来源是扫描器 ASN
  ⇒ 全球测绘，不是目标后台。真后台回调会带图片完整路径或 Referer。
- **客服二维码常是占位图**（`example.com`）：解出来先看域名，不要兴奋。
- **Flutter 同一模板多品牌复用**：同一个 `libapp.so` 壳会被改成多个 App（健康/IM/资产），
  域名要按 App 分别 strings 提取，别拿 A 包的域名去打 B 包。
- 业务域名轮换后旧域 A 记录会死：**先查 TXT 再提 DNS 失败**，否则会误判“基础设施已下线”。
