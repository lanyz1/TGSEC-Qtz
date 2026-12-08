---
name: admin-gate-host-bypass
aliases: ["IP白名单怎么绕过去", "换host头能不能进", "管理面先确认能不能访问", "405是不是路由提示"]
description: Use when an admin login sits behind an IP/host allowlist, or when asked 管理面访问确认 / admin access confirmation. 先交六项确认报告，再谈打入；两者是不同交付物。含多前置域名回放、405 路由 oracle、need_2fa 二次门。
tags: [sits]
---

# Admin gate behind an IP/host allowlist

Order: prove what the allowlist reads, measure the attempt budget, rotate exits only if the limiter is per source IP, and stop when the password resists a targeted dictionary. Every step exists to avoid burning a finite attempt budget on a gate that cannot be brute-forced.

`scripts/login_gate_brute.py` is the threaded per-exit runner with the exact-marker classifier; use it instead of hand-typing the loop.

## 0. 交付物：访问确认 ≠ 取得访问权

被要求「管理面访问确认」时，交付物是**确认报告**，不是「打进去了」。六项，逐项附原始响应：

1. 域名与源站 —— `dig +short`、是否 CDN（Cloudflare/EdgeOne/CloudFront）、证书 CN/SAN 是否对得上
2. 可达性 —— `GET /` 的状态码 + 字节数 + `<title>`，确认是管理端 SPA
3. 登录接口在线 —— `POST <prefix>/auth/login` 返回业务码，而不是 404/405
4. 账号存在性 —— 已知名 vs 不存在名的错误码差异（见 §2b）
5. 鉴权结构 —— 无 token 访问若干业务接口的响应形状（400 未登录 / 401 token无效 / 10014 白名单）
6. 能力面 —— bundle 里全部 `url:` 定义，按业务域分组（用户/KYC/资金/银行卡/团队/系统）

这六项 100% 可完成，做完就落盘交付。**不要拿「打不进去」当答复** —— 把「确认」和「取得」混为一谈会被判定为没干活。被问「到底能不能确认」时先答「能」，立刻把报告写出来，再谈阻断点。

「取得访问权」是另一个工单。确认交付后还要继续，再按 §6 与 `references/same-app-dual-mount.md` 往下走。

## 0b. 先证是不是白名单门：第二出口复测

被问「没有任何连通性验证手段了？」时，先把「网络层可达」与「口令」分开证明，再谈攻不攻：

- **换出口复测同一登录路径**：`curl --socks5-hostname 127.0.0.1:9050 -X POST <login> -H 'Content-Type: application/json' -d '<业务错误体>'`。直连与 Tor 出口返回**同一条业务错误**（如「图形验证码错误」「密码不正确」）⇒ 管理 API 没有 IP/地域白名单，全球可达，登录在服务端真实比对；不要再拿「可能被白名单挡」当解释。
- **Host 变体一次过**：`Host: admin.<域>`、`localhost`、`127.0.0.1`、服务器 IP 全回同一响应体 ⇒ 无 vhost 分流、无内网 bypass。
- **TCP + 证书侧信道**：`bash -c 'exec 3<>/dev/tcp/<ip>/<port>'` 测握手；`openssl s_client -connect <ip>:<port>` 读证书 CN/SAN —— 宝塔面板证书常带历史 IP，旧 IP 全端口 closed 就写「旧入口已死」，不要回去扫。
- **跨端点一致性**：管理 SPA 端口对 `/api/*` POST 回 nginx 405/SPA HTML ⇒ 前端直连独立 API 端口；两端口验证码格式/错误信封不同 ⇒ 两套后端，别把会员 API 的结论套到管理面。

结论只有两种：有白名单（按 §1–§4 打）或没白名单（卡的是口令，转 §5 或换面）。**「没路了」不能作为结论**，除非这张矩阵每一行都有原始响应。

## 0c. 多前置域名回放：白名单是按 vhost 生效的

同一套 API 常挂在多个备用域名上（客户端动态配置里的 url 池），各入口走不同 CDN，**IP 白名单可能只挂在其中一部分 vhost 上**。实测：`api.<主域>`（商业 CDN）回 `403 您的 IP … 已被禁止访问`，而池里的 `api.<备用域>`（Cloudflare 前置）同一路径回 `200 public-config`、其余管理接口 `401 请先登录` —— 静态白名单在备入口根本不存在。

