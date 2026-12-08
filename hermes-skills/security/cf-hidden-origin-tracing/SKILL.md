---
name: cf-hidden-origin-tracing
aliases: ["CF后面的站找真实IP", "绕Cloudflare直连源站", "CF挡着怎么摸源站", "cloudflare站怎么溯源"]
description: "Use when tracing real origin behind Cloudflare. CF 后面的站找真实 IP/源站 IP、绕 CF 直连源站。"
tags: [真实IP, 源站IP, 找源站, CF背后, 绕CF, origin, cloudflare]
---

# Tracing an origin hidden behind Cloudflare

For the class of target where DNS and every public index only ever show Cloudflare: the site is
`CF Pages` (or a CF-hosted SPA) plus a **Worker that reverse-proxies `/api/*` to the real origin**.
The origin accepts traffic from the CF network only, so nothing outside it will ever see it.

The job is not "keep scanning" — it is to **collect the leak channels that still exist**, and to
state plainly when the answer is *not externally obtainable* and hand over the in-app path.

## Model the stack before probing

```
DNS  -> CF anycast edge (everything resolves here)        -> no signal
edge -> Worker / Pages Functions (path whitelist, auth)   -> LEAKS the most
     -> origin host (unknown IP, CF-only allowlist)       -> silent by design
```

Signals you can actually harvest: **historical DNS**, **CT logs**, **gateway headers**, **session
cookie contents**, **in-app config endpoints**, and **proof-of-death for candidate IPs**.

## 第 0 步：主域全线 CF 时，先从辅助子域突破（WS / IMG / API）

主域 + 主 API 全在 CF 时，别在主域上继续加端口扫。**长连接和静态资源子域经常单独部署在
云主机上、不在 CF 后**——CF 免费计划对 WS 空闲/并发有限制，运维只能把 WS 网关拆出去直连。
它们往往是你唯一能直接摸到的真 IP。

1. **从应用自己的配置接口拿辅助主机名**：`/api/settings`、`/settings`、`/service-domains`、
   `/integration-domains`、`/platform-contacts`、`/resources/notices`，以及 bundle 里的
   `wss?://` 与 `https?://[a-z0-9.-]*(wss|ws|img|cdn|api|upload)-`。
2. `dig` 这些 `-wss` / `-img` / `-api` / `w.` 子域，**IP 不在 CF 段**的那个就是突破口。
3. 用该子域所属的**真实 apex**（不是 CF 后的站点域名）跑 crt.sh / CertSpotter，
   `include_subdomains` 才能把 `moyu-api` / `moyu-img` / `wss` 整个家族连根扒出来。
4. **最强单证：同一条路径在边缘 403、在候选源站 200。** 本案 `/api/users` 在 CF 边缘
   403（WAF 拦），在源站 `200 []` → 源站确认，且 WAF 只挂在 CDN 侧、源站裸奔。
5. 拿到源站后**把全路径表重扫一遍**：边缘的 403 是 WAF 产物，不是后端鉴权结论。

完整案例（hostname 家族、四项验证、反例清单）：
`references/ws-aux-subdomain-origin-pivot.md`

## 全文导航（已拆分）

主卡保留前 1 节；其余 4 节在 `references/full.md`：

- Verified techniques (each produced a real finding)
- Reporting discipline (this is what the user actually wants)
- Dead ends — do not spend time here again
- References

加载：`skill_view(name='cf-hidden-origin-tracing', file_path='references/full.md')`

**CT 子域枚举首选免费通道**：`references/ct-log-subdomain-recovery.md` —— crt.sh 不可用时
改用 CertSpotter API（`include_subdomains=true&expand=dns_names` 两个参数缺一不可），
能把泛域名证书下签发过的具体子域连根扒出来，含从未公开链接、DNS 已经不解析的隐藏镜像。

> 全文较大（44559 字符），已分 2 片：`references/parts/index.md`（每片约 12KB）。整包仍可读 `references/full.md`。

---

## 脚本清单

本卡自带 3 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `host_differential_probe.py` | Host-differential vhost prober — the md5 control for CDN-origin hunting. |
| `link_farm_miner.py` | Link-farm miner: given N known SEO-farm pages, find the domain pool the same buyer owns. |
| `triple_fp_verify.py` | Triple fingerprint gate for CF-hidden static SEO landers. |

```bash
cd /root/.hermes/skills/security/cf-hidden-origin-tracing/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
