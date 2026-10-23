---
name: password-spray-lockout-bypass
description: "Use when a login locks out during password spraying."
version: 0.1.0
author: Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [web, brute-force, password-spray, lockout-bypass, collation, cloudflare]
    related_skills: [waf-fronted-login-attack, pentest-execution, web-sec, api-contract-mining]
---

# Password Spray / Lockout Bypass

The credential-attack class: getting a valid token when the login rate-limits or locks accounts. Covers lockout fingerprinting, bucket-minting variants, spray ordering, and running a campaign durably.

Sibling skills: `waf-fronted-login-attack` (egress blocked by a WAF — bans, `1006`, challenge solving, transport crypto), `api-contract-mining` (endpoint + request-shape map from the JS bundle).

## When to Use

- Login answers `用户名或密码错误` / `Invalid credentials` but locks after N tries (`账号已被锁定，请2分钟后再试`)
- You need a `sa-token` / JWT / session to reach authenticated endpoints
- A brute run keeps stalling on lock messages instead of finishing
- A previous run found nothing and you cannot say how much was actually tested

## 1. Fingerprint the lockout before spending attempts

Measure, don't assume — thresholds and keys differ per app:

- Burn one **throwaway identifier** (`probe7x`) until the lock message appears; the attempt count is the threshold (commonly 10–20 within a 1–5 min window).
- Record the cooldown: clears on a timer, or only on success?
- **Test whether nonexistent users lock too.** If they do, the endpoint is *not* an existence oracle — do not build strategy on username enumeration from it.

## 2. Test whether the counter is keyed on the raw submitted string

This is the whole game. Replay the *same real account* with nearby variants while the exact string is locked:

| Probe | Result | Inference |
|---|---|---|
| `probe7x` again | `账号已被锁定` | threshold hit, exact-string bucket locked |
| `probe7x ` (trailing space) | `用户名或密码错误` | different bucket ⇒ per-raw-string key |
| `PROBE7X`, `Probe7x`, `probe7x\t` | `用户名或密码错误` | same ⇒ **unlimited attempts** |

A per-raw-string key means the lock limits *per spelling*, not per account.

Do not confuse this with **path-bucketed** rate limiting (auth middleware normalising the URL): there, percent-encoding/case/trailing-slash/`;` variants all land in one bucket and repeated probing is a platform-wide login DoS. Test once, write down which key it is, and only then automate.

## 3. Mint buckets that still resolve to the same account

Variants only authenticate if the DB comparison treats them as equal. Ranked by how safe that assumption is:

1. **Case patterns — portable.** Works under any `*_ci` collation and is safe under both PAD SPACE and NO PAD. An L-letter identifier has at most `2^L − 1` distinct patterns (3 letters → 7, 4 → 15, 5 → 31).
2. **Combining diacritics — effectively unlimited.** Accent-insensitive collations (`utf8mb4_general_ci`, `*_0900_ai_ci`) treat `admín` / `admiń` as equal to `admin`. Appending `U+0301` k times yields k+1 distinct raw strings, each a fresh bucket.
3. **Trailing spaces / `\t` — alias only under PAD SPACE** (`utf8mb4_general_ci`, `utf8mb4_unicode_ci`). Under MySQL 8's default `utf8mb4_0900_ai_ci` (NO PAD) they still mint buckets but may match nothing.

```python
def variant(user, i, per_string=15):
    """Alias of `user`; each distinct raw string buys `per_string` attempts."""
    blk   = i // per_string
    nvar  = max(1, min(2 ** len([c for c in user if c.isalpha()]) - 1, 31))
    s     = apply_case_pattern(user, blk % nvar + 1)
    extra = blk // nvar                  # overflow -> the weaker mechanisms
    s    += "\u0301" * (extra % 5)        # diacritics: accent-insensitive collations
    s    += " " * (extra // 5)            # spaces: PAD SPACE collations only
    return s
```

Budget the mechanisms in order: case patterns are the only one with no collation caveat, so spend that budget on the highest-probability passwords first and fall through to diacritics/spaces only after. Keep `per_string` at the measured threshold — one attempt over re-locks that bucket.

## 4. Order the spray: breadth before depth

Coverage per identifier is capped (only the case-pattern budget is high-confidence), so iterate **password-priority across many accounts**, not exhaustive-per-account:

1. Top ~250 passwords × every candidate username.
2. Then the next tranche, re-using the same runner and state files.

