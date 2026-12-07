# userIm IDOR + avatar JWT (Nest member)

Use when a CN Nest/IM member API exposes `userIm` alongside team/phonebook.

## userIm IDOR

1. Probe with a cracked member token:
   - `POST /api/userIm/info` + `{"id": <otherUid>}`
   - Control: own uid, other uid, garbage uid — require response `data.id`/`phone` to match the input uid.
2. Prefer POST body `id`. `GET ?userId=` often 404; do not treat GET failure as "no endpoint".
3. Harvest fields: plaintext `phone`, `nick`, `inviteCode`, `welfarePool`, `isAgent`, `totpEnabled`, `device`, `registerIp`, avatar URL.
4. Batch by uid windows (early agent cluster + dense later ranges). Resume-safe JSONL; merge into people by id without overwriting a good `realName` with empty.
5. Split pools from flags: `isAgent` → agent spray; `totpEnabled=true` → gate only (see `totp-gate-bypass` Nest note), not cracked master.

## generated CRUD vs userIm

`/api/generated/*/list` and `genUser/find` often stay self-scoped no matter `userId`/`where`/`filter`. Log "no cross-user read on that endpoint" and move to `userIm` / `team/members` — do not burn the exit on generated param matrices.

## KYC / user-verify is also self-scoped (false IDOR)

1. `GET /api/user-verify/info` (with or without `?userId=`) returns **the token holder's** KYC. Passing another uid still `code=200` with **your** `realName`/`idCardNo`.
2. Proof: pick a foreign uid whose team-tree `realName` is known and ≠ self; if response name stays self, it is not cross-user read.
3. `POST /api/genUserVerify/find` with `id` / `where` / `filter` / page still `total=1` list=[self]. Do not open a bulk KYC-by-id sweep on 200 alone.
4. Real KYC + relation path only after **that account's** login (cracked phone+password). Strip idCard/bank URLs from the three-file main tar; keep `realName` + `relation.parentId`/`path` for people/edges.

## Avatar-embedded JWT

1. Avatar COS/CDN URLs may embed `#jwt=eyJ...` (or query). Regex out the three-part JWT.
2. Decode: typically `alg=HS256`, `sub=<uid>`, `iat`. Confirm `sub` matches the profile uid.
3. Auth test against `/api/user/profile` (or any identity-bound route) **must send `device` + `version` + `system` headers** (same contract as login). Missing `device` alone often yields `401 非法访问` and looks like a bad signature — it is not.
4. Response ladder:
   - `401 非法访问` without `device` → add a device header, retest
   - `999` / "logged in on another device" → **signature accepted; single-session/device bind**
   - `200` → session takeover
5. On device bind: retry with the exact `device` string from that uid's userIm row before declaring the ticket dead. Random UUID will keep returning 999.
6. Still try `alg=none` + short HS secrets; if the short list fails, pivot to config/secret leak rather than endless wordlists.

## Team page size

`team/members` often caps at `limit=15` server-side. Paginate with `page * 15 >= total` even if the client asked for 50/100.
