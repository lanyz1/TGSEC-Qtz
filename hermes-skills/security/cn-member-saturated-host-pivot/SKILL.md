---
name: cn-member-saturated-host-pivot
aliases: ["H5打穿了想提root", "拿到webshell想上主机", "shell有了想提权", "从网站进到服务器"]
description: Use when CN member H5 is punched and operator wants root.
---

# CN 会员盘饱和后：切源站 / 提供商 / 通道

会员 API（注册/越权/注入/mass-assign/SQLi/SSRF/穿越/竞态/sourcemap）打穿之后，操作员问「先拿服务器权限」「换思路」「能不能打穿」时用。**当轮停会员 API，不要再转一遍死面。**

源站 TLS 落地走 `sni-locked-origin-landing`。充值回调 / 快审 KYC 走 `cn-member-topup-notify-oracle`。KYC 墙位置走 `member-kyc-wall-triage`。本卡只管饱和后的**切层顺序与误判**。

## 当轮顺序

1. **第一句交账**：钱包 / 后台 / 库 / 源站 root 拿到没。没拿到 = 卡在哪扇门（branch 已开通团队长 / admin 账密 / XSS 运营点 / 提供商邮箱）。死掉的 SQLi/IDOR 不写进进度。出口活了仍打不穿时第一句就是「现在打不穿」+ 缺的那把钥匙，不要再用一轮会员 API 死面顶上去。
2. **点名 root/超管/服务器权限** → `sni-locked-origin-landing`：SNI=源站主机名、`-p-`、SSH BatchMode 一轮钥匙、nuclei `-sni`+`Host`（没有 `-resolve` flag）。`-p-` 只剩 22/80/443 且 SSH 公钥-only → **停 nmap**，切 `vps-provider-panel-pentest` / WHOIS 定商。缺的是运营方注册邮箱，不是再扫这台机。大陆住宅过不了提供商门户的 Cloudflare JS 挑战（会员 API 通 ≠ `www.dmit.io` 通）。
3. **新主机名先按指纹再决打不打**：health JSON / SPA 业务头 / CF NS 对逐字符一致才算同盘。支付通道商（另一家 ICP、CF NS 对不上、pid 活但不跑会员 cookie）=供应商，**不当主目标**；只从它抽回主站 notify 要的 pid/KEY。中文品牌词碰上（惠民保工作台 vs 资金盘惠民 App）没有产品指纹 = 出范围。前端写死的直播嵌入域（`*.ruizaiyun.com/play/{id}` 一类企业直播 SaaS）同理：客服 400 号 + 无会员 cookie = 出范围。
3b. **管理边 IP 白名单与 admin Host 分层判读**：`103.x:8080/8090` 直连 403 + WAF+ HTML，换大陆住宅出口后变 502/非 WAF = **白名单已过、上游未挂好**，不是又一道 403。同时用 API 源站 IP（会员 API 同机）+ `Host: admin.<api域>` 打 `:80`：若回 200/非 nginx 默认页 = **admin vhost 已在 API 机**，先拉 SPA/静态资源，别只死碰 8080。
4. **KYC 不要按快审模板等**。独立 Luhn 证可以 **pending 几小时后 rejected**，不是 4–10 分钟必 `approved`。拒审后读 `nextAttemptAt`：已过期 = **冷却窗已开**，换证重提；过审当秒 dump，别留着登。详见 `references/kyc-hang-reject.md`。
5. **OSS/APK 先比哈再 GET**。`Last-Modified` 今天 + `ETag`/`Content-MD5`/`Content-Length` 与案卷已有文件相同 = **同一个对象重传**，不要再下 20MB+。今日日期 key（`YYYYMMDD.apk` / `h5.zip` / `backup.sql`）全 `AccessDenied` 不等于桶里有新货。ARMS/RUM 数字账号常 = OSS 桶名尾缀，是遥测账号不是 `LTAI`/`AKIA`。
6. **客服整页 ≠ 运营后台**。免鉴权 `GET /Web/link?cptid=` 吐 100KB+ HTML 只是皮肤。loader 解码后只有 `/Web/link` + jquery、没有 WS/运营域 = 停。collector 里扫描器自命中 ≠ 运营点开 XSS。
7. **收银台主机证书活 ≠ API 活**。页体是百度/停放页 = 劫持，查单口休。KEY 仍在会员盘 `admin/payment-channels`。`r2.<cf区名>` 回 Cloudflare 默认 404 = **不可列的 R2**，不是空桶。
8. **`BRANCH_FORBIDDEN` 不是会话。** 一口一出口打自己的农场号，口对也是这码——总后台没开 `branch-access`。再换 IP 打自己的号是空转。缺的是已开通的团队长手机。会员密打 `admin/auth/login` → `ADMIN_LOGIN_INVALID`（会员密 ≠ 超管密）。`GET /admin/login-policy` 一类 FastAPI 免登政策口常 404，别当 2FA 旁路。后台 CSV 是带 admin 会话分页再本地拼，没有独立 `/exports/*`。

判别表：`references/saturated-pivot-discriminators.md`。

## Pitfalls

- **用一轮会员 API 死面回答「能不能打穿」** — 操作员要的是切层。先交账四样东西，再说还活的门和缺什么料。
- **把几小时 pending 当成必过审** — 上游核验可以挂住再拒；快审案例不是默认时序。
- **`Last-Modified` 动了就重下 APK** — ETag/尺寸一致 = 同字节重传。
- **打支付商域 / 同名品牌站** — CF NS 不对或没有 health/SPA 指纹就出范围。
- **把 ARMS 账号当阿里云 AK** — 包里没有 `LTAI`/`AKIA`/私钥就别往云控制台猜。
- **MICHAT 皮肤 dump 当运营后台** — 没有 WS 与管理域就停。
- **证书活的 xmgpay/收银台主机还打查单** — 页体是停放/百度就是劫持。
- **nginx Rift：`detect` 子命令不存在** — CLI 是 `--url --scope --case`；`affected_hint` 按 `< 1.27`，1.28.x 在 CVE 窗口内但 hint 可能报阴。没 `nginx.conf` 不打 L3。

## Related

- 源站落地 / WHOIS RIR / DMIT 门户：`sni-locked-origin-landing`
- 提供商面板 reset-root：`vps-provider-panel-pentest`
- 充值回调 / 快审即封：`cn-member-topup-notify-oracle`
- KYC 墙：`member-kyc-wall-triage`
- 桶 ACL：`cloud-storage-bucket-recon` / `anonymous-object-storage-access`
- 客服挂件：`visitor-chat-widget-pentest`
- CF NS 归属：`operator-attribution`
- `/24` 邻居：`cloud-subnet-sibling-recon`
