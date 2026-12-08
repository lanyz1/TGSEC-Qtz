---
name: scam-app-download-chain
aliases: ["下载链路是怎么跳的", "app下载跳转后端", "国内诈骗app下载源", "下载页调的哪个接口"]
description: Use when a CN scam app download chain needs its backend.
category: security
version: 1.0.0
---

# 下载链 → 真实后端 / 资金盘

用户丢来一个下载域名（数字域名、短域名、IM 落地页）说「找这个关联的资金盘/IM/后端」时的固定流程：**先画完整跳转链，再判断拿到的是真包还是诱饵，最后才碰壳。**

## 脚本清单

本卡的可执行件在 `scripts/`，直接调，不用自己拼：

- `scripts/chain_walk.py`（4501B）— python3 chain_walk.py <landing-url>
  `python3 scripts/chain_walk.py` ｜ 位置参数，见上面用法

占位符 `<host>` / `<token>` 按现场替换；带 `-h` 的先跑一遍看全参。

## 1. 画链，不跟跳

`requests.get(url, allow_redirects=False)` 逐跳打印 URL / 状态码 / Location / Content-Type / 长度。

- 数字域名**所有路径** 301→302 到同一随机子域路径（`https://<rand>.xyz/<rand>`），只有该路径有内容、其余 404 —— 这是纯分发跳转，别再在落地域上找页面。
- 换 UA（Android Chrome / 微信内置 WebView）、加/不加 Referer、改 Accept-Language 各下一次，**比 md5**：md5 不同 = 按访客/地区生成载荷，不是同一个文件。

## 2. iOS 描述文件是最高效的旁路

落地页常同时给 `/xxx.mobileconfig`。它是二进制头 + XML 的签名 plist，用 `grep -a PayloadContent`（不要 `head`，会看到乱码）：

- `PayloadContent.URL` 常是 **S3 静态跳板**（`https://<bucket>.s3.<region>.amazonaws.com/index.html`）；
- 跳板 index.html 的 JS 写死 `TARGET_URL = 'https://www.xxx.com/'` → 就是关联的 H5 盘；
- 对盘域跑 crt.sh：出现 `api.` / `ws.` 同构子域，且与该 APP 的 `api/ws` 结构一致 = 同一运营方。

## 3. 先判诱饵，再决定要不要逆壳

按顺序检查，任一命中即按诱饵处理，**不要在诱饵上烧脱壳时间**：

1. **签名**：`unzip -l app.apk | grep -E 'META-INF/.*\.(RSA|SF|MF)'` —— 无签名 = 安卓装不上 = 研究诱饵，而不是给受害者的包。
2. **载荷熵**：MB 级 `assets/**` 或 `lib/**` 文件熵 ≈ 8.000 且无结构 = 随机填充；真密文/压缩在 7.9x 且能看出块结构。
3. **壳期望的 assets 是否存在**：从 jadx 出来的加载器代码里找它读的路径（如 `apg/apg.cfg`、`apg/ab/*.bin`），缺失 = 壳自己都跑不起来。
4. **伪造证据**：`config_*.json` 里写 AES-256-GCM + 假 checksum、`trace_*.log` 里「Key generation: xxxx」这类假密钥，是诱饵常见配套。

判成诱饵 → 结论写「按地区/UA 下发诱饵，真包需目标国家出口」，用**目标国家出口**（用户境内手机最稳）重下再比 md5。

## 4. 壳的第一眼（不深挖）

- jadx 只跑 dex（几秒）：找加载器主类、`CFG_ASSET` / `XOR_MASK` / `decryptV1` / `addDexPath`、JNI 库名与导出（如 `ep5_decrypt`）。
- `aapt dump --values resources app.apk | grep -a '填写服务器地址'` —— strings 能直接定应用类型（服务器可自定义 = Telegram 分叉客户端，模板常见 `api.botgate.cn` 这类网关）。
- 原生解密（JNI + 运行时派生 key）只在**确认是真包且没有动态条件**时才投入 unicorn/capstone 仿真。

## 5. IM / 后端侧

- 从 dex 抽 API host（`https://api.*`、`wss://ws.*`）和云配置引导（COS/OSS 上的 `*-domain.json`）。
- 未鉴权面先打：`/api/im/app-configs`、`/api/im/discover`、`/api/im/legal`、`/api/ping`。**`discover` 常是占位（指向 baidu）**，不要用它推断资产。
- 运营方归属：APK 托管域 WHOIS（注册公司/邮箱）、证书 SAN、CT。

## 判据与报告

- 链式图：入口 → 各跳（状态码 + Location）→ 载荷 → 后端/盘，逐跳写清。
- 诱饵结论必须带证据（无签名 / 熵 / 缺 assets / 伪造配置）。
- 卡点写成**机制 + 需要的条件**（地区围栏 → 需要哪国出口），不写「没有入口」。

## Pitfalls

- **状态码不是证据**：Go 服务回 HTTP 200 + `{"error":{"code":404}}`，SPA 对任意路径回 index.html 200 —— 每次看 body 再下结论。
- mobileconfig 是二进制头 + XML，必须 `grep -a`。
- 每次下载 md5 不同不代表应用不同，比 package/version 而不是比文件。
- 「落地域所有路径 302」不是站点坏了，是设计。
- 诱饵包的载荷是随机填充，逆不出来不是能力问题；把「这是诱饵」本身作为交付结论，并给出重下所需条件。

## 工具

`scripts/chain_walk.py <landing-url>` —— 逐跳打印、mobileconfig 提取 URL/TARGET_URL、双 UA 下载比 md5、APK 签名/熵快检。

## Related（用户自有技能，只读参考）

- `chinese-private-im`、`app-channel-landing-dist`、`apk-recon`、`flutter-apk-runtime-recon`