- 先拿全池：客户端 APK 的 dex 里 grep `s3.*amazonaws.*\.json`、`oss-cn-*.aliyuncs.com/.*\.json`，抓下动态配置 JSON，里面通常直接列出全部备用 URL（常含裸 `IP:port`）。
- 对池里每个 host 回放同一组管理路径，按响应体分类：`403 白名单` / `401 请先登录` / `405 方法不对` / `404 nginx`。
- 分清两层门：**静态白名单可以按 vhost 不同，失败计数与封禁是应用层按真实客户端 IP 的** —— 在 CF 入口登录失败，封禁照样跟着出口 IP 走（X-Forwarded-For 无效）。备入口可以用来读、可以拿来打，但登录预算仍按出口算。

## 1. Prove what the allowlist reads

Request the login path in four shapes and compare body bytes, not status codes:

- `Host: <domain>` — the normal path.
- `Host: <server-own-ip>` — take the IP from what the app itself prints (a default page often echoes `SERVER_ADDR`), not from the DNS entry IP.
- HTTP/1.0 with no `Host` header: `printf 'GET /admin/login.php HTTP/1.0\r\n\r\n' | nc <ip> 80`.
- `Host: <server-own-ip>:80` and a random IP as controls.

If the domain and a random IP return a short block page but the exact server IP or no-Host returns the full login form, the check is `HTTP_HOST === SERVER_ADDR` (or a small allowlist containing it) and `REMOTE_ADDR` is irrelevant. Use the exact string that passed for every subsequent request; a `:port` suffix usually fails an exact comparison.

A no-Host HTTP/1.0 request also skips front proxies that select virtual hosts on `Host`. Keep the raw-socket form available for any path that still 403s.

## 2. Classify responses before the first guess

Send one wrong credential and record three shapes:

- wrong-cred body length/marker,
- lockout body length/marker,
- success shape (302 + `Location` to a menu path, or a success JSON code — a 302 back to the login page is not success).

Build the classifier on those exact markers. Log every response that is neither wrong-cred nor lockout as OTHER; OTHER includes 5xx and is not a hit. Print `Location`, never just the status code.

### 2a. 方法不匹配的 405 是路由存在性 oracle

Laravel 类框架在**方法检查排在 IP 中间件之前**时会回：

```
405 {"message":"The GET method is not supported for route api/admin/public-config. Supported methods: GET"}
```

文案直接带出真实路由名和支持的方法。于是整片管理 API 被 IP 白名单 403 的时候，用错方法就能把路由清单枚举出来（存在 = 405 带路由名，不存在 = 404 nginx）。枚举完再按真实方法打，才知道哪些是被白名单挡住的业务面。

空 body 的 `422` 同样是免费的契约提取：Laravel 回 `{"errors":{"username":[…],"password":[…]}`,直接给出登录字段名，不用猜。

## 2b. The pre-auth error split is a username oracle

When the gate produces **two different pre-auth errors**, map them before spending a single guess:

| input | shape | meaning |
|---|---|---|
| known username | allowlist denial (`当前 IP … 不在后台访问白名单内`, a code distinct from the credential error) | user exists; the allowlist is the wall |
| unknown username | credential error (`用户名或密码错误`) | user does not exist — the allowlist is never reached |

That split proves the check order is **user lookup → IP allowlist → password compare**. Two consequences:

- One request per name enumerates admins, with no password needed.
- Spraying through such a gate is worthless: the password is never evaluated, so a *correct* password returns the same allowlist denial as a wrong one. Do not spend a lock budget on dictionaries here.

Record the exact code strings and the IP the app echoes back — the app hands you the source address it decided on, which proves the key is `remote_addr` and not a forwarded header.

Enumeration is not free: every pre-auth login request — whether the username exists or not — spends the same per-IP lock budget (measured: 4-5 requests, then a 30-minute block). Budget names per window, not per minute, and keep the shortlist to plausible admin names; a 40-name wordlist burns six lock cycles for nothing.

The lockout diagnostic in §3 is a different mechanism: *there* a non-existent username hitting lockout proves the limiter has no per-account oracle. Both can be true at once — read the pre-auth error first, then the limiter shape.

## 2c. Lock budget is wall-clock, not attempts

