---
name: white-label-platform-recon
description: "Use when reconing a white-label/SaaS platform and its panel."
tags: [白标, 包网, 盘口, 后台入口, 白标后台, 包网后台, 平台侦察, 租户枚举]

---

# White-label platform recon

Applies to white-label fleets: crypto casinos, scam "casinos", storefronts,
TG cloud-control. The pattern is worth memorising because the interesting surface
is never the brand you were handed — it is the **shared back end** and the
**operator panel** that runs the fleet.

## The shape, in order of discovery

```
brand domain  --CF-->  shared origin (one IP, many brands via Host header)
                             |
                       operator / affiliate panel  (separate domain)
                       image CDN, docs site         (separate domains)
```

Expect the brand to be one of dozens. If you identify the platform software, you
have the whole fleet: sibling brands, their origins, and their panel.

## 1. Mine the frontend config object

Modern brand frontends ship a config literal naming every internal API. Grep the
JS bundles for it — it is usually a plain object, not computed:

```js
{ wsLink: "/api/ws", api: "/api",
  localApi: IS_DOCKER ? "http://host.docker.internal:80/api" : "http://localhost:3001",
  paymentsApi: "/payser", slotsApi: "/api/slots",
  picturesApi: e => `https://<shared-cdn>/...` }
```

From that one object you get: the WS path, hidden API prefixes that are *not*
under the obvious `/api/` (e.g. `/payser`), an internal Docker hostname proving
container topology, and the shared CDN that ties the fleet together.

## 2. The vendor's public docs site is the API goldmine

White-label vendors document their panel for their customers. `wiki.<panel-domain>`
(or `/docs`) is frequently **wide open** and enumerates the entire API.

```bash
curl -s https://wiki.<panel>/llms.txt          # full doc index
curl -s https://wiki.<panel>/llms-full.txt     # everything, one file
curl -s https://wiki.<panel>/<any-page>.md     # gitbook-style: append .md
```

Read it for: every endpoint + method + body/response shape, the auth header
format, exact error strings, rate/whitelist notes, and — most valuable — the
**business model itself**. Worked example in this skill's `references/`: the docs
exposed a `newDrain` event whose payload is `{mammothId, domain, network:
"private key"|"phrase", balances:[{token, usd}]}` — i.e. the platform's job is
collecting victims' seed phrases and draining their wallet balances — plus a
`crash`-multiplier prediction endpoint that contradicts the brand's public
"Provably Fair" claim, and a 280-template landing library (celebrity + adult
themes) generated per-domain.

Treat docs as **the highest-value artifact of the engagement** when the panel
itself is unreachable: they are both an API map and proof of purpose.

## 2b. ★ Read the config endpoint unauth — it names the panel and the whole fleet

Before guessing panel hostnames, call the brand's own configuration API with no
auth. The `preInfo` / `site_config` / `getSiteConfig` family routinely answers and
returns the operator's **entire domain map** inside a single JSON object:

```json
{~"agentPcDomainUrl":"https://...", "agentH5DomainUrl":"https://...",
  "pcDomainUrl":"https://...", "siteDomainUrl":"https://...",
  "h5StreamlineDomainUrl":"https://...", "whiteDomain":["... 80+ entries ..."],
  "name":"4号店", "id":1, "title":"..."}
```

Three things fall out of one request: the **affiliate/agent panel address** (the app
you actually want), the **player entrances** on their real hostnames, and the fact
that a `name` like `4号店` ("store #4") with `id=1` means a **multi-tenant**
platform — tenants 1..N exist, each with its own brand, captcha policy and
recruitment funnel. Correlate the CDN/image hostnames across those entries to tie
the fleet together.

## 2c. ★ When the brand's signup is closed, sign up on the *panel*

The brand side is often locked down while the **agent/affiliate panel is a separate
application with its own registration form** — frequently gated by nothing but a
plain 4–6 character image captcha, no GeeTest/Turnstile. This is the highest-value
move on a hardened white-label target, and it is easy to miss because you are
staring at the brand's `/register`.

Signals that you are looking at a *policy* block rather than a payload bug: the
brand returns one generic failure (`注册失败`, `signup unavailable`) across **every**
domain, with the operator's own invite code, *and* through the official recruitment
links you found inside the fleet. Genuine field errors come back as **field-specific**
messages — so a generic failure after all fields validate is policy. Stop iterating
payloads; move to the panel.

Once inside, the panel's own `/promote`-style page leaks **per-agent recruitment
links** (each carrying the agent's sub-code and affiliate id) and each link is
another domain in the fleet. Harvest them before concluding you are out of surface.

**Recruit-loop granularity check (run once inside).** Register a throwaway member through
one of those links carrying *your* code (`/entry/register<subcode>/?i_code=<your
affiliate code>`), then read it back in the panel: `member/list` shows it in your
downline and `member/detail` returns a **full profile** (~19 KB in this family:
deposits, withdrawals, per-venue win-loss, bank/mobile/IP). Two facts, verified in one
loop: the recruitment funnel really binds members to the agent, and the panel's data
granularity is *team-scale full profiles* — everything outside your team stays closed
(refusals / `total:0`). That is what "panel data" honestly means: team full, platform no.

Detail, route inventory and the AES-enveloped variant of this platform family:
`references/agent-panel-and-crypto-envelope.md`.

## 2d. ★ The ban is per-DOMAIN — rotate hosts before rotating IPs

On a multi-tenant fleet the WAF blocks **one hostname at a time**, not the
back-end. Check this before reaching for proxies or a real browser:

```
your-IP -> hostA (the one you were hammering)  -> 000 / 416 block page
 your-IP -> hostB (sibling in the SAME config map) -> 200 + normal JSON
