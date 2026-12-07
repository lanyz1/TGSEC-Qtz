---
name: cn-scam-download-chain-recon
aliases: ["从下载页摸真实站", "资金盘下载页找后端", "IM下载链接追到主站", "下载页跳转摸真实域名"]
description: Use when 从CN资金盘/IM下载页摸真实站点与后端。
tags: [recon, cn, scam, mobileconfig, apk, waf, egress, register]
---

# CN 资金盘/IM：下载链 → 真实站点与后端

## 何时用

- 手里只有一个下载页/落地域名/一个安装包，目标是把真实 H5 站点、IM 后端、API、域名池、注册面全摸出来。
- 目标按源 IP 地域拦截：本机/真实浏览器/Tor 全部 403 或连接被重置。
- 包是壳：随机包名、`lib*protect.so`、payload 熵拉满、assets 里一堆随机名文件。

## 固定流程（按序执行，不跳步）

### 1. 落地页指纹

```bash
curl -sSkL -m 20 "<url>" -o home.html -D hdr.txt
curl -sSk -m 20 "<url>" -D- -o /dev/null | head -15      # Server/via/X-Px 判 CDN
```

`grep -oE '<title>[^<]*</title>|(src|href)="[^"]+"' home.html`：抓 JS bundle、APK 下载口、`*.mobileconfig`。

### 2. 下载链与取包

- 下载口常是 JS 跳转：响应体只有 ~190 字节，内容形如
  `window.location.href=decodeURIComponent('%2Fffapk%2Fdown%3Fip%3D<ip>%26app_no%3D<code>%26time%3D<ts>%26sign%3D<md5>')`。
  sign 绑 ip+time，直接请求 `/down` 会 403 或空包。
- 用安卓 UA 取包，否则拿到 HTML 占位页：
  `curl -sSkL -A "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/120 Mobile" -o app.apk`
- `file app.apk` 必须是 `Android package`；再 `aapt dump badging app.apk | head -3` 取包名/版本。

### 3. dex / 资源情报

```bash
unzip -l app.apk | head -20            # classes*.dex 很小 + libXXXprotect.so = 壳
unzip -o -q app.apk -d apk_x
for f in apk_x/classes*.dex; do strings -n 8 "$f" | grep -oE 'https?://[A-Za-z0-9._~:/?#@!$&()*+,;=%-]{8,120}'; done | sort -u
```

域名全表：`grep -oE '[a-z0-9-]+\.(com|cn|cc|xyz|top|vip|net|org|io|app|club|shop|site|online|tech|fun|live|pro|store)'`。
重点找两类：`api/ws/dl` 子域；`*-domain.json` 的 COS/OSS/S3 URL（App 启动先拉它做域名切换）。

### 4. 域名引导 JSON（最高价值一步）

App 常从公开对象存储拉域名池，直接取：

```bash
curl -sS "https://<bucket>.cos.<region>.myqcloud.com/<brand>-domain.json"
curl -sS "https://<bucket>.oss-cn-beijing.aliyuncs.com/<brand>-domain.json"
curl -sS "https://<bucket>.s3.<region>.amazonaws.com/<brand>-domain.json"
```

内容通常是数组：H5 域（`lwgc.*` 一类）+ `api.*` + `http://<ip>:<port>` 裸口兜底。两个镜像都取、取并集，逐个探活，选响应最全的做后续 base。

### 5. mobileconfig 跳板（iOS 链）

```bash
curl -sSk -m 20 "https://<domain>/<name>.mobileconfig" -o ios.mobileconfig
strings ios.mobileconfig | grep -A2 -iE 'Label|URL'
```

plist 的 `Label` 是应用名（常与 APK 品牌不同，白标常态）；`URL` 多为 S3 静态跳板页（`https://<bucket>.s3.<region>.amazonaws.com/index.html`）。取跳板页 `grep "TARGET_URL"` 直接得到真实 H5。