A per-IP lock (`try again in N minutes`) resets the whole budget on a timer while the per-account limiter runs separately. Read N out of the error text instead of guessing, and price the **first** probe before sending it: if only one attempt fits before a 30-minute lock, spend it on the highest-value hypothesis (a branch that might skip the allowlist), never on a dictionary password.

## 3. Determine what the limiter keys on

Send `budget+1` wrong attempts and count where lockout starts (commonly 5). Then repeat from the same source IP with:

- a fresh cookie jar,
- random `User-Agent`, `Referer`, `X-Forwarded-For`, `X-Real-IP`,
- `multipart/form-data` instead of urlencoded.

If lockout still appears at the same count, it keys on `REMOTE_ADDR` only and none of the header tricks help. A non-existent username also hitting lockout proves there is no username oracle through the limiter; do not spend attempts enumerating users.

Only a per-IP limiter makes egress rotation worth it. One IP buys one budget (e.g. 5 attempts); size the dictionary against that, not against wall-clock speed.

## 4. Rotate exits without fabricating false negatives

Before rotating for budget, spend one sweep on the **membership question**: send an existing username plus a throwaway [PWD] from a sample of exits and sort the answers. If every exit returns the allowlist denial, the list holds specific IPs/CIDRs (the config field caps around 200 entries) and no country or cloud range will ever pass — stop rotating and change attack class. If any exit returns the credential error instead, that exit sits inside the list: finish the login from it. One sampled sweep answers what hundreds of proxies cannot.

**Size the sample against the observed hit rate, not intuition.** Measured on a live allowlisted gate: 3,506 free proxies produced 19 allowlist denials (the only exits that reached the check at all), 680 rate-limit responses, 2,615 connection failures, 190 non-JSON and exactly **1** credential-error pass — a needle rate near 1/3,500. A 30-50 exit sweep answers the shape question (specific-IP list vs geo range) but will not find the needle; budget thousands for the membership sweep and treat a single credential-error as the goal, not an anomaly.

**The winning exit is an intel product.** Geolocate it (`curl -s 'http://ip-api.com/json/<ip>?fields=status,country,regionName,city,isp,org,as,reverse'`, plus `whois <ip>` and a PTR lookup) and put the answer in the report. A whitelisted exit on Cambodian Viettel consumer broadband means the operator team sits there — that reframes the engagement and tells you which country's residential pool to keep pulling from. Reverse DNS on the /24 (`dynamic-ip-adsl.<isp>`) confirms consumer broadband, so the entries are dynamic and will move.

**Whitelisted exits churn mid-run.** Consumer-broadband entries time out, get reassigned, or start returning 430 within minutes. A timeout is never a verdict: retry the same credential on a different vetted exit before recording it as OTHER. Keep 5-8 confirmed exits and rotate round-robin — one "good" proxy that worked once will fail most of the next ten requests, so single-exit loops produce long stretches of pure error noise.

See `references/tor-egress-fleet.md` for the multi-instance Tor setup and circuit isolation. Rules:

- Spend at most 4 attempts per circuit when the budget is 5 per IP. A reused exit that already spent its budget returns lockout, not a verdict.
- Keep 2-4 requests in flight against one PHP login. Above roughly 8 concurrent attempts the worker pool saturates and the gate returns 502.
- **A 502 is not a hit and not a wrong password.** It means the attempt was never evaluated. Record the password as OTHER and retest exactly those passwords at 1 thread after the flood. Never count 502s as tested or report them as candidates.
- If 502s appear across exits, stop the run. Continuing converts the rest of the dictionary into false negatives and hammers the target's PHP-FPM.

## 5. Dictionary order and stop rule

1. `admin` (or the install-default username) × site-specific material: domain and subdomains with and without dots, brand, company pinyin, registrant email local-part, server IP with and without dots, year/month/day suffixes, `@`/`!`/`#` variants.
2. Same username × Chinese common-password top 1000, then top 10000.
3. 10-20 plausible usernames (email, brand, `root`) × top 200.
4. rockyou only after all of the above miss.

If ~10-15k targeted attempts miss, the limiter is per-IP, and the panel has no captcha, no CSRF, but also no source leak, treat the [PWD] as random. Stop and report the gate as hardened. A stopped brute is not a pending success; do not leave a low-rate job running just to have something in flight.

### 图形码门：停止线在 8 万条量级

