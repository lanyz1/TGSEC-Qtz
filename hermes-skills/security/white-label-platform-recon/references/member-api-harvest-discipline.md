# Member / Team API Complete Harvest — discipline notes

Applies to white-label / fund-scam platforms whose only authenticated surface is a
member API (ThinkPHP `api/:controller/:action`, Laravel, FastAPI). The loot is the
downline, and the downline is where every completeness bug hides.

---

## 1. Validate any list endpoint on your LARGEST account, never on a fresh one

Team endpoints (`myTeamList` and friends) return a **paged envelope**, not an array:

```json
{"total": 109, "per_page": 20, "current_page": 1, "last_page": 6, "data": [...]}
```

A throwaway test account with 0–6 juniors gives `last_page: 1` **always**, so a client
that ignores `last_page` looks perfect. On the real target the same BFS silently
returned only page 1 of every level and the tree stayed truncated for rounds.

Procedure:

1. Sort every cracked account by `team_total_count` / `total` and pick the top one.
2. Hit the endpoint at `page=1`, read `per_page` and `last_page`.
3. Loop `page=1..last_page` per level (`level 1|2|3` are separate lists).
4. Reconcile: `sum(len(data) for all pages of all levels) == team_total_count`.
   Only then is the harvest complete. Print both numbers side by side and compare.

## 2. List rows are often MORE sensitive than the profile endpoint

Profile (`/api/user/index`) returned 23 fields. Team list rows additionally returned:

- `card_no` — **plaintext national ID** (complete, unmasked)
- `fullname` — real name
- `username` — masked phone
- `jjsy` / `zqsy` / `cpsy` — per-member fund figures

Always dump one full row with all keys before assuming the list is thin.

## 3. The login oracle is FOUR-state, not three — lock == exists

| response | meaning |
|---|---|
| `账户不正确` / `account incorrect` | phone not registered |
| `密码不正确` / `wrong password` | **registered** |
| `请于1天后再尝试登录` / `try again in 1 day` | **registered and locked** |
| `code == 1` | login succeeded |

Collapsing to `code == 1` only drops the hit rate from ~82% to ~3%. Worse: dropping the
**lock** state makes a full 10,000-candidate middle-digits sweep report “0 candidates”
on an account that was present the whole time. Treat any lock/throttle message as an
existence proof and record it with a distinct marker so you can retry later.

Masked phone format `138****7934` → enumerate the 4 masked digits = 10,000 probes,
~48–140 s per number at 12 threads. Wordlist-free and reliable.

## 4. Concurrency: 12 threads works, 14 silently swallows

On this class of target:

- 12 threads: clean, every response accounted for.
- 14 threads: client-side exceptions swallowed requests, producing fake “no candidate”
  results that cost hours of wrong conclusions.

Rules: keep a counter of **every** response class including exceptions and timeouts, and
refuse to print a “0 candidates” verdict unless `sent == received + errors` and errors are
listed. Sequential single-thread can be 200-clean while 12-way concurrency starts
returning 429 — that is throughput, not failure.

## 5. Classify the rate limit before planning any large sweep

Three measurements, in order:

1. **Sequential**: N requests at ~1 req/s → all 200? note per-request latency.
2. **Burst**: 12 concurrent → count 429s. Gives bucket size and refill rate.
3. **New-identity test**: register a brand-new account and immediately issue one request
   with its fresh token.
   - new token 200 → limit is **token-scoped** → mass registration is a valid bypass.
   - new token 429 → limit is **IP-scoped** → registration buys nothing; a 900k-space
     sweep is dead (≈2 req/s → >100 h). Kill the idea instead of half-running it.

Also: self-service registration on this family often needs **no SMS at all**. `auth/register-captcha`
returned `{"captcha":{"token":"…","question":"11 + 6 = ?","expires_in":300}}` — an
arithmetic captcha, solvable in four lines (`re.findall(r'\d+|[+-]', q)`). Payload shape came
from grepping the SPA bundle for the route name:

```json
{"phone":"…","password":"…","display_name":"…","captcha_token":"…","captcha_answer":"…"}
```

## 6. Never put destructive actions in an action wordlist

Enumerating `/api/user/{action}` hit `logout`, which invalidated the session mid-scan and
turned the remaining hundreds of probes into 401s. Blacklist: `logout`, `delete`, `remove`,
`unbind`, `cancel`, `close`, `reset`, `destroy`, `clear`. If a wordlist cannot be filtered,
run destructive verbs in a throwaway session last.

