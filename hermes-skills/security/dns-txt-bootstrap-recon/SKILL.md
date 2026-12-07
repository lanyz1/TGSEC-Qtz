---
name: dns-txt-bootstrap-recon
aliases: ["txt记录里藏了接口域名", "从dns里翻api地址", "APP的接口藏在解析记录里", "查下这个域名的文本记录", "想知道真实接口域名在哪"]
description: "Use when a CN app hides API domains in DNS TXT records."
version: 1.0.0
tags: [recon, dns, txt, doh, apk, cn-app, domain-rotation, openim, hides, domains]
---

# DNS-TXT 引导：从死域名里捞出活域名

资金盘/IM 类 App 不再把 API 域名写死在包里，而是：**包里只放一个 bootstrap 域名，真域名从它的 TXT 记录里拉**（base64 → 逗号分隔主机表），客户端用多个 DoH 源解析（Google / AliDNS / Cloudflare / 360 / doh.pub）。bootstrap 域名本身的 A 记录通常是死的（NXDOMAIN），**只活在 TXT 里**；域名一轮换就改 TXT 值。

适用于：APK 拆出域名全是死链、或业务域名突然消失但 App 还能用。

## 何时用

- `strings libapp.so | grep -E 'resolve\?name=|type=TXT'` 命中 DoH 查询。
- 域名清单接口 (`*-domain.json` / `/config`) 已死，App 仍在跑。
- 同一运营方多个产品（IM/健康/资产）共用一套 bootstrap。

## 步骤

```bash
# 1) 在客户端二进制里找 bootstrap 域名与查询类型
strings -n 6 lib/arm64-v8a/libapp.so | grep -E 'resolve\?name=|type=TXT'
#  → https://dns.google/resolve?name=dnstongxin.com&type=TXT

# 2) 多源 DoH 查 TXT（不要用系统 resolver，容器里常不监听）
curl -s 'https://dns.google/resolve?name=dnstongxin.com&type=TXT'
curl -s 'https://dns.alidns.com/resolve?name=dnstongxin.com&type=TXT'

# 3) 解 base64 拿主机表
echo 'Z2J1d2tlLmVnbHN3LmNvbSxjaGF0LnRvbmd4aW5saWFvLmNvbQ==' | base64 -d
#  → gbuwke.eglsw.com,chat.tongxinliao.com
```

```bash
# 4) 逐个判活 + 判身份（OpenIM 网关指纹）
curl -sk -X POST https://<host>/api/auth/user_token -d '{}'
#  OpenIM: {"errCode":1001,"errDtl":"userID is empty"}
#  业务服: 别的错误码 / 404 page not found
```

## 判据表

| 现象 | 含义 |
|---|---|
| `Status:3` + 有 SOA | NXDOMAIN；bootstrap 只活在 TXT |
| TXT 值 base64 解码后是 `host1,host2` | 当前业务域名表（2-3 个） |
| `/api/auth/user_token` 回 `errCode 1001 userID is empty` | 裸 OpenIM Server 网关 |
| `/api/conversation/*` 回 `header must have token` | 同上，路由子集已注册 |
| `/api/user/find/public`、`/api/client/*` 回 `404 page not found` | 该网关只开 IM 路由，业务服在别的域名 |
| 平台会员 JWT 打 `/api/user/get_users_info` → `1505 TokenUnknownError` | **两套身份体系**，token 不通用 |

## 坑

- **bootstrap 域名 A 记录死了不代表链断了**：先查 TXT，别看到 NXDOMAIN 就判死。
- **TXT 会轮换**：抓到一次就把整批主机全测完，别只测第一个。
- **一个运营方常有多套部署**（`im.*` / `chat.*` / 随机域名各一套），`/api/` 路由一致但 **secret/token 不通用**。
- 客户端同时查多个 DoH 源，任一源结果即可，别被单源失败误导。
- Flutter 包里 `strings` 出的旋转域名（如 `gbuwke.eglsw.com`）看着像随机串，**不是噪音**。

## 支持文件

- `references/case-2026-11-tongxinliao.md` — 完整实测：bootstrap 域名、TXT 解码、三个 OpenIM 网关并列、错误码原文。
