---
name: bug-chain-escalation-matrix
aliases: ["低危怎么串成高危", "小漏洞拼大链", "单点怎么升级", "从信息泄露打到RCE"]
description: Use when 低危单点要拼成严重链：15 条链式与升级阶梯。
category: security
tags: "利用链,chain,升级,escalation,影响放大,impact,SSRF,IDOR,ATO,subdomain takeover,OAuth,缓存投毒,请求走私,CVSS"
metadata:
  tags: "利用链,提升定级,impact,chain"
  category: "security"
---

# 利用链拼接与影响放大（15 型 + 升级阶梯）

单个低危报告会被降级，**链式报告才定级**。本卡只回答一句：手上有 A，怎么把 B 接上，让攻击者拿到单独 A/B 都拿不到的东西（ATO / 资金 / PII / RCE）。

## 0. 十问过滤（30 分钟内跑完）

```
Q1  跨用户？        → IDOR/BOLA
Q2  跨租户？        → SaaS 最大乘数
Q3  泄漏凭据/token？→ secret 族（云/管理面尤其值钱）
Q4  预认证？        → 不需要社工
Q5  0-click？       → 不需要受害者交互
Q6  持久化（存储型）？→ 报告后还继续生效
Q7  能到内网/元数据？→ SSRF 链
Q8  读到源码/配置？ → 喂后续漏洞
Q9  能到 RCE/SQLi/admin？
Q10 可批量？        → 规模乘数
```

3+ YES = 可报；1–2 = 找连接器 gadget；0 = 弃。

## 1. 十五型链（A–O）

**A. 侦察 → 源码泄露 → 漏洞洪水**
`.git/HEAD` 可读 / `.js.map` 在 wayback / 公开 S3 有前端包 → 拉源码 → grep SQL 拼接、命令执行、反序列化、硬编码密钥、弱 JWT key、内部端点 → 逐个打活目标。
信号：`.git/HEAD` 回 `ref: refs/heads/main`；`target-frontend-assets` 桶。

**B. 子域接管 → Cookie/CSP/OAuth → ATO**
悬空 CNAME（GitHub Pages/Heroku/Fastly/Zendesk/Shopify/S3/Azure）→ 在对应 provider 注册同名资源 → 目标子域归你。接着三连问：主站 cookie 是否 `domain=.target.com`？CSP 是否放行该子域？该子域是否是 OAuth redirect_uri？任一 YES 就从小打小闹变成 ATO。三问全 NO → 弃。

**C. 开放重定向 → OAuth code 窃取 → ATO**
`redirect=`, `return_to=`, `next=`, `url=`, `r=`, `continue=` 任一处可跳外域 → 看它是否在 OAuth allowlist → `/oauth/authorize?redirect_uri=https://target.com/redirect?to=https://evil.com`。变体：`*.target.com` 通配 + 先做 B；`target.com.evil.com` 后缀绕过；`/oauth/../../redirect` 路径穿越。

**D. SSRF → 云元数据 → 云凭据 → S3 → 更多洞**
盲 SSRF（OOB 打点）→ `169.254.169.254/latest/meta-data/iam/security-credentials/`。IMDSv2 只放 PUT 时换面：GCP `metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token` + `Metadata-Flavor: Google`；Azure `169.254.169.254/metadata/instance?api-version=2021-02-01` + `Metadata: true`。拿到 AK 后 `aws s3 ls` 找源码桶，回到 A。内网跳板优先：6379 Redis、8080 管理面、9200 ES、8200 Vault。

**E. IDOR + 批量赋值 → 自升管理员**
IDOR 证明能碰别人对象 → PATCH/PUT 接受 `role/isAdmin/isOwner/plan/credit/verified/balance/permissions/group_id/subscription_tier` → `PATCH /api/users/{id} {"role":"admin"}`。

