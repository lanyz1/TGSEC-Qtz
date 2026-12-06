---
name: flutter-hidden-api-reverse
aliases: ["包里翻不到真接口", "抓包只有壳的请求", "真接口藏哪了", "App真实域名怎么找"]
description: "Use when a Flutter APK hides its real API."
---

# Flutter hidden-API reverse

Flutter apps in this family ship `libapp.so` with a dead or placeholder API domain (`api.<random>.cn`). The live bases are **AES-encrypted in a remote config** fetched from three mirror URLs (COS / S3 / Gitee raw). Blutter's `pp.txt` exposes the key/iv, and the API contract is recoverable from the same binary.

## Procedure

1. **Unpack**: `unzip app.apk 'lib/arm64-v8a/*' 'assets/*' -d libs`. Flutter apps have `lib/*/libapp.so` + `libflutter.so`; Dart strings live in `libapp.so`.
2. **Find the config mirrors**: `strings -n 8 libs/lib/arm64-v8a/libapp.so | grep -aoE 'https?://[^" ]+'` — three URLs ending in the same `<md5>.js`. Fetch one; the body is base64 of 96 bytes (AES-CBC, 6 blocks).
3. **Blutter**: `python3 blutter.py <dir containing libapp.so and libflutter.so> <outdir>`. The CLI takes **two positional dirs** — no `--arch`, no `-o`. First run builds the Dart VM (~5–10 min). Output `pp.txt` (all strings/objects), `objs.txt`, `blutter_frida.js`.
4. **Recover key/iv**: in `pp.txt`, grep around `AES/`, `cbc`, `PKCS7`, `_key1`, and the config URL. The key/iv are 16-char alnum strings adjacent to each other. Example for the 云上诚通/ysct family: key `yrrVvbxH5X4wAeeR`, iv `488n3RaiXxsn3rUU` — always re-read `pp.txt`, builds rotate.
5. **Decrypt**: `AES.new(key, AES.MODE_CBC, iv).decrypt(base64.b64decode(remote_js))`, unpad PKCS7. Plaintext is a comma-separated list of API bases. Probe `/v1/ping` on each; live hosts answer `{"code":200,...,"data":{"status":"ok"}}`.
6. **Decode responses** (critical): the envelope's `data` is **base64 of [random prefix + base64(JSON)]**. `base64.b64decode(data)` yields ASCII; try `pre` 0..3 by prepending `b"A"*pre`, base64-decode again, then find `b'{"base64"'` or `b'{"'` and `json.loads` from that offset. Full decoder in `references/api-contract-mining.md`.
7. **Register**: GET `/v1/captcha`, decode it the same way, OCR the PNG. Body: `username, phone, password, confirmPassword, callingCodeId, code, uuid, inviteCode`. `callingCodeId` comes from `GET /v1/calling-code` (China = `"1"`, not `"86"`). Read the error ladder to fill fields — see reference.
8. **Map the contract**: `strings libapp.so | grep -aoE '/v1/[a-z0-9/-]+'` gives the app's paths; fuzz `/v1/FUZZ` for the rest. Test every record endpoint with `userId`/`memberId`/`parentId` and compare the returned id to your own — this family ignores those params (token-scoped), so confirm before claiming IDOR.
9. **Auth**: JWT is RS256 (`alg:none` rejected); register mass-assignment (`type`/`uType`/`level`) is ignored; identity headers (`X-User-Id`, `X-Member-Id`, `X-Forwarded-User`, …) are ignored.

## Pitfalls

- **Blutter CLI**: `blutter.py indir outdir` only. `--arch`/`-o` are unrecognized and waste a run.
- **ddddocr digit mapping**: the captcha is 4 digits; OCR confuses `o/O→0`, `I/l→1`, `S→5`, `B→8`, `Z→2`, `g→9`. Apply `str.translate` to digits. Wrong OCR surfaces as `CAPTCHA_ERROR`; a missing field as `*_EMPTY`.
- **Field names come from errors**: `CALLING_CODE_EMPTY` means the field is `callingCodeId`, not `callingCode`/`areaCode`. Guessing field names burns rate-limit budget (login is ~2 tries per 15 min per host).
- **Invite code is required**: empty string → `REGISTER_ACCOUNT_INVITE_CODE_ERROR`; this family's default is round-number `100001` (also try `1000001`, `888888`). Success returns a token directly; re-register then returns `REGISTER_ACCOUNT_ALREADY_EXITS`.
- **Response envelope**: do not AES-decrypt `data` first — it is plaintext JSON with a random prefix and a 0–3 char base64 misalignment. Brute the alignment before assuming encryption.
- **Member API is scoped**: `/v1/user`, `/v1/user-team`, `/v1/*-log`, `/v1/bank-user`, `/v1/project-order` ignore `userId`/`memberId`/`parentId`; `/v1/project-contraat/{id}` returns `403 无权查看该项目订单合同`. Do not report IDOR without the returned id differing from your own.
- **Admin is usually not a public subdomain**: a 20k `dnsx` sweep + CT + vhost + port scan on the known hosts found only `api`/`web`; the admin/DB is internal. State this once and move to another vector — do not spend the session on DNS brute.

## Operating rules (this user)

- "继续深挖" / "不要停下来" / "自己想办法" = **run another concrete test now**. Never end a turn with a wall narrative or by asking for the admin domain; the user treats that as failure.
- Report the artifact first (file path, count, response), then one short line. No long status essays.
- If a vector is closed, say it in one clause and immediately name and run the next vector. Keep the account/API capabilities alive for the next session.