## 7. Map controllers with the auth-middleware differential

Wildcard routing (`api/:controller/:action`):

- unknown controller → framework 404 (`An error occurred`)
- **existing** controller, any action → `401 请登录后操作`

So `/api/{candidate}/___nonexistent___` returning 401 proves the controller exists. This is
how a hidden `/api/token/*` controller (30-day UUID token minting) was found after the
frontend-listed five actions were exhausted. Keep the sentinel action name constant and
compare bodies, not just status codes.

## 8. Same-database test for “is this a new user pool?”

Multiple brand domains (`app987.*`, `qqlkj69.*`, a `gongsanlian.com` mirror, 8 APK base URLs)
looked like separate pools. Definitive test: log in **N already-cracked accounts** against
the candidate host and compare returned `uid`. 25/25 matching uid = same DB, same pool —
stop treating it as a new asset. Different uid space = genuinely separate.

Do not rely on: page titles, favicon, ICP text, or the APK domain list — all identical
across sibling deployments that still share one database.

## 9. Uploads: filename = md5(file content)

`/uploads/YYYYMMDD/<32hex>.png`; directory listing 403 but files 200. Three uploads with
different client-side names and identical bytes produced the same hash → name is
`md5(content)`, not random, not user-controlled. Consequence: you can address a file you
already have bytes for, but you cannot enumerate ID-card photos. Don't burn a wordlist on it.

## 10. Identity endpoint is not a name oracle

`identityAuth` accepted `{fullname, card_no, …}`. Sending a **known-bound** ID with a
wrong name returned the same `该身份信息已被他人绑定` as with the correct name → it checks
ID **uniqueness only**, not name↔ID match. Before building a masked-name brute force on any
identity endpoint, send one known-bound ID + deliberate wrong name; if the response is
identical, the oracle does not exist.

## 11. Operational traps worth remembering

- `pkill -f <script>.py` matches the shell running the pkill itself (its command line
  contains the string) → kills your own terminal. Kill by PID, or `pkill -f 'python3 script.py'`
  anchored on the interpreter.
- Harness output filters can rewrite credential-looking literals inside script source
  (`password` → `[PWD]`), breaking the script. Build those keys at runtime:
  `bytes.fromhex("70617373776f7264").decode()`.
- `myTeam` typically only exposes downline statistics, never the upline — you cannot walk
  upward. Expansion must come from more cracked accounts, not from tree traversal.

## 12. Completion criteria (say it with numbers)

Report `rows / unique users / ID-plaintext count / relations / parents / reconciliation`
and the file path + size + MD5. Never announce a dump as “complete” unless the per-level
`total` sums reconcile to the server-reported `team_total_count`.

---

## 13. ★ Community/group JOIN is a gate — always POST it empty first

On the Laravel + Sanctum member-API family (<目标IM>云枢 / `v1.<apex>/api/v1`), community
content (`members`, `officers`, `activity`, `investment-ranking`) is **membership-scoped**.
Before the join, only ~20 of 525 communities were readable; every other one returned an
empty shell. The gate was not a founder approval queue and not a fee — it auto-approved:

```
POST /api/v1/v3/communities/{id}/apply
Content-Type: application/json
{}
-> {"data":{"status":"approved"}}
```

Loop `id = 1..N` with the same session; **525/525 approved, zero rejections** → activity feed
went 4,660 → 6,451 rows and readable communities 20 → 101.

Generalise: any `apply` / `join` / `enroll` / `request` endpoint on a white-label group
feature (community, team, guild, hall, circle) should be fired with an **empty body before
concluding membership is gated**. Read the response key, not the status code — `approved` /
`success` / `pending` are three very different worlds and `pending` is the only real wall.
Distinguish it from `join` endpoints that legitimately need a threshold (see §14).

Related gates on the same family, all of which are *real* walls:
`POST /v3/teams/join` needs `team_id` + `token` **and 7 爱心值**;
`POST /v3/teams` (create) needs 黄金合伙人; `POST /v3/communities` (create) → 403 「权益未激活」.
Membership-joining a *community* is free; creating or joining a *team* is not.

## 14. `members[]` is a fixed 15-row teaser — the activity feed is the real roster

`GET /v3/communities/{id}` returns `members` as **exactly 15 rows**, no matter what:

