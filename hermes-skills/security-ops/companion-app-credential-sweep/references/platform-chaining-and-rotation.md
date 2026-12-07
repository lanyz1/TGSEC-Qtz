# Platform Chaining and Domain Rotation

How a CN white-label operation hands you its next product, and how to tell its infrastructure apart from CDN noise.

## The `client_base_url` chain

White-label platforms publish their next door in their own public config:

1. `POST <api>/api/common/config` (usually unauthenticated) → `{client_base_url, download_url_android, download_url_ios, customer_service_url}`.
2. `client_base_url` is the *frontend* of the current product. Fetch its bundle and read the axios env branch — it hardcodes one API base per environment (`product` / `test` / `localhost`).
3. Repeat at the new API's `/api/common/config`.

Each hop is a different product behind the same operator. Observed shape: money platform admin settings → `client_base_url` = fake-exchange Telegram Mini App → its bundle's `product` branch → `api.<next>` → next `client_base_url` = ad-alliance H5 → another hop. Five hops, five products, one operator.

```bash
curl -sSk -X POST https://<api>/api/common/config -H 'Content-Type: application/json' -d '{}' | jq -r '.data.client_base_url'
# then on that frontend:
curl -sSk https://<frontend>/ | grep -oE 'src="[^"]+\.js"'
curl -sSk https://<frontend>/<bundle>.js | grep -oE "https?://[a-zA-Z0-9._-]{6,45}|baseURL[^,;]{0,50}" | sort -u
```

## `/api/entry/domains` leaks the rotation list

`GET /api/entry/domains` on the member API is typically **unauthenticated** and answers:

```json
{"domain":"web.<a>","backups":["web.<b>","web.<c>","web.<d>","web.<e>"],"entry":"web.<a-lookalike>"}
```

That is the operator's own mirror map — use it instead of guessing hostnames. The `entry` domain is often a deliberate one-character look-alike of `domain` (`…noryx` vs `…zoryx`). Probe each backup for `<title>` and `/api/common/config`; the live ones all return byte-identical config because they share one backend.

## Mirror pools do not multiply the rate ceiling

Paired reading is the only proof: hold host A at `x-ratelimit-reset` (or `rem=0`), fire one request at host B inside the same second. Same second ⇒ **one bucket**, no matter how many hostnames exist. Observed repeatedly on a Laravel fleet: five live mirrors, one 5-per-60s counter, rotating the hostname does not reset it. Concurrent mirror probing also re-creates self-contention and makes every drain unreadable — run one channel at a time.

## The "operator IP" in admin logs is a CDN edge

| Range / header | Who |
|---|---|
| 104.21.x, 104.22.x, 172.68.x, 172.70.x, 162.158.x + `cf-ray` | Cloudflare edge |
| 14.0.41.x, 203.55.x + `x-ws-request-id` | Wangsu (网宿) edge |
| 2406:da12::/32 | AWS client address |
| 43.198.x.x | AWS ap-east-1 server |

Scanning an edge IP yields the CDN's spoofed ports — 888 / 9000 / 9090 / 8080 all report open, all answer `400 Bad Request` with a `Server: nginx` + `x-ws-request-id` header. That is port deception, not a 宝塔 panel. Before writing "operator's real IP", check the headers: no `cf-ray` / `x-ws-request-id` / `server: cloudflare` means you have a real host; any of them means you have a doorway.

## Same codebase, different tenants

Fingerprint the error envelope, not the brand:

- `{"status_code":400,"data":[],"message":"账号或密码错误"}` → this white-label family.
- `{"message":"Unauthenticated."}` → a different (often clone-of-a-real-exchange) codebase.

Same codebase means **API paths, param names and the 2FA flow transfer** — a 6-digit TOTP `verify-2fa` with no throttle on one deployment is worth retrying on the sibling. It does **not** mean tokens or `admins` rows transfer: a token minted on one tenant answers `401 请先登录` on the other.

## Admin surfaces worth probing first

- `GET /api/admin/settings` — the config blob, and on some deployments readable with a leaked token; contains `client_base_url`, `group_chat_list` (official download pages and chat entries), `cs_web_url`.
- `GET /api/admin/public-config` — often unauthenticated; the whole asset index.
- `POST /api/admin/auth/login` — check the rate contract with five rapid requests before any dictionary; a 429 body here is an egress verdict, not a credential verdict.
- `GET /api/admin/operation-logs` — admin actions with IPs; the IP column is CDN edges (see above) but the action sequence (login → mint → approve KYC → approve withdrawal) describes the operator's live workflow.
