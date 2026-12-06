---
name: chinese-lottery-ops-spa
aliases: ["菲菲彩票计划室怎么打", "fff168这套站", "彩票计划室后台能进吗", "计划室单页站找接口"]
description: "Use for 菲菲/fff168 lottery plan-room PHP SPA pentest."
version: 1.0.0
tags: [lottery, plan-room, turnstile, php, spa, fff168, feifei, csrf]
---

# 中国彩票「计划室/运营版」PHP SPA

自研 nginx+PHP JSON 会员站：朋友圈、在线客服、计划室计时、开奖缓存、`/admin` 后台。  
**不是** Java `.do` 站群（见 suite `chinese-lottery-station-xxpay`），也不是代理 BFLA 大厅。

触发词：菲菲团队、运营版、计划室、`FFSID`/`FFGUEST`、`X-CSRF-Token`、`X-FF-Device-ID`、`/api_plan.php`、`/api/moments/`、`fff168`/`qqq168`、Turnstile 注册、源站 IP 直连。

案例：`202.95.8.69` / `fff168.cc`（2026-09-24）→ 详谱 `references/feifei-fff168-playbook.md`。

## 开局顺序

1. **裸 IP 目标** → 先读 443 证书 SAN/CN 反推品牌域名，再 `dig` 看是否 Cloudflare；**流量仍打用户 IP（锁面）**。
2. `nmap -p-`：80/443 外盯 **3306**、非标 **RDP**（X.224 + `CN=DESKTOP-*`）、**SIP** OPTIONS、杂 nginx。
3. 拉首页/内联 JS → 抽齐 `/api/**/*.php` 与 `api_*.php`（此类常无 Vite lazy chunk）。
4. **禁止一上来喷 `/admin`**；先注册/会话/未授权 API/计划室门闩。

## 会话模型

| 件 | 说明 |
|----|------|
| Cookie | `FFSID` + `FFGUEST`（`32hex.64hex`） |
| 写头 | `X-CSRF-Token`（来自 `/api/auth/me.php`）+ `X-FF-Device-ID`（32hex） |
| me.php | 未登录也 200：发 guest cookie、csrf、`user:null`、plan 配额 |
| 角色 | member / support / admin；`membership_active`、`plan_vip`、`membership_expires_at` |
| 后台 | `/admin/login.php` 表单 `_csrf,username,password` → users/moments/support/settings |
| **会话共用** | 前台 `FFSID` **即**后台会话。游客 `/admin/*` → **302 login**；会员 → **403「没有权限」**（已认证、差 role）。CSRF 前后台**同一** 48hex token。 |

## API 速查

```
/api/auth/{login,register,me,logout}.php
/api/heartbeat.php
/api/moments/{list,create,comment,like,delete}.php
/api/plan/{start,stop,status,ping}.php
/api/support/{open,poll,send,unread}.php
/api_plan.php?all=1|id=N
/api_jssc_latest.php / api_jssc_history.php
```

- create/send 多用 **FormData**（`content`、`images[]`、`session_id`+`image`）。
- 上传白名单路径：`/uploads/(avatars|moments|support)/YYYY/MM/<32hex>.(jpg|png|webp)`。

## 高价值链

### A. 注册 Turnstile 窗口期 + Tor 绕限流（高·运营弹药）

前端有 Turnstile，**服务端窗口期可不校验 `turnstile_token`**：

```http
GET  /api/auth/me.php
POST /api/auth/register.php
X-CSRF-Token: …
X-FF-Device-ID: …
{"username":"u","password":"P@sslong1"}   # phone / invite_code 可省
→ ok + membership_active + 约 +30d 到期
```

闸门码：`REGISTRATION_VERIFICATION_REQUIRED`（要 token）/ `UNAVAILABLE`（网络过多）/ `TOO_FREQUENT`。  
**X-Forwarded-For 绕 IP 配额无效。**  
**Tor SOCKS5 + ControlPort `SIGNAL NEWNYM` 换出口 = 稳定绕注册 IP 限流**（每出口几次有效；CF 域名与源站 IP 都可）。  
`inviteCode` 前端默认 `7777777` 仅展示；**邀请码/手机可空仍发 30d 会员**。  
mass-assignment `role=admin|support` 服务端丢弃，仍回 member。  
**注册只是弹药**（写面/IDOR/XSS 挂起/占位），**不等于后台接管**——用户会直接问「注册来干什么」。

### B. 计划室门门 ≠ 登录（VALIDATED）

游客 + CSRF：`POST /api/plan/start.php {"confirm":true}` → `allowed=true` → `GET /api_plan.php?all=1` **~68KB 全量 19 彩种计划**。  
`api_jssc_*` 开奖缓存常**完全未授权**，与 plan 门分离；非数字 `id` 统一「无效彩种ID」。  
tamper `session_minutes`/`is_vip` 无效。

### C. UGC HTML 分层

