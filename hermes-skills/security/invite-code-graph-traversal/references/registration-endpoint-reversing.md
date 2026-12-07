# Registration endpoint reversing (CN member apps)

## Encrypted request / response
- Request body: AES-ECB/PKCS7 of JSON, base64; `encrypt-key` header = RSA(PKCS1_v1_5) of the AES key.
- Response: the server picks its own AES key and puts it in the response `encrypt-key` header, RSA-encrypted; the RSA private key is often hardcoded in the frontend bundle. Decrypt: RSA-decrypt header -> base64-decode -> AES-ECB-decrypt body.
- `Padding is incorrect` almost always means the key-order is wrong (header is base64-of-base64) or you decrypted with the request key instead of the server key.

## Obfuscated (non-AES) responses
- Some Go/Flutter backends return `data` = base64(random prefix + base64(JSON)). `b64decode(data)` yields printable junk and is often not 16-aligned. Do not treat it as ciphertext first: for `pre in 0..3`, `b64decode(b"A"*pre + raw + b"===")`, then `find(b'{"')` and `json.loads`. One working offset is shared by every endpoint on the platform.
- Error bodies may be plain JSON even when success bodies are wrapped; parse the raw text before assuming the decode failed.

## Captcha OCR (ddddocr)
- Normalize common confusions before submitting: `o/O→0`, `I/l→1`, `Z→2`, `S→5`, `B→8`, `g→9`. A single wrong char returns CAPTCHA_ERROR and looks exactly like a field-name problem.
- A captcha `uuid` is one-time: every attempt needs a fresh GET.

## Field names from Flutter/Go backends
- Flutter `pp.txt` usually contains the exact JSON field names; grep it before guessing. A dialing-code field is often `callingCodeId` (the row id from `/v1/calling-code`, e.g. China = "1"), not `callingCode`/`areaCode`.
- Register typically needs `password` + `confirmPassword` + `callingCodeId` + `code` + `uuid` + `inviteCode`; iterate the error `reason` string: `REGISTER_CONFIRM_PASSWORD_EMPTY` → add confirmPassword, `CALLING_CODE_EMPTY` → callingCodeId, `CAPTCHA_EMPTY`/`CAPTCHA_ERROR`, `REGISTER_ACCOUNT_INVITE_CODE_ERROR` → try low default codes.
- Go/proto backends reject type juggling: `inviteCode: 0` returns `body unmarshal proto: ... invalid value for string field`. Keep strings.
- Login rate limit is per account/exit, often 15 min (`retryAfter` 900). Rotating `X-Forwarded-For` does not help; rotate the real exit host or wait.

## Captcha
- `GET /login/getCode?username=<phone>` returns `{img: "data:image/png;base64,...", uuid}`. OCR with ddddocr (`show_ad=False`); pass `uuid` and `code` in register/login.
- OCR errors are the main failure source. Retry three or four times with a fresh captcha before concluding field names are wrong.

## Field names
- Do not guess. Parameter-diff the error messages: a message naming a missing field gives you its exact name; names are often all-lowercase (e.g. `paypassword`).
- For uploads, mine the bundle for `uni.uploadFile` or `FormData` and copy the exact multipart `name` (e.g. `avatarfile`, not `file`). A wrong field name surfaces as a generic service exception, not a validation error.

## Rate limits
- Register and login are IP+phone rate-limited. Rotate `X-Forwarded-For` per attempt, use a new phone per registration, keep 1-2s spacing.

## Bundle integrity before mining
- Verify downloaded size against `Content-Length`; Vite bundles commonly truncate mid-download. Resume with `curl -C -` until the size matches.
- A truncated bundle has no route table or API strings and will make you conclude the SPA has no endpoints. Grep the full file for `import("./index.<hash>.js")` and `assets/*.js` to recover chunk names, then fetch the specific chunk (login, member list, upload) for its API paths and crypto helpers.
- A hardcoded AES key in a login chunk is often for remember-me/localStorage, not the request body. Check the HTTP interceptor for a per-request key plus RSA header before reusing it.
- Route-level chunks may be 5-40KB wrappers that import a shared module; fetch the shared module named in the wrapper's import list to get the actual `url:"/..."` table.
