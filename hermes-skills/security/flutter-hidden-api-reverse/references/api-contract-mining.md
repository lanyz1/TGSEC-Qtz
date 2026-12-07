# API contract mining — envelope decode, error ladder, IDOR checks

## 1. Response envelope decoder

The API's `data` field is base64 of `[random prefix][base64(JSON)]`. Decoding once gives ASCII; the inner base64 is misaligned by 0–3 chars. Brute the alignment and parse from the first `{"`:

```python
import base64, json

def decode_data(d: str):
    b = base64.b64decode(d)
    for pre in range(4):
        try:
            pt = base64.b64decode(b"A" * pre + b + b"===")
        except Exception:
            continue
        for marker in (b'{"base64"', b'{"'):
            i = pt.find(marker)
            if i >= 0:
                return json.loads(pt[i:])
    return None
```

Why it works: the app prepends a short random string before the JSON's base64, which breaks 4-char alignment. Prepending 0–3 filler chars restores it. Do **not** try AES on this field first — it is plaintext JSON, not ciphertext.

## 2. Register/login error ladder

The Go API returns `reason` codes that name the missing/invalid field. Walk the ladder instead of guessing:

| reason | meaning | fix |
|---|---|---|
| `REGISTER_CONFIRM_PASSWORD_EMPTY` | missing `confirmPassword` | send both `password` and `confirmPassword` |
| `CALLING_CODE_EMPTY` | wrong field name | send `callingCodeId` (from `GET /v1/calling-code`; China id `"1"`), not `callingCode`/`areaCode` |
| `CAPTCHA_EMPTY` | missing captcha | send `code` + `uuid` from `/v1/captcha` |
| `CAPTCHA_ERROR` | OCR wrong / expired | fetch a fresh captcha and re-OCR |
| `REGISTER_ACCOUNT_INVITE_CODE_ERROR` | invite required/invalid | try round codes `100001`, `1000001`, `888888` |
| `REGISTER_ACCOUNT_ALREADY_EXITS` | account created | success signal; the account is real |
| `LOGIN_PASSWORD_ERROR` | account exists, password wrong | username-enumeration oracle |
| `PARSING_PHONE_NUMBER_ERROR` | non-phone username | use an 11-digit Chinese mobile |
| `LOGIN_RATE_LIMITED` | ~2 tries / 15 min / host | rotate API hosts, do not hammer |

Login body: `{"username", "phone", "password", "callingCodeId"}`. The `metadata.retryAfter` is seconds.

## 3. IDOR / scope checks

For every record endpoint, send your token and append each candidate key with value `1`: `userId`, `memberId`, `id`, `uid`, `parentId`, `inviterId`, `teamUserId`. Then:

- Compare the returned object's own id (`userId`, `id`) with your account's id. **Same id = param ignored, no IDOR.**
- Empty list with `total: 0` is ambiguous — do not claim a vuln from it.
- An explicit `403 无权查看…` is a real ownership check, not a bug.
- Also try POST with a JSON body (`{"userId":1}`); a `404 page not found` means the route is GET-only, not that the param is unfiltered.

Known scoped endpoints in this family: `/v1/user`, `/v1/user-team`, `/v1/user-team-count`, `/v1/*-log`, `/v1/bank-user`, `/v1/project-order`, `/v1/user-address`, `/v1/project-contraat/{id}`.

## 4. Go/proto hardening signals

- Int params are parsed with `strconv.ParseInt` → SQLi payloads return `400 CODEC … invalid syntax` (closed).
- `orderBy`/`sort` are ignored (no dynamic ordering).
- Multipart uploads are rejected (`unregister Content-Type: multipart/form-data`); uploads are base64 JSON fields.
- Unknown routes return Go's `404 page not found` (19 bytes); nginx default 404 is 146 bytes — use the body size to tell which layer answered.
