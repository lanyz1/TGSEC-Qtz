---
name: ip-ban-vs-waf-rule
aliases: ["突然全超时了", "一开始能访问后来403", "是被封还是WAF拦", "扫着扫着就403"]
description: "Use when a target starts timing out or 403ing."
version: 1.0.0
tags: [pentest, egress, waf, ip-ban, proxy, triage]
---

# IP Ban vs Global Rule: classify before you rotate

When a host that answered a minute ago starts timing out or 403ing, there are two very different causes with opposite responses: **your exit is banned** (rotate egress) or **a global WAF/nginx rule blocks the path for everyone** (rotation is pure waste). One response from one exit can never distinguish them.

## Steps

1. **Scope the outage on the same host.** Time the business port, a second unrelated service on the same IP (edge/CDN port, SSH), and the same path through any CDN-fronted sibling hostname.
   - Business port + unrelated ports all time out while the CF-fronted sibling answers `200` ⇒ the services are alive and your IP is dropped at the host firewall: host-level ban, rotate.
   - Only the business port fails, other services answer ⇒ service problem, not a ban; do not rotate.
1.5 **Split "upstream dead" from "banned" by latency.** Time the 502/503 against a static asset on the same host. Near-identical fast totals (e.g. 0.316 s vs 0.315 s) mean the proxy got `ECONNREFUSED` immediately — the backend process is not listening and no egress rotation changes it. A timeout (seconds to tens of seconds) is a drop/ban. If another API on the same host answers 200, host and nginx are healthy and exactly one upstream is down; write "backend down", not "blocked".
2. **Differential test across exits.** Replay one byte-identical request from at least three distinct-origin exits (different proxy/ASN, same method, headers, body). Compare `status`, `len(content)` and a body prefix.
   - Identical triple on every exit ⇒ **global rule**. Stop rotating; record the byte length and `Server` header as the layer fingerprint.
   - Different (`403` on one, a business error on another) ⇒ **egress-keyed**; rotate and continue.
   - **No proxy needed for the "is the host alive anywhere" question:** a multi-node probe service (check-host.net `check-http` with `Accept: application/json`, then `check-result/<request_id>`) runs the same URL from many countries and also resolves the name per node, exposing GeoDNS edge pools. All nodes timing out ⇒ host is down, do not arm any brute/one-shot race against it. Some nodes `302/200`, ours `403` ⇒ our exit is keyed, rotate. **Always force HK/JP/SG nodes**: a random sample of CH/IR/IT/RU/SE says nothing about a Hong-Kong-hosted target.
3. **Egress-keyed: use a free proxy pool** (below), keep the winners in a file (e.g. `cn_working.txt`), re-test before each run.
4. **Interleaved block pages are a rule you can step around, not a ban.** A Chinese "域名未过白/域名未备案" page (or any ICP-style 366-byte block body) that appears on ~80% of requests and 200s on the rest is a front-end whitelist keyed on the `Host` header — rotation and retry loops only waste time. Two probes settle it:
   - **Protocol downgrade:** send `HTTP/1.0` with **no `Host` header**. Frameworks that only parse `Host` for 1.1 treat the request as a direct-IP hit and pass it through: 12/12 and 20/20 `200` on the same URL that 200s ~25% of the time with `Host:` set. Verify per host — it costs one request.
   - **Per-connection stickiness:** once a request on a socket passes, every later request on that same socket passes (15/15, then 6208/6208). So keep the winning socket alive and pipeline the whole job over it; that alone turns a 0.02 req/s retry loop into 7+ req/s.
