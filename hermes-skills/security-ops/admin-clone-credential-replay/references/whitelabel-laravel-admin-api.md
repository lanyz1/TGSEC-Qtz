# 白标 Laravel 后台 API 速查（六网工程 / daye / kaltp 同类盘）

同一套代码被反复改皮复用，路由、包体、文案高度一致。下面的形状在多站实测一致。

## 鉴权

- `Authorization: Bearer <id>|<random>`（Sanctum 风格，两段用 `|` 分隔）。
- 前端把 token 存在 `localStorage.admin_token`，SPA 每请求带 `Authorization: Bearer ${token}`。
- 会员端同构：`Authorization: Bearer <uid>|<random>`，两套 token 不通用。
- 后台与会员 API 同一域名不同前缀：`/api/admin/*` 与 `/api/*`。

## 文案 → 含义（逐字读，混了就废一轮）

| 返回 message | 含义 | 动作 |
|---|---|---|
| `账号或密码错误` | 账号存在性不可区分；密码错 | 继续换候选 |
| `账号已被锁定，请联系管理员解锁` | `locked_at` 已落库，**永久锁**，换 IP 无效 | 换账号 |
| `登录失败次数过多，IP: x 已被临时封禁` | IP 维度临时封（约 30 分钟） | 换出口 |
| `登录失败次数过多，请 30 分钟后再试` | 同 IP 维度 | 换出口 |
| `您的 IP: x 已被禁止访问` | 应用层静态黑名单（非临时、非白名单） | 换出口或走 CDN 兄弟域名 |
| `请求过于频繁，请稍后重试` | 速率维度 | 降频 |
| `请先登录` (401) | IP 已通过，token 缺失/失效 | 拿 token |

## 关键路由（后台）

- `POST /api/admin/auth/login` `{username,password}` → `{data:{admin:{...},token:"id|rand"}}`；开了 2FA 则回 `need_2fa` + `login_token`，再 `POST /api/admin/auth/verify-2fa` `{login_token,code}`
- `GET /api/admin/auth/me`（部分版本无此路由，404 正常）
- `GET /api/admin/admins?per_page=100` / `POST /api/admin/admins` / `PUT /api/admin/admins/{id}`
- `POST /api/admin/admins/{id}/unlock` · `/kick` · `/login-as` · `GET /api/admin/admins/{id}/2fa` · `POST .../2fa/reset`
- `GET /api/admin/roles`（角色 → permissions 全量）、`GET /api/admin/permissions`
- `GET/PUT /api/admin/settings`
- `GET /api/admin/ip-rules` · `POST/PUT/DELETE /api/admin/ip-rules/{id}`
- `GET /api/admin/verify-logs`（KYC：real_name + 18 位 id_card + 图片/视频路径）
- `GET /api/admin/payment-accounts`（银行卡：account_name + 完整卡号 + 银行）
- `GET /api/admin/users` · `POST /api/admin/users/{id}/login-as` · `POST /api/admin/users/{id}/reset-password`
- `GET /api/admin/recharge-orders` · `withdraw-orders` · `engineering-withdraw-orders` · `credit-logs` · `transfer-records`
- `GET /api/admin/login-logs` · `operation-logs` · `sessions`
- `GET/POST /api/admin/backups` · `GET /api/admin/backups/{id}/download`（经常回「备份文件不存在或已被清理」，文件多半在别的磁盘/容器，别死磕）
- `GET/POST /api/admin/exports` · `GET /api/admin/exports/{id}/download`（导出类型被 enum 限制：users / recharge_orders / withdraw_orders / credit_logs / operation_logs / user_team；users 导出里手机号是打码的）
- `GET /api/admin/public-config`（未鉴权，含 `site_name` / `app_version`，判断两站是否同部署的最快指纹）

## 分页包体两种形状

- `{"data":{"list":[...],"total":N}}` —— users / admins / agents / login-logs 等
- `{"data":{"data":[...],"current_page":N,"total":N}}` —— verify-logs / payment-accounts 等 Laravel paginator

翻页脚本两种都判一下，只认 `list` 会拿到空数组还以为 0 条。

## settings 写入

```json
PUT /api/admin/settings
{"settings": {"login_fail_lock_count": "999999", "login_fail_lock_minutes": "0"}}
```

常用 key（security 组）：`login_fail_lock_count`（后台登录失败上限）、`login_fail_lock_minutes`（锁定分钟）、`user_login_fail_count`、`user_login_fail_lock_minutes`、`trade_password_fail_count`。

## 角色/权限

- `GET /api/admin/roles` 返回每个角色的 `permissions[].slug`。
- 高价值 slug：`admins.view/create/edit/delete`、`ip-rules.view/create/edit/delete`、`settings.view/edit`、`backups.*`、`exports.*`、`verify_logs.view/approve`、`user_addresses.view`。
- 常见角色：超管(1) / 运营(2) / 代理(3) / 管理(~4，140+ 权限=全权) / 接待(5) / 群+客服(6) / 财务(7)。

## 会员端相关（同域）

- `GET /api/auth/userinfo` → 自己的 realName + 完整 id_card（手机号打码）
- `GET /api/verify/status` → 自己的 KYC 记录，含 `verify_code`（4 位）
- `POST /api/verify/submit` 需要 `phone` 与注册手机号完全一致，否则回「手机号与注册信息不一致」（手机号从注册脚本的日志里捞，别指望 API 回显）
- 公开面：`/api/products`、`/api/notices`、`/api/news`、`/api/banners`、`/api/text-config/{slug}`、`/api/auth/captcha`
- 会员接口普遍按 session 隔离，IDOR 扫描前先接受「大概率 0 命中」，别在这里耗一晚上
