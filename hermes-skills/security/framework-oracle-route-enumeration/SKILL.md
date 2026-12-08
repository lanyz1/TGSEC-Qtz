---
name: framework-oracle-route-enumeration
aliases: ["目录扫出来全是404", "换什么路径都404", "框架路由猜不到", "扫目录一点反馈没有"]
description: "Use when dir-scanning an app yields uniform 404s."
version: 1.0.0
tags: [route-enumeration, cms, oracle, admin-discovery, multi-tenant, header-routing]
---

# Framework Oracle Route Enumeration

Directory brute force dies when the app answers every path with the same 200 template or the same 404 shell. The app still tells you what exists — through **differential error responses**. Find the oracle first, then enumerate controllers, then actions. This is how you find a hidden admin/management route space on a custom CMS that has no discoverable panel directory.

## 参考文件

本卡内容在 `references/`，共 1 件：

- `references/dx065-cms-case.md`（4.5K）— DX-065 style CMS: concrete case notes

## 1. Find the oracle before touching a wordlist

Probe one known-good route and one guaranteed-bad route, then diff status, length, body and headers. Typical oracles on custom Chinese CMS / MVC apps:

| Signal | Meaning |
|---|---|
| `405 {"code":400,"msg":"POST only"}` | **controller exists**, wrong method |
| `{"code":400,"msg":"<字段>的值没有设置"}` | **action exists**, missing required param |
| `{"code":400,"msg":"参数错误"}` | action exists, param wrong |
| 93-byte `{"data":[],"status":0,"msg":"系统错误","crypt":true}` | **controller/action NOT found** |
| 404 + the app's own HTML shell (~140KB) | route not found, app fallback |
| 404 `nginx/1.28.3`, 153B, no app shell | route not registered on that fleet |
| `400` with empty body | invalid router/tenant selector value (see §5) |

Capture the not-found response once as a raw **byte baseline** and compare bytes for the rest of the run.

## 2. Two-phase enumeration

1. `/entry.php/<controller>` over the full wordlist → keep everything that is not the byte baseline. A 405 is the gold hit.
2. For each live controller, `/entry.php/<controller>/<action>` over an action wordlist → keep everything that is not the baseline. `…的值没有设置` confirms the action exists.

Both phases are cheap and finite. A 20k-word controller pass found 8 controllers; a 147-word × 8 action pass found the real actions and nothing else. Do phase 2 before claiming the surface is closed.

## 3. Pitfall: unicode-escaped JSON silently breaks Chinese string matching

`"msg": "\u7cfb\u7edf\u9519\u8bef"` **is** `系统错误`. So `if '系统错误' in body` is False for every response — every route looks like a hit and the whole enumeration becomes garbage.

Fix: `json.loads(body)['msg']` and compare decoded, or compare the raw bytes against the captured baseline. This bug produces thousands of false positives and is easy to hit twice in one session.

## 4. Pitfall: multi-origin fleets answer differently

Same URL, same headers, 12 calls: 9× `503` (app, `nginx/1.22.1`) + 3× `404` (`nginx/1.28.3`). That is not a flaky target — it is a load balancer over fleets with different nginx configs.

- Never conclude "disabled" or "not found" from a single probe. Count N=8–12 and read the `Server` header.
- **Query strings are often not in the cache key.** `?z=<random>` can still hit a cached 5xx (`X-Cache: Error from cloudfront`, `Age: n`). Vary the *path* to force a miss; if `Age` is present you are replaying.
- A status that survives path variation, several egress IPs and multiple fleets is the real answer.

## 5. Technique: header-based entry / tenant routing

Multi-tenant Chinese CMS route by a **request header**, and trust the client for it. Pattern: `X-<VENDOR><id>-Entry: <entry>` (observed: `X-DX065-Entry: web|transit|admin`).

Discovery loop:
- send candidate values `web, transit, admin, manage, houtai, guanli, console, api, h5, m, pc`
- **invalid value → `400` empty body** — the app rejects unknown entries, which is itself the validity oracle
- valid value → different routing (another fleet's 404, or an entirely different app)
- the response header `X-…-Entry` usually **echoes the effective entry** — read it to know which app served you
- the entry may only take effect on a path prefix (`/admin*`); `/` still serves the default entry, so do not test the header on `/` and conclude it is ignored

If the admin entry returns a **stable 503 with empty body plus the app's own CORS headers**, the admin module exists but is disabled on that host. Confirm from ≥3 distinct egress IPs (include one in the operator's likely home country) and then stop — the panel is on a vhost whose entry is set server-side, not reachable from public DNS.

## 6. Reporting discipline

- Separate three outcomes: **not found**, **found but disabled**, **found and reachable**. Only the third is access.
- Never upgrade a 503 entry into "got the panel". The user reads the difference and it destroys trust.
- Write the oracle strings, the not-found baseline and the fleet split into the case STATUS — they are what makes the next session's enumeration reproducible.

## Related
- `references/dx065-cms-case.md` — concrete oracle bytes, header-discovery transcript, egress matrix, sibling app auth split, and the cheap full-user-table endpoints from one Chinese video-platform CMS.
