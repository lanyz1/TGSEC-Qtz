---
name: cdn-domain-gate-tenant-pivot
aliases: ["所有路径都跳域名提示页", "边缘节点全跳一个页面", "每页都返回域名页", "换个域名能不能绕过去"]
description: Use when a CDN edge gates every path with a domain page. 口语：边缘节点所有路径都跳到一个域名提示页
version: 1.0.0
license: MIT
platforms: [linux]
---

# CDN 域名门 → 多租户发现

## 何时用
- 扫段发现一批 IP 的 80/443/8088 全部回**同一张**「Please access via the domain name」/「域名未过白」/「请通过域名访问」页 → 看着像 WAF 封死，其实是 Host 白名单门。
- 一个网段内多台机器指纹相同（同一套 SPA + 同一套 `/api/*`），怀疑是**白标集群**。
- 已拿到一个盘，需要横向找同集群的其它租户 / 它们的旧版机。

## 第一步：判层（别把门当墙）

| 现象 | 结论 |
|---|---|
| 任意路径 → 同一个 7KB 左右的门页，状态 200 | **域名门**，有解 |
| 403 + 168 字节自定义页 / nginx 标准 403 | **硬 IP 白名单**，信任头通常打不动 |
| 404 + 框架错误页 | 已到后端，路由不存在（进展）|
| 200 + 业务 JSON/落地页 | 已到后端 |

## 第二步：两刀（任选，先各试一次）

```bash
# 刀 1：Host 填该边缘机自己的公网 IP（白名单常认 IP 形式）
curl -sk https://<edge-ip>:8088/ -H 'Host: <edge-ip>'

# 刀 2：信任头族，值用环回（Host 保持原域名）
for h in X-Forwarded-For X-Real-IP True-Client-IP Client-IP X-Client-IP X-Originating-IP; do
  curl -sk https://<edge-ip>:8088/ -H "$h: 127.0.0.1" -o /dev/null -w "$h %{http_code} %{size_download}\n"
done
```

**命中判据**：200 **且** body 从门页变成落地页/业务 JSON。
- 仍是同一张门页 → 这门不认这刀。
- 变成 404 → 已破门但路径不存在，换 `/api/index/get_setting`、`/api/index/ping`、`/` 再确认。
- 变成 403 → 硬白名单，换机或放弃。

## 第三步：确认多租户边界

破门后对每台各打一次能吐品牌信息的接口：
```
POST /api/index/get_setting {"site":"<任一域名>"}
```
看 `notify_domain` / `siteCode` / 站点标题 / `domain_list`：
- **同段多台各自不同品牌 = 一台一租户**（常见白标农场）。
- **`site` 参数不切租户**：改 site 仍回本机数据，别据此判断「共库」。
- **全平台聚合接口会骗人**：排行榜类可能跨盘聚合（同样 TOP uid 出现在所有盘），不代表用户表共享；判共享要看「A 盘注册的号能否在 B 盘登录」。
- 配置字段数就是版本指纹（如 224/234/271/300 字段分属不同 OLD/NEW build）。

## 第四步：拿该租户的完整域池（两条路）

1. **现取**：落地页 HTML 里的 `window.__BASE_URL_LIST__` / `highDefenseApi` / `staticCdn` / `accountAuthDomain` —— 每次 build 都换随机域，永远以最新落地页为准。
2. **配置中心**（若存在）：先从 APK/前端拿密钥，再解密 `GET {center}/index/index?code=<siteCode>` 的 base64url 响应。算法通常是 AES-GCM，key+IV 硬编码在 APK 的 `BuildConfig` 或 `MainActivity` 的 decrypt 方法里。产物 = 该租户全部 `center_domain` + `site_domain`（含高防 IP、CDN 域、`fix.*` 域）。

APK 取密钥流程：
```bash
unzip -o app.apk -d apk && jadx -d src apk/classes.dex
grep -rn 'AES\|SECRET\|Cipher.getInstance' src | head
grep -n 'decrypt' src/**/MainActivity.java
```

## 第五步：版本分诊（决定哪里有数据）

同集群往往 OLD/NEW 两种部署并存：
- **OLD 机**：多出旧接口（列表/导出类，如 `newaddlist`、`api/user/export|download|all`），可能全字段。
- **NEW 机**：这些路由被删，但**中间件先拦 token 再查路由** → 无 token 回 `code 3 用户授权过期`，看起来「接口在」，带有效 token 立刻 404。**只有带 token 后非 404 且非 code 3 才算接口存在。** 批量扫子域时这条会造成上千条假阳性。

## 坑

- **IP 级限速 ≠ 旁路失败**：注册/登录「访问太过频繁」换任何 XFF 值都无效，只能真换出口 IP。
- **打码号多为历史号**：按掩码枚举老用户命中率可能为 0；先用已知存在的号验证 oracle 再投入。
- **批量存在性探测会被限速后假阴性**：`check_phone` 类接口 40+ 并发后恒返「成功」，改用登录报错文案做 oracle。
- **门页大小是指纹**：记录每台 (status, size, 首段文本)，区分「同一张门」「不同租户落地页」「框架错误页」。
- 破门后再跑 `Host: <IP>` 与 `XFF` 的交叉验证，别只用一刀就下结论。
- **别把门判死**：门页跟 404/403 视觉相似，最容易误判成「接口不存在」。判死前固定跑一遍：`Host: <IP>`、XFF 族全打、80/443/8088 三端口 — 实测这一遍就能把「全站 404」翻成 5 个租户。
- **被问「没有任何连通性手段了？」= 禁止直接认死**，按四补走：XFF 头族 → UDP + IPv6（`dig AAAA`/`curl -6`）→ OOB 双通道（dnslog **＋** 自建 HTTP listener）→ TCP 侧信道（IP ID/TTL/filtered vs closed）。补齐后仍无面才说「没有其他路」。

## 实战样本
完整白标集群（XCDN 域名门、8 盘 IP/域名池、center 解密脚本与 APK 明文密钥、各盘 OLD/NEW 状态）：`references/xx-cluster-2026-11.md`
