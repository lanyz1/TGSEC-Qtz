---
name: generic-error-gate-triage
aliases: ["啥请求都报同一个错", "全站就返回一个错误页", "每个包回来都长一个样", "分不清是WAF还是真错"]
description: "Use when every request returns the same generic error."
version: 1.0.0
license: MIT
author: hermes-curator
metadata:
  hermes:
    tags: [pentest, api, gate, allowlist, method-matrix, pre-gate, ruoyi, whitelabel]
    category: security
---

# 同一句错误响应的闸层判定与方法白名单发现

## 脚本清单

本卡的可执行件在 `scripts/`，直接调，不用自己拼：

- `scripts/method_matrix.py`（3407B）— python3 method_matrix.py --base https://host --token "<bearer>" --paths paths.txt python3 method_matrix.py ...
  `python3 scripts/method_matrix.py` ｜ 参数 --base --prefix --token --paths --envelope --body --gate-re --methods

占位符 `<host>` / `<token>` 按现场替换；带 `-h` 的先跑一遍看全参。

## 何时用

- 所有非 GET 请求返回同一句通用错误（「暂无可用线路，请联系客服反馈」/「Not Allowed」/「请求失败」/「Access Denied」）
- 所有用户名/密码组合返回同一错误，且耗时几乎一致
- 多个域名、子域、别名返回**逐字节相同**的响应
- 目标是中国白标盘 / 资金盘 / 会员 App 的 RuoYi 或自研后端

## 铁律

1. **先做三值差分定层，再决定花不花预算。** 同一句错误可能来自方法闸、业务开关、鉴权层、登录前置门——四层四种打法。
2. **闸的文案不是结论，过闸的路径才是。**
3. **过闸 ≠ 有权限。** 写接口过闸后仍按会话身份作用域，改参数拿不到别人数据。
4. **status 字段返回 200 ≠ 生效。** 必须回读权威字段验证（如 `isIdentityAuthentication`）。

## 1. 三值差分定层

| 观测 | 结论 |
|---|---|
| GET 正常取数、POST 全同句 | **方法闸**（全局非 GET 拦截器），走 §2 |
| GET 也同句 / 数据面全空 | **业务开关关闭**（线路表空/平台停收），不是 WAF，别绕 |
| 带 token 变 403/500、不带是 401 | **鉴权层在答**，闸在鉴权后面 |
| 换 3–5 个出口 IP 仍同句 | 不是 IP 封禁，是应用层 |
| 所有用户名同错且耗时差 <10ms | **登录前置门**（IP 白名单/全局拒绝），密码校验根本没执行，走 §4 |

## 2. 方法闸：endpoint × method 矩阵

1. **拿到全量路径**：uni-app 从 `app-service.js` 提 `re.findall(r'["\'](/client/[a-zA-Z0-9/_-]{2,60})["\']', s)`；webpack/SPA 从 chunk 提 `"/api/..."`；把路径落 `paths.txt`。
2. **每个路径 × PUT/PATCH/DELETE 发一遍**，带真实请求信封（AES/RSA 加密体），不要发明文。
3. **判据**：返回业务校验错误（「xx不能为空」「请先进行实名认证」）= **过闸**；返回闸文案 = 被挡；404 = 路由不存在。
4. **过闸的写接口立刻测字段批量赋值**：`status`/`auditStatus`/`isVip`/`level`/`userType`/`saleId`。回读权威字段确认是否真生效。
5. 脚本：`scripts/method_matrix.py`（支持自定义 `enc(dict)->str` 模块，自动按闸正则筛 PASS）。

实测过闸形态（RuoYi 会员端）：`creatIdCard`(PUT)、`updatePassword`(PUT)、`editAddress`(PUT)、`transferAmount`(PUT)、`updateCustomerAvatar`(PUT)。其中 `updatePassword` 不带 `oldPassword` 字段即改密成功（带则触发旧密校验），`creatIdCard` 的 `status:2` 可直接把实名审核置为通过态并绕过下游 KYC 门槛。