5. **Global vs literal-rule: compare body fingerprints, not just status.** A blanket nginx `deny` / WAF path rule normally decodes and normalizes `%2F`, `%2e`, `//`, `./`, `..`, case and `;.css` before matching, so every variant returns the same 403 page — same triple on every variant proves a global rule; write "global rule, path unreachable", never "module absent". But a WAF that matches the **raw URI string** can be walked past by normalization: `/./www.zip` may return the origin's short nginx 404 while `/www.zip` returns the WAF 403 (different status body length/title). A different triple means the literal rule was bypassed and the file simply does not exist — re-run the trick on real targets. Extension rules (`.sql`, `.env`) usually still fire; a bypassed literal rule does not imply a bypassed extension rule.
   - **Static-suffix baseline is the fastest global-rule test.** Pick the cheapest asset the front always serves from its `location ~* \.(ico|png|css|js)$` block — `favicon.ico` is ideal (always present, tiny, cached). If it returns `200` while every dynamic/archive path (`/index.php`, `/www.zip`, `/backup.sql`) returns the same-length `504`/`403` body from 3+ distinct exits **and** 2+ origin IPs, the rule is **suffix-keyed and global**: the host is alive, that path class is closed. Write "global path rule" and stop buying exits. Conversely, if the baseline also fails, you are looking at an egress ban or a dead origin, not a path rule.

6. **Allowlist-keyed 403: the third state.** A 403 that is neither your ban nor a global rule may be an IP allowlist in front of the app — satisfied by a header you control. The trusted IP usually leaks: ThinkPHP debug output (`admin_allow_domain`), an nginx `allow` line quoted in an error page, phpinfo, or the app's own gateway list.
   - Replay the exact blocked payload twice: normal headers, then with `X-Forwarded-For: <trusted-ip>` (also try `X-Real-IP`, `True-Client-IP`, `CF-Connecting-IP`, `Client-IP`). A `403 → 200` flip while other exits still 403 is an XFF-keyed allowlist, not a per-IP ban.
   - Treat it as a finding in its own right: the edge control is defeated by anyone who learns the trusted IP. Record it separately from the payload result.
   - The WAF and the app often each check the same header independently (e.g. WAF allowlist plus an app-side `X-Forwarded-For` gate on the admin route). Spoofing the header satisfies one layer at a time — verify which layer answered from the body.
   - **Iterate headers one per request, same value.** The one whose response body changes is the header the front nginx actually reads as `real_ip_header` — e.g. a 548-byte nginx `403` page turns into a 21 KB framework debug trace. A CDN normally rewrites `X-Forwarded-For` with the real client IP but often passes `True-Client-IP` / `X-Real-IP` through untouched, so one of those is usually the usable one behind a CDN. Then test the app layer separately: ThinkPHP's `Request::ip()` prefers `X-Forwarded-For`, so nginx can pass while the app still sees the real client and 403s — two layers, two different "client IPs".
   - **The allowlist value must be a syntactically valid IP.** A header carrying HTML/JS (`<svg onload=...>`) makes nginx/WAF drop the connection outright (client sees `ConnectionError`) even when an allowlisted token sits in the same header. Chain it as `payload, 1.2.3.4` to pass a last-token validator — but verify which token the realip module uses: with `real_ip_recursive off` the **rightmost** address wins. Prove it before relying on it: `X-Forwarded-For: <trusted>, 1.2.3.4` returning 403 while `1.2.3.4, <trusted>` returns 200 means rightmost wins. Consequence: any field that stores `request()->ip()` (`loginip`/`joinip`) can never carry HTML on that stack — the stored value is the trailing valid IP, so an XSS plan built on it is dead.
   - **IP-keyed allowlist with no header bypass: mine the membership from the app's own success logs.** When `X-Forwarded-For` / `X-Real-IP` / `True-Client-IP` / `CF-Connecting-IP` all fail and the body echoes your real socket IP, the gate reads `REMOTE_ADDR` and cannot be spoofed. The membership list is still readable: login-audit tables carry `username` + `ip` + a status column. Filter to the success status, group by username, and you have each account's allowlist footprint — often tens of thousands of rows, mostly failed attempts (99%+ in practice; only the `status=1` sliver matters).
     - **The footprint's shape tells you what egress you need.** A single carrier's IPv6 `/48` (e.g. all staff logging in from one mobile/residential ISP block) means you need that ISP's address space, not a random VPN; a handful of single IPv4s means literal per-IP entries; a hosting VPS or proxy-node IP in the list means that node sits inside the gate.
     - **An address inside the allowlist is a candidate egress, not a working one.** A proxy node that appears in the success log is worth attacking for its credentials, but it almost always has its own inbound source filter — "it is in the target's allowlist" and "you may connect to it" are two independent gates. For trojan-go specifically, a stock `go install github.com/p4gefau1t/trojan-go@latest` yields a **stub binary whose only flag is `-version`** — every proxy component sits behind build tags, so compile with `-tags "full"` or the client rejects `-config` outright and you will misread that as a credential failure. Once a real client runs, a sweep of candidate SNI values that all end in `tls failed to handshake | connection reset by peer` on a port you *can* reach is an inbound source filter on that node, not a wrong SNI: stop guessing domains and treat the node as unreachable. Prove the tunnel builds before budgeting a password run against it.
     - **Falsify the exit before reading anything into a 403.** The `403 … IP 已被禁止访问` body proves an account exists only when the *same exit* answers `400 账号或密码错误` for a random nonexistent username — that pair is the only signature of per-account gating. If the nonexistent username also gets 403, the exit is burned and **every 403 in that sweep is IP noise carrying zero account information**; discard the whole enumeration instead of promoting the 403 set to "confirmed accounts". A 400 on a nonexistent username proves nothing about the account either — it only certifies the exit reached the password layer, which is exactly what makes it the usable channel.
     - **The two states flip within minutes on the same host.** One front answered `400` for both a fake and a real account in one round; twenty minutes later the same front answered `403` for both. Never carry an account inventory across rounds — re-run the falsify probe on that exit first.

