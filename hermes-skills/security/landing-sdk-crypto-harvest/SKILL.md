---
name: landing-sdk-crypto-harvest
aliases: ["落地页那个加密sdk", "追踪sdk密钥怎么抠出来", "前端加密的埋点怎么解开", "页面上报的数据全加密了"]
description: "Use when a landing page ships an encrypted tracking SDK."
version: 1.0.0
tags: [pentest, landing, sdk, aes-gcm, adtech, recon, cdn]
---

# 落地页 / 投放 SDK 密钥收割

渠道落地页（`/chan/<ID>`、`?aff_code=`、`?hgdj_aff=`）几乎都带一个「投放 SDK」：把点击/安装事件加密后
POST 到自建回传域。**密钥通常明文硬编码在那个 SDK 的 JS 里**，而配置接口往往免鉴权。
这条链比拆 APK 快十倍，还能直接摸到运营商的整个投放基建（投放域、回传域、源站、事件名表）。

## 判断入口

页面里出现下列任一特征就适用：
`is_encryption` / `lasting_data` / `encryptedConfig` / `configCipher` / `_secondGcmKeyBase64` /
`landing-sdk*.js` / `crypto-js.min.js` + `batchReport.json` / `data-obfuscation="N"`。

## 五步

1. **先在真浏览器里跑一遍落地页，抓 Network。** 配置接口常常只在 JS 初始化时才请求，静态翻 HTML 看不到。
   CDP 抓包的最小可用姿势见 `references/cdp-capture-notes.md`（含 WebSocket 403 的修法）。
   重点跟这几类 URL：`/download/<app>/report-config`、`/download/<app>/config`、
   `/www/api/v1/download/*`、`api*/api/eventTracking/batchReport.json`。
2. **直接打配置接口，不要 token。** 实测形态：
   ```
   GET /www/api/v1/download/report-config?aff_code=<码>&tpl=<模板>
   → {"is_encryption":1,"app_name":"短剧","encryption_key":"<16字符>","encryption_iv":"<16字符>",
      "sign_key":"<32hex>","authentication_key":"<32hex>","authentication_time":"3600",
      "click_app_id":"DX-<n>","click_transit_path":"https://<回传域>/api/eventTracking/batchReport.json",
      "lasting_data":"<base64 密文>"}
   ```
   `app_name` / `click_app_id` 是租户标识，**不同租户 key 不同**；同一套代码换租户必须重取。
3. **去 SDK JS 里抠硬编码 GCM key。** `assets_site1/js/landing-sdk-*.js`：
   ```js
   this._secondGcmKeyBase64="<44字符 base64>"   // 32 字节 AES-256
   ```
   同文件里就有解密实现，照着抄最稳：
   `base64 解码 → 前 12 字节 = IV → 其余 = 密文 + 末尾 16 字节 tag → AES-256-GCM`。
4. **解 `lasting_data`。** 配方与可跑代码：`references/decrypt-recipe.md`。解出来通常是：
   ```json
   {"adDomainList":["https://api-ad1.<投放域>", "..."],
    "domainList":  ["https://api-dc-prod-00X.<域>", "...", "<AWS被绑IP>:15212"],
    "eventList":   ["comic_like","novel_purchase","video_event","im_message_content",
                    "ad_impression_sdk","app_install","user_register","order_paid", "..."]}
   ```
5. **按解出来的东西扩面。**
   - `adDomainList` = 自建广告平台（`adsdk*.cc` 一类），**是新的一等目标**：多数有独立投放后台/素材管理。
   - `domainList` 里的裸 IP + 高端口（如 `:15212`）是回传源站，`POST /api/eventTracking/batchReport.json`
     常**无鉴权可重放**（可伪造转化/灌水）。
   - `eventList` 是产品线指纹：出现 `comic_*`/`novel_*`/`im_*`/`ad_sdk_*` 说明该运营商不止一个内容 App，
     可据此判定「同一运营商」并反查兄弟域名。

## 坑

- **投放 key ≠ 业务 API key。** 拿 `encryption_key`/`encryption_iv` 去打主业务接口的 `{"data":"<base64>"}`
  会全失败（实测 31 种派生 + GCM/CBC 全落空）。业务 key 另有一套，且常只能从自身加密的
  `/api/v1/app/config` 拿 —— 先有鸡问题，别在这上面耗。
- **长度先判模式。** 160 字节同时满足 `12+132+16`(GCM) 和 `16+144`(CBC)，两种都试；
  1467 字节这类**非 16 倍数**根本不是分组模式（自定义流/异或），别在 CBC/ECB 上耗。
- **未知路径会返回落地页兜底页，别当命中。** 该层对任意 `/www/api/v1/<词>` 都回同一个混淆落地页；
  判据是 body **任意位置**含 `landing-payload`（只看前 100 字节会全判成命中）。真接口的判据是
  返回 JSON 且 `Content-Type: application/json`。
- **主域有反爬（Cloudflare 挑战 / 混淆 JS），但 `/www/api/v1/download/*` 这层是明文 JSON。**
  被主域挡住不代表没入口，先试 download 层。
- 反代裸 IP 回 `Server: Lego Server` / `TencentEdgeOne` / `CF` 是**边缘节点**不是源站；
  别看到 6379/9300 开着就当 Redis/ES 裸奔，先看 banner 和证书。

## 交付口径

这层拿到的是**投放基建情报 + 未授权配置泄漏**，不是权限突破。上报按「未授权接口泄漏加密密钥 →
可离线解密/伪造投放数据」定性，别写成「拿到后台」。

## 参考

- `references/decrypt-recipe.md` — `lasting_data` 解密的完整 Python 与批量验证姿势。
- `references/cdp-capture-notes.md` — 无头 Chromium 抓落地页 Network 的最小脚本与 WebSocket 403 修法。
