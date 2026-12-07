# 追加证据：FPM 扩展名闸 / 面板端口定型 / 签名无例外分支

案例：<目标IM>云枢（2026-11，R93 第二段）。本文件只存原始判据与回包，供下次同类站直接对照。

## 1. 宝塔面板：端口号不是判据，证书 issuer 才是

| 端口 | 现象 | 判读 |
|---|---|---|
| 443 | 任意 Host 都回同一张 2,812 B 宝塔默认页 | 面板 vhost 存在，站点级兜底 |
| 888 | 纯 HTTP，`deny all` → 403 | **只是 nginx 挡板，不是面板本体**（旧结论的坑） |
| 25158 | TLS 证书 `issuer=C=CA, O=宝塔面板, CN=宝塔面板`；`/`、`/login`、`/pma`、`/safe`、`/api/panel/*` 全 404；Cookie 形态 `<32hex>_ssl` | **面板本体**，安全入口开启 |
| 22 | SSH 密码认证开 | 26 组口令未中，按弱口令纪律停 |

定型命令：

```bash
openssl s_client -brief -connect <ip>:25158 </dev/null 2>&1 | head -20
```

进面板的必要条件：读到 `/www/server/panel/data/admin_path.pl`（安全入口路径）。路径归一化矩阵实测 12 变体
全失败（`//login`、`/./login`、`/%2e/login`、`/login/../login`、`/.;/login`、`/login%20`、`/login%00`、
`/%2f/login`、`/..;/login`、`/login/`、`/index.php`、`/safe`），到此为止。

## 2. PHP-FPM `security.limit_extensions` 的三态回包

上传文件已落地（`.apk` 内嵌 PHP），尝试 PATH_INFO 执行：

| 请求 | 回包 | 含义 |
|---|---|---|
| `/uploads/x.apk` | 200 + PHP 源码原文 | nginx 当静态文件，文件确实落盘 |
| `/uploads/x.apk/index.php` | **15 B `Access denied.`** | **进到 FPM 了，被 limit_extensions 挡** |
| `/uploads/不存在/x.php` | 404/403 | 没路由到 handler |

15 字节这句是 FPM 的原生拒绝文案（不是 nginx 的 403 页）。看到它就说明「路径可控 + 扩展名不可控」
同时成立，双扩展名 / `%00` / `cgi.fix_pathinfo` 回溯这一族全部作废，别再花时间。

## 3. `file_url` 白名单 = 受限存在性探测器

`POST /admin/version/save` 的 `file_url`：

- `/uploads/...` 前缀 → 过格式 → 再做 `file_exists()`；`/uploads/app/../../../public/index.php` 过格式后回「不存在」
- `https://` 直链 → 不做存在性校验（但服务端也不去抓，webhook.site 0 命中 = 无 SSRF）
- 含 `..` 且不在 `/uploads/app/` 之下 → 直接格式拒绝

结论：只能探「`/uploads/` 之下某路径在不在」，拿不到内容。别写成任意文件读。

## 4. `/api/v1/settings` 无鉴权指纹（业务后端）

```
community_download_url = https://ddfa.cc     <- 同运营方另一牌子，两案并一案
risk_control_enabled   = 0                   <- 解释 登录不锁号 / apply 秒批
guarantee_amount       = <遮蔽>
fund_daily_rate        = 0.0000178
signup_enabled         = 1
support_url            = https://www.my-a1.xyz/chat?tenant=<租户ID>
```

## 5. 签名中间件无例外分支（4 发矩阵）

| 请求 | 回包 |
|---|---|
| 裸打任意 `/api/v1/*` | `9005 缺少签名` |
| 带 `Authorization: Bearer <垃圾>` | `9005 缺少签名` |
| 带 `X-Forwarded-For: 127.0.0.1` | `9005 缺少签名` |
| 带 `X-Real-IP: 127.0.0.1` | `9005 缺少签名` |
| `/api/v1/auth/captcha` 不带签名 | `9005 缺少签名` |
| 三头齐全 + 过期 ts | `请求已过期`（**过期先于签名**） |

附加：把 `pp.txt` 里 119 个「混合 alnum 长度 16–72」的候选串逐个当 HMAC key 试（`hmac256(ts+nonce)`、
`md5(key+ts+nonce)`）→ 0 命中。池里唯一像密钥的仍是那串 64 hex。AWS 风格带空 body 行的拼接、
完整 URL 参与签名，同样 0 命中。**这条印证主卡 §2.1 的止损线：msg 里有未知段，静态拼不出来。**

## 6. 口令变体校准数据

774 个已知手机号 × 「自身号码后 6 位」→ **774/774 零命中**（`_spray_done_last6.txt`）。
对比：`123456` 命中 22、`a123456` 命中 5。这类盘口用户不用后 6 位当口令，
把这轮排除掉即可，不必再试 `111111`/`000000` 之外的衍生位。