7. **A block page is an edge verdict, not an app verdict.** Never write "patched" or "not vulnerable" from a 403 or a WAF error page. Retest the exact payload through step 6 and read the layer tell: the edge returns its own HTML/`502`, the app returns its JSON/error contract. If the app answers and sanitizes (tags stripped, `id` cast to int, path ignored), that is genuine app-layer defense and a real negative; if only the edge blocked it, the payload was never tested.

## Free proxy pool (no VPN/Tor)

Free SOCKS5/HTTP lists are a permanent egress source when the target bans your IP and VPN/Tor nodes are burned.

- Pull a fresh list (e.g. `proxifly/free-proxy-list` `data/*.txt`, split by protocol and country).
- **Probe a known-good business path, not a generic echo**, and reproduce the exact vhost the direct hit used — including any `Host: <IP>:<PORT>` gateway header. An origin that only routes `Host: 154.x.x.x:8088` answers "Please access via the domain name" for `Host: site.com`; that is the vhost gate, not a dead proxy.
- **A proxy's `200` is not proof it forwarded.** Free exits answer arbitrary `host:port` locally with their own device pages (NAS/camera/IPTV titles, tiny HTML); one proxy returning unrelated 200s for three different targets is the tell. Match the body against the real service, never the status alone — otherwise you record a fake hit or a fake negative.
- **A free SOCKS exit may accept CONNECT to every `host:port` and then close.** A port sweep through it reports every port open. Before trusting any scan, connect to an unused high port (`12345`): if that also "opens", the exit answers locally and every port verdict is fake. Require a real protocol banner (MySQL handshake, FTP `220`, `SSH-2.0`) or an application body before recording a service.
- Run `scripts/proxy_test.py` (thread pool, only hits printed). A batch of 100 CN exits typically yields ~15–20 alive.
- Free exits are shared and rate-limited: fine for verification, reads and light probes; a heavy brute through one kills that proxy before the target bans it. **Calibrate the budget before sizing a job: behind a CDN WAF a verified-clean residential exit usually carries only a handful of requests (single digits) before the challenge page appears.** A 10k–100k enumeration over a 25-exit pool is therefore not viable — price it at ~5–15 requests per exit and re-hunt the pool, or drop the enumeration and pick a replica whose admin is reachable directly.
- Re-test the working list before each run — free exits die within hours.
- **验证代理用「无鉴权的 GET + 契约比对」，不要用登录 POST**：优先找便宜的公开端点（`/api/admin/public-config`、`/api/version`、`/robots.txt` 之类），要求 `200` + 带固定字段的 JSON。**拿不存在的用户名打登录来验出口是下策**：每一发都是一次失败记录，在「按 IP 计数」的站上会把出口直接烧掉（阈值 5–7 发），还会把自己推进静态黑名单；只有确实没有无鉴权面、且已验证计数是按账号时才用登录 oracle，并要求回精确的 `用户不存在` / `user not found` 正文（回 WAF 页、空 body、`尝试次数过多` 都不算可用）。实测 390 发任务里只有 80 发真的落到应用是常态，汇报给真实校验数。
- **假出口会伪造目标响应**：免费池里混着返回自建页的代理，典型特征是把你的请求元数据回显出来（`REMOTE_ADDR = <该代理IP>` / `REQUEST_URI = ...` 这种 `$_SERVER` dump）。凡响应不符合目标应用的契约就当出口不可用，**没验过的出口不送真口令**。
- **App 级「设备锁」是第三种状态，不是封禁**：`400 当前设备登录失败次数过多，已被锁定15分钟` / `尝试次数过多，请五分钟后再试` 是按出口 IP 的短时计数，阈值 5–7 次；触发后所有请求在凭证校验前就返回锁文本（连不存在的用户名也一样，锁定期间拿它做用户名枚举全是假阳性）。`X-Forwarded-For`/`X-Real-IP`/`X-Client-IP`/`True-Client-IP`/`device-id`/body `device_id` 都重置不了；Cloudflare 前置时手填 `CF-Connecting-IP` 会被边缘直接 403。只能真换出口；窗口过后同一出口可复用，别永久拉黑。
- **`您的 IP: x.x.x.x 已被禁止访问` 是第四种状态：应用层静态黑名单**（区别于上面的短时设备锁）。判据：响应体把你真实出口 IP 原样回显，且是应用自己的 JSON 契约 → 判断在 `request()->ip()`，**此时找到源站、直连 IP、加 Host 头通常也没用**（源站同样读真实 remote_addr），`X-Forwarded-For`/`X-Real-IP`/`True-Client-IP` 也全部无效。只有换出口一条路；而且等时间不会恢复（实测账号层 `账号已被锁定，请联系管理员解锁` 55 分钟未解），别把冷却时间预算进去。
- **同一句文案里回显的 IP 不是你的出口时，封的是 CDN 回源 IP，换自己的出口零收益。** 先比对：body 里的 IP ≠ `curl ifconfig.me` 的出口 ⇒ 那是 CDN 节点的回源出口（腾讯云/网宿段，如 `140.249.104.x` / `183.131.72.x` / `210.71.196.x`）。此时：① 自己换代理/Tor 只会换到另一个同样被封的节点，纯浪费；② 正确变量是**换一家 CDN 前缀**（同一应用常同时挂 CF / 腾讯云 / 网宿，各有独立回源池）或**同厂商的另一个边缘节点/域名**；③ **直连源站 + `Host: <生产域名>` 往往能直接绕过**——实测同一路径在 CDN 面上回「您的 IP: 140.249.104.22 已被禁止访问」，而直连源站同一路径回 `账号或密码错误`，证明这条封禁挂在 CDN 面而不是源站。先用「回显 IP 是不是我」决定该换出口还是该换面，别一看到 403 就开轮换。

