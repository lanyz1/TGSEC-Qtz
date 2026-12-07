---
name: app-distribution-backend-pivot
aliases: ["下载页二维码后面是后台", "app下载页漏出后台地址", "扫码跳的那个接口能打"]
description: Use when an app download/QR layer leaks its backend.
version: 1.0.0
tags: [leaks]
---

# APP 分发层 → 真实后端 反推

盘口/App 的**业务 API 常被 CDN 和地域墙包着**，但它们的**分发层往往裸奔**：
下载页跑在裸 IP 的 nginx 上、渠道二维码直接写裸 IP、下载配置接口免鉴权。
分发层是整条链最软的一环——打穿它就能拿到后端真实 IP、内部 API、甚至 IM 用户库。

## When to Use

- 主站 API 被 EdgeOne/Cloudflare 地域拦截（567/403），但 App 有下载页/渠道二维码
- 落地页 `Server: nginx`、裸 IP 可直连、无 CDN 响应头
- 响应里出现 `set-cookie: ...; Domain=<IP>` 或 `Domain=<内部域名>`
- 目标 App 内置聊天（IM），要找 IM 后端真身
- 下载域 CNAME 指向 CDN 但**中国 DNS 也解不出 A 记录**（边缘已死，别死磕 CDN）
- 关键词：下载站、App 下载、download/urls、release.apk、群二维码、tio_session

## 成功口径

| 档 | 成立 |
|----|------|
| L1 | 解出裸 IP 分发站 / 免鉴权下载配置接口 |
| L2 | 从 cookie/证书/端口反推出真实后端 IP，并指纹出产品（t-io IM、Spring、Go 等） |
| L3 | 后端免鉴权面出数据（配置读、手机号 oracle）或拿到会话/后台 |

## 七步

```text
① 找入口：App 下载页 / 渠道二维码 / 轮换落地域（群二维码常由业务 API 下发）
② 取图：地域墙挡图 → 中国住宅代理取回 → cv2.QRCodeDetector 解码
③ 落地：二维码常是 http://<裸IP>/?g=<群ID>&applyuid=&invitecode= → 直接扫该 IP 端口
④ 读 JS：落地页内联脚本里的 fetch("/api/...") —— 免鉴权配置接口是金矿
⑤ 看 cookie：任一响应 set-cookie 的 Domain 若写成 IP/内网域名 = 后端真身
⑥ 指纹后端：证书 CN/SAN、Server 头、会话 cookie 名（tio_session/tio_* = t-io 系）
⑦ 换编码重试：中国 Java 后端常常只吃 form 表单，JSON 一律「无效参数」
```

## 关键手法

**Set-Cookie Domain 泄漏**：CDN/分发 nginx 反代后端时若不改 cookie domain，
后端把自己 IP 当 domain 写进 cookie。看到 `Domain=18.167.105.217` 立刻扫那个 IP，
往往就是真后端（API 端口、IM socket、后台全套都在）。

**群二维码**：业务 API `/v1/official-group` 会回 `qrcodeUrl`（图床常被地域墙挡）。
用代理取图后 `cv2.QRCodeDetector().detectAndDecode()` 解码，常得到裸 IP + 群 ID + 邀请码。

**下载配置接口**：`GET /api/download/urls` 一类免鉴权接口直接吐
`{androidDownloadUrl, iosVisitUrl}` —— 拿到轮换域名池和 APK 直链，是扩面锚点。

**配置读取作为数据面**：`POST /config/query {configName}` 这类逐条配置读，
能读 sitename/资源域/费率/开关；有 oracle 价值的还有短信前校验（手机号是否注册）。

**iOS 描述文件 `.mobileconfig` 是常被忽略的情报包**（2026-11 国经盘实测）：
下载页除了 APK 直链，常另给一条 `./download_asset/apkios/<App名>.mobileconfig`。
这是个 CMS/PKCS#7 签名的 XML plist，`plistlib.load()` 会因内嵌二进制 `\x04\x03` 字节炸掉 ——
**按 latin-1 解码全文，再用 `re.search(r'<data>\s*\n([\s\S]{500,}?)\n\s*</data>', txt)` 抽 base64 块**即可。
一个文件里通常有三类 Payload：