Wordlist order beats size: site-specific strings (`<brand>123`, `<brand>@2026`, the vendor default host hardcoded in the SPA) → locale top-1000 → global top-100 → synthetic locale names (common surnames × numeric tails, pinyin × digits).

Username list: use the panel's own vocabulary, not just `admin` — `administrator root sa superadmin kefu kefu01 service test demo user sms smsadmin boss laoban guanliyuan system vip merchant api agent` plus the brand name itself.

### 4b. Get a real directory instead of guessing usernames (do this FIRST)

Fifteen real logins with real names beat three hundred guessed ones, and they turn the spray from a lottery into a targeted job. Before committing to a wordlist, spend ten minutes turning any enumeration signal into a directory:

- Existence oracles: lock-vs-no-lock differential, `users/{id}` 200-vs-404, "账号已被删除" style states, format-error messages.
- **Better: a relationship/list endpoint that leaks what the detail endpoint redacts.** Detail endpoints commonly null sensitive fields (`GET /users/{id}` → `loginName: ""`), while a sibling endpoint in the same resource family (friends / members / contacts / participants) returns the **complete object**. A relationship-write endpoint (`POST .../friends/add {"friendId":"<any id>"}`) often has **no authorization and no recipient consent**, so you can walk the whole ID space and then read the list.
- Worked example (opensms.xin): `friends/add` returned `添加成功` for every id — including nonexistent ones — and the follow-up `GET /friends` dumped `name` / `loginName` / `mobile` / `email` / `deptId` for all 16 accounts, including `id=1` = the administrator (`admin`, its mobile, its mailbox). Full recipe: `api-contract-mining` → `references/relationship-endpoint-field-leak.md`.
- Harvest every field, not just the login: mobiles, mailboxes, department/parent ids (feed them back as new enumerable ids), and `*ModelTimes`-style counters that identify **active** accounts worth spraying first.

### 4c. Shape the wordlist from the app's own password policy

If any config/profile endpoint discloses the password rule, generate candidates that *satisfy* it instead of dumping a generic list. Live example: the client config exposed "≥8 chars, must contain upper+lower+digit, 90-day rotation" → the accounts are necessarily carrying passwords like `Admin@123` / `Daili123456` / `<Brand>@2026`, i.e. policy-shaped weak passwords, not `123456` alone. Combine:

1. Role word × `123` / `1234` / `@123` / `@1234` / `123456` (site language, capitalised)
2. Brand word + digits, brand + `@2026`
3. Every identifier field you harvested: the person's own mobile number and its fragments, `admin<mobile>`, `<mobile>@123`
4. Locale tops (see §4) and the vendor default host name

Policy-shaped lists are short (~2k) and high-yield; rank them ahead of the generic tranche and spray them **across all discovered accounts**, breadth-first as in §4. Run the generic list afterwards — it is the fallback, not the opening move.

## 5. Make the campaign durable and the reporting honest

- **Resumable state**: one file of tested secrets per identifier, skipped on resume. **Never mark a secret tested when the response was junk/WAF HTML** — track tested vs skipped separately.
- **Egress throughput is the real ceiling — build an egress POOL, not one proxy.** A single shared proxy measured ~0.35 req/s with ~50 % junk responses, which turns a 30k-attempt list into a 24-hour job. Keep the fast/paid proxy and add N fixed Tor circuits, round-robin across all of them, and raise workers to 24: `-x socks5h://127.0.0.1:9050 --proxy-user circ<i>:x` (under IsolateSOCKSAuth a FIXED proxy-user = one stable circuit; a random one per request rebuilds the circuit every time and costs ~20 s). Same list, same target: **0.35 → ~7 req/s** after pooling. Pin a worker to a circuit for its whole batch; on failure retry on a *different* egress, never the same one back-to-back.
- Sample egress quality before a campaign (10 parallel requests, count non-JSON/`000`): a proxy can look alive on one probe and still drop half your attempts, and every dropped attempt silently shrinks real coverage.
- A `no_agent` cron watchdog (every 5 min) that restarts the runner when `pgrep` is empty and prints only on a hit keeps the campaign alive past the chat session.
- Raising the limit or growing the wordlist later **resumes** (state-skip); it does not restart. Say so, or "the list was covered" is wrong.

## Pitfalls

