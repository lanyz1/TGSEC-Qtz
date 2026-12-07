# TanStack Start Seroval wire format (and meiguo.app/cardhub case)

## Server-function stubs

```js
t({method:`GET`}).middleware([n]).handler(e(`d8392732dc3e90c2fc095c13567924cfe1fd2af361aadd026ae49ce7d956605d`)),
t({method:`POST`}).middleware([n]).handler(e(`c497fb3563b4fdad405af1e201b1e5b51f99b6691967f9fa22f4e86c0dfb2ad1`))
```

Collect every `\b[a-f0-9]{64}\b` from the chunks, label by chunk filename, keep the `method`.

## GET with args

`GET /_serverFn/<id>?payload=<urlencode(JSON)>`

Envelope: `{"t":<serialized-value>,"o":0}`. Args are wrapped `{"data": <serialized-object>}`.

Real capture for `{data:{status:1,page:1,limit:20}}`:

```json
{"t":{"t":10,"i":0,"p":{"k":["data"],"v":[{"t":10,"i":1,"p":{"k":["status","page","limit"],"v":[{"t":2,"s":1},{"t":0,"s":1},{"t":0,"s":20}]}}]}},"o":0}
```

For `{data:{cardId:"1"}}`:

```json
{"t":{"t":10,"i":0,"p":{"k":["data"],"v":[{"t":10,"i":1,"p":{"k":["cardId"],"v":[{"t":1,"s":"1"}]}}]}},"o":0}
```

## Seroval primitive table (observed)

- object: `{"t":10,"i":N,"p":{"k":["key",...],"v":[<value>,...]}}`
- string: `{"t":1,"s":"..."}`
- number: `{"t":0,"s":123}`
- boolean: `{"t":2,"s":0|1}`
- `i` = reference id (root 0, nested 1+); `o:0` on the envelope.

## POST

`POST /_serverFn/<id>` with `x-tsr-serverFn: true`, `accept: application/x-ndjson, application/json`;
body = the same Seroval serialization. No-arg function → empty body.

## Error discriminators

- `500 ... Seroval Error (step: 3)` → malformed payload / missing `data` wrapper.
- `405 expected GET method. Got POST` (or reverse) → wrong method per stub.
- `403 Forbidden` with a `$TSR/Error` JSON body → server-side role middleware; real gate.
- `200` with app error (e.g. `Cannot destructure property 'cardId'`) → handler reached, parameter missing.

## meiguo.app/cardhub sweep (2026-10)

- 175 admin-chunk ids with a normal user session: **95×403, 72×405, 8×200**.
- The 8×200 were user-scoped/param-missing: cardhub `{items:[],total:0}`, kyc-checkout
  `{items:[],total:0,page:1,limit:20}`, `cardId` functions `卡片不存在`, `accountId` function `false`.
- `adminusers` POST with empty body → `403 Forbidden` (role gate solid).
- `/admin/*` client-redirects to `/dashboard/cards/list`; the server function is the real boundary.

## Better Auth 1.7.10 results

- `GET /api/auth/ok` → `{"ok":true}`; `GET /api/auth/get-session` → session + user (`role:"user"`).
  `GET /api/auth/session` → 404; use `get-session`.
- `POST /api/auth/sign-up/email` needs the Turnstile token in `x-captcha-response`; missing →
  `400 {"message":"Missing CAPTCHA response","code":"MISSING_RESPONSE"}`.
- `POST /api/auth/update-user` with `role` → `400 FIELD_NOT_ALLOWED`; `emailVerified` also protected.
- `/api/auth/admin/*` (list-users/set-role/create-user) → 404 (admin plugin not enabled).
- `POST /api/auth/api-key/create {"name":"x"}` → 200 with full `key` (`mg_...`); `api-key/list` only shows
  `start`. Client `referenceId:"1"` is ignored (server uses the session user); body `userId` →
  `401 UNAUTHORIZED_SESSION`; `permissions` must be an array.

## API-key-scoped business API

- `GET /api/v1/accounts` with `x-api-key` → own accounts only.
- `GET /api/v1/emails?email=<other>` → `404 该邮箱不存在或不属于当前 API Key 的账号`; same for
  `PUT /api/v1/forwarding`. Ownership enforced — not IDOR.

## Client bundle leakage pattern

Drizzle schema is often bundled (`cardhub_account`, `cardhub_card`, `cardhub_transaction`, `pgTable`,
`references`). Env vars appear as getters (`get BETTER_AUTH_SECRET(){return g("BETTER_AUTH_SECRET")}`) —
**names only**. Confirm literal values before reporting a secret leak.
