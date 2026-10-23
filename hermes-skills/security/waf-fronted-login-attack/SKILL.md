---
name: waf-fronted-login-attack
description: "Use when a WAF-fronted login must be attacked."
version: 0.1.0
author: Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [web, waf, cloudflare, brute-force, lockout-bypass, ecdh, tor]
    related_skills: [pentest-execution, web-sec, api-contract-mining, cdn-origin-tracing]
---

# WAF-Fronted Login Attack

Attacking a login/API behind Cloudflare (or similar WAF) **when your own egress IP is blocked or challenged** and the goal is a valid credential/token.

## When to Use

- Target's login is reachable in a browser but 403s from your box
- `Error 1006 — The site owner has banned your IP`, `Just a moment...`, `cf-mitigated: challenge`
- Need a `sa-token` / JWT / session cookie to reach authenticated endpoints
- Login has an account-lockout ("账号已被锁定，请N分钟后再试") that blocks wordlist runs

Related: `cdn-origin-tracing` (finding the origin), `api-contract-mining` (endpoint map from the bundle).

## 1. Get an egress that reaches the origin

Classify the block first — a JSON body means you reached the origin, HTML means WAF:

| Signal | Meaning |
|---|---|
| body starts with `{` | origin responded (good) |
| body starts with `<` | WAF challenge page (retry with another exit) |
| `error code: 1006` | hard IP ban for that exit |

```bash
unset ALL_PROXY all_proxy HTTP_PROXY HTTPS_PROXY http_proxy https_proxy   # env proxies hijack direct calls
curl -s -k --socks5-hostname 127.0.0.1:9050 --proxy-user u$RANDOM:p$RANDOM \
     -A "<mobile UA>" -m 30 https://TARGET/csapi/serverTime
```

- Random `--proxy-user` per request ⇒ fresh exit (Tor `IsolateSOCKSAuth`).
- **Same credential = same exit** — that is how you pin a good exit for a whole session/campaign.
- Exit pools are mixed: some exits are banned, some challenged, some clean. Hunt in a loop until the body is JSON.
- Redirecting a real browser through Tor usually loops on the challenge — do the API work with `curl`, not a headless browser.

## 2. Map WAF method/path exemptions BEFORE brute-forcing

Cloudflare frequently challenges GET and passes POST (or whitelists the login-flow paths only).

- Extract the real endpoint list from the JS bundle: `/assets/*.js` → `this.url = "/csapi/..."`, `` `${HOST}/...` ``, `yt.get("/serverTime")`.
- POST every candidate and classify by body; record `REACHABLE` vs `CHALLENGED`. This is the whole attack surface — do it once, write it down.
- `X-HTTP-Method-Override: GET` and `_method=GET` do **not** defeat a challenge — don't burn time there.

Helper: `scripts/tor_post_json.py` (exit hunting + retry-until-JSON POST).

## 2b. Map WAF CONTENT rules before assuming a bypass exists

Path/method exemptions are only half the picture. When an injection or upload is blocked you do **not** know whether the WAF or the app rejected it until you map the **content** ruleset: which characters, in which fields, at which locations. Run a 3-axis sweep and classify every probe by response size (`0` bytes / `444` / `403` = WAF kill; normal body = passed):

| Axis | Sweep |
|---|---|
| character | `'` `"` `\` `(` `)` `;` `--` `#` `/*` `*/` `<` `>` `=` `,` `%` `0x` space `+` backtick `\n` `\t` `\|` `&` `$` `@` `!` |
| keyword | `and 1=1`, `union select`, `sleep(1)`, `or 1=1`, `/**/and/**/` |
| location | header · GET query · POST body · Cookie · Referer · User-Agent · URL path |

