# The countdown discriminator — telling a lock fold from a fresh lock budget

Measured 2026-10 on a Chinese ops panel (Vue + Spring Boot): `gtadminops.<apex>` and
`manager.<apex>` on one origin, JSON envelope `{"code":...,"message":...,"data":null}`.

## Why `430` is not enough

The same code carries two different meanings, and the message text plus the countdown
separates them:

| response | meaning |
|---|---|
| `430 {"message":"当前IP已被临时锁定，请于29分钟后重试"}` | IP budget exhausted — **your whole test is about to be garbage** |
| `430 {"message":"账号已被临时锁定，请于30分钟后重试"}` | account/lock-key budget exhausted |
| `429` right after the `430` | second-tier throttle on the locked key; further probes are waste |
| `10002` | bad credentials **or** no such row (same code — not an oracle) |

## Step A — clear the IP dimension (one request pair)

```
POST /admin/auth/login {"username":"admin","password":"zzWrongPass123"}
  -> 430 当前IP已被临时锁定，请于29分钟后重试          # IP lock live
POST /admin/auth/login  + X-Forwarded-For: 8.8.8.8
  -> 10002 用户名或密码错误                            # real auth reached
```

If the second request still shows the IP message, the limiter is not header-keyed —
stop and rotate egress instead. Once it clears, **every subsequent probe carries a
random XFF**, otherwise the IP timer shadows the account timer and the counts lie.

## Step B — countdown comparison (the actual oracle)

All probes with a fresh `X-Forwarded-For` per request:

| submitted username | code | remaining | reading |
|---|---|---|---|
| `admin` | 430 | 24 min | base key locked |
| `Admin` | 430 | 24 min | same key → trim+lowercase canonical |
| `ADMIN` | 430 | 24 min | same key |
| `aDmin` | 430 | 24 min | same key |
| `AdmIn` | 430 | 24 min | same key |
| `admin ` (trailing space) | 430 | 24 min | same key → trailing space trimmed |
| ` admin` (leading space) | 430 | 24 min | same key |
| `administrator` | 430 | **13 min** | **different key** |
| `Administrator` | 430 | 13 min | same key as `administrator` (its own canonical form) |
| `admin.` | 10002 | — | row lookup exact — no such row |

Conclusions this buys, with zero passwords:

1. Lock key = `trim()` + `lowercase()` of the submitted string. Case/space variants buy nothing.
2. `administrator` is a **distinct lock key**, therefore a distinct row — a real second
   admin account. Its shorter countdown is just its own last-failure time.
3. `admin.` returning `10002` while `admin` is `430` proves the row lookup is binary.
   Together with (1) that is a dead variant track — kill it.

**Do not** read a differing countdown as "account exists". Locks are string-keyed and a
random name locks too (below), so the countdown only proves key distinctness.

## Step C — blind-lock check (is `430` an existence oracle?)

```
zq_random_nouser_8812 x7 with rotating XFF -> 10002 10002 10002 10002 10002 430 430
```

Locks apply to submitted strings, not to rows. **No existence oracle.** Say that out loud
instead of reporting user enumeration.

## Step D — sibling-panel shared-store check

Lock a name on panel A, then immediately probe panel B with the same name:

```
A: 5 failures -> 430 账号已被临时锁定（6 minutes）
B: 1 failure  -> 430 账号已被临时锁定（5 minutes）   # same store, no extra budget
```

Both front-ends on one origin shared one Redis. Two panels never means two budgets —
verify before you double the campaign's expected rate.

## Throughput consequence

`attempts/day = 5 x 48 x n_accounts` — adding usernames widens the (user, password) grid
but does **not** accelerate any single account: each row still advances 5 passwords per
30-minute window. With 149 passwords the floor is ~15 h per account. Plan around the
window, not around request concurrency; concurrency only decides how fast one window's
5 attempts land.

## What this cost when skipped

The IP message was first misread as an account lock, and case-variant probes were run
against a source that was IP-locked — every `430` looked like "same account, locked", which
is consistent with two opposite conclusions at once. Clearing the IP dimension first, then
comparing countdowns, resolved the whole picture in ~40 requests.
