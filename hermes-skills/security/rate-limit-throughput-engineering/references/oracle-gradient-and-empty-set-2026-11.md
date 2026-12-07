# Red-packet code oracle: gradient triage, business-state pre-check, empty-set delivery (2026-11)

Target: a Chinese white-label "fortune" membership app (`/api/user/canhuikl`, `/api/user/klredpacket`,
param `kouling`), origin reachable directly by IP with a `--resolve` override, no WAF on the API path.

## 1. Oracle gradient

| Endpoint | Input | Response | Verdict |
|---|---|---|---|
| `/api/user/canhuikl` | `""` | `{"code":0,"msg":"请输入口令！"}` | graded |
| | `"0000"` | `{"code":0,"msg":"口令不存在！"}` | graded |
| | hit (never observed) | would be `code:1` + payload | — |
| `/api/user/klredpacket` | anything non-empty | `{"code":0,"msg":"该口令已过期"}` | **degenerate** |

`klredpacket` returned the identical body for 2 000-char bodies, arrays, objects, booleans, and SQLi
payloads — it never reveals existence, so it cannot be enumerated; only `canhuikl` was used.

Auth shape: token accepted **only** as a JSON body field `token`; in a header every call returns
`{"code":3,"msg":"请登录"}`.

## 2. Business-state pre-check (the cheapest win of the whole engagement)

Anonymous `POST /api/index/meeting` returned the meeting table:

```json
{"id":211,"docdate":"2026-11-01 18:20:00","koulin":"","type":2,"zhuchi":"唐建国"}
{"id":212,"docdate":"2026-11-02 18:20:00","koulin":"","type":1,"zhuchi":"唐建国"}
```

`koulin` empty on every row (including the previous day's finished meeting), `hongbaototal=0`,
`hongbaosend=0` ⇒ the valid-code set was empty; any sweep was guaranteed zero. Code is published at the
18:20 (Beijing) session, so the retry is a timed re-run of the same one-liner after 18:25.

## 3. Sweep numbers (kept for pricing future runs)

- Space covered: 4-digit `0000–9999`, 4-digit no-pad `1–9999`, 5-digit, 6-digit `000000–999999` —
  **1,120,200 distinct** candidates, **1,638,565** requests, ~80 min wall clock.
- Throughput: **282 QPS** at 50 threads / 161–650 ms per request. Zero `429`, zero `403`, zero bans.
- Errors: 1× `IncompleteRead`, 1× transient `HTTP 500` (replay returned `口令不存在`).
- Same host, same window: the login handler was returning `429 操作过于频繁` on another route ⇒ throttling
  is **per-endpoint**, not global; the code endpoint had none.
- Endpoint `500`s that are unconditional after auth (`/api/user/level`) do not recover under parameter fuzz —
  the handler crashes before reading params, so the contract is not recoverable externally.

## 4. The predicate bug that manufactured a false zero

Phone-existence scan used `'已经注册' in msg`. Server text is `手机号**已经被注册**` → predicate never fired,
20 000 probes reported `reg=0`. Fixed to `'已经被注册'`; same range still ≈0 registered, so the range was
empty for real — but the lesson costs nothing to apply and would have hidden a real hit: **assert the predicate
against a known positive before the loop**, and print hits as they land.

## 5. Deliverable shape used

Coverage table (per length class ✓/✗ + reason), structural-zero evidence (meeting table + `levels: []` +
`hongbaototal: 0`), the single unfalsifiable assumption (API returns `koulin: ""` rather than omitting the
field — if the backend blanks it for non-admins the inference fails), and the timed retry command.
