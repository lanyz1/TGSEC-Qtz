---
name: chrome-variations-http-seed-fallback
aliases: ["Chrome种子拉不下来", "HTTPS种子失败走HTTP", "Chrome配置被降级", "158之前版本种子问题"]
description: "Use when 在链路中间打 Chrome：158.0.8127.88 之前 HTTPS seed 失败会明文 HTTP 重试并接受配置。"
version: 1.0.0
revision_date: 2026-11-24
license: MIT
category: redteam
tags: [chrome, chromium, variations, seed, mitm, http-fallback, protobuf, client-side, cve, abraxas, 中间人, cve-2026-134401]
---

# Chrome VariationsService — HTTPS 失败后明文 HTTP 重试（cve-2026-134401，abraxas lab）

Chrome 的 A/B 配置（variations seed）正常走 HTTPS。修复前，HTTPS 拉取失败会**立刻用明文 HTTP 重试**并把响应当新配置落库 —— 在浏览器进程里、沙箱外处理。Google 定为 Critical（CVSS 3.1 **9.6**，CWE-20），紧急单修复版本 **158.0.8127.88**。

## 一、机制

`components/variations/service/variations_service.cc` 的 `VariationsService::MaybeRetryOverHTTP()`：HTTPS seed fetch 失败 → 用 `insecure_variations_server_url_`（HTTP）重试 → 响应喂进 seed store。修复提交带 `b:554051967`，把重试挂到 `kVariationsHttpFallback` feature 后面，默认关。

## 二、lab 的做法（abraxas 差分复现）

- 两个 pinned Chrome for Testing：**158.0.8127.36（pre-fix）** / **158.0.8127.88（fix）**，每次跑前校验版本串。
- 本地 HTTPS seed 端点：接受连接即关（模拟 on-path 阻断）；另一个明文 HTTP 端点回**手搓的 `VariationsSeed` protobuf**（一个 study，名字带 marker）。
- 用浏览器自己的测试开关 `--accept-empty-variations-seed-signature` 接受未签名 seed（**没有伪造 Google ECDSA 签名**）。
- oracle 是 profile 里的 `variations_compressed_seed` 状态。

实录：

```text
RESULT vuln-http-fallback   pass  1 plaintext GET /seed after failed HTTPS fetches
RESULT vuln-seed-accepted   pass  attacker seed persisted in profile
RESULT fixed-no-http        pass  0 plaintext seed requests in 270s window
```

## 三、实战口径（诚实的边界）

- **能证明的**：阻断 HTTPS seed 主机后，Chrome 会用明文 HTTP 取配置并把攻击者 seed 落进 profile（浏览器进程接受未认证 HTTP 数据）。
- **这条 lab 没证明的**：签名伪造、具体 exploit payload、Google 评级里的代码执行结果。完整链要把注入配置和恶意 HTML 页面配合（配置开了某个实验特性才有效）。
- 攻击位置：**on-path**（恶意 Wi-Fi、 captive portal、透明代理、ARP/DNS 劫持）。不是"远程打任意 Chrome"。

## 四、可操作步骤（授权/自建环境）

1. 架代理/热点，DNS 或 hosts 把 Chrome 的 seed 主机指到自己，**丢弃 HTTPS（443）连接**制造失败。
2. 在同一主机的 HTTP 端口提供 `/seed`（或 Chrome 期望的路径），返回构造的 `VariationsSeed` protobuf。
3. Chrome 启动参数加 `--accept-empty-variations-seed-signature`（受控测试）或目标构建本身未强制签名。
4. 检查 profile 的 `Local State` / `variations_compressed_seed`，确认 marker study 落库。
5. 对照：打补丁的 158.0.8127.88 在同样阻断下 0 次明文请求。

protobuf 定义在 `components/variations/proto/variations_seed.proto`（`VariationsSeed`：`serial_number`、`study[]`、`signature`…）。最小 seed 的 protobuf 手搓代码在 abraxas lab 的 `cve-*-Abraxas-Labs.py` 生成器里（README 只描述形状，不贴二进制）。

## 五、判据

- **L1**：代理日志里出现明文 `GET http://<variations-host>/...`，且发生在 HTTPS 连接被重置之后。
- **L2**：profile `variations_compressed_seed` 变化，解出的 study 名含自己的 marker。
- **L3**：注入的 study 打开实际特性（需配合对应 feature 的页面/参数），lab 只到 L2。

## 六、坑

- 只有 **HTTPS 失败**才触发重试；正常网络下不会明文。
- Chrome 自己的 fetch 调度有延迟（lab 里第二次尝试约 6 分钟才发生），测试窗口要留够。
- 无 `--accept-empty-variations-seed-signature` 时，未签名 seed 会被拒 —— 这条打的是**传输降级**，不是签名绕过。
- 不同平台 seed URL 不同（`clients2.google.com` / `clients4.google.com`），以抓包为准。
- 分支版本按 chromereleases 的 stable-channel-update 页核对；别只盯 158 主线。

## 七、修与检测

- 升 158.0.8127.88+ / 156.0.8078.114+；修复默认关掉 HTTP fallback。
- 企业侧检测：代理日志中 variations host 的明文 HTTP 请求、`variations_compressed_seed` 异常变更、非 Google 签名的 seed（若开启签名强制）。

## 八、相关卡

`chrome-automation`（本机可控 Chrome 的调试面）、`browser-cdp-pentest`（CDP 会话）、`mitm-traffic-capture-and-reclaim`（抓包与证据）。