**F. 上传 → 管理面存储型 XSS → CSRF 装插件 → RCE**
SVG/HTML 在后台渲染 → 盲 XSS 取管理员 CSRF token+session → 用管理员身份调插件安装/webhook → 服务端执行。可试载体：`.svg` `.html` `.xml`(XXE) `.pdf`(注释 SSRF) `.docx/.pptx`(rels XXE) GIF+PHP 多语言、CSV 注入。

**G. 缓存投毒 → 存储型 XSS → 批量会话窃取**
未键控头（`X-Forwarded-Host`/`X-Forwarded-For`/`X-Original-URL`）反射进响应 → 投毒进缓存 → 所有访客吃 payload。变体：fat GET（CDN 忽略 body，源站读 body）、query 归一化差异。

**H. 请求走私 → 缓存投毒 → ATO**
CL.TE / TE.CL 前置代理与后端解析不一致 → 走私前缀污染下一个用户响应（跳转或回显 cookie）。
探测：发畸形 chunked，只有后端回 400。

**I. JWT alg 混淆 → 跨租户 ATO**
RS256 → 改 HS256 用**公钥当 HMAC 密钥**签 → 改 `user_id/tenant_id/role/aud`。变体：`alg=none`、`kid` 路径穿越（`../../../../dev/null`）、弱密钥 `hashcat -a 0 -m 16500`。

**J. GraphQL node() 绕 REST 鉴权 → 管理类型 IDOR**
REST `/admin/users` 有鉴权 → GraphQL `node(id:"AdminUser:123")` 同一对象无鉴权 → 读/改。附带：GraphQL batch / alias 绕 OTP 与字段级限速。

**K. 优惠券竞态 → 负价 → 白拿/套现**
并发打 coupon/refund/credit/subscription 端点（HTTP/2 single-packet 最准）→ 重复应用 → 叠加成负价 → 退成余额 → 买实物。

**L. SAML 里的 XXE → 文件读 → 云 AK → S3 源码**
SAML 断言收 XML → 注入 DOCTYPE 外部实体 → 读 `/etc/passwd`、`/proc/self/environ`、`~/.aws/credentials` → 接 D。同类：SVG 上传、DOCX/PPTX rels、SOAP、`application/xml` 的 REST。

**M. Self-XSS → CSRF → 记录页存储型 XSS**
payload 只在自己视图生效 → 找一个能替任意用户写该字段的 CSRF → 受害者看自己资料页时触发 → 窃会话。

**N. 老子域 CVE → 共享 cookie 横移到主站**
营销/博客子域跑老 WordPress/Drupal/Jira → 打公开 CVE 拿 RCE → 看 `Set-Cookie: domain=.target.com` → 伪造/窃取主站会话。
只证到"能读 cookie 域"为止，别导真实用户会话。

**O. 依赖混淆 → 构建 agent RCE → 部署密钥 → 生产**
从 GitHub/报错/lock 文件抠内部包名 → 在公共 npm/pypi/RubyGems/Maven 抢注 → 构建机装包执行 → 导构建机 env（部署密钥/IAM role）。
到 RCE 与 env 自证即止，不推生产。

## 2. 条件链对照（单点不够，缺 gadget）

| 单点 | 缺的 gadget | 成立后 | 档 |
|---|---|---|---|
| 开放重定向 | OAuth redirect_uri 收录该跳转 | ATO | Critical |
| 点击劫持 | 敏感操作可被框 | 动作被执行 | Medium |
| CORS 通配 | 带凭据请求能导出 PII | PII 导出 | High |
| CSRF | 转账/改邮箱/删除 | 状态变更 | High |
| 限速绕过 | OTP/重置 token 被爆破成功 | 认证绕过 | Med/High |
| SSRF（仅 DNS） | 内网服务可达并回显数据 | 信息/RCE | Medium |
| Host 头注入 | 重置邮件用注入 host 发链接 | ATO | High |
| Prompt 注入 | 读到别的用户数据 | IDOR | High |
| S3 可列 | JS 里有活的 API key | 密钥泄露 | Med/High |
| Self-XSS | 有 CSRF 能写入该字段 | 存储型 XSS | Medium |
| 子域接管 | 该子域注册为 OAuth redirect_uri | ATO | Critical |
| GraphQL 内省 | 有绕鉴权 mutation 或 node() IDOR | 数据访问 | High |
| 登出页反射 XSS | 能 CSRF 打到活跃会话 | XSS→ATO | High |

