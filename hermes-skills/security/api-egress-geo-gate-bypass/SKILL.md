---
name: api-egress-geo-gate-bypass
description: "Use when a CN API geo-gates or breaks after IP change."
version: 1.0.0
license: MIT
author: hermes-curator
metadata:
  hermes:
    tags: [geo-gate, xff, session-binding, cn-api, co-location, signed-api]
---

# 地理门与会话 IP 绑定分诊（CN API）

## 何时用

- 会员/业务 API 回 `20021 当前网络暂不可访问，请联系平台客服`、`地区限制`、`Service not available in your region`
- 加密/签名 API 换出口、换代理后突然全回 `20015 缺少会话/时间戳/随机数/签名`
- 需要证明「会员 API 与 admin 后台是不是同一台机」

## 1. 地理门：只有 XFF 生效

```
无头                        → {"code":20021,"message":"当前网络暂不可访问，请联系平台客服"}
X-Forwarded-For: 223.5.5.5  → {"code":200,"message":"成功"}     ← 同一路径同一秒
```

实测有效：`X-Forwarded-For`（任意中国大陆公网 IP：223.5.5.5 / 114.114.114.114 均可）。
实测无效：`X-Real-IP` / `True-Client-IP` / `Client-IP` / `X-Client-IP` / `X-Originating-IP`。
`CF-Connecting-IP` 会被 Cloudflare 边缘直接 403 —— 那是 CF 禁止伪造该头，**不是地理门**，别记成「无效尝试」。

判据：拿一个**明文无 session 的**探针接口（`/app/health`、`/common/module-config`）做 A/B，先确认门在应用层。

## 2. 加密会话绑 XFF（最贵的坑）

一旦 API 走 RSA+AES 信封（`secure/public-key` → `secure/handshake` → 每请求签名头）：

```
handshake 用 XFF=A → OK
后续 secure 请求改用 XFF=B → {"code":20015,"message":"安全请求头缺少会话、时间戳、随机数、请求标识或签名"}
```

- **20015 有两个完全不同成因**：① 签名/信封写错；② **会话与当前 IP 不匹配**。先排②再改代码。
- 并发扫描时**每个 worker 固定一个 XFF，整个生命周期不换**。实测 12 线程每请求随机 XFF → 12 发全 20015，
  扫描进程空转 10 分钟零产出；改成“每 client 固定 XFF”后同一份代码跑到 56 条/秒。
- 需要换出口就重建 client + 重新 handshake，不要只换请求头。
- 明文接口不受此限，随便换 XFF 都能读——用它们区分「门挂了」还是「会话挂了」。

## 3. 同机判定：API 与 admin 是不是一台机

```bash
curl -sk --resolve <会员域名>:443:<候选IP> -X POST https://<会员域名>/api/client/app/health \
  -H 'Content-Type: application/json' -d '{}'
```

- 回**应用层 JSON**（`{"code":500,"message":"系统繁忙"}` 也算）⇒ 该 IP 是 API 源站。
- 回 874B 的 `<!DOCTYPE html>` SPA 兜底页 ⇒ 只是默认 vhost，不能当源站证据。
- 实测价值：会员 API 与 admin 同机（同一台 Spring）时，「会员面任意 SSRF → 127.0.0.1/admin」就是绕 admin IP 白名单的可规划路径。

## Pitfalls

- **不要把 20015 当“签名写错”直接重写加密逻辑**：先换回 handshake 同一个 XFF 打一发对照。
- **公开列表常是硬编码条数**：`page` / `pageNum` / `current` / `lastId` / `beforeId` / `cursor` 全部试过都返同 10 条 ⇒
  后端写死，`total` 只能当规模锚点，不要排“翻完全量”的工期。
- **CDN 边缘对未知 Host 回 418**（如 EdgeOne 43.159.x）：说明该域名没在那个边缘配置，别当“被拦截”。
- 同一台机可能对任意 Host 都返同一个 SPA 外壳（默认 vhost），**Host 头 200 不等于源站**，必须用业务路径 + 应用层 JSON 判定。
- 会话/IP 绑定常只对**加密接口**生效；明文接口可跨 IP 读，于是“一半能读一半不能读”是正常现象，不是两个系统。