### 同一家 CDN 的多个边缘节点 = 多个独立回源 IP

一个 CDN 前缀不是一条通道，而是一个池：同一个域名解析出几十上百个边缘 IP，**不同边缘回源到该厂商回源池里的不同地址**（实测同一域名回源分散在 `43.168.115.x` / `43.168.116.x` / `43.146.7x.x` / `43.152.128.x`）。所以源站静态黑名单烧掉的只是某几个回源 IP，不是整个 CDN 面。

**先确认自己站在哪个面上。** 同一套应用常同时开好几个入口域名，每个域名挂不同厂商的 CDN（CF / 腾讯云 / 网宿 / EdgeOne，回源池彼此独立）。拉一遍候选域名的 `index.html` 比 MD5：完全一致 = 同一份构建、同一套 API，只是不同入口。所以「换面」有两条路——同一域名换边缘，或者换一个入口域名——后者往往一步跨到另一个回源池，比筛边缘便宜。入口域名从哪来：公开配置接口（见下）、通告/客服页外链、证书透明日志。

1. **解析拿边缘样本**：`dig +short <domain> A`，再对相邻网段做 443 并发扫（两个 `/24` 一般能出 200+ 个存活边缘）。
2. **逐边缘 falsify**：`curl -s --resolve <domain>:443:<edge> https://<domain>/<登录路径> -d '{"username":"<随机不存在用户>",...}'`，只留 `400` 的。403 的 body 会回显该边缘用的回源 IP，顺手记下来就是黑名单成员表。**优先用无鉴权叶做这个探测**（见第 5 条的 `public-config` 类）：一发 GET 既验证边缘又不动登录失败预算；只有整站确实没有无鉴权面时才退回登录路径，因为登录 POST 每发都是一次失败记录，等于拿凭据预算买边缘情报。整段流程（扫边缘 → 逐边缘 falsify → 输出干净列表）已封装为 `scripts/cdn_edge_falsify.py`，`--extra-cidrs` 传厂商回源段相邻的 `/24`。
3. **干净集合是单轮弹药**：实测 232 个边缘里 19 个干净，几分钟后同一批大面积转 403 —— 每轮开打前重筛，不要缓存上一轮的干净列表。
4. **「先筛后打」是错的：筛选本身就是消耗。** 每个边缘探测都是一发真实回源请求，烧的是该回源 IP 的失败预算。实测一次 1227 边缘全量并发筛之后整池归零（0 个 400），把一个几分钟前还活着的面直接关掉；随后 252 发候选里只有 3 发真正落到密码校验层，其余全被 403 吃掉。**把筛选折进打击**：一个候选配一个从未用过的边缘，发一次，从响应分类 —— `400` + 应用自己的密码错文案 = 该边缘干净且密码错（这一发同时完成筛选与尝试），`403` + 回显封禁 IP = 该边缘已烧、对凭据零信息。维护已用边缘清单；池子不再回 `400` 就收手，也别反复重筛「看恢复没有」—— 用最高价值的那一发去探恢复，否则探测本身又把窗口烧掉。封装：`scripts/edge_once_cred.py`。
5. **拿到干净面之后，先画读取面，再花凭据预算。** 用一发一接口的 GET 把 admin 路由分成三类：`401 请先登录`（只差一个 token，根本不用猜密码）、`200`（直接可读）、`403`（IP 闸门）。实测干净面上 `/api/admin/users`、`/exports`、`/backups`、`/ip-rules`、`/settings` 全是 `401`，只有 `/dashboard`、`/roles`、`/payment-channels` 是 `403` —— 这张矩阵比 200 发密码尝试值钱得多，而且一个接口一发、不消耗任何账号锁定预算。先画图才知道该不该破解；顺序反了就会在密码上烧光窗口，而真正的门只是缺一个 token。常见的无鉴权叶：`/api/admin/public-config`、`/api/public/config`、`/api/admin/site-config` —— 实测一条 `public-config` 就回了站点名、App 版本、客服/群聊外链、默认头像与上传路径、各功能开关，够拼出下一轮攻击面；这类路由常因要在登录页渲染而被排到 auth 中间件之外。**配置叶常是 POST-only**：`GET` 回 404/405，`POST {}`（空 JSON body）才回 JSON——`405 Method Not Allowed` 出现在配置类路径上是「换方法」，不是「不存在」；只试 GET 会把它当成没有。它同时是最好的边缘验针：一发空 body POST，`200` + 固定字段 = 该边缘干净、且不消耗任何登录失败预算；`403` + 回显回源 IP = 该边缘已烧。代价为零，优先用它而不是登录 POST 去筛边缘。