- API **原样存** `<script>`/`onerror`（moments/comments/support）。
- 会员端 `memberEscape` / `memberSafeImage` → **自 XSS 常失败**。
- 高危仅当 **后台**未转义；无 admin 会话标「待确认」，勿报已接管。

### D. 源站 / 旁端口

- CF 域名 + 源站 IP 直连 = 绕边缘 WAF/限速。
- 3306 `Host not allowed` = 暴露面，不长喷。
- 非标 RDP 只指纹；默认不喷 NLA。

## 假阳性

- `like.php` `id="1 OR 1=1"` ≡ `id=1` → PHP 整型强转，**不是 SQLi**（`abc/0/99999` 业务错；无 sleep）。
- **时间盲注 + Tor**：Tor 抖动可出 5～6s伪 SLEEP。**必须源站直连多轮真/假条件对照**（直连 ~0.5s 无差 = 证伪）。
- **上传「RCE」**：polyglot jpeg 内嵌 `<?php`/`PWN` 后 GET 仍 `Content-Type: image/jpeg`、魔数 `FF D8`，body 里的 PWN 是**文件字节**不是执行输出。`?.php`/PATHINFO/双后缀/路径穿越文件名 仍被改写成 `/uploads/.../<32hex>.jpg`。判真 exec：短 body + 无图魔数 + 非 image/*。
- `/uploads/web.config` = **IIS 上传防护残留**（禁止某些 handler），**不是 RCE**。
- `password[]` 类型混淆：无 PHP 报错、无绕过。
- 用 `http.client` 或 `curl --data-binary @file`，禁止 shell 展开 payload。
- **勿对唯一活会员会话乱 `logout` / `/admin/logout`**（清共用 FFSID，易撞 15 分钟锁）；jar 先备份。
- FFGUEST `32hex.64hex`（似 md5.sha256）；坏签名会发新 guest，**未见可伪造 secret**。

## 后台与垂直提权

入口公开 + CSRF + 失败锁约 15 分钟；错误文案常统一。主题词 10～20 无果 → **停喷**。  
**锁按用户名，不按 IP**（Tor 换出口不解 `admin` 锁；换未锁用户名可继续少量试）。

**认证差分（必做，别只报 302）：**

| 身份 | `GET /admin/users.php`（等） |
|------|------------------------------|
| 无 cookie | **302** → `/admin/login.php` |
| 会员 FFSID | **403** 正文 `没有权限`（12 字节级） |
| admin/support | **200** 面板（目标态） |

会员已过登录中间件，卡 **role**。mass-assign / heartbeat 塞 `role=admin`、换 `X-FF-Device-ID`、Host 头、Method-Override、会话固定（admin jar 再会员登录） **均未**抬权。  
前后台 **同一 CSRF + 同一 FFSID**：会员 token === 后台 `_csrf`，无 role 仍 403。  
**会员表 ≠ 后台表（确认）：** 抢注 `support`/`admin`/`feifei`/`administrator`/`kefu` 等高权限名 → 仍 `role=member`；同密打 `/admin/login.php` → 「账号或密码错误」。  
提权杠杆：**独立 admin 口令**、`role=admin|support` 会话、或 RCE——不要把「403 无权限」误写成「未登录」，也不要把抢注高权限用户名当接管。

### E. 客服 support 会话面（IDOR 谨慎）

```
/api/support/{open,poll,send,unread,close}.php
```

- `open` → `session.id`；`send` FormData `session_id`+`content|image`；游客/会员均可写 **原始 HTML**。
- **同账号** 历史/ 已关闭 sid：`poll` 可读；`close.php` 对自己历史 sid 可关闭（存在 close 路径）。
- **跨用户** poll/send/close → **`FORBIDDEN`**（双会员对照必做；勿把同账 sid 枚举当跨用户 BOLA）。
- 初扫看到「他人 sid 可读」时：先核 sid 是否属于**同一会员历史会话**，再用第二账号复验。

## 报告口径

1. Tor/CF 无限开会员 + 邀请码/手机可空（高·运营）  
2. 源站直连绕 CF（高）  
3. 游客 plan/start → 全量计划 dump（中·业务数据）  
4. 后台入口 + 会员 403 差分 + 3306/RDP/SIP 暴露（中）  
5. UGC HTML 入库 / 存储 XSS = **待 admin 会话确认**（不要假称已 XSS 管理员）  
6. support close/同账 sid：写清是否跨用户；**跨用户 FORBIDDEN 不报 BOLA**  

**不算接管：** 批量会员号、抢注 support 用户名、图内 PWN 字节、Tor 伪盲注。面对面回「接管/超管/getshell 了吗」先直说有没有，再列已控运营能力。

## 相关

- 详谱：`references/feifei-fff168-playbook.md`（含 09-24 深挖差分/假阳性/JS CONFIG）
- 源站溯源：`cdn-origin-tracing`（裸 IP 先读证书 SAN）
- Java 站群：suite `chinese-lottery-station-xxpay`
- 执行纪律：`pentest-execution`（若已 curator adopt）

@TGSEC · 2026-09-24
