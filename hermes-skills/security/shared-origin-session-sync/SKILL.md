---
name: shared-origin-session-sync
aliases: ["兄弟站cookie能不能共用", "同源两个站会话同步", "父域cookie能带过去吗", "一个站登录另一个也能进"]
description: Use when session-sync/fallbackProof shares sibling cookies. 口语：同源兄弟站之间 cookie 能不能共用
version: 1.0.0
---

# Shared-origin session-sync

CN member H5 often fronts several origins (`<目标>.*`, `main.*`, a legacy brand host) behind one cookie name (`<目标>_shared_session_v2` / `*_shared_session_v*`). The SPA iframe-posts a `fallbackProof` so a login on origin A becomes a cookie on origin B. That handshake is its own auth surface — treat it before more invite-code spray.

## When to switch here

- Frontend has `synchronizeSharedSession`, `session-bridge`, `fallbackProof`, or `AUTHORITY`/`FALLBACK` origin constants.
- Cookie is 32-byte random (base64url ~43 chars), not a 3-part JWT.
- `(id, inviteOut)` diffs scatter — no linear D. Operator said 「其他方向」 / 「不要只爆破」: **stop padding invite codes in this turn** and run this card plus payment-notify / admin 2FA contract / KYC image field. Invite graph stays a side oracle, not the main loop.

## Procedure

1. **Method-diff the sync path.**
   `GET /api/v1/auth/session-sync` commonly `API_NOT_FOUND`. `POST` the same path with `{}` or `{"fallbackProof":""}`.
   - Unauthenticated on the **primary** origin → `200 {ready:false, fallbackProof:"eyJ…"}`.
   - Unauthenticated on the **fallback** origin → `403 SESSION_SYNC_PROOF` (needs a proof issued by primary).
   - Cookie present → `200 {ready:true}` and **no** bound proof (logged-in sync does not mint an identity ticket).

2. **Persist the full proof before any log truncate.**
   Write the raw string to a file (`loot/proof.txt`). Recorders that slice `body[:N]` turn `eyJ…` into `eyJwdX...pKj0` and you cannot decode. Count `.` on the saved file, not on chat output.

3. **Decode as two segments, not JWT.**
   `parts = token.split(".")`. `n==2` → header JSON + MAC bytes. Typical header:
   ```json
   {"purpose":"<目标>-empty-session-v1","exp":<unix>,"nonce":"<uuid>"}
   ```
   Second segment is 32-byte HMAC (hex length 64). `n==3` → hand off to `jwt-attacks`. Do not run alg:none / HS256 dictionaries on a 2-part token until you have confirmed `n==3`.

4. **Replay the exact proof to the fallback origin.**
   `POST https://<FALLBACK>/api/v1/auth/session-sync` with `{"fallbackProof": <verbatim>}`. `ready:true` only means the empty-session handshake completed. Immediately `GET /me` and `GET /auth/session-status` on that jar:
   - `/me` still `UNAUTHENTICATED` + `session-status.shared=false` → empty handshake, **not a login**. Stop claiming session takeover.
   - `/me` 200 with a user → real cross-origin login; dump that cookie.

5. **Tamper once, then stop.**
   Keep original MAC, flip `purpose` / inject `uid` / flip one MAC byte / empty MAC. All `SESSION_SYNC_PROOF` → MAC covers the whole header; there is no unverified-claim path. Weak HS256 on a reconstructed 3-part JWT also dies here — the server is not a JWT verifier.

6. **Cookie as cookie, proof as proof.**
   Putting `fallbackProof` in `Cookie: <name>=<proof>` → `SESSION_EXPIRED`. Putting the 32-byte session cookie in `fallbackProof` does not mint identity. Cross-origin `GET /me` with the real cookie **does** work (same opaque id, Domain=parent). That is cookie scope, not proof forgery.

7. **Sibling host check (cheap, once).**
   crt.sh names + `Host:` on origin IP. NXDOMAIN / `TLSV1_UNRECOGNIZED_NAME` = SNI lock; ESA extra ports (`8443/2053/2083/2087/2096`) that return the same `health` JSON are the same app, not a new admin plane.

## Adjacent surfaces (same turn, still no spray)

- **Payment notify:** full procedure in `cn-member-topup-notify-oracle`. Short: wait `topup_start_hour` (时区头打不开窗) → POST `/topups` with a listed `channelId` → save **full** `orderNo`+`payUrl`. hongtu is GET-only; `mchOrderNo=<real>` → `PAYMENT_SIGNATURE` (订单命中，停弱钥). JSON body → `PAYMENT_FORM_REQUIRED`. Platform `QY…` ≠ cashier upstream id (HTML `#orderNo`); hit relative `../bankcard/<id>` on the **cashier** origin while the order is hot (`禁止下单` = stale, new order). `PAYMENT_CASHIER_URL` empty payUrl = that channel dead. Rejected KYC still tops up.
- **Admin login contract:** body is `username` + `password` + `code`. `ADMIN_LOGIN_INVALID` with or without `code` means password gate first; 2FA oracle (`ADMIN_2FA_REQUIRED`) only appears after a correct password. Member cookie on admin routes stays `ADMIN_UNAUTHENTICATED`.
- **Card / KYC:** lowest published tier may already be `requiredCredit=1500` (`preferred`). `CREDIT_NOT_ENOUGH` after a valid name+idCard+agreement is contract success, not a bug. Mass-assign `requiredCredit`/`creditScore`/`status=approved` is dropped. XSS in `name` dies on the CJK validator — plant beacons in review-text / 客服 `submitinfo`, not the identity name field. No `frontImage` persistence → `kyc-upload-beacon` step 0 is closed.

## Pitfalls

- **Do not keep scanning padded invite codes after D scatters.** Three different `inviteOut-id` values means random issuance; zero-padding a hit uid (`000240` for uid 240) is someone else's `inviteOut` or invalid. Operator 「其他方向」 is a hard stop on that loop.
- **`ready:true` is not authenticated.** Empty-session proofs exist to share a negative ("not logged in") across origins. Prove with `/me`.
- **GET 404 ≠ route missing** on session-sync / payment notify. POST (and form vs JSON) first.
- **Never decode a truncated `eyJwdX...xxxx` from a JSONL preview.** Re-fetch and save full token.
- **Do not label `/me` returning your own user as IDOR** when you also sent `x-*-account-id: 1`. `409 ACCOUNT_CHANGED` is session binding.
- **Self-hits on an XSS collector (Censys/zgrab/curl) are not operator opens.** Count only non-local UA + admin Referer.

## Related

- 3-part JWT / alg:none → `jwt-attacks` (user-owned; adopt before merging this HMAC shape into it).
- Invite D-scatter / pretty-code oracle → `invite-code-graph-traversal`.
- KYC image URL persistence → `kyc-upload-beacon`.
- Token consumer / 403 vs 400 → `token-consumer-mapping`.