### Batch-issued commercial pools: single-use ammunition

A paid CN residential pool (`dmgetip.asp`-style API, `getnum=N`) hands out a fresh batch per call; exits expire in minutes. **Durability is not a constant — measure one exit before pricing the job.** Fire ~25 sequential requests through a single exit against the business path and count non-empty replies. Measured on one CN pool against a member API: 24/25 succeeded over 40 s, so one exit carried an entire 1k-number sweep segment (25× what a "single-use" assumption prices it at). Against a pickier edge or after the provider recycles that IP, the same exit dies after 1–2. Price from the measured rate; default to ammunition only when the probe says so.

This changes which job shape is viable: a **one-shot money target** still wants `getnum=N` fanned across the batch (first request per exit, no warm-up); a **small enumeration** (≤ ~1k probes) becomes viable through a handful of exits once a probe shows they hold 20+ requests each.

- **A warm-up error is not a failure.** The provider allowlists the *calling* IP on the first call and answers something like `code 605 … 已自动添加到白名单,请等待更新` with an empty list. Wait 60–90 s and call again; re-calling in a loop before the window passes just re-triggers it.
- **Never health-check the batch.** Sweeping N exits against the business path costs N exits and finds nothing. Fan the **money target** across the whole batch in one pass — first request per exit, full browser header block, correct vhost via `--resolve`, no warm-up call.
- **Price the batch first.** N exits ≈ N probes of *one* path, not N probes of five. Pick the single highest-value path (backup archive, export endpoint, admin API) and hit only that; every extra path halves coverage.
- **A uniform SPA shell across the batch is a vhost bug, not N dead exits.** Without `--resolve` the proxy substitutes its own `Host` and every exit returns the same N-byte page — confirm on one exit with `--resolve` before writing off the batch.
- **Re-pull, do not retry.** Issued exits expire in minutes; discard dead ones and start the next round from a fresh batch.
- **Echo-check the batch against the issued proxy IPs before believing any rotation.** If one request through exit `A` and another through exit `B` both come back echoing the *same* address `C`, the provider is NAT-ing the whole batch behind one gateway: you were issued 200 proxies and own exactly one IP. Rotating through that pool changes nothing and buying more of the same product is pure loss. The same probe exposes a provider that silently ignores its geo filter — asking for a specific country and receiving an unrelated region's addresses in the issued list means the `area`/`country` argument is decorative, not that the pool is out of stock.