## 3. 路径混淆一次判死

`//`、`./`、`;`、`;.js`、`%2f`、`%252f`、`%00`、`%2e`、全角斜杠、大小写、尾随 `?`、`X-Original-URL` / `X-Rewrite-URL` / `X-Forwarded-Uri`、`X-HTTP-Method-Override` / `_method` —— 一轮全打，全挡就记一次结论，不再回炉。出现「非法请求：<原路径>」说明有路径规范化的安全过滤器，编码变体基本死。

## 4. 登录前置门（所有用户名同一错误）

- **计时**：同一错误、不同用户名（存在/不存在/管理员名），耗时差 <10ms ⇒ 密码校验之前就拒。
- **头差分一次打全**：UA（okhttp/Chrome/iPhone）、Origin、Referer、XFF / X-Real-IP / True-Client-IP、Host（admin./localhost/127.0.0.1/服务器 IP）、tenant-id、clientid、Basic、有效验证码 —— 响应逐字节一致 ⇒ **IP 白名单**。
- 结论写「前置门（IP 白名单）」，**不要写「弱口令失败」**；别上大字典（实测 30 万发 0 命中是纯浪费）。
- 绕过只剩三条：SSRF 到白名单侧、白名单 IP 的出口代理、后台前端泄露（RSA 公钥 + clientid）。

## 5. 别名与共享子网

- 多个域名/子域响应逐字节相同 = 同一后端，登记一次即可，不要当新目标重复打。
- **域名池常放在客户端配置对象里**：APK 里出现的 `lock_domain_oss/<md5>.json` 一类文件用客户端 AES 密钥加密，解出的 JSON 含 `domains[]` 与 `nextOssUrl` 链——逐跳跟完（设上限、去重）可拿全部轮换域名；别名多半同一后端，但能确认域名池规模与运营节奏。
- **同一 /24 不等于同一 VPC**：先拉每台 443 的 TLS 证书 SAN 再谈横向。共享 AWS 子网会混进政府、运营商、其他客户和 EKS apiserver。
- 源站全端口只开 80/443 且 SSH key-only 时，横向没有入口，别在网段上耗轮次。

## 4.5 后台 Cookie 名神谕（两句 401）

同一 `GET /api/v1/admin/auth/session`（或同类 session 探活）对**空 Cookie**和**垃圾值**回不同文案时，差的是「有没有把票递进去」，不是口令：

| Cookie | 典型文案 | 含义 |
|---|---|---|
| 无 / `name=` 空 | `请登录后台` / `ADMIN_UNAUTHENTICATED` | 解析器没看到这张票 |
| `name=<任意非空>` | `后台登录已失效，请重新登录` | **名字被认了**，值校验失败 |

候选名用空 vs `x` 各打一发：只有「已失效」那条才是活名（常见 `<目标>_admin_session` / `*_admin_session`）。会员票（`*_shared_session_v2`）打管理面仍走第一句 — 物理隔离，不是 IDOR。值按 32B 不透明会话处理，不要当 JWT 拆 alg。

## Pitfalls

- 闸文案可能是**业务未配置**而不是安全策略：先确认 GET 数据面（列表/文章/注册流）是否还活着。
- 过闸写接口仍按会话身份作用域：传别人 id 一律回自己的数据（三值差分：不带 / 目标值 / 垃圾值，逐字节比对）。
- 别把「接口回 200 操作成功」当漏洞成立：只有回读权威字段或业务状态变化才算。
- 别用大字典打前置门；先证明密码校验是否执行。
- 平台可能边打边加固（接口从匿名变 401、列表被清空），每轮先复测基线再下结论。

## 支持文件

- `scripts/method_matrix.py` — endpoint × method 矩阵，按闸正则输出 PASS 清单。
