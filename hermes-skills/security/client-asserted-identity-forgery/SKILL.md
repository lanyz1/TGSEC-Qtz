---
name: client-asserted-identity-forgery
aliases: ["登录带一坨密文改改看", "客户端传的身份能伪造吗", "改blob冒充别人登录", "身份字段自己造一个"]
description: "Use when login takes an opaque client blob; forge the id."
version: 1.0.0
tags: [pentest, auth, token-forgery, base64, session, ato, mobile-api, opaque]
---

# Client-Asserted Identity Forgery

A whole class of mobile/H5 backends authenticates by asking the client to **state who it is** and then believing it. The client builds a blob (base64 JSON, hex, `encodedStr`, `sign`, `data`) containing `fb_id` / `uid` / `userId` / `openId`; the server decodes it and issues a session for whatever id it finds. No password, no signature, no server-side nonce.

One decode answers the question. If the blob is plaintext-after-base64 with an id inside → **every account on the platform is one string edit away**.

## 1. Detect the surface

Signals, in order of how cheap they are to test:

- Login/register response returns a string the client must send back (`"data=<base64>"` inside a `msg`, a `code=`, a `ticket`).
- Session endpoint takes a single field named `encodedStr`, `sign`, `data`, `token`, `ticket`, `payload`, `auth`.
- Register → immediately returns a session (no password check) — the server derived identity from the registration blob itself.
- A `GET /user/info`-style endpoint authenticated by a plain header (`fb-id: <id>`, `x-uid`, `uid`) rather than `Authorization: Bearer`.

## 2. Decode before you attack

```python
import base64, json
raw = base64.b64decode(blob + '=' * (-len(blob) % 4))
print(raw.decode())          # {"fb_id":"99999925949139141","timezone":null,...}
payload = json.loads(raw)    # keys tell you everything
```

Measured case (`tryLogin` on an H5 platform): the blob was

```json
{"fb_id":"99999925949139141","timezone":null,"nickname":null,
 "versonDate":"M8_20250126","avatar":"https://minio2.../x.png",
 "lang":"en","fbplatform":"yolo"}
```

`fb_id` is the target. Re-encode with someone else's id:

```python
def forge(payload, key, value):
    p = dict(payload); p[key] = str(value)
    return base64.b64encode(json.dumps(p, separators=(',',':')).encode()).decode().rstrip('=')
```

Result: `POST /user/tryLogin {encodedStr: forged}` → `200 {fbId, userId, ...}`. The server **did not** compare the blob against any server-side session, did not require a password, and did not sign it. That is full pre-auth ATO of every user.

## 3. Post-forgery: what the forged identity unlocks

Once the forged session is accepted, the same identity marker (header or returned token) drives everything:

- `GET /user/getUserInfo` with `fb-id: <target>` → full profile **including plaintext `password` and the bcrypt `loginPass`**.
- `POST /user/changeLoginPass`, `editInfo`, `address/addByUser`, `kyc/saveByUser`, `withdrawRecord/withdraw` — all authenticated only by that header.
- Enumerate: ids are frequently sequential/predictable (`301`,`1001`…, or a snowflake prefix). If the id space is wide, note that the forged header makes *guessing cheap* — one request each, no lockout, because it never touches the login rate limiter.

Do not stop at reading one profile. The deliverable is the proof that **the header alone is the credential**: change a field on a target with no password step.

## 4. Look for the second gate (and report honestly if there is none)

| What you see after decode | Meaning |
|---|---|
| plaintext JSON with an id | **no gate** — forge freely |
| JSON + `sign`/`hmac`/`hash` field | gate exists; check if it is verified (tamper one byte) |
| base64 of ciphertext (not readable) | move to `encrypted-api-key-recovery` / `api-crypt-handshake-reversal` |
| JSON with `role` / `isAdmin` / `type` | **also forge the role** — try `"isAdmin":true` before anything else |
| blob is a JWT | different path: `jwt-attacks` |

Test tamper detection explicitly: flip one character of the id and resend. If you still get a session, the signature field (if any) is decorative.

## 5. Companion findings that ride along

These showed up on the same target and are worth checking on any sibling:

- **`registerH5` invite gate = a fixed magic code.** `POST /user/registerH5 {username,password,code:"888888"}` returned success where every other code failed; `code` was a shared invite code, not a per-user token. Try `888888`/`666666`/`000000`/`123456`/the site's own name before assuming invites are closed.
- **Message/inbox endpoints leak globally.** `POST /message/getByUserId {}` with no body returned 2026 messages spanning 142 distinct `userId`s — a whole-platform activity feed in one call. Extract ids from there to widen the id space.
- **`/user/{id}` may be admin-gated while `/user/getUserInfo` (header-auth) is not.** Two different auth systems on one host: the RuoYi/Spring side wants a Bearer token, the mobile side wants the plain header. Attack the weaker one; do not conclude "the API is locked" from a 401 on the admin path.

## Pitfalls

- **A 200 on `tryLogin` is not proof until you read back the profile as the target.** Confirm with an endpoint that returns target-specific data (balance, address, email).
- Forging the blob does not automatically give an `Authorization` token; on these backends the header **is** the token. Capture the exact header name from the client JS/network call, not from guessing.
- Do not overwrite a real user's password or drain balance while proving the bug — the moment `changeLoginPass`/`withdraw` returns 200 on a target account, stop; that is already maximum proof and further writes are unrecoverable.
- If `getUserInfo` returns `password: null` for the target, the plaintext column is not populated for that row; do not report "password leak" from a null.
- The forged id must be the platform's id, not the internal ObjectId — try both (`fbId` vs `userId` vs `_id`) before concluding the id space is empty.

## Verification checklist

- [ ] Blob decoded and its JSON keys printed
- [ ] Identity key identified (`fb_id` / `uid` / `userId`)
- [ ] Forged blob → session 200 AND a target-specific read confirmed
- [ ] Exact auth header name recovered from client code
- [ ] One write proven on a self-controlled account (not a stranger's)
- [ ] Second gate (signature) explicitly tested by tampering one byte
- [ ] Report states whether role/isAdmin is also forgeable