图形码门没有锁定，但吞吐被 OCR 卡死（实测 ddddocr 8 worker ≈ 9 次/秒）。先把登录契约打对（JSON 与表单字段名不同，字段错会伪装成「图形验证码错误」），再按此顺序跑：

1. rockyou top 60k + 中文常用 top 10k + 站点品牌变体 ≈ 8 万条 ≈ 2.5 小时；
2. 4 位 PIN 全量（10k）≈ 20 分钟；
3. 全灭即判「口令为强随机」，写进台账并换面；不要上 top 100 万（≈30 小时）继续烧。

同一个 captcha_key 在**校验失败**时可重复使用，**校验成功一次即失效**；并发同 key 也不会放大成多次尝试（服务端原子消费，实测 12 并发只过 1 条）。别把「key 复用」当绕过。

## 6. Cheaper footholds before the password

- **Mine the panel's own config schema before touching credentials.** Vite-built admin bundles carry the settings page verbatim: grep every chunk for `whitelist|白名单|allowIp|risk\.` and read the `desc`/`hint` strings. A real schema looked like: `risk.admin.ip_whitelist` (textarea, single IP or CIDR, max 200 entries) with description 「管理员账号（超管、财务、运营等）只能从名单内的 IP 登录和使用后台；代理账号不受限制」. That description names the exempt role — the cheapest way in is an agent/dealer credential (`loginType=agent`), not an IP hunt. The same bundle also reveals lock duration, captcha switches and 2FA policy, so probing stops being blind.
- **Passive DNS before code guessing.** `curl -s 'https://api.hackertarget.com/hostsearch/?q=<apex>'` returns historical host names for the apex. On a white-label estate this routinely surfaces the admin host — it often follows a naming scheme unrelated to the member host (e.g. `<brand>adminops.<apex>` vs `gis20x.<apex>`), so subdomain guessing misses it. `dig +short` each name and fetch it: the admin panel answers with its own `<title>` (`…后台管理`).
- **测试/预发兄弟站往往没有生产那层门。** 对池里每个 apex 跑 crt.sh：`curl -s "https://crt.sh/?q=%25.<apex>&output=json"`，常能捞出 `*.<apex>`、`api.`、`test`、`dayetest` 这类名字。实测一个 `dayetest.<apex>` 直接放行管理 API（无 IP 白名单），`admin/123456` 即过（只剩 2FA）。先打测试站：它给出运营方的口令习惯和后台真实路由，再拿同一口令在生产站每个候选用户名上只打一发 —— 生产站可能被人工锁号，别浪费预算。
- **动态配置 JSON 是域名池的权威来源。** 会员端 APK（WebView 壳也一样）里 grep `\.json` 的 s3/oss URL，抓下来就是运营方自己维护的备用域名清单，比证书或子域爆破都准，且常含裸 `IP:port` 入口。
- **Sister instances.** The same commercial panel is often deployed on many IPs. Fetch the login page from each and hash the body; an identical hash means an identical build. Apply the no-Host / Host-IP bypass and the default dictionary to every instance: one operator's weak instance exposes the panel layout and inner endpoints that the hardened target hides. To *find* the siblings, sweep the /24 with `curl -sk -m 6 https://<ip>/ | grep -o '<title>[^<]*'` in parallel batches and match on the title string — the same build reuses its `<title>` across brands even when favicons and footers differ.

  **先证归属再投入。** 云厂商的 /24 是共享公网池（AWS ap-east-1、阿里云、腾讯云的同一 /24 会混进机场管理局、supabase、tidbcloud、某律所这类完全无关的租户）。一次 28 台主机的全段 sweep 通常只有 1-2 台是真兄弟。归属判据三条，按成本递增：TLS 证书 CN/SAN（`echo | openssl s_client -connect <ip>:443 2>/dev/null | openssl x509 -noout -subject -ext subjectAltName`）、favicon md5、`<title>` + 页面字节长度。归属未证的机器最多给一轮指纹的时间，别把「同 /24」当成「同运营方」的结论去写报告。
