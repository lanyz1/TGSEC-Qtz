# yzecku 钓鱼套件 · 被 CF + 入口门票双重锁住的运营后台（2026-10）

> 案例价值：演示「CF 质询 + 源站 UA 门 + 64hex 入口 cookie」三层叠加时，
> 怎么把浏览器里的门票抠成裸 HTTP 通道，再用状态码差分定位隐藏后台 location。

## 目标定性

- `yzecku.com` / `yzecku.org`，2026-10-25 注册（Dynadot，同秒同证书），CF NS。
- WhatsApp「链接设备」盗号钓鱼件：假安全中心骗 8 位配对码。
- 架构：443 = PHP 门页（桌面 UA → `403 Please use a phone or tablet`）；
  `:2083` = Node/NestJS 后台 API + Vite 移动端 SPA；另有一套 Brauser 远程浏览器实例
  （未授权可分配实例、输入号码、取回实时配对码）。

## 三层门怎么过的

1. **CF Under Attack (443)**：桌面 Chrome + UA 末尾追加 ` Mobile` + `xdotool` 物理点击
   Turnstile 复选框。纯 CDP 点击会被识破死循环。
2. **源站 UA 门**：同一招顺带解决 —— CF 当它是桌面（发可解挑战），源站中间件看到 `Mobile`
   就渲染移动版。
3. **入口门票 `__Host-ws_gate`（64 hex）**：`:2083` 无此 cookie 一律 404。
   从 CDP `Network.getAllCookies()` 取出后直接 `curl -H 'Cookie: ...'` 复用 → **门票是长期的，
   不是一次性会话**；直连速率 10–11 req/s（浏览器内 7.8）。

## 隐藏 location 差分（本案例最大发现）

| 请求 | 结果 |
|---|---|
| `/gate/`，Android/iPhone/桌面/curl UA | 404（nginx）|
| `/gate/`，过门混合 UA **不带** cookie | 404 |
| `/gate/`，过门混合 UA **带** cookie | **403** |
| `/gate`（无斜杠）| 301 |

→ 判定 nginx 存在独立 `location /gate/`，带 allow/deny 或只放行本机；这就是后台入口的形状。

绕行全部失败（一轮试完就停）：`X-Forwarded-For` / `X-Real-IP` / `CF-Connecting-IP` /
`True-Client-IP` / `X-Originating-IP` 伪造 127.0.0.1 / 10.x / 192.168.x / ::1；
`//gate/`、`/./gate/`、`/gate//`、`/gate/..;/`、`/gate/%2e%2e/`、`%67ate`、`%00`；
Host 换 `localhost/127.0.0.1/gate/internal/ws/brauser/node/backend`；
13 个国内住宅代理全换一遍 —— 全 403。

## API 面（带门票实测）

- 无鉴权 200：`GET /api/client-settings`、`/api/tutorial-images`、`/api/marketing-images/*`、
  `GET /api/login-access/session`、`GET /api/user/browser-sessions/*`
- 受 JWT 保护 401：`/api/users`、`/api/accounts`、`/api/settings`、`/api/auth/me`、
  `/api/login-access/{recent,stats,daily}`
- **写接口（方法差分挖出来的）**：`POST /api/users` → 401（可建用户 = 直接加管理员）、
  `PATCH /api/settings` → 401（可改配置）；其余方法均 404 `Cannot <METHOD> <path>`

## 登录口与时间侧信道

- `POST /api/auth/login`，字段 `username`/`password`，错误中文「用户名或密码错误」，
  无验证码、无 429、无锁号。
- 空闲基线 210–250ms；`admin` 稳定 585ms（`[351,368,586,586,588]`）→ 账号存在。
- **假阳性教训**：`aaa/bbb/ccc` 因先前被扫过，中位 360–378ms，差点被当成真账号。
  必须先停爆破、只用冷用户名、打乱顺序、≥5 次交错复核。

## 打死的方向（不要再重复）

- 96,340 条中文泄漏字典 ×admin：约 1 万条无命中（10.2/s）
- JWT：alg=none 四变体、jku/x5u 外带（零回调）、kid 穿越、1500 个常见 secret、
  用门票当 secret —— 全 401
- SQLi：`/api/client-settings/texts?lang=` 等文本接口 `pg_sleep(3)` 无时延
- SSRF：`v=` / `lang=` / `countryCode=` 塞 webhook，0 回连
- CORS：反射任意 Origin + `Allow-Credentials: true`，但 token 在 localStorage，无法直接盗
- 存储 XSS 饵（`errorReason`）：0 回连
- Swagger/OpenAPI/GraphQL/health：全 404；子域 40 词 DNS 全空；2053/2087/2096/8443 不通

## 最贵的一课

爆破开始约 1.2 万次登录 + 20 多次实例分配后，运营方在一小时内把公开业务路由
改成应用层 404、443 回 CF Under Attack。**下次先快照公开面再动手**。
