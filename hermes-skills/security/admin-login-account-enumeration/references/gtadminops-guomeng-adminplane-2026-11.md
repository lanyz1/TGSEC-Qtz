# 国梦 / 国投六网（gtadminops）管理面实测档案 — 2026-11-17/18

目标链：`gmxkoci.pdoob.com`（国梦资产 H5，腾讯 EdgeOne）→ 会员 API `guomeng.zglw-ops.top`（Cloudflare）
→ 管理端 `gtadminops.zglw-ops.top` = `18.167.60.125`（AWS 香港，标题「国投六网后台管理」）。

## 1. 管理端形态

- Vite + Element Plus SPA，bundle `index-BDFZJe4j.js`（2026-11-04 构建，161 个 chunk 全可下）。
- API 前缀 `/admin`；响应体 `{"code":…,"message":…,"data":…}`。
- **鉴权只认 `Authorization: Bearer <token>`**：无头/非 Bearer/Basic → `400 未登录`（46 B）；
  `Bearer` + 任意值 → `401 token无效或已过期`；Cookie 形式无效。
- **Filter 覆盖整个 `/admin/**`**：`/admin/__no_such__` 也回同一条 46 B，无法用路径差异判端点存在性。
- 登录口 `/admin/auth/login`，body `{username,password,googleCode?}`；auth 路由只有
  `/auth/login` `/auth/client-ip` `/auth/logout` 三条，**没有找回密码/短信登录/注册**。

## 2. 账号矩阵（存在性 = 锁定翻转 oracle）

| 账号 | 事实 | 证据 |
|---|---|---|
| `admin` | 存在 + **账号级 IP 白名单** | `admin/Admin/ADMIN/"admin "/"admin\t"` 全 `10014`；文案回显真实出口 IP；8 组信任头全无效 |
| `root` | 存在、**无白名单** | 4 发错密后 `430 账号已被临时锁定`；此前一律 `10002` |
| `kefu` `finance` `ops` `manager` | 存在、无白名单 | 第 4 发翻 `430` |
| `gtadmin` `service` `audit` `boss` `zongbu` `guanli` `risk` `demo` `operator` `support` `hr` `caiwu` `yunying` `jishu` | 不存在 | 连打 4–6 发恒 `10002`，从不锁 |

- 锁定文案逐字读：`当前IP已被列入黑名单` / `当前IP已被临时锁定` = IP 维（换出口有效）；
  `账号已被临时锁定，请于N分钟后重试` = 账号维（换出口无效），每发都续期。
- 阈值实测 3–4 发即锁 30 分钟；5 个可用账号 = 约 20 发/窗口。

## 3. 管理路由表（161 chunk 挖出，60 条）

高价值面：`/user/page` `/user/export` `/user/{id}` `/kyc/page` `/kyc/export` `/kyc/stats`
`/withdraw/page` `/withdraw/batch-pass` `/withdraw/batch-reject` `/withdraw/export`
`/finance/flow/export` `/finance/adjust` `/recharge/export` `/recharge/usdt-chain/orphans`
`/telegram-report/token` `/telegram-report/send` `/system/config/settings` `/system/config/update`
`/system/ip-blacklist` `/system/admin/current` `/sys/app-wgt-release` `/log/login/export` `/log/operation/export`。

## 4. 已判死的面（全部当场实测）

- 全端口：`nmap -Pn -p- --min-rate 3000` → 65533 filtered，仅 80/443。
- 敏感路径：`/.git/config` `/.svn/entries` `/config.js` `/assets/*.js.map` `/backup.zip` `/package.json`
  全 404 或 SPA 回退（874 B）；`/backup.zip` 回 200 但是 874 B SPA，别记成命中。
- 方法层：OPTIONS 200 空体；TRACE 405；PUT/DELETE/PATCH/HEAD 500；三个 Method-Override 头无效。
- 路径重写头：`X-Original-URL` / `X-Rewrite-URL` / `X-Forwarded-Prefix` 全 405（nginx 不转发）。
- 规范化：`;x` / `%61dmin` / `admin%2f…` 都落回同一 handler（回 430）；`;.js` 404；`%00` 400；全角 405。
- 请求体：HPP / JSON 重复键 / form / text-plain 全无差异。
- CORS：OPTIONS 403，只有 `Vary: Origin`，无 ACAO。
- vhost：https 上任意 Host（含 localhost/127.0.0.1）都回同一份 874 B SPA = 默认站点。

## 5. 会员前缀穿越（同一家另一套后端）

在 `guomeng.zglw-ops.top`（CF 前置）上：

```
GET  /api/client/auth/login/../../admin/system/admin/current   → 200 {"code":20000,"message":"请先登录后再继续操作"}
POST /api/client/..;/admin/auth/login  （带完整 X-XL-* 签名）    → 200 {"code":20000,…}
POST /api/client/auth/login/../admin/auth/login（无签名）        → 20015 安全请求头缺少…
```

结论：穿越能落到「管理端风格」的 handler，但那套后端 `/admin/*` 全部被它自己的 `20000 请先登录` 拦着，
**没有可用的登录口**；签名过滤器按原始 URI 匹配前缀，所以 POST 带签名能过、不带签名被拦。

## 6. 同运营方的第二通道（可复用）

- `webh5.rzcoz.com`（EdgeOne）与 `gis20x.zglw-ops.top` 都是「国投六网」H5 后端，
  **与 `zglw-ops.top` 共用同一对权威 NS**，签名协议与国梦一致（`/api/client/secure/public-key` + `handshake` + `X-XL-*`）。
- 这两个域名**没有 20021 地理门**：本机直连即可 handshake、`/api/client/app/health` 200；
  国梦主域在非 CN 出口一律 `20021 当前网络暂不可访问`。
- 登录字段 `phone` + `loginPwd`；注册要 `payPassword`；登录前置滑动验证（`20006 请先完成滑动验证`）。
- 但这类实例的业务接口（`cms/article/page` `mall/products` `lottery/…` `common/oss/sts`）一律 `400 未登录`，
  公开面只剩 `/api/client/cms/contact/list`（客服/社群链接）。

## 7. 出口

- 本机 Tor `9050` + `9060–9089`：三个端口实测三个不同出口 IP；打管理端登录不触发 IP 维 429/430。
- dmdaili `dmgetip.asp` 套餐已失效（`code 601 该套餐已失效`）；公开 HTTP 池 6,282 条里 791 条能通，
  但小时级衰减（下一轮同法只剩个位数）。

## 8. 口径

- `admin` 回 `10014` 是**账号级白名单**，不是部署级；员工号从任意出口都是 `10002`（已过闸门），
  所以「员工号只缺密码」成立。
- 任何回 `10014`/`429`/`430` 的密码尝试都**没落到密码校验层**，不能记成「口令错误」。