- **Measure the IP-key before assuming XFF is dead or alive.** Two opposite live patterns:
  - **Socket-IP key** (hardened farm panels): 13 client IP headers still 429; only real egress change helps → Tor `IsolateSOCKSAuth` / proxy pool.
  - **Client-header key** (4li.com / vinext 收号站): after ~7 fails → `429 请15分钟后再试`; one forged `X-Forwarded-For` or `CF-Connecting-IP` with a fresh public IP → immediately `401 账号或密码错误`. Budget: rotate XFF per attempt (cheap). Still obey the 10–20 weak-password stop; large lists need user OK.
  Fingerprint in ≤5 probes on a throwaway user before spraying.
- **Account-keyed lockout ≠ IP-keyed.** If messages look like `账号错误次数超过限制，请3分钟后重试` / `错误N!admin`, Tor/`IsolateSOCKSAuth` **will not help** — the counter is on the account. Switch to **≤3 attempts per window + hard sleep ≥ cooldown** (often 180–210s), then resume. Wasting exits on IP rotation is noise.
- **Size the variant space to the identifier's length.** A generator that cycles 31 case patterns on a 4-letter name repeats strings, burns a second bucket on the same raw string, and re-locks mid-run. Symptom: lock messages after a long clean stretch. This is the most common self-inflicted failure in this workflow.
- **Do not claim the aliasing assumption is validated.** With no oracle beyond lock behaviour, a null result is not proof the password is outside the list. Never report "no weak password exists" from an unvalidated run.
- **Timing enumeration: conditional, not forbidden.** Over WAF/Tor egress with a fast hash the jitter is swallowed by network noise — don't bother. On **direct egress + a slow hash (bcrypt-class)** it is decisive: take a baseline median over ≥5 probes with a random username, then 8 probes per candidate, and treat a stable ≥150 ms delta as "account exists". Worked case: `admin` 753 ms vs 429–458 ms across 24 other names, reproducible every run — that is the directory §4b asks for, and it is a CWE-208 finding in its own right. Spend this budget *before* spraying, and note that each probe consumes login rate-limit budget.
- Read the *body*, not the status code: a WAF interstitial is 200/403 and can be mistaken for a real "wrong credentials" reply. JSON body ⇒ origin, HTML/empty ⇒ junk ⇒ retry on a fresh egress.
- `-x socks5-hostname://host:port` is rejected by curl (`Unsupported proxy scheme`). The **URL form of `-x` only accepts `socks5h://` / `socks4a://`**; `socks5-hostname` exists solely as the `--socks5-hostname host:port` FLAG. And always pass `--proxy-user user:pass` **with the colon** — a colon-less value makes curl stop and prompt for a password (looks like an instant `000` / auth failure in batch runs, and it is your command, not the proxy).
- A directory leak makes the username list free — but nothing is "covered" until the runner's tested-vs-skipped counts say so. Junk/HTML responses must be counted as skipped, not tested.
- `curl -D -` mixes headers into stdout; use `-D hdr.txt -o body.txt`.
- Never report a credential as found without replaying the login cleanly on one fresh egress.

## Verification

- [ ] Lockout threshold and cooldown measured on a throwaway identifier
- [ ] Bucket key identified (raw submitted string vs normalised path) and recorded
- [ ] Variant count sized to the identifier's letter count; a long run produces **zero** lock messages
- [ ] Runner resumable + watched by cron, with tested-vs-skipped counts reported
- [ ] Any coverage claim states which alias mechanism was validated vs assumed

## Session detail

- `references/opensms-case.md` — Cloudflare-fronted SMS panel: lockout fingerprint, the variant-space bug and its fix, spray results per pass.
- `references/account-keyed-lockout.md` — when Tor does not help; 3-attempts/window + hard cooldown pattern (712win3 admin spray).

## 2026-10 极狠锁窗：15 分钟 / 实测 2-shot（zgycpd 类）
- 三级 oracle：`invalid username or password`（错密）/ `invalid authenticator code`（**密码 HIT**，缺 OTP）/ `too many login attempts; try again in 15 minutes`（锁）
- 预算：每 host 每窗 **1 密**，cool ≥16m；单线 oneshot，禁 site_dict / twin / 探针叠喷
- 阈值因后台而异：同一报告里一个后台实测 `2-shot / 16min`，另一个写「每窗口 ~8 次即封」→ **首轮先 1 发**，读冷却文案确认阈值再定 2 或 8
- 叠喷一次烧整窗；`gate_unlocked()` 类「错密探针」本身也算一次，必须删
- 记录 WINDOW 去重数，别把重复密码算进预算
- 密码 HIT 后立即落 `ADMIN_PWD_OK`，转 OTP 面；无种子就停，别继续喷
- 前置：确认锁是按账号还是按 IP（换出口是否重置）；按账号锁时 Tor 无用
