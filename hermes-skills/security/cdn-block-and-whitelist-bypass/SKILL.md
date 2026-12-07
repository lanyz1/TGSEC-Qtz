---
name: cdn-block-and-whitelist-bypass
aliases: ["CDN只让国内访问怎么办", "源站白名单怎么绕", "国外IP打不开站点", "回源被限制怎么打"]
description: "Use when a CDN geo-blocks or whitelists its origin."
version: 0.1.0
tags: [cloudflare, geo-block, country-proxy, origin-whitelist, cdn-edge, open-proxy, whitelists]
---

# CDN 地域封锁与源站白名单绕过

适用：页面回 **“Sorry, you have been blocked”**（CF 自定义规则，不是 JS 挑战），或源站只放 CDN 段。

## 0. 先判层（别把自定义封锁当 JS 挑战）

| 现象 | 类型 | 动作 |
|---|---|---|
| `Just a moment` / Turnstile | JS 挑战 | 真实浏览器/CDP（不是本卡） |
| **“Sorry, you have been blocked”** + `Server: cloudflare` | 自定义 WAF/地域规则 | **换国家出口** |
| 浏览器也 403，curl 也 403 | 出口 IP 被判 | 换国家出口 |
| 同域部分路径 200 | 路径级规则 | 变形/静态通道 |

## 1. 国家出口代理（实测有效）⭐

免费国家列表（raw GitHub，无需 key）：

```
https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/countries/<CC>/data.txt
```

- `<CC>` = `MY`/`CN`/`SG`/`HK` 等；每行 `scheme://ip:port`（http/https/socks4/socks5）。
- 一次拉多国，30 并发测目标根路径；**命中率约 5–10%**，只要一条通就够。
- 实测：CF 按 IP 封 US 机房；**马来西亚住宅出口直接 200** 拿到 SPA。
- `requests`：`proxies={"http":"https://ip:443","https":"https://ip:443"}`；socks 用 `socks5h://`（DNS 走代理）。
- 通了以后 **HTML/JS/API 全走这条**，不要只在首页用。

## 2. 出口纪律

- 每次请求前 `http://ipinfo.io/json` 确认出口国家/ASIN。
- 一条通了先落盘，别并发压测——**打挂了就没了**。
- 目标限速时换另一条已通的，不要在同一条上重试。

## 3. CDN 边缘的开放代理（源站白名单旁路）

- `nmap -Pn -T4 --top-ports 200 -sT <edge_ip>`：CDN 边缘常开非标端口（实测 `9999`，`Server: cdn`）。
- 试 `curl -x http://<edge>:9999 https://<target>/<api>`：能回业务 JSON = **开放 CONNECT 代理**，请求从 **CDN 自己的 IP** 发出。
- 限制（实测）：只放 **80/443**（3306/6379/22 全 `400`）；**不解析** `origin/upstream/localhost` 等内网名；打目标域名会**回环到 CDN 自己**。
- 判据：`400 Bad Request` + `Server: cdn` = 代理在，但目标/端口不在允许列表。
- 价值：**拿到源站 IP 后**用它从白名单内部打（443 可达）；没有源站 IP 时它不解决问题。

## 3.5 高防裸口：业务直连端口（绕整个 CDN 的首选）

CDN 封的是**域名入口**，不是业务进程。目标常把 API 单独挂在一台「高防机」的非标端口上
（如 `:9905`），该端口**不经 CDN、不做地域判定**，直接回业务 JSON。

**识别**
- 响应体是业务 JSON（`{"code":1,"msg":"成功",...}`）而不是 CDN 的 403 页面 ⇒ 命中
- 响应头带 `Set-Cookie: session_sslproxy_server=...` / `X-Cache: BYPASS` / `X-Request-Id` ⇒ 高防反代节点
- 该节点可能有**自己的** WAF：`461` + `<title>Something Wrong</title>`（拦 SQL 关键词、`<?php`、危险上传扩展名），
  与 CDN 的 403 是两层，规则完全不同；在 CDN 侧被拦的 payload 到这里可能是另一种命运，反之亦然

**怎么找到它**
1. **客户端里 grep 裸 IP:端口** — APK 的 `app-service.js`、Flutter `libapp.so`、SPA bundle 常留着内网/测试/备用 API：
   `grep -aoE '([0-9]{1,3}\.){3}[0-9]{1,3}:[0-9]{2,5}' app-service.js`
2. **同 C 段扫同端口** — 已知一台高防机时 `nmap -Pn -p 9905 --open 110.42.49.0/24` 找兄弟节点；不同节点可能挂不同 vhost
3. **C 段常规端口扫** — 同段内 `80/443/3306/8888` 常是宝塔机，可作旁路

**陷阱**
- `nmap -p-` 对高防 IP 会显示**几千个端口 open** = SYN 欺骗假象；只有少数真开，一律用业务请求验证
- 该端口往往**只转发 `/api` 前缀**，`/admin.php`、`/install.php` 一律 404（本地 nginx 处理）——不是"万能直连"
- 它可能有**连接数阈值**：上千并发 POST 会把上游 PHP-FPM 打挂，整站 502，1–3 分钟自愈。批量前降并发/加 delay，
  打崩后不要判定"目标死了"
- `proxy_pass` 常把 `$request_uri` 拼进 `?s=`，`/api/../admin.php`、`%2e%2e`、`%2f` 全被 normalize 掉，**不要指望路径穿越**
- 直连成功只解决"能不能到达业务"，不解决"能不能进后台"——后台仍是独立的 WAF 规则

## 3.6 备案/域名白名单防火墙的 `//` 路径绕过 ⭐

现象：Host 对得上时 `/` 返回业务页（常见 `<meta http-equiv="refresh" content="0; url=http://localhost/<随机目录>/x.aspx">`），
但把那个路径直接请求就回 `404` + **「域名未备案 / 域名未过白」**（Apache 自定义页，正文带 `dev:******* domain:<host>`）。
即防火墙按「域名+路径」放行，只给 `/` 开了口。

绕过：请求行路径前面加 **双斜杠** —— `GET //<随机目录>/x.aspx`。
规则只匹配单斜杠路径，后端 IIS/ASP.NET 会正常路由 `//`。

关键坑：客户端会把 `//` 规范化掉。
- `curl` 必须加 `--path-as-is`
- Python 用 `http.client` 直接塞原始 path；`requests` 会 normalize 成 `/` → 照样 404

放行是**间歇**的（实测约 10%）：每个请求重试 30–80 次、间隔 0.15–0.3s。
GET 拿到 ASP.NET 的 `__VIEWSTATE/__VIEWSTATEGENERATOR/__EVENTVALIDATION` 后，同一 `ASP.NET_SessionId` 可对这些字段复用多次 POST 登录尝试。

适用面：ICP 备案拦截、宝塔/安全狗路径白名单、只放行 `/` 的 vhost 反代。

## 4. 源站不可得的收敛条件（别再烧时间）

- 边缘同段 `/24`、相邻 IDC 段 `/24` 带 Host 全扫 → 0
- 被动 DNS（OTX/bufferover/mnemonic）→ 无记录
- apex/www → 无 A 记录
- 子域 5000 词 → 只出已知的那个

四条全中 = **CDN 白名单 + 无历史 DNS，外部拿不到源站**；把「能从 CDN IP 发请求」的能力记录下来，等源站地址出现（泄露/后台域名/客服配置）再打。

## 5. 报告口径

写 `白名单未破，缺口是源站 IP 未知`，不要写“已绕过”。