## 3. 按类的升级阶梯（每级都要有回显）

```
XSS:   alert(1) → document.cookie 可读 → 窃会话 → 代受害者发请求改邮箱/密码 → 盲打后台 → 管理员会话
SSRF:  DNS 外带 → HTTP OOB → 内网端口 → 云元数据拿 IAM → 用凭据读 S3/跨账号
IDOR:  读自己 → 读他人 → 批量读全量 → 写他人（改邮箱/角色）→ 删他人 → 跨租户
SQLi:  报错栈 → 布尔差分 → 拖数据 → 登录绕过 → INTO OUTFILE 落 webshell → xp_cmdshell
认证:  无锁定 → OTP/口令可爆 → token 复用越过登出 → token 经 Referer/日志泄露 → Host 头改投递 → 0-click ATO → 批量 ATO
```

## 4. 影响写法（决定定级的就是这一段）

模板：
```
An attacker can [确切影响] via [端点] by [方法],
demonstrated against test account [ID].
[N] users are affected. Requires [无认证/免费账号/付费账号].
```

- 给数字、给具体对象（"读到 #12345 的 API key、账单、2FA 恢复码"）
- 分 CIA：读=Confidentiality，改=Integrity，断=Availability
- 已演示 vs 理论要标清楚；为了不伤生产，演示到"最狠但可控"的一步

禁写："could potentially"、"might be able to"、"under certain conditions"。

## 5. CVSS 链式乘数

| 链结果 | 分数 | 关键向量 |
|---|---|---|
| 0-click ATO 任意用户 | 9.0–9.8 | AV:N/AC:L/PR:N/UI:N/C:H/I:H |
| 需点击 ATO | 8.0–8.8 | UI:R |
| 租户横移拿全租户数据 | 9.1 | PR:L/S:C |
| 预认证 RCE | 9.8 | C/I/A:H |
| 云凭据跨账号 | 9.1–9.8 | S:C |
| 链式绕管理面 | 9.0 | PR:N/UI:N |
| IDOR 批量 PII | 7.5–8.5 | PR:L/C:H/I:N |

链跨出原组件（子域 XSS 拿主站 cookie、SSRF 摸到云控制面）→ `S:C`，乘数最大。

## 6. 30 分钟链钟

```
0:00 定候选 → 0:05 十问 → 0:10 对号入座 A–O → 0:20 找连接器 → 0:25 写 PoC 步骤
0:30 决策：链成立→写报告 | 不成立→存档换面
```
30 分钟内证不出端到端就放下；只有在新面发现缺失 gadget 时才回来。

## 7. 不付钱的链（直接弃）

- Self-XSS + "如果攻击者能诱导用户…"
- CORS 通配 + "如果 credentials=true 就能…"（没证出来就是没证）
- SSRF 仅 DNS + "可用于访问内网"（拿不到数据就是没到）
- 开放重定向 + "可用于钓鱼"
- 限速绕过 + "可被用于爆破"（没爆出账号就是没到）
- 管理员本来就能做的事 + "这是安全风险"
- 需要受害者在本机跑二进制
- 同时需要 4 个以上前置条件

## 8. 反模式

把 A、B 当一条链报（其实是两个洞，拆开报两份）；没端到端 PoC 就写链（triager 一律判理论）；把要社工的写成 0-click；只列步骤不给响应体；链还没通就先写报告。

## 关联

`triage-validation`（7 问闸/去重）、`api-authz-idor-testing`、`business-logic-vulnerabilities`、`hunt-saml`、`subdomain-takeover`、`request-smuggling`、`cache-poisoning`