### 6. 诱饵判定（决定要不要换出口）

四条里中两条以上，就按「假包」处理，去走第 7 步，别在壳上耗：

- 无签名：`unzip -l app.apk | grep -iE 'META-INF/.*\.(RSA|DSA|EC)'` 为空 → 安卓装不上。
- payload 熵 8.0 且原地解不开；壳声明的 assets（`apg/apg.cfg`、`apg/ab/*.bin` 一类）在包里不存在 → 壳自己都跑不起来。
- assets 里 `backup/config_*.json`、`trace_*.log` 含伪造的 AES 元数据和假 key。
- 两次下载 md5 不同 = 按访客水印/分桶；真实包按 IP 地域下发。

### 7. CN 出口（地域 WAF 的正解）

```bash
curl -sS -m 20 "https://api.proxyscrape.com/v2/?request=getproxies&protocol=http&country=CN&timeout=5000" -o cn.txt
```

逐个测（requests + CONNECT 比 curl 单跳稳）：

```python
proxies={'http':f'http://{p}','https':f'http://{p}'}
requests.get(url, proxies=proxies, verify=False, timeout=12, headers={'User-Agent': mobile_ua})
```

判据：200 **且** body>2000 **且**不是 WAF 403 页。活代理一个就够，后续所有站点+API 请求都用同一个 session 走它。

### 8. API / 注册面

- 公开面（先拿全）：`/api/products`、`/api/notices`、`/api/news`、`/api/banners`、`/api/meeting/list`、`/api/product-categories`。
- 管理面常带 IP 白名单：回 `{"message":"您的 IP: <ip> 已被禁止访问"}`。
- 契约从 bundle 取：`/assets/api-*.js` 里搜 `` $\\.(get|post)\(`(/[^`]+)` `` 得全路由；`/assets/register-*.js` 取注册 body 字段与前端校验顺序。

### 9. 注册闸顺序（先定顺序再谈爆破）

校验顺序实测：**captcha → name+id_card（实名库匹配）→ invite_code → 频控**。

- 用一对已知有效的真实姓名+身份证越过实名层，否则只会看到「姓名与身份证号不匹配」，看不到邀请码的真实反馈。
- captcha 4 位数字：ddddocr 默认模型稳定，beta 模型会把 `0` 认成 `o`，长度不等于 4 直接重取。
- 频控「请求过于频繁」：6s 间隔可稳定通过，连发必锁。
- 邀请码是现有用户的 `invite_code`（分享链接 `?code=`），不是种子码；空间未知，不做全量爆破，从客服/推广渠道拿。

## 判死清单

- **状态码 200 不是命中**：Go 服务常用「200 + `{"error":{"code":404}}`」，控制台/SPA 全路径回 index.html。pprof/metrics 这类扫描必须先抓一条 body 再记账。
- **UA 伪装过不了地域 WAF**（Baiduspider/Googlebot/微信内 UA 全试过）——拦截键是源 IP，只有换 CN 出口有用。
- mobileconfig 的 Label ≠ APK 品牌时不要硬关联成同一个 App，白标一牌多壳是常态。
- 公开客服 SaaS（iframe 型，如 `mddlink.<saas>.cn`）是拿邀请码/注册链接的社工入口，不是技术突破口。
- 引导 JSON 有 COS/OSS 双镜像，取并集再探活，漏一个会误判「域名池只有一个域」。
- 真实姓名+身份证会落库：一个案子只用一对、只注一个号；用户明确反对批量注册污染。

## 交付

中文、短句、数字优先。链路列全：入口域 → 下载口 → 包名/版本 → API/WS 域 → H5 真站 → 域名池 → 注册闸结论。区分「已验证可达」/「有权限」/「仅接口契约」三档，不混写。

## 参考

- `references/register-gates-and-cn-egress.md` — 注册错误码表、代理池端点、壳（ep5/apg 型）指纹与 aarch64 .so 反汇编要点。
