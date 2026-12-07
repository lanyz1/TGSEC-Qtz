# Laravel debug pages, Ignition, and error-body oracles

## 1. Confirm both preconditions in one request

`GET /_ignition/health-check` → `{"can_execute_commands":true}` proves **Ignition is installed** and **APP_DEBUG is on**: the endpoint only answers when debug-enabled Ignition is mounted. This is the CVE-2021-3129 precondition, not the exploit — never report it as RCE.

## 2. The execute-solution local-IP gate

`POST /_ignition/execute-solution` with a solution body:

- Send `X-Requested-With: XMLHttpRequest` (and/or `Accept: application/json`) so the refusal comes back as JSON naming the reason, e.g. `"Solutions can only be executed by requests from a local IP address..."`.
- Patched Ignition compares the **real remote address**, not header-derived values: `X-Forwarded-For: 127.0.0.1`, `X-Real-IP`, `Forwarded: for=127.0.0.1`, `CF-Connecting-IP`, `X-Originating-IP` all fail identically. Do not spend rounds on header-spoof variants.
- The one real bypass is making the request originate **from the host itself** — an SSRF/RewriteRule-proxy primitive on the same or a sibling vhost, an internal-only proxy hop, or a server-side fetch you control. No server-side-request primitive ⇒ the RCE leg is closed even though the health-check said `true`.

Decision rule: health-check `true` + remote-only gate + no SSRF primitive = record the RCE leg as blocked with the reason, then keep working the oracles below. Do not restate the precondition as a vulnerability.

## 3. Debug error pages are a middleware / route oracle

With APP_DEBUG on, Laravel returns the exception page for 404/500s, leaking:

- the middleware stack with class + file:line — e.g. `App\Http\Middleware\CheckPanelAccessMiddleware:16` calling `abort(401)`, which names the gate on a panel you have not reached yet;
- controller namespaces, route-file paths, framework version, and which middleware apply to the URL you hit;
- on validation failure, the exact request field names.

Trigger it deliberately (unknown path, malformed body, wrong Content-Type) rather than waiting for luck.

## 4. HTML errors → JSON oracle

`X-Requested-With: XMLHttpRequest` or `Accept: application/json` flips the error body to JSON. Two uses:

- **Field map:** validation errors enumerate required fields and types, so the request schema can be built without docs.
- **Account oracle:** `These credentials do not match our records` (Laravel `Auth::attempt` failure) versus an app-specific message such as "the administrator has not opened your access yet" distinguishes a wrong password from an existing-but-unapproved account. Read this before any credential work; it also tells you whether registration alone can ever open the panel.

## 5. Session cookies are encrypted — no client-side forgery

The Laravel session cookie value is encrypted and MACed with APP_KEY. You cannot edit a role/approval flag into it, so a panel behind `Authenticate` or a custom `abort(401)` middleware is not bypassed by cookie tampering. Levers that actually move the flag: leak APP_KEY (`.env`, debug page, backup, git history), find the server-side approval/invite flow, or reach an internal-only page via SSRF.

## 6. `:6001` + Laravel Echo ⇒ beyondcode/laravel-websockets

Tells in the front-end bundle: `new WebSocket(...)`, `/broadcasting/auth`, `/xhr_streaming`, an `Echo`/`Pusher` config block with `wsHost`/`wsPort`/`wsKey`. A Ratchet-style 404 on the root path is expected — the real path is `/app/<key>` plus a signed `broadcasting/auth`. The app key is required (read it from the bundle) but is **not** a bypass by itself; `/laravel-websockets` is an admin UI behind the same auth.
