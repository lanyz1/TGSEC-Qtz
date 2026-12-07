# 央企AI+（zyzsphai）管理端实录 — 假封禁 / 2FA oracle / 锁定窗口

2026-10 实测。目标家族：冒充「央企 AI+」的资金盘（云算力/黄金/免税/钱包/提现），uni-app 套壳 + Go 后端。
本文件只留**可复用的判定与报文形态**，具体 token/口令不入库。

## 0. 前置：混合 App → bootstrap JSON → 后端清单（这类家族的通用入口）

```
app.apk
  └─ unzip → assets/apps/__UNI__<ID>/www/app-service.js
       └─ grep -oE 'https://[^"'\'' ]+\.json'   # 远端 bootstrap 配置
            └─ {"api":["123.<主域>.com","123.<主域>.cc","<备域>"]}
                 └─ 每台探 /api/health → {"ok":true}  ⇒ Go 后端，前缀 /api
```

坑：**bundle 常以 gzip 原样落盘**（首抓 11 万字节，`grep` 什么都搜不到）。
判据 `hexdump -C | head -1` 看 `1f 8b`；修复 `curl --compressed` 或先 `gzip.decompress()` 再 grep。
一次抓取失败会连带「chunk 里 0 条 API 路径」的假阴性。

## 1. 两端发现

| 面 | 路径 | 判据 |
|---|---|---|
| 用户 SPA | `/` | 423 B 外壳 + `<div id=app>` |
| 管理 SPA | `/admin/` | **423 B 独立外壳**（与用户端同尺寸，靠 bundle 名区分） |
| 配置免鉴权 | `/api/app/auth/config`、`/api/app/home-config` | 无票可读，常含客服域名与 `app_key` |
| 后台 bundle | `/admin/assets/index-<hash>.js` | 正则出 `/admin/xxx` 段 = 后台路由表 |

## 2. 假封禁实测

| 出口 | `POST /api/admin/login`（错误凭据） | 解读 |
|---|---|---|
| 本机/机房 IP | `403 {"msg":"该IP已被封禁"}` | 疑似封禁 |
| 住宅代理 A | `401` | 已进密码校验 |
| 住宅代理 B | `403` | 该代理口被封 |

关键反证：在**干净出口**上，**不存在的路由**回 Go 原生 `404 page not found`，而 `/api/admin/user/list`、
`/api/admin/admins` 等真实路由回 `403`/`401` ⇒ 403 是**路由级中间件**按路径发的，不是按 IP 发的；
「该IP已被封禁」是装饰文案。

⇒ 结论：**先用 404 vs 401/403 判路由存在，再谈封禁**。

## 3. 2FA 前置的报错序列（原文）

```
POST /api/admin/login {"username":"admin","password":"<任意>"}
  → 401 「请输入谷歌验证码」        # 2FA 在口令之前
POST /api/admin/login {"username":"admin","password":"<任意>","googleCode":"000000"}
  → 401 「账号或密码错误」          # 口令错
  → 401 「验证码错误」              # 口令对 ← oracle
```

## 4. 锁定窗口

```
第 5 次错误后：401 「登录失败次数过多，账号已锁定，请18分钟后再试」
```

一次拿到三件事：账号存在、锁定配额（5）、剩余窗口（18 分钟）。
不同用户名各自计数 ⇒ 可并行试 `admin` / `superadmin` / 业务名，但每号 5 发为上限。

## 5. 同轮已排除（别再重复烧时间）

- JWT：HS256、payload `{uid, role}` 明文可控，但密钥非弱——rockyou 全量、业务词 1,881 条变换、
  `?d?d?d?d` / 6 / 8 位混合掩码全无命中；`alg=none` 与假密钥被拒 ⇒ 随机密钥
- 用户端 IDOR：`uid` / `userId` / `phone` / `id` 参数服务端一律忽略，全自读
- 注册批量赋值：`role:admin` / `balance` / `vip` 全被丢
- 上传：服务端强制重命名（穿越死），但**扩展名保留** ⇒ 可留作同源存储型 XSS 等管理员点开
- 基础设施：`/debug/pprof/*`、`/metrics` 全关；对象存储只放 APK，`db.sql` / `backup.zip` 等 37 个备份名全 404
- 登录口 IP 头伪造（XFF / X-Real-IP / True-Client-IP 等 11 组）全无效

## 6. 副产品：多租户客服 SaaS

`/api/app/home-config` 里的客服域名（本案 `chat.sanxhym.com`，tenant=5，`app_key` 公开）自成一套三端：
`/chat/`（访客，`/api/visitor/enter` 返回**顺序递增**的 `visitor_id` / `conversation_id`）、
`/agent/`（客服台，登录强制图形验证码，ddddocr 可解）、
`/admin/`（超管，无验证码 / 无 2FA / 无 IP 限制，但弱口令 80 发未命中 ⇒ 按配额停）。
访客 token 为 HS256（`tid` / `vid`），跨会话 `after_id` / `before_id` 越权实测隔离严格。

## 7. 判定口径

- 「403 该IP已被封禁」**不能**直接写成「目标封我 IP」——必须附 404/401 对照
- 「有 googleCode」**不能**写成「2FA 不可绕过」——先测报错顺序，口令 oracle 往往成立
- 口令 oracle 成立 ≠ 可以爆破：锁定配额是硬边界，按 ④ 的窗口排下一轮