### Pool viability is per-CDN-front — sample every front before judging the pool

One pool, two fronts, opposite verdicts: against a Cloudflare-fronted host **every** proxy in a CN residential batch came back with CF's own `Attention Required` 403 (CF flags proxy/datacenter ASNs at the edge), while against the Tencent-style CDN fronting the same application **161 of 200** proxies returned the business JSON. So the grid to fill is **front × pool**, one probe per cell, before any verdict:

- CF front → assume the pool dies there; that front needs Tor or real hosts.
- Domestic CDN front → the plain pool is the cheapest rotation you have; keep the winners in a file and re-test each round.
- Never record "pool dead" / "target blocks proxies" from a CF-only sample — that discards the only channel still open on the other front.

### Tor + NEWNYM: the free rotating egress when the pool is burned everywhere

A local tor daemon outlives every proxy contract and survives CF far enough to be useful: CF blocks datacenter ASNs wholesale, but a large share of Tor exits still reach the app.

1. Check the listener and the auth mode: `ss -lntp | grep -E ':9050|:9051'` and `grep -E 'ControlPort|CookieAuthentication' /etc/tor/torrc`. **`CookieAuthentication 0` means stem authenticates with no cookie file at all** — no `tor-gencert`/cookie plumbing needed.
2. Rotate via the control port, not by restarting processes: `Controller.from_port(9051).authenticate(); c.signal(Signal.NEWNYM)`, then sleep **8–9 s** (NEWNYM is internally rate-limited; shorter sleeps hand back the same exit).
3. **Measure the banned fraction before budgeting.** A 12-exit sweep against one CF-fronted admin gate split 5 banned / 4 `账号或密码错误` / 3 account-locked. Banned-exit is a per-exit coin flip: sample 10+, keep the clean list, and re-probe it (exits rotate between rounds).
4. First request per exit carries the full browser header block plus SPA-matching `Origin`/`Referer`, and the verdict comes from the JSON body (after `json.loads`) — a CF challenge page is a transport dead end, not a credential result.
5. Tor is ~1–2 s per request. Use it for low-volume credentialed probes on an IP-banned surface; for volume, go find a domestic-CDN front where the plain pool still passes.

