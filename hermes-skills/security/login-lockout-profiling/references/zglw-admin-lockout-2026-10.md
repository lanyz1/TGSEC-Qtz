# Measured case: Chinese operations admin panel (2026-10)

Target shape: Spring Boot + Vue/Vite admin SPA at `gtadminops.<brand>-ops.top`, login `POST /admin/auth/login`
body `{username,password,loginType}`, token subsequently sent as `Authorization: Bearer <accessToken>` (localStorage key `accessToken`).

## Error-code dictionary (confirmed by probe)

| code | message | meaning |
|---|---|---|
| 10002 | 用户名或密码错误 | bad credentials |
| 4001 | (TOTP prompt) | password correct, Google Authenticator needed |
| 10014 | IP 不在白名单 | account has an IP allowlist |
| 430 | 账号已被临时锁定，请于N分钟后重试 | account lock, N = remaining minutes |
| 429 | 账号登录尝试过于频繁 | rate limit |

`loginType` accepted and ignored for every value tried (admin/agent/kefu/…). Sending the platform's *app* phone + app password to this endpoint → `10002`: the admin table and the app user table are not shared.

## Lock policy (measured)

- **Account**: 5 attempts / 30 min per **normalized username**; 6th → 430. Lock duration 30 min, message carries remaining minutes (watch it climb when another process keeps failing → the window restarts on each failure).
- **IP**: 5 attempts / 30 min; message distinguishes it ("当前IP已被临时锁定"). Fully bypassed by `X-Forwarded-For` + `X-Real-IP` + `X-Client-IP` with random values.
- **Nonexistent usernames lock identically** → no existence oracle.
- Timing is flat (~0.25s both for real and fake users; first attempt after idle ~0.64s) → no timing oracle either.

## Lock-key normalization results

| variant | result | conclusion |
|---|---|---|
| `AdMiN`, `aDmIn` | 430 (inherits) | key is lowercased |
| `admin `, `admin  `, `admin\t`, `\x0b`, leading+trailing | 430 (inherits) | key is trimmed |
| `admin\u3000` | independent key (10002) | not trimmed — but also does not match the row |
| `ádmin`, `admín` | independent keys (10002) | independent, match unproven |

Sibling collation test (same operator family, ThinkPHP/FastAdmin mall, credentials held): `CESHI` logged in, `cèshi` did not → **case-insensitive, accent-sensitive**. Conclusion drawn: do not assume `utf8mb4_0900_ai_ci`; the accent-variant multiplier was abandoned in favour of case-limited keys.

Net result: the multiplier did **not** work here (trim+lowercase collapses case/space variants), so throughput stayed at 240 guesses/day/account.

## Campaign configuration actually used

- 255 candidate usernames (role words, brand words, pinyin names, ops handles, numeric variants).
- 7,916 passwords: 136 brand/operator-targeted (vendor tokens + operator identity strings + years) interleaved 3:2 with a local-language top-N list.
- 5 passwords per username per window, window 1860s, state in JSON, `HITS.json` on `200`/`4001`.
- Post-auth extractor written beforehand: user page → user detail → identity → bank-card number → export endpoints.

## Adjacent findings from the same engagement (worth re-using)

- **SPA baseURL trap**: 201 admin API paths were mined from lazy chunks as `url:"/user/page"`. Probing them bare returned `200 text/html` (SPA fallback) which reads as "endpoint alive". With the `/admin` prefix they return the JSON envelope; without a token → `400 未登录`.
- **Object-level authz proof**: replaying 10 object endpoints × 19 ids (1…50000) produced byte-identical response bodies for every id — identity comes from the JWT, so BOLA is disproven by **response-hash equality**, not by status code.
- **Legacy prefix on the same vhost**: `GET /api/index/*` returns `{"code":400,"message":"未登录"}` — a *separate token space* (the app JWT is rejected as invalid). `POST` → 500 (body-decrypt filter), and a handshake obtained from the app vhost is not accepted there (sessions not shared across vhosts even though both resolve to one IP). Open lead, unresolved.
- **Vhost enumeration**: the origin answered every `Host:` with the same SPA, i.e. it is the default server — vhost fuzzing is useless there; DNS is the only gate.
- **Object storage**: public-read bucket with listing denied — observed keys `kyc/YYYYMMDD/<32-hex>.png` are not derivable, and 1,832 guessed backup/db keys returned nothing. Readable ≠ enumerable.
