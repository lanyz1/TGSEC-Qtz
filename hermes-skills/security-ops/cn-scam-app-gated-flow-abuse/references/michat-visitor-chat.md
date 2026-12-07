# MICHAT visitor chat recon

MICHAT is a Chinese hosted chat SaaS used as the "customer service" front for many scam apps. The tenant id (`cptid`) is in the page's `chatlink.html` loader; the tenant account belongs to the target, the SaaS does not — do not attack the provider.

## Loader and JS

- `GET https://<chat-host>/Web/js/loader.js`; the file is obfuscated with `\uXXXX` escapes. Decode and grep for `/js/`:
  `re.sub(r'\\u([0-9a-fA-F]{4})', lambda m: chr(int(m.group(1),16)), s)`
- Main files: `/Web/js/michat.js`, `/Web/js/michatutil.js`, `/Web/js/v1/phone.js`. Grep for `api/...` strings to get the endpoints.

## Visitor API (tested)

- `POST /api/chat/init` form `cptid=<id>` → `data.params` with `visitorid`, `accountid`, `coname` (tenant contact name), `encryptkey` (RSA public key), `lmtip` (offline text), `lmfields` (leave-message fields). All `/api/chat/*` calls are POST; GET returns 405 — a GET probe is not proof the endpoint is dead.
- `POST /api/chat/start` form `cptid&accountid&visitorid` → may return `{"error_code":1020,"description":"block_error"}` when the tenant is offline or the source IP is outside the provider's allowed region.
- `POST /api/chat/send` without a started session → `1001 param_error`; the send path expects the session and the encrypted content.
- `POST /api/chat/polling` takes the same parameters as start.

## What is worth extracting

- `coname` is the operator/agent display name (a real identity lead).
- `lmtip`/`lmfields` tell whether agents are online; if offline, the chat is a leave-message form, not a live channel.
- `accountid` and `visitorid` are needed for any scripted session.
- Free proxies are usually dead and the provider may block overseas/datacenter IPs; a mainland exit is required for a live session. Do not present the chat as a working data path until a session actually starts.