## Pitfalls

- **Rotation resets the IP, never the account.** Server-side lock ledgers are keyed per account: 13 accounts × 5 wrong passwords is 65 guesses no matter how many exits you burn, and every extra rotation just re-confirms a lock you already triggered. Establish the lock key and window (per-account? cross-IP? how many tries?) on ONE account before spending a multi-account matrix through a rotating pool — a cross-IP account lock makes the whole rotation pointless and must be reported as such, not retried.

- **A random pass rate is not luck.** Before writing "needs retries", test the `Host`-less `HTTP/1.0` variant and socket reuse; a ~10–25% success rate is almost always a header-keyed whitelist with a deterministic bypass, and the retry loop you built is the slow path.
- **A timeout is not "service down" and a 403 is not "IP banned".** Name the layer with the two tests above before writing either verdict into the case file.
- **Do not spend the proxy pool proving a point twice.** Once ≥3 diverse exits return byte-identical responses, stop; more exits add no information.
- **Proxy auth/format:** `requests` needs the scheme in the proxy string (`socks5://`, `socks4://`, `http://`); a bare `ip:port` silently fails as a dead exit.
- **A proxy that lands on a challenge page is alive.** A 302 to a verification path plus a `Set-Cookie` (`server_session_*`-style) means the exit works and the edge wants one handshake: keep a cookie jar, follow the redirect once, then replay the business request with that cookie. Discarding such an exit as dead, or reading its 302 as the target being down, burns a working proxy.
- **A second login rotates the account token.** Token-auth APIs usually mint a new token per login and invalidate the previous one; a mid-suite re-login silently kills the token earlier requests used, and the resulting `please log in` on some endpoints looks exactly like separate auth. Issue one token per run and reuse it, or re-issue after every deliberate re-login.
- **Tokens and sessions are usually IP-bound.** A session issued on the direct IP may be rejected through a proxy; re-login on the proxy exit when the app pins sessions.
- **A wide connect/SYN sweep can trip the host's anti-scan and burn your IP for the services you actually want.** Ports that completed a handshake during the sweep can return `No route to host` minutes later when you send application data. Probe the service you care about first from a second egress, or keep the sweep targeted; a post-scan `No route to host` is a host-firewall ban to rotate around, not evidence the service is closed.

- **MySQL host blocking is a separate ban layer.** `max_connect_errors` counts handshake failures/timeouts, not completed `Access denied` replies. A burst of concurrent attempts through a flaky proxy produces timeouts → the exit IP is blocked (`Lost connection ... reading initial communication packet`) and every later credential looks wrong. Test one connection first, keep 2-4 workers, and rotate exit when the handshake stops arriving.
- **An identical short HTML body for every path through a proxy means the proxy rewrote `Host`.** A front with a catch-all vhost answers its SPA shell (same byte length on every request) instead of the target's API, which looks like a dead or blocked target. Keep the exit and force the vhost with `curl -x http://<proxy> --resolve <domain>:80:<origin-ip> http://<domain>/path`. Body changes to the real app response ⇒ the exit was fine all along; body collapses to the WAF page ⇒ true global rule.
- **`HTTP/1.0` with no `Host` is not universal.** It only walks past whitelists keyed on `Host` at the nginx/framework layer. In front of a CDN it produces an origin-resolution error (`530`) instead, which is the CDN telling you the vhost was lost — revert to `--resolve` with the correct Host.

## Reporting

Every conclusion carries its egress state: `verified clean exit → request → result`. A negative obtained from an exit the target itself rejects is not a dead end; a negative obtained from three verified exits with identical bodies is a global rule and can be closed.

---

## 脚本清单

本卡自带 3 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `cdn_edge_falsify.py` | Enumerate CDN edge IPs for one hostname and falsify each with a nonexistent account. |
| `edge_once_cred.py` | Fused screen + attack against one host fronted by many CDN edges. |
| `proxy_test.py` | Test a free proxy list against one probe URL; keep the exits that answer like the direct hit. |

```bash
cd /root/.hermes/skills/ip-ban-vs-waf-rule/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