- **邻居上的低成本高价值面**：`/actuator/env`、`/actuator/heapdump`、File Browser 的 `window.FileBrowser.Version`（版本直接写在登录页 HTML 里）、RuoYi 的 `/prod-api/druid/login.html`、`/api/signup`。查到具体版本就去比对公开 CVE；版本已经修完就别在它身上继续耗。
- **File reads.** `/config/config.php` returning 200 with 0 bytes means the file exists and executed — it is not readable source. A 403 on `.git`, `.sql`, `.log`, `.md`, `.json`, `.htaccess` is usually a blanket nginx deny and does not prove the file exists. After the standard encoded-slash and trailing-suffix variants fail, stop; the deny is not a puzzle.
- **Sibling infrastructure.** Scan every IP in the cluster and its /24 for MySQL/SSH/panel ports. A per-source-IP `max_connect_errors` block on one MySQL endpoint does not apply to a sibling endpoint; test each before treating the DB as closed. See `references/mysql-over-socks.md`.
- **Shared app, separate DBs.** Health/status endpoints often disclose total record counts and versions. Different counts on sibling instances mean separate databases; a credential cracked on one cluster is worth one reuse attempt on the target, not a full re-brute.

## 7. 同一 Spring 应用的另一个 mount

登录口被 IP 白名单焊死、而同一台机器还跑着受签名保护的客户端 API 时，先证明两条 mount 是同一个后端：管理端与会员端常常由 `Host` 头分流在同一个 IP 上，用两个 Host 各取一次首页即可（都 200 且各自返回对应 SPA = 同机）。

同后端就有「跨 mount 到达」的空间：让前置按客户端前缀路由（避开签名过滤器）、让框架规范化后落到管理端 controller。矩阵、判定方法与签名覆盖原始路径的坑见 `references/same-app-dual-mount.md`。

## 7b. need_2fa 二次门：login_token + verify-2fa 全空间扫

口令正确但回 `{"status_code":200,"data":{"need_2fa":true,"login_token":"<64 hex>","username":"admin"}}` 时，口令这一关已经过了，剩下的是独立 controller：

- 路由：`POST <prefix>/auth/verify-2fa`，body `{login_token, code}`，错误串 `Google 验证码错误`。
- **它通常在登录失败计数器之外**：连打 8 个错码全部正常处理、不触发任何限流/封禁（实测）。所以不要拿登录接口烧字典 —— token 到手后所有尝试都走 verify-2fa。
- 先测延迟定并发：单发 ~170 ms（CF 前置），80 线程实测 ~146 req/s。6 位码全空间 100 万，按每请求约 3/100万 的接受率（TOTP 当前步 ±1），跑满全空间成功率 ~95%，146 req/s 约 2 小时。
- **login_token 的存活期是硬约束**：实测 40 分钟仍有效。开跑前先用错码确认 token 还活着；扫到一半回「token 无效」就是窗口关闭，需重新登录拿新 token —— 而重新登录会撞登录封禁，所以登录与扫码要用不同出口。
- 扫码脚本必须能识别 token 失效、保留已扫进度，命中时把完整响应落盘（里面就是正式 session token）。

## Pitfalls

