---
name: proxy-protocol-validation
aliases: ["怎么判代理是啥协议", "代理连上了但协议不对", "批量验证代理协议"]
description: "Use when brute-forcing through proxies: validate protocol."
version: 1.0.0
license: MIT
platforms: [linux]
---

# 代理协议级验真

## 何时用
- 目标服务的口令爆破需要换出口（出口被 ban、限频、geo 封锁）。
- 用公开/低价代理池时出现「明明通了但全失败」或「代理报成功」的假象。

## 铁律
**TCP 通 / 能握手 ≠ 能完成认证。** 公开池里大量代理只转发前几个包或直接回假响应。必须用**故意错误的凭据**触发服务端**真实认证错误**，这条出口才算能走完协议。

## MySQL
- 连上后先读 banner（如 `8.0.45`）确认到达真服务。
- 用**错误口令**跑一次认证：
  - `1045 Access denied` → 真能完成认证，收进干净池。
  - `2013 Lost connection` / 超时 / 直接断开 → 代理丢包，丢弃。
- 实现：PySocks 建连后 monkey-patch `pymysql.connections.socket.create_connection` 返回该 socket，`finally` 还原。
- 实测比例：606 条能握手的出口里只有 261 条能完成认证。

## HTTP
- 用**目标真实端点 + 已知标记**验（如验证码接口返回含 `img` 的 JSON），不要用 `ifconfig.me` 这类任意 200 判通。
- CF 前置站：SOCKS5 常 TLS 超时；先试 `http://` 明文 + HTTP 代理，再谈 HTTPS。

## FTP
- `curl` 退出码 0 不是成功；用 `curl -v` 看对话，必须出现 `230` 才算登录成功。
- 假代理会回 canned 成功/空目录；换第二条独立出口复验一次再采信。

## 出口封禁 vs 口令错
- MySQL 的 `max_connect_errors` 会把出口 IP 打进 `host_cache` 黑名单；症状是 `Connection refused`/超时，**不是 1045**。
- 看到 refused/timeout 先换一条已验证出口；在原 IP 上重试只会加深封禁。
- 限频/风控键通常是**真实出口 IP**，随机 `X-Forwarded-For` 不改出口。

## 池子构建
- 多源下载（proxifly / TheSpeedX / monosans / hookzof 等），裸 `ip:port` 归一化成 `socks5://ip:port`，去重。
- 先批量 TCP 探活，再协议级验真；两级都过才进池。
- 每次尝试随机取一条，一条一用，记录异常类型；别把同一出口打成目标侧黑名单。

## Pitfalls
- 握手成功就当可用 → 假阴性（真口令也被记成失败）。
- 代理回 200 / 退出码 0 就当命中 → 假阳性；必须换独立出口复验。
- 公开代理可 MITM；只用测试凭据，不投真实账号口令。