| PayloadType | 拿到什么 |
|---|---|
| `com.apple.security.pkcs1` | **代码签名证书**（tbsCertificate）—— 看 subject/issuer/有效期，可判运营方用的是盗用/借用的签名证书（本例：`Nmap Software LLC`，DigiCert，2024-07→2027-06），是溯源与仿冒的硬证据 |
| `com.apple.webClip.managed` | **URL** —— 往 iPhone 桌面加书签的那个地址，常常是一个**从未在网页里出现过的落地域**（本例 `gmjj.srdaik.com`，DNS 直指会员站源站），直接扩一条域名 |
| `com.apple.vpn.managed` / `com.apple.wifi.managed` | 内网 IP / SSID / 代理配置（有则白拿） |

同一页面还常有 `app1` / `app2` 两套卡片：`app1` = 正常客户端（APK + mobileconfig），`app2` =「客服/专用版」，其 iOS 链接直接指向客服 SaaS（`/api/c/<渠道号>`），等于把客服后台入口也漏出来。

## Pitfalls

- **JSON 回「无效参数」≠ 参数错**：先换 `application/x-www-form-urlencoded` 重试（本次唯一解锁点）
- **IP 白名单伪造头全无效**：nginx `proxy_set_header` 会覆盖 X-Real-IP，后端只认覆盖后的值或 socket IP；
  XFF/X-Real-IP/True-Client-IP/Forwarded、`type=app`、`platform=android`、路径变体（`//login`、`/./login`）全试过全失败
- **白名单配置名猜不中就别硬猜**：110+ 变体全未中说明它在 application.yml，不在 config 表
- **下载域 CNAME 无 A 记录**：中国 DNS 也解不出 = CDN 边缘已删，别把「解析失败」当目标不可达；
  真正的 APK/落地常另有轮换域
- **代理 CONNECT**：住宅代理池里只有一部分支持 HTTPS CONNECT（本次 60 条里 48 条可用），
  先用 `curl -x proxy https://www.baidu.com` 筛一轮再打目标，别拿全池硬超时
- **APK 拿不到不代表线断**：分发页 JS、下载配置接口、群二维码仍能给出后端面
- **中文文件名的下载链接是 GBK 字节，不是 UTF-8**：下载页 HTML 用 GBK 解码后服务端得 `å½æ°ç»æµ1.31.mobileconfig` 这种乱码。
  正确做法是把 HTML 按 `latin-1` 取回、抽出原始字节再 `urllib.parse.quote(raw_bytes, safe='')`，
  或者直接用 GBK 编码拼 URL（`"国民经济发展1.31.mobileconfig".encode('gbk')` 再 quote）。
  用 UTF-8 编码拼接会 404，别误判成「文件不存在」。
- **mobileconfig 里的证书不是客户端 mTLS 证书**：`com.apple.security.pkcs1` + `Code Signing` EKU = 给描述文件签名的代码签名证书，
  拿去打服务端 mTLS 没意义；它的价值是归属/证据/仿冒，不是认证。

## 交接

| 认到 | 走 |
|------|-----|
| `tio_session` / `/mytio` / SPA `yliao_new_web` | 本卡 `references/tio-yanliao-mytio-im.md` |
| 云桶 / COS / S3 分发 | `app-channel-landing-dist` |
| CDN 真实 IP 溯源 | `cdn-origin-tracing` / `origin-ip-discovery` |
| 拿到后台/会话后 | `admin-panel-postauth` |

## 真源

- 产品级实测（t-io「炎聊」mytio：form-only、config/query 免鉴权、手机号 oracle、IP 白名单墙）：`references/tio-yanliao-mytio-im.md`
- iOS 描述文件拆解 + 中文文件名编码 + 双卡片（app1/app2）实测：`references/ios-mobileconfig-recon-2026-11.md`
