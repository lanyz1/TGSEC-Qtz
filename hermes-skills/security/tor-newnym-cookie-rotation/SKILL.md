---
name: tor-newnym-cookie-rotation
aliases: ["tor换IP要带cookie", "换身份请求发不出去", "控制端口认证过不了", "tor换完出口没变化"]
description: Use when rotating Tor exits. NEWNYM needs cookie.
tags: [tor, newnym, socks5h, refuse-bare, torrc, 电路隔离, 出口轮换, control-cookie, anon-session, 预检]
---

# Tor NEWNYM 出口轮换（限流绕过的前提）

## 何时用
- 用 Tor 出口绕 `4 次/IP/15min` 这类登录限流
- 爆破/喷洒脚本显示"进度正常"但命中率恒为 0
- 新建了隔离 Tor 实例（`SocksPort 9060` / `ControlPort 9160` …）后准备并发轮换

## 先判封的是谁：封禁文案里的 IP 往往不是你的 IP

决定“要不要上 Tor”之前先做这一步，否则会拿出口去碰一个根本没封你的墙。

- 403 文案形如 `您的 IP: 140.249.104.12 已被禁止访问` 时，回显的常是 **CDN 回源 IP**：腾讯云 `140.249.104.x` / `125.94.x` / `183.131.72.x`，网宿 `210.71.x` / `210.61.x`，也可能是 Cloudflare 透传的 `CF-Connecting-IP`。
- 判法：拿本机出口 IP（`api.ipify.org`）和文案 IP 对比。**不同 = 封在 CDN 回源侧**；此时换代理、换 Tor 出口**完全无效**（回源 IP 不变），只有换 CDN 域名/兄弟域、找源站直连、或等配额重置有意义。**相同 = 应用层按真实 IP 记账**，换出口才有效。
- 同一套代理池在两套 CDN 上的通过率可以完全相反。实测：同一 200 个国内代理，对 Cloudflare 前置站 `0/200` 可用（全被 `Attention Required` 挡），对腾讯云 CDN 前置的同源站 `161/200` 可用。**代理池不是“能用/不能用”，是“对这个边缘能不能用”**——换目标前重测，不要因一次 CF 全灭就丢掉整个池。
- 选路：Cloudflare 前置站优先 Tor（CF 按 `CF-Connecting-IP` 记账，Tor 出口常放行，而数据中心/家宽代理段反被 WAF 挡）；云厂商 CDN 前置站优先代理池（回源 IP 才是被封对象，代理无用）。
- 出口普查要分类记：`GOOD`（返回业务错误文案）/ `BANNED`（文案里的 IP 不是本机）/ `RATE` / `LOCK`（账号或 IP 限流）。实测大约 1/4 出口干净；NEWNYM 后 sleep 8–9s 再判。连续两轮全 `BANNED` = 上游封的是网段而非单出口，停。

## 核心坑
隔离实例的 torrc 通常带 `CookieAuthentication 1`。此时控制端口只接受带 cookie 的认证：

```text
AUTHENTICATE            -> 514 Authentication required（NEWNYM 不执行）
AUTHENTICATE <hex>      -> 250 OK
SIGNAL NEWNYM           -> 250 OK
```

裸 `AUTHENTICATE` 失败后，脚本若忽略返回值继续发 `SIGNAL NEWNYM`，**出口 IP 永远不变**：每个出口第 5 次开始全部返回限流文案，而**按 POST 次数计数的进度条照样涨**——看起来跑了几千次，实际一次密码都没校验。

## 正确做法
1. 先看实例 torrc：`CookieAuthentication 0`（本机默认实例常见）时裸 `AUTHENTICATE` 即可直接 `SIGNAL NEWNYM`；为 `1` 时才需读实例 DataDirectory 下的 `control_auth_cookie`（新建实例通常在 `/tmp/torinst*/`），hex 后作为 `AUTHENTICATE` 参数。
2. 每次尝试前：`AUTHENTICATE <hex>` → `SIGNAL NEWNYM` → sleep 3.5–4s。
3. **验证轮换真的生效**：同一 socks 端口请求 `https://api.ipify.org`，NEWNYM 前后 IP 必须变化；逐实例验，不要只验一个。
4. **只统计真实校验**：响应含限流文案（`操作太频繁` / `429` / `too many`）的不算已测——换出口重试同一密码（最多 3–4 次），仍失败则跳过并记账。
5. 进度计数器只加"非限流响应"，否则整轮结果不可信。

## 测量纪律
- 先做 10 条已知错误口令的对照：应全部返回"账号或密码错误"，0 条限流。出现限流 = 轮换没生效，停。
- 旧 runner 会占用同一出口额度，干扰新测量；开跑前 `pgrep -fa 'brute|spray'` 清场。
- 报告口径：`真实校验数 / 总候选数 / 覆盖率`，不要拿 POST 次数当尝试次数。

## 工程化封装（实例管理 / 会话层 / 预检）

把 Tor 做成脚本可直接用的出口层（`tor_guard.sh` + `AnonSession` + `anon_check.py` 三层），
含 `socks5h` 防 DNS 泄漏、`refuse_bare`、多实例端口分配、预检三问、批量升级存量脚本：
`skill_view(name='tor-newnym-cookie-rotation', file_path='references/tor-guard-engineering.md')`

## 反例（真实踩坑）
某次 10 路并发跑了 6,200 次"尝试"，全是限流响应；换成 cookie 认证后同目标 1.7 次/秒真实校验，前 10 条对照 0 限流。同一批字典重跑后结果完全不同——**先验证轮换，再谈字典**。