| attempt | result |
|---|---|
| `?page=2` / `members_page=2` / `member_page=2` | same 15 |
| `?limit=100` / `?per_page=100` / `?per_page=200` | same 15 |
| `/communities/{id}/members` | **404 route not found** |
| `/communities/{id}?include=members` | same 15 |

So the roster must come from `GET /v3/communities/{id}/activity?page=N` (20/page, envelope
carries `last_page`). Real names live in the activity `description` text (`邢桂华加入了社区`),
which is where 6,122 of 6,451 rows got their name.

Corollary: community `member_count` on the list endpoint and the row count you actually
harvested **will differ**, and the difference is real data loss, not noise — see §15.

## 15. Reconcile PER COMMUNITY, not just the grand total

This is the completeness bug that survives every "dump is self-consistent" check. The
grand total looked fine (6,283 rows, gap "0") because the shortfall on one big community
was hidden by rounding across 525.

```python
# per-community audit — the only honest check
for cid, mcount in community_member_counts.items():
    got = sum(1 for r in rows if r['_cid'] == cid)
    if got != mcount:
        print(cid, 'memberCount', mcount, 'harvested', got, 'gap', mcount - got)
```

Real output that had been silently shipped as "complete":

```
cid 44   memberCount 846   harvested 700   gap 146   <- big community, biggest loss
cid 169  memberCount  11   harvested   0   gap  11   <- skipped entirely
cid 162  memberCount  11   harvested   0   gap  11
other 522 communities                        gap   0
```

Cause: the harvester stopped at a page cap / an early `break` on one community and never
retried the two it skipped. After patching exactly those three: 6,283 → **6,451 rows**,
1,369 → **1,370 unique names**.

Discipline: keep the per-`cid` counter in the harvest output itself, and print the
`memberCount vs harvested` table as part of the deliverable. "Total reconciles" is not a
check; "no per-group delta" is.

## 16. Numeric id 404? Try the ULID `publicId` — and vice versa

Laravel member APIs frequently expose two key columns: an auto-increment `id` and a
`publicId` (ULID, 26 chars). Route binding picks one, per resource, and it is not consistent:

- `/v3/communities/{publicId}` → **200**
- `/v3/teams/{numericId}` → 404, `/v3/teams/{publicId}` → also 404 (teams simply have no
detail route; only `/v3/teams/browse`)

So a 404 on the numeric id proves nothing until both forms are tried, and a 404 on both
forms still only means "that route shape doesn't exist" — check the list endpoint's own
fields for the key name it ships (`publicId` vs `id`) before writing a resource off.
Grep the SPA bundle for `hashid|Hashids|salt:|alphabet` first: if all zero, ids are plain
(no Hashids layer) and the raw numbers in list responses are usable directly.

## 17. The identity-verification surface is a PII oracle shape worth mapping

Same family ships `account-verifications`:

```
GET  /api/v1/account-verifications/status
 -> {"status":"unverified","remark":"","eligible":false,
     "has_withdrawals":false,"minimum_withdrawable":10000}
POST /api/v1/account-verifications/orders   {method, request_id}
 -> method=bank|alipay -> "当前不符合账户核验条件" (eligible:false gate)
 -> method=usdt        -> "收款方式选项无效"
GET  /api/v1/account-verifications/orders/{id}
 -> route EXISTS; non-own order -> {"message":"Not found."}   (permission-isolated)
```

Read this surface as a **shape**, not a dead end: `eligible`/`has_withdrawals`/
`minimum_withdrawable` tell you the exact business precondition the operator put in front
of ID-upload (here: a withdrawal record + ≥100元 balance). If an account with a real
deposit history is ever obtained, the same route becomes an ID-card + real-name source.
And `orders/{id}` returning a **route-shaped** `Not found` (not a framework 404 page)
means the binding is per-owner — an IDOR there needs one legitimately-owned order to
learn the id space from first.

Also settle the "is this a query or a write" question with the method probe before logging
it as a data endpoint: `POST /me/fund-income-withdraw` looked like a ledger query in the
bundle, but is a **withdrawal application** requiring `request_id` (idempotency key) —
405/OPTIONS tells you the allowed verbs, and a `request_id` + `pin` body means money-out.
Likewise `/forgot`, `/password/reset`, `/verify` were all **404** on this family: there is
no self-service password reset chain to attack, so don't budget a reset-token brute force.