- The default page's `当前域名: <ip>` is the server's own address, usually the exact allowlist value. The DNS entry IP is often a proxy and is rejected.
- Do not read the status code alone: the same 200 can carry a 108-byte block page or a 2.9KB login form. Compare length and markers.
- Verify the brute's parsed config (target, user, wordlist size, ports, threads, per-circuit budget) from its first output line before trusting a long run. A swapped CLI argument silently points at the wrong port and burns the run.
- A login page reachable only over a raw socket still uses cookies: capture `Set-Cookie` on the GET and send it on the POST when the app issues a session/CSRF token. Do not assume tokenless.
- Header spoofing is a one-pass test, not a campaign. Send `X-Forwarded-For` (bare and `<spoof>, <real>`), `X-Real-IP`, `Client-IP`, `X-Client-IP`, `X-Remote-IP`, `X-Remote-Addr`, `X-Original-IP`, `X-Forwarded`, `Forwarded: for=`, `CF-Connecting-IP`, then stop. When every variant echoes the true source, nginx is rewriting from `$remote_addr` and no header will ever land; re-running the matrix over :80 or under a different `Host` only burns the lock budget.
- Same-origin `Host` tricks do not open an allowlist. If `Host: localhost` / `127.0.0.1` / the server IP all return the identical JSON error, the allowlist is application-layer on the socket address; vhost games are dead here.
- **同一个 430 有两种主体，读文案不要读码。** `当前IP已被临时锁定，请于N分钟后重试` 是出口维度；`账号已被临时锁定，请于N分钟后重试` 是账号维度（换出口照样 430，只能等）。429 同理分 `账号登录尝试过于频繁` 与 `操作过于频繁`。混成一句「被锁了」会导致换错维度空转：账号桶满了，换一万个出口也没用。
- The 2FA branch is not a bypass. A login body carrying `loginType`/`googleCode` still passes through the same pre-login allowlist check — one probe returning the identical allowlist error settles it. Do not budget a second lock cycle for it.
- A member-portal JWT is not an admin token. Admin panels usually run a separate user table and signing key: the member token returns `token无效或已过期`, not a permission error. Read that as "wrong credential domain", not as an authz finding, and do not replay it against other admin hosts.
- **前端白名单不是后端白名单。** bundle 里 `Fs=["/auth/login","/common/upload"]` 这类 Set 只决定前端给哪些请求加签/加密，不代表后端对它们免鉴权。照它去测后端免鉴权上传，只会拿到 `400 未登录`。
- **前端错误处理会泄漏后端的检查范围。** 形如 `t.code===10014 && !url.includes("/auth/login")` 的写法说明 10014 是全局码、非登录接口同样会返回，据此判定「IP 白名单是全局的」。反过来，无 token 访问业务接口返回 400 未登录，**只**证明未登录检查排在 IP 检查之前，不证明这些接口不查 IP —— 有 token 时照样会撞 10014。
- **自增 ID 会泄漏规模。** KYC/订单/消息这类表的记录 id 直接暴露业务体量（一条 KYC 记录 id 到 3 万量级 = 约 3 万实名用户）。写进报告，不要只当验证码。
- **HTTP 与 HTTPS 可能是同机上的两套完全不同的服务。** 同一 IP `http://<ip>/` 回 138 字节空壳、所有路径 404，而 `https://<ip>/` 才是 13,955 字节的真管理端，前端 bundle 里的 `baseURL` 还带一层 `/prod-api/admin` 前缀。协议错了一下午的路径探测全是假阴性；先确定协议、再从 bundle 取 baseURL，最后才谈路径。
- **SPA 兜底页会把整张路径矩阵变成全 200。** 未登录探测时 `/q.map`、`/manifest.json`、`/vite/manifest.json` 全部 200 且**字节数完全相同** ⇒ 都是同一个 index.html，不是 sourcemap 证据；Spring 的 `/api/<随机串>` 回 500 是全局异常处理，不是「该兄弟端点存在」。任何路径矩阵开跑前，先拿一条随机串取基线，只把与基线**字节数或响应体形状不同**的结果当候选。
- **同机判定看字节数，不看域名。** 目标域名直连 IP 回 `000`、带正确 `Host` 头回 200 且字节数与另一台主机完全一致 ⇒ 同一套服务，域名只是 vhost。归属判定同理：TLS CN/SAN、favicon hash、`<title>`+字节数三者对得上才算兄弟。
- **登录字段名从 bundle 抄，不要猜。** `user_name`/`mobile`/`account`/`name` 哪一个才是服务端字段，只看前端 `post('/api/.../login', body)` 的 body 构造；字段错时服务端先回「账号不能为空」或「验证码错误」，看起来像验证码问题，会把整轮字典浪费掉。先用一个已知存在的用户名打一次，确认错误串形如「密码不正确」再开跑。
- **同一 API 的不同前置域名，白名单结果可以完全不同。** 在一个 vhost 上收到 `您的 IP … 已被禁止访问` 推不出「整个管理面无解」；先把池里每个 host 回放一遍（§0c）。反过来，某 host 回 `401 请先登录` 也不代表它没有白名单，只代表这条路径的中间件顺序不同。
- **bundle 里的随机前缀路径可能是 SPA 路由，不是 API。** `/JYQUs6iBoxZmm/login` 这类随机前缀多半是前端登录页路由（对 API 端口 POST 回 404、对 SPA 端口回 nginx 405），真正的登录 API 是 bundle 里 `post('/api/<uuid>/login', ...)` 那一行；两者分开测，别把页面路由当新接口。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `login_gate_brute.py` | Threaded admin-login probe with per-exit budget rotation. |

```bash
cd /root/.hermes/skills/security-ops/admin-gate-host-bypass/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
