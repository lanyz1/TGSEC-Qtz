---
name: residential-proxy-egress-ops
aliases: ["住宅代理轮换过WAF", "代理池被墙了换IP", "换出口IP绕防护", "住宅IP池怎么转"]
description: "Use when rotating residential proxies against a WAF."
version: 1.0.0
tags: [proxy, egress, waf, rotation, triage, china, rotating]
---

# Residential Proxy Egress Ops

Operating a pool of `ip:port` residential exits and, above all, **judging what the target is telling you** so you stop buying pools for a wall that rotation cannot move.

Companions (user-owned; may not exist in every profile): `chinese-proxy-provider-usage` for provider API parameters, `ip-ban-vs-waf-rule` for the block taxonomy.

## 1. Per-entry request budget

A plain `ip:port` list is not a tunnel; each entry is a borrowed exit with a tiny budget, and the call pattern decides usability.

- **Spend the first request on the highest-value path.** Entries commonly serve 1–2 requests then answer `000` to everything. Do not burn the entry on a health check and lose the API call behind it — hit the target's money path first, health-check on a *different* entry.
- **Do not assume expiry from one `000`.** A single healthy entry has been observed serving 25 consecutive requests (24 OK in 40 s) to one host. Burst-test one entry before declaring the pool dead; if it sustains you own a worker and can scan from it instead of rotating.
- **Run wide, then deep.** Fetch the whole list, fire one request per entry in parallel (`ThreadPoolExecutor`, 20–40 workers), keep the entries that returned real content, and only then reuse a survivor for volume.
- **Budget the pool against the work.** `requests_needed / usable_entries` tells you whether the run is feasible before you start; a 10k-probe sweep on a 2-request-per-entry pool does not exist.

## 2. Host rewriting — the failure that looks like a dead target

The proxy derives `Host` from the URL you ask for, not from your `-H` header.

- Wrong: `curl -x http://proxy http://<ip>/path -H "Host: vhost"` → lands on the provider default vhost.
- Right: `curl -x http://proxy --resolve <vhost>:<port>:<ip> http://<vhost>/path` → curl emits the correct Host itself and the proxy tunnels to `<ip>`.
- HTTPS targets: add `-k`; `--resolve` still governs where the TCP connects.
- **Fixed-size body = catch-all, not the app.** When every exit returns the same byte count that differs from the real API size, you are on the fallback vhost. Record the true size from one known-good exit and treat that number as the "wrong vhost" marker forever after.
- **Auth shape on these entries is usually whitelist-by-caller-IP.** A uniform `401` with a tiny body means that entry wants per-request credentials; whitelisted entries answer normally with no auth at all. Do not read it as the target rejecting you.

## 3. Provider API first-call quirk

Rotating providers commonly auto-whitelist the IP that called the API. The first call may return an error object such as `{"code":605,"msg":"<your-ip> 已自动添加到白名单,请等待更新"}` — that is success-in-progress, not a failure.

- Wait ~60–70 s and re-issue the **identical** URL. Do not change parameters, re-auth, or switch form; that resets the window.
- A second call returning a full list means you are done — parse `ip:port` lines and go straight to work; the whitelist window is short.

## 4. Stop-rule: identical blocks are a path rule, not an IP ban

Rotation is correct only while responses **differ**. Once ≥3 diverse residential exits return a **byte-identical** block for one path while a static asset on the same host returns 200 through those same exits, the block is a path/suffix rule and more exits add exactly zero information. Report the wall; do not buy another pool.

- **Suffix-whitelist signature**: `favicon.ico` → 200 with real bytes; `/www.zip`, `/backup.zip`, `/db.zip`, `/www.sql` and every encoding variant (`%2E`, `%69`, `%2e`, `;.ico`, `/.ico`, `%00`, `%3F`, `%23`, case flips, trailing slash, leading `./` and `//`) return the same 504/403 from every exit. The whole variant sweep costs one batch and settles the question permanently.
- **504 ≠ 404.** A uniform 504 behind a CDN error page is an edge/WAF/origin-timeout verdict; 404 would mean the file is absent. Never report "file not found" from a 504, and never re-run the download with more exits.
- **`HTTP/1.0` + empty `Host:` returning a Cloudflare 530** proves a CDN sits in front. The Baota-style "no Host" bypass does not apply on that host — abandon it immediately instead of generating more variants.
- **Cross-check the IP-ban hypothesis directly**: request a static asset from the same exit. Static 200 + API 504 on the same exit = path rule. Static 000 + API 000 = exit or IP ban, and only then is rotation the right answer.

## 5. Reporting

State the wall in mechanism terms with the counts that prove it: "N exits × M source hosts, byte-identical `<code>/<size>` for `<path>`, while `<static path>` returned 200 from the same exits → path/suffix rule at the edge, not an IP ban." That sentence is what lets the operator stop spending on egress.

## Pitfalls

- Killing a directory of scripts by `pkill -f <keyword>` matches your own command line and SIGTERMs the shell mid-teardown; enumerate PIDs and kill by PID.
- A pool that worked an hour ago may be entirely dead now (short lease). Re-fetch before a new run instead of reusing a saved `proxies.txt`.
- **Geo-block is per source host.** Provider copy saying overseas/HK cannot use the pool is not a skip for this box. A Hong Kong VPS can TCP-timeout the whole list while another fleet host TCP-alives tens-to-hundreds of the same `ip:port` rows. Verdict = TCP from **this** process, then one CONNECT to **this** target. Do not skip the probe because a previous session on a different IP was geo-blocked.
- **Many `ip:15001` exits are ~1-shot.** First HTTPS CONNECT works; the next dies with `401 PROXY 401 RET`, refused, or handshake timeout. Re-fetch + TCP-probe a fresh slice before every batch. Never reuse a previously-good `ip:port` for a second login or a health loop then the money path.
- A residential exit that reaches the member API does **not** land a Cloudflare JS-challenge on a VPS-provider portal. Test each host independently; `www.dmit.io` staying 403 through the same pool is expected.
- Never paste provider credentials, API URLs with keys, or the raw proxy list into a report or chat; pass the URL to the fetch script only.
- Do not pair `--resolve` with a bare-IP URL — the two mechanisms conflict; use `--resolve` plus a vhost URL.
