---
name: scam-app-distribution-tracing
aliases: ["假app是从哪下的", "下载页背后的接口在哪", "骗子app域名溯源", "app落地页真实地址"]
description: "Use when a scam app download hides its real site/API."
version: 1.0.0
license: MIT
author: hermes-curator
metadata:
  hermes:
    tags: [pentest, recon, scam, apk, fund-ponzi, distribution-chain, mobileconfig, flutter, packer]
    related_skills: [apk-backend-pentest, mobile-app-api-contract-extraction, flutter-app-backend-admin-discovery, anonymous-object-storage-access]
---

# 诈骗 App 分发链 → 真实站点/后端

一个纯下载页背后通常有三层：跳转域 → 下载直链/描述文件 → 真站（H5 盘 / api + ws）。**先走描述文件和跳板页，再考虑逆 APK；壳包不硬啃。**

## 何时用

- 拿到「软件下载」页 / 短数字域名 / 跳转域名，要找出它关联的资金盘 H5、会员站或后端 API。
- App 有包名但不知道真实服务器；APK 是壳/加固，静态解不开。
- 需要把一批域名按角色归类（跳转域 / 下载 / 跳板 / 真站 / API），而不是每个都当独立目标打。

## 第 1 步：落地页只取外链

- `curl -skL <domain>` 取 HTML 与 JS bundle，正则抽全部 `https?://` 外链。下载页通常只有 1–2 个外链：APK 直链 + iOS 描述文件。
- 页面无外链、所有路径都 302 到同一地址 ⇒ 纯跳转域，别在它身上做指纹、目录爆破或口令尝试，直接跟 302。
- 短数字/随机域名 + Cloudflare + 建站 <30 天 = 一次性分发域；同一运营方会换很多个，别把域名当主体。

## 第 2 步：iOS 描述文件是最快的一刀（优先于逆 APK）

- 下载页 JS 里常引用 `<name>.mobileconfig`；直接 `curl -sk https://<site>/<name>.mobileconfig`。
- plist 的 `PayloadContent` → `URL` 键往往就是**真实 H5 站点或 S3 跳板页**；文件里的应用名（如「六网工程」）与下载页品牌（如「同心同力」）可以完全不同，说明同一 App 被多个盘复用。
- 这一步几分钟出结果，比解壳快一个量级；先做完再决定要不要动 APK。

## 第 3 步：S3/OSS 跳板页源码里写死 TARGET_URL

- 形如 `https://<bucket>.s3.<region>.amazonaws.com/index.html` 的「系统加载中」页：源码里 `window.location.replace(TARGET_URL)`，TARGET_URL 就是真站。
- 桶 `?list-type=2` 常 AccessDenied，但 index.html 公读；试常见对象名（index/a/b/h5/app/go…）可发现同族多个跳板。
- 对 TARGET_URL 做 CT：`api.<domain>` 与 `ws.<domain>` 同时存在 = 会员 H5 + API + WS 同一套架构；与 IM 侧的 api/ws 双域对得上即可确认归属。

## 第 4 步：APK 静态只取三样东西

- 下载 URL 常先回一段 HTML JS 跳转（`window.location.href=decodeURIComponent('%2F...down%3F...sign%3D...')`），带移动端 UA 重请求才拿到真包。
- `jadx` 后优先看 `AppConfig` / `EndpointConfig` / `BOOTSTRAP_URLS`：`prodFallback` 里就是 api / ws / dl 三域；bootstrap 常是 COS/OSS 上的 `<name>-im-domain.json`，公读可直接拉。
- `strings` 抓 `wss://` 与 `/api/<prefix>/...` 路由族；资源 strings.xml 里的示例地址（`https://api.botgate.cn` 这类）是**模板默认值**，不是运营方后端。
- 包名/启动 Activity（`com.test.demo.MainActivity`、随机包名）是壳模板，别当品牌或归属证据。

## 第 5 步：壳/加固判型与止损

- 壳特征：随机命名 assets 目录（`2s50/upgst` 之类）、极小 .so 只导出 `ep5_decrypt`/`decrypt`、dex 里 `readAsset`/`addDexPath`/`InMemoryDexClassLoader`、`assets/backup/config_*.json` + `trace_*.log` 伪造 AES-256-GCM 元数据与假 key/iv（纯诱饵）。
- **同一 URL 不同 UA/Referer 下载的包 md5 不同** = 按访客生成/水印；一份样本不代表全量，也别指望复现同一份。
- 载荷是加密 Flutter/DEX blob 时，静态 AES 试（全零 key、包名 md5）基本不中；止损转动态：真机安装后抓 TLS SNI（客户端启动即连真实域名），比啃壳快。
- 壳引用的 `apg/apg.cfg`、`apg/ab/*.bin` 在包里不存在 = 变种壳或样本被裁剪，按无效样本处理，别继续按老壳逻辑解。

## 第 6 步：被 WAF 挡住时的写法

- byteshieldcdn / Cloudflare 对数据中心 IP 和 Tor 常 403 或直接 empty reply，真实浏览器也未必过；这类站按地区放行，CN 移动出口能看到真内容。
- 结论只写实测（403 / empty reply / 超时 + 哪一层），不写「站点已关闭」；把「需要 CN 出口复核」作为下一步交给有真机的人。

## 交付口径

- 每个域名标注角色：分发跳转域 / 下载直链 / S3 跳板 / 真实 H5 / API / WS，一张角色表比域名清单有用。
- 归属证据用：CT 同 SAN、api/ws 同族、注册商与建站时间聚类、页面模板字符串互指；不要只凭页面标题。
- 没拿到的部分明说（载荷加密未解 / WAF 按地区拦），不用「疑似」代替结论。

## 参考

- `references/chain-shapes.md` — 三种已实测的分发链形态 + 分诊表（跳转域 / 描述文件 / 跳板 / 打包壳）。
