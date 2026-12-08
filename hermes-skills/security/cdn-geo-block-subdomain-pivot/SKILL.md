---
name: cdn-geo-block-subdomain-pivot
aliases: ["国内站直接567封我IP", "同IP换个域名就通了", "主站403换子站试试", "被地域封了换个子域名", "567403s"]
description: "Use when a CN site 567/403s your IP; pivot hosts."
version: 1.0.0
tags: [recon, cdn, geoblock, china, api]
---

# 地域墙 → 子域跳板（CN 站从境外打不动时）

## 触发
- 目标返回 **567**（腾讯 EdgeOne 自定义拦截页）/ 521 / 530 / HTML 403 拦截页
- 主站能开但 `/api`、`/v1` 全 404 或拦截
- 用户给的盘口/资金盘站只在国內可用，你手里只有境外 VPS

**核心判断：地域墙是 CDN 边缘的策略，不是站点的策略。同一个盘的 web/api 往往挂在不同 CDN 上，换一个子域就绕过去了。**

## 判墙（30 秒）
| 现象 | 含义 |
|---|---|
| `HTTP/2 567` + `<title></title>` 空标题 + 大段内联 CSS 插画 | 腾讯 EdgeOne 地域/风控拦截（**站点本身没毛病**）|
| `server: TencentEdgeOne` | 同上 |
| `server: ESA` + `set-cookie: acw_tc=` + `eagleid:` | 阿里云 ESA / 边缘安全 |
| CNAME → `*.eo.dnse3.com` / `eo.dnse4.com` | EdgeOne |
| CNAME → `a1.initah.com` / `a1.initak.com` | 另一家 CDN —— **大概率不拦地域，优先试** |
| CNAME → `*.qiniudns.com` | 七牛（静态资源）|

## 第一步：子域枚举（免费、不要 key）
```bash
# certspotter（CT 日志，最稳）
curl -s "https://api.certspotter.com/v1/issuances?domain=EXAMPLE.cn&include_subdomains=true&expand=dns_names"
# hackertarget（顺带给 IP，主域+子域一次出）
curl -s "https://api.hackertarget.com/hostsearch/?q=EXAMPLE.cn"
```
一次做完枚举 + 逐主机测墙：
```bash
python3 scripts/subdomain_geo_pivot.py example.cn
```
**关键动作：对每个子域从你当前的境外 IP 直接请求。** 实测：主域 567 全拦，同域一个 API 子域落在阿里云 ESA 美国节点，直连 200，业务接口全通。

## 第二步：在能通的那台上定 API 基址
```bash
curl -s https://<能通的子域>/health        # Go 服务常回 ok
curl -s https://<能通的子域>/v1/captcha    # 有业务 JSON = 就是它
```
拿到 API 域后，后续所有逆向 / 注册 / 枚举都打这个域，**别再打主站**（主站只负责发前端）。

## 第三步：全被墙才上中国住宅代理
```bash
export DMDAILI_APIKEY=... DMDAILI_PWD=...
python3 scripts/cn_proxy_pool.py build https://<api>/health    # 取批 + 并发筛活
python3 scripts/cn_proxy_pool.py get  https://<api>/v1/captcha # 带轮换请求
```
- 代理**分钟级失效**：一次取 50，筛完立刻用，别屯
- **GET 通 ≠ POST 通**：注册/登录这类 POST 必须单独验
- 共享 IP 不要用来打带账号锁定的接口（登录/短信），会连坐

## Pitfalls（都是踩过的）
1. **别对 CDN 边缘猛扫路径**：数百次快速请求后边缘 WAF 会直接封源 IP，返回 HTML 403（带 `ecode`/插画），之后直连全 403、住宅代理仍 200。控制节奏，一条连接一个探针。
2. **通配符 DNS 让子域爆破全命中**：某域 191/191 全解析 = 全落 CDN，爆破结果无意义。判据不是"解析成功"，是**内容不同**（同 status/size/标题 = 通配）。
3. **CDN 端口签名不是源站**：2052/2053/2082/2083/2086/2087/2095/2096/8080/8443/8880 全开 = Cloudflare/EdgeOne 类节点，别据此下"3306/6379 暴露"的结论。
4. **两种 403 要分清**：应用层 403（JSON/短页）vs 边缘 WAF 403（HTML 拦截页）。后者说明**你被封了**，换出口，不是接口鉴权。
5. 子域解析出的 IP 是边缘 IP，扫段没意义；源站只能靠 CT / 证书 / 历史 DNS / 社工拿。

## 到了 API 之后（SPA 盘口常见契约）
详见 `references/hongchuan-sscavu-2026-10.md`：密码 AES 信封、验证码包裹解析、错误驱动字段名反推、Go 严格类型判死 SQLi。

## 支持文件
- `scripts/subdomain_geo_pivot.py` — 枚举 + 逐主机测地域墙（含 CNAME 分类）
- `scripts/cn_proxy_pool.py` — 中国住宅代理池（取批 / 筛活 / 轮换取用）
- `references/hongchuan-sscavu-2026-10.md` — 实战细节与实战数字

---

## 脚本清单

本卡自带 2 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `cn_proxy_pool.py` | 中国住宅代理池（dmdaili 接口）——取批 / 筛活 / 轮换取用。 |
| `subdomain_geo_pivot.py` | CN 站地域墙 → 子域跳板。 |

```bash
cd /root/.hermes/skills/security/cdn-geo-block-subdomain-pivot/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