your-IP -> the panel host                        -> 200
```

If any sibling answers, you are **not** blocked — just on the wrong hostname.
Three consequences worth writing down:

- **Sessions are cross-domain.** The cookie/token from hostA authenticates on
  hostB for the same tenant (`member/info` returned the same account on three
  different hosts). No re-login, no captcha, no lost foothold.
- **You may be able to drop the browser entirely.** If you were only using a real
  Chromium because the WAF rejected plain HTTP clients, a clean sibling host often
  accepts **plain curl**, which is an order of magnitude faster for enumeration.
- **`chrome-error://chromewebdata/` after `Page.navigate` is an IP-domain block,
  not a dead route.** Confirm by curl-ing a sibling host — if that's healthy, go
  back to §2b and pull the domain map again.

Take the sibling list from the same unauth config endpoint as §2b, or from the
frontend's own cached `customUrl` / domain constants in localStorage.

**Per-instance build ⇒ per-instance constants.** Sibling hosts are not always the same
deployment: `<meta data-commit-info="main_refactor/master_<hash>">` in the served HTML
differs between them (`master_1e203a69e` vs `master_36608c26f`), each with its own
`buildId` and chunk set. So a `6003 非法请求` on a *new* instance usually means **the module
constant harvested from the old build does not apply** — not that the route is gone.
Re-harvest `X-API-XXX` inside that instance's own browser session before concluding
anything about the sibling. A domain that only `301`s to another instance is still an
instance lead: follow the redirect and fingerprint the target (commit hash, chunk count,
buildId) — the fleet's real inventory is in those hashes, not in the brand names.

Relatedly, when a path like `/dpty/api/sport/...` returns the **SPA's HTML** rather than
JSON, it is a frontend route, not an API: grep the chunks for the bare hostname the app
actually calls (that is how `www.jnty.vip` → 301 → the real instance surfaced).

## 2e. ★ Unauthenticated "runner"/marquee endpoints leak real user activity

Front-end tickers (win feeds, invite feeds, red-packet marquees) are decorative and
are routinely shipped **without auth**. They are the most commonly missed real-data
surface on this family:

```
POST /act/api/v1/invite/getMarquee            # no token at all
 -> {"data":{"list":["恭喜会员fp****57,成功邀请cy****21,获得彩金22.00元", ...]}}   # 50 rows
```

Verify properly: **strip the cookie and every `X-API-TOKEN` header and replay.** Still
data = unauthenticated disclosure. Rate it honestly though — this family masks names
server-side (`fp****57`) and flipping `mask/isMask/showAll/pageSize/limit/type` never
unmasks them, so the impact is "real activity feed, masked identifiers", not a user
dump. Say that instead of calling it a user-list leak.

Siblings worth trying: `operationPageBet/getPageBetMarqueeAwards {activityId}`,
`redEnvelope/marquee`, `activityShow/memberApplicationRecords`, `promotion/applyList`,
`bonusService/records`, `realTimeFS/info`, `vipWeek/VipWeekInfo`, `config/ecup/log`.
Most need a **valid `activityId`** — sending `{}` yields `参数错误` or empty `data`,
which is not proof the surface is closed; take ids from the in-app `/activity/list/<id>`
routes or the activity config endpoint.


## 全文导航（已拆分）

主卡保留前 7 节；其余 18 节在 `references/full.md`：

- 2f. ★★ The venue matrix is the credential harvest — one call, nineteen providers
- 2g. ★ The uid auto-increment sequence is the "is this real?" oracle
- 2h. ★ Account-factory chain: register → solve captcha → re-fill → submit
- 2i. File-upload assessment matrix (run it in one pass)
- 2j. ★ The fleet's asset bucket is the tenant roster — and the APK is the platform
- 2k. ★ The shared ingress is the operator's whole cluster — vhost it
- 2l. ★ A wildcard host can be the admin console itself — read the title, not the byte size
- 3. Use error semantics as a route/stack oracle
- 3b. Code-split SPA panels: enumerate the routes, then prove completeness
- 3c. Next.js targets: the build manifest is the whole route map
- 3d. ★ Every oracle needs a negative control — the guard that fakes a finding
- 4. Operator-config fields leak the fraud model
- 5. Expect to be locked out of the panel — and say so precisely
- 6. Separate "vulnerability" from "operator configuration"
- 7. The drainer's ingestion endpoint lives on the brand side, not the panel
- 8. How to work with this operator (standing instructions)
- Pitfalls
- Files

加载：`skill_view(name='white-label-platform-recon', file_path='references/full.md')`

> 全文较大（30767 字符），已分 3 片：`references/parts/index.md`（每片约 12KB）。整包仍可读 `references/full.md`。
