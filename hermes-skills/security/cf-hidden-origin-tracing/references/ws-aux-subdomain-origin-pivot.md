# 辅助子域 → 源站突破法（WebSocket / IMG / API 家族）

案例：2026-11，魔鱼客服（`<目标IM>.vip`）。主客服域 `my-a1.xyz` 全在 Cloudflare 后，
`:8080`/`:8443` 一律 521，邮件头回溯源、bundle 硬编码 IP、`crt.sh` 查主域 apex 全部无果，
四次探源站中止。突破点：**WS 子域压根不在 CF 后**。

## 触发条件

- 主域与其 API 子域全部解析到 CF anycast（104.x / 172.67.x / 188.114.x / 162.158.x）
- `crt.sh` 查主域 apex 只出泛域名证书，没有具体子域
- 站点是 SPA / Go / Node，bundle 里有 `wss://`、图片 CDN 或 `service-domains` 类配置接口

## 五步

### 1. 从应用自身的运行时配置拿辅助主机名

优先顺位：

1. 后端 config 接口：`/api/settings`、`/settings`、`/api/service-domains`、
   `/api/integration-domains`、`/api/platform-contacts`、`/api/me`、`/resources/notices`
   —— 这些接口常把客服 / WS / 图片域明文回给前端，因为前端要拿它拼 URL
2. SPA bundle grep：`wss?://`、`https?://[a-z0-9.-]*(wss|ws|img|cdn|api|upload)-`
3. 客服 / 工单 / 公告里的 `support_url`

本案路径：主站 `/settings` → `support_url = https://www.my-a1.xyz/chat?tenant=gfkz34dp9q`
→ 客服站自身 bundle 硬编码 `wss://moyu-wss.<目标IM>.vip/ws`。

### 2. 先解析「长连接 / 静态资源」子域，它们最可能不在 CDN 后

```
moyu-wss.<目标IM>.vip  -> 47.243.58.168     # 阿里云香港，不在 CF
```

原因：长连接在 CF 免费/Pro 计划上限制多（100s idle、并发连接数上限），运维通常把 WS 网关
单独部署在云主机上直连；图片 / 上传 / CDN 域同理更容易裸奔。

判据：`dig +short` 得到的 IP **不在** CF 段。CF 段速查：`173.245.48.0/20`、`103.21.244.0/22`、
`103.22.200.0/22`、`103.31.4.0/22`、`104.16.0.0/13`、`104.24.0.0/14`、`172.64.0.0/13`、
`188.114.96.0/20`、`162.158.0.0/15`、`198.41.128.0/17`。

### 3. 用该子域所属的真实 apex 再跑一遍证书透明

拿到 `<目标IM>.vip` 这个真实 apex 后（注意：不是 CF 背后的 `my-a1.xyz`），
crt.sh / CertSpotter `include_subdomains=true&expand=dns_names` 会把整个家族扒出来：

```
moyu-api.<目标IM>.vip  -> 47.243.31.15    ★ 真实 API 源站
wss.<目标IM>.vip       -> 47.243.31.15
moyu-img.<目标IM>.vip  -> 47.243.224.111
w.<目标IM>.vip         -> 47.238.129.57
```

四个里三个直连，**全部无 WAF**。

### 4. 四项验证：证明这是源站，不是另一个反代

```
GET https://moyu-api.<目标IM>.vip/healthz            -> 200 {"status":"ok"}
GET https://moyu-api.<目标IM>.vip/api/auth/captcha   -> 200 image/png
GET https://moyu-api.<目标IM>.vip/                   -> 404 "page not found"   # Go 原生 404，非 CF 错误页
GET https://moyu-api.<目标IM>.vip/api/users          -> 200 []                # 边缘同路径是 403
```

**最强单证：同一条路径在边缘 403、在候选源站 200。** 说明中间那层 WAF（本案 aaPanel）
只挂在 CDN 侧，源站直接裸奔。

框架指纹干 404：`page not found`（Go，小写无句点）vs nginx 的 `<html><center>404 Not Found`
vs CF 的 `cf-error-details` 页。三者一眼分得开。

### 5. 收敛：源站上重扫全路径表

同一份路径清单（本案 74 条）在 CF 上先扫、再到源站重扫，结论完全不同：

- CF 层：11 条 403（看着像「权限锁死」）
- 源站层：其中多条变 401（路由存在、要鉴权）或 200（可读数据）
- 净增 29 条 200、26 条 POST-only

**教训：CDN/WAF 层的 403 不是后端鉴权结论。** 任何「某路径 403 打不动」的判断，
在拿到源站前都不能定案。

## 反例 —— 别在这里浪费时间

- 直接扫主域的 `:8080`/`:8443`/`:8888`：被 CF 或前置 nginx 挡住，全是 521/403
- 只跑「CF 后那个域名」的 crt.sh：apex 是托管商域时结果为空，会误判「无子域泄露」
- 假设 888/8888 是宝塔入口：本案 888 只是 nginx 403，不是面板
- 目标自己把登录模板删了导致 500 时，别当成 WAF 拦截 —— 看响应体里是否含框架报错路径
  （本案报 `模板文件不存在:/www/wwwroot/.../login.html`，是源站代码问题）
- 拿到源站 ≠ 拿到后台。本案 `/api/auth/admin/login` 可无限撞（配 XFF 换 IP 绕 429），
  225 条口令全 401 —— 源站暴露解决的是「能不能打」，不是「打不打得开」

## 与限流的关系

源站裸奔通常意味着**限流也退化成应用层自己实现**，而应用层实现经常 key 在
`X-Forwarded-For` 上。本案源站 4 次错误就 429，换 XFF 立刻恢复 —— 见
`rate-limit-quota-engineering` 的「限流键是转发头」一节。
