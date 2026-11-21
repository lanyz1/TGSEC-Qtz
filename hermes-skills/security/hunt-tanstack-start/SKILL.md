---
name: hunt-tanstack-start
description: "Use on TanStack Start apps hiding APIs in /_serverFn."
version: 1.0.0
tags: [pentest, tanstack-start, server-functions, better-auth, seroval, spa, idor]
---

# TanStack Start / Server-Function Hunt

Class: an SSR/SPA React app built with **TanStack Start**. The client never calls a plain REST API — it
calls **compiled server functions** at `/_serverFn/<64hex>` with a **Seroval**-serialized payload. The
JS bundle *is* the API contract: function ids, GET/POST method, middleware, Drizzle table map and
Better Auth endpoints are all in `/assets/*.js`. Treat route guards as decoration; the server function's
middleware is the real auth boundary.

## Procedure

1. **Map the bundle before touching the host.** Pull the entry HTML and every `/assets/*.js`; chunks are
   referenced from `__vite__mapDeps` lists, so extract all `assets/[A-Za-z0-9._-]+\.js` names from the
   downloaded bundles and fetch those too. Grep for: `createServerFn`, `/_serverFn/`, `x-tsr-serverFn`,
   `createMiddleware`, `createClientRpc`, `__vite__mapDeps`, `router`, `route-`, and Drizzle tokens
   (`pgTable`, `drizzle`, `primaryKey`, `references`).
2. **Extract server-function ids and methods.** Each stub is
   `t({method:'GET'}).middleware([n]).handler(e('<64hex>'))` or `i({method:'POST'})...`. Collect every
   64-hex string per chunk; the chunk name tells you the feature (admin-users, admin-orders, cardhub,
   kyc-checkout, api-keys...). Do not guess ids — they are content hashes.
3. **Capture one real GET with args from the logged-in browser.** Any paginated list page works. Log the
   `_serverFn` request URLs and copy the exact `?payload=` encoding — that is the authoritative format for
   every function in the app. The same capture gives you response shapes and error strings.
4. **Build calls with the exact Seroval envelope.** GET:
   `/_serverFn/<id>?payload=<urlencode({"t":<value>,"o":0})>`; args wrapped as `{"data":{...}}`.
   POST: same serialization as the raw body; for no-arg functions send an **empty body**, not `{}`.
   Primitives: object `{"t":10,"i":N,"p":{"k":[...],"v":[...]}}`, string `{"t":1,"s":"..."}`,
   number `{"t":0,"s":N}`, boolean `{"t":2,"s":0|1}`. See `references/seroval-wire-format.md`.
5. **Sweep every id with a normal session and classify.** `403` = server-side role middleware (solid),
   `405` = wrong method (retry the stub's method), `404` = absent, `200` with an app-level error =
   handler reached / parameter missing, `200` with data = the bug. Put the admin-ish chunks first; do not
   trust the client redirect (`/admin` → `/dashboard`) as proof the server refuses you.
6. **Check Better Auth separately.** `/api/auth/ok` and `/api/auth/get-session` confirm the stack;
   sign-up may need a CAPTCHA header (`x-captcha-response`); `update-user` usually blocks `role` with
   `FIELD_NOT_ALLOWED`; the admin plugin (`/api/auth/admin/*`) is often 404 while the api-key plugin is on:
   `POST /api/auth/api-key/create` returns the full key once, `api-key/list` only shows `start`, and
   `referenceId` is taken from the session (client-supplied `referenceId`/`userId` is ignored or 401s).
7. **User-scoped functions need ownership tests, not role tests.** For each `200` function taking an
   `id`-style argument, probe a foreign id; record the exact refusal string (`卡片不存在或无权限`,
   `not found or not owned`). If no owned object exists, report the path as **untestable**, not as tested.
8. **Mine the Drizzle map, but do not cry secret.** Table/column names and relations are useful for
   parameter names; env vars normally appear as runtime getters (`get BETTER_AUTH_SECRET(){return g(...)}`)
   with **no values**. Only report a secret if a literal value is present.

## Reporting and pivots (operator expectation)
- **Never ask the user for an admin account or target credentials.** 2026-10 user's words: 「别在问我这种白痴的问题 我有admin 不会自己拿了吗」 — if they had one they would take it themselves. Asking converts an exhausted auth surface into homework for the user.
- When the app's auth boundary holds, pivot to the **operator estate**: the payment processor named in checkout ("Pay X, Inc."), partner/affiliate portals, the object-storage host in the bundles, a second deployment/region, sibling brands in the footer. Fingerprint each as a new target; report each result and the hard blocker (403/502/no creds/paid action) as a fact, not a request.
- Say "untestable without a purchased object" for card/account/order data, not "tested" and not "give me an account".

## Pitfalls
- **A bare `{}` POST to a no-arg function returns `500 Seroval Error (step: 3)`.** That is a parsing
  failure, not a role denial and not an RCE. Empty body reaches the handler.
- **Missing `{"data": ...}` wrapper** gives the same Seroval error. Wrap every argument object.
- **GET vs POST is per-stub.** `405 expected GET method. Got POST` is a contract answer; do not conclude
  the function is dead until you retry with the other method.
- **`403 Forbidden` is the role gate; `500` may be pre-auth body parsing.** Order matters: if `{}` returns
  500 and an empty body returns 403, the middleware is fine and your payload was wrong.
- **Client route guards are not auth.** Non-admins get redirected client-side while the server functions
  remain directly callable; conversely, a 200 on a list function can be an empty user-scoped list.
- **Do not report env getter names as leaked secrets**, and do not report an empty `{items:[],total:0}` as
  IDOR — it is a per-account empty list until you prove a foreign id returns data.
- **Rate limits exist on auth/signup.** Back-to-back signups can return `429 Too many requests`; wait out
  the window instead of treating it as a credential failure.
- **Signup Turnstile often lazy-renders only after the form is filled.** If no `challenges.cloudflare.com`
  frame exists at first paint, fill email/password, wait 2-5 s, then grid-click the site's 300×65 iframe
  checkbox (`x+20..44`, `y+26..36`, mouse down → 0.1 s → up) and poll `input[name=cf-turnstile-response]`.
  A self-rendered widget can mount but never callback on managed/invisible sitekeys; prefer the site's frame.
  Cross-ref `cloudflare-turnstile-bypass`.

## Support files
- `references/seroval-wire-format.md` — exact `payload=` examples (GET with pagination and with `cardId`),
  Seroval primitive table, error discriminators, Better Auth results, and the meiguo.app/cardhub 175-ID sweep.
