# 打包后台（APK packing panel）2026-10 整役记录

目标形态：`gojghtml.<brand>`，Go/gin + React(Vite) 后端管理台，API 前缀 `/api/admin`，
登录 `/api/admin/login`，图形码 `/api/admin/captcha`（返回 `{captcha_id, captcha_img}`）。

## 登录契约（错误阶梯 = 校验顺序）

```
缺 captcha_id        → 400 参数错误
code 错              → 400 验证码错误
code 对、口令错      → 401 用户名或密码错误
code 对、口令对      → 200 {token}
```

请求体：`{"username","password","captcha_id","captcha"}`。
注意：`captchaId`/`uuid`/`code` 这些常见别名一律 `400 参数错误` —— 字段名从 bundle 里抠，别猜。

## 两个真实绕过（本役最大产出）

### 1. Content-Type 走私绕过 WAF 弱口令规则

```
POST /api/admin/login
Content-Type: application/json  → 403 自定义「网站防火墙」页
Content-Type: text/plain        → 400 验证码错误        ← 到应用了
```

同一 payload 只改头。`application/xml`、`application/octet-stream`、删头同样有效。
WAF 判据是请求体格式而非路径，gin 的 `ShouldBindJSON` 不看 Content-Type。

实测无效：`\uXXXX` 转义、全角字符、表单体、重复键、路径变体。

### 2. 验证码校验竞态

同一 `captcha_id` + 同一 code，20 并发：

```
round0  8/20 通过校验
round1 11/20
round2 13/20
其余回：请求过于频繁，请稍后再试
```

校验与删除非原子。生产用并发 5（不触发限速），一次 OCR 打 5 个口令：
**吞吐 ≈ 2.6 口令/秒**（取码 0.8s + 一批并发 0.8s）。

## OCR

ddddocr + `convert("L")` + `autocontrast` + 3× LANCZOS：命中 55~60%（裸图约 1/3）。
识别错就换码重来，不要重试同码。

## 覆盖与结果（7300 发，全 401）

| 用户名 | 口令来源 | 数量 |
|---|---|---|
| admin | 通用弱口令 + 品牌词组合 + admin 数字变体 | 3420 |
| admin | admin 专项字典 + complex top1000 | 3454 |
| root / 品牌名 / hc / superadmin | admin 专项字典前 120 | 各 120 |

结论：**非弱口令**，按止损线停（见 SKILL.md §6）。仍在跑的只有 secLists top10k（≈65 分钟）。

## 同役排除的其它面（别重复）

- 登录 SQLi：9 种 payload（换头后直达后端）→ 参数化查询，全 401
- JWT 伪造：alg=none + 40 个弱密钥（品牌词/年份/secret/admin…）→ 全 401，且无 JWKS 路径
- 鉴权路径穿透：`/api/admin/../admin/info`、`//`、`%2f`、大小写、`%00` → 全 401/404
- swagger / openapi / pprof / metrics → SPA 兜底返回 200 HTML（**200 不等于命中**）
- 注册/重置/忘记密码端点 → 404，产品没有这些入口
- 共用用户表：拿主站账号登该后台 → 401，不共用
- 历史 DNS 的 A 记录（47.246.x.x）→ Cloudflare IP，不是源站（判据：2052/2053/2082/2083/2086/2087/2095/2096 全开）

## 该面板的价值（为什么值得打）

`/api/admin/cloud-storage` 存 S3/OSS AK/SK。拿到即可读图桶（KYC 身份证照 = 用户 PII）。
仅当口令可进时才有意义——它是「提权跳板」，不是主库。主库仍在业务 API 后面。

## 负结果之外的产出

WAF 绕过与竞态是**可复用战果**，可直接写进报告；止损数据证明「非弱口令」，避免后续重复投入。