Typical result (EmpireCMS fleet, 2026-09-25): the WAF guarded **exactly two headers** (`X-Forwarded-For`, `Client-IP`) and blocked exactly `'` `"` `\` there — every other character, every SQL keyword, and every other *location* passed untouched. That single fact is what proves the injection is unreachable rather than merely mis-encoded, and it saves a dozen dead-end bypass attempts.

**Then test the gap.** A block is final only if the WAF and the app read the *same* input.
- Time-based probe EVERY IP-ish header (`X-Real-IP`, `True-Client-IP`, `X-Client-IP`, `Forwarded`, `X-Originating-IP`, …) one per request. On EmpireCMS only `X-Forwarded-For`/`Client-IP` reached `egetip()`; 23 other headers passed the WAF but were never read — a "bypass" through them is worthless.
- Probe the WAF's own parser: a legal-IP-format `Client-IP` made it skip checking a payload-bearing `X-Forwarded-For`; `Client-IP: unknown` made the app skip to `X-Forwarded-For` but made the WAF inspect it. When the app's skip-condition (`strcasecmp($v,'unknown')==0`) and the WAF's "valid IP?" test have **no gap**, the injection is structurally dead — write it up as **blocked**, don't keep grinding.

Tested and **did not** work here (don't re-burn time): `%27`/double-encoding (app never urldecodes a header), underscore header names (`X-Forwarded_FOR` slips the WAF regex but nginx drops underscore headers by default), HTTP/2, HTTP/1.0, chunked, duplicate/folded/empty/oversized headers, Tor exit rotation (rule was content-based, not IP-based), path/case variants.

Full probe log + raw results: `references/waf-content-rule-mapping.md`.

## 3. Lockout bypass via identifier-variant aliasing

Fingerprint the policy, then test whether the counter is keyed on the **raw submitted string**:

1. Burn the threshold on a throwaway identifier (`probe7x`) until you see the lock message (typically 15 attempts / 2 min).
2. Immediately retry the *same account* with variants: `probe7x ` (trailing space), ` PROBE7X`, `Probe7x`, `probe7x\t`.
3. Variants returning "wrong password" instead of "locked" ⇒ the bucket is the raw string ⇒ **unlimited attempts**.

Generate variants that stay equal to the identifier under the DB collation:

- **Case-mixing is the portable choice** — works under any `*_ci` collation, and is safe under MySQL 8's default `utf8mb4_0900_ai_ci` (NO PAD). For a 5-char name there are 31 non-exact case patterns × 15 attempts ≈ 465 free tries.
- Trailing spaces add more buckets but only alias under **PAD SPACE** collations (`utf8mb4_general_ci`, `utf8mb4_unicode_ci`). Use them only past the case-pattern budget, and note they may simply fail to match.
- Emails / phones / order-ids: same trick (case, `+tag`, trailing chars) — verify the app normalises or not first.

**Validate before trusting a long run**: if the schema is case-sensitive/binary, variants match nothing and the campaign silently finds nothing. Cheap checks: timing differences (hash compare for existing users) are usually lost in Tor jitter — if you cannot validate, say so in the report instead of claiming coverage.

## 4. Reverse the transport crypto instead of fighting it

Many Chinese panels wrap request/response in an ECDH session. Pull it from the bundle: grep for `handshake`, `clientPubKey`, `ecdh`, `deriveKey`, `X-Session-Id`, `X-Encrypted`, `subtle`.

Reference scheme (opensms, implemented and verified): P-256 ECDH → `PRK = HMAC-SHA256(shared_x, 32×0x00)` → `key = HMAC-SHA256(PRK, "sms-im-ecdh-session-v1" + 01 00 00 00)` → AES-256-CBC/PKCS7, wire `base64(IV(16) || ct)`, headers `sa-token` + `X-Session-Id`, encrypted replies flagged `X-Encrypted: true`.

Success criterion: the live handshake endpoint returns `{sessionId, serverPubKey}` and your derived key lets you decrypt a reply. Full detail + client: `references/opensms-case.md`.

## 5. Make the campaign survive your session

- Write a **resumable** brute: per-account state file of tested secrets, skip on resume, never mark a secret tested when the response was junk.
- 8–16 threads, one pinned Tor exit per thread ⇒ ~5 req/s. Rotating the exit per request costs ~20 s/request.
- Register a `no_agent` cron watchdog (every 5 min): restart the process if `pgrep` is empty, print **only** on a hit. The campaign then outlives the chat session and pings on success.
- Wordlist order matters more than size: site-specific strings (`<brand>123`, `<brand>@2026`, vendor default host) → Chinese top-1000 → global top-100.

## Pitfalls

- One 403 is not proof a path is blocked — exit quality varies. Re-test with fresh exits and classify by body.
- `curl -D -` mixes headers into stdout; use `-D hdr.txt -o body.txt` and read the files.
- Never report a credential as found without re-playing the login cleanly on a single fresh exit.
- Banned-range bans are often /24-wide — a second box on the same subnet is no help.

## Verification

- [ ] Origin JSON observed from at least one egress
- [ ] Reachable-path map recorded (method + path + evidence)
- [ ] Lockout threshold measured and bypass demonstrated on a throwaway identifier
- [ ] Crypto client validated against the live handshake
- [ ] Campaign resumable + watchdog cron registered
