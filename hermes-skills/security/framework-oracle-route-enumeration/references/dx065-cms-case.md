# DX-065 style CMS: concrete case notes

Custom PHP MVC used by a Chinese UGC video platform family (`book.<domain>.cc` main site plus mirror/line hosts). Front-end entry `index.php`, app API `w2.php`, encrypted API `api.php`.

## Response shapes

```
# unknown controller/action (the not-found baseline, 93 bytes)
{"data":[],"status":0,"msg":"系统错误","crypt":true}

# controller exists, GET sent
{"code":400,"msg":"POST only","data":null}          # HTTP 405

# action exists, param missing
{"code":400,"msg":"video_id的值没有设置","data":[]}
{"code":400,"msg":"参数错误","data":[]}
```

The `crypt:true` envelope means the app may also answer with a raw base64 blob instead of JSON (the encrypted API path). Do not treat "body is base64, not JSON" as a broken route.

## Enumeration yield (one engagement)

- controllers: `account, user, publish, upload, contest, report, notify, creator` — 17,681 words, 2 hits beyond the known set
- actions per controller: 147 words × 8 controllers → only `publish/{list,save,delete,submit,offline,cover}`, `contest/rank`, `creator/{info,videos}`, `notify/list`
- `api.php` modules: 17,558 words → only `report`
- object-level auth held on every write tested (`publish/save|delete|offline`) — cross-account always `403 请先登录` or `作品不存在`

## Header entry routing

`X-DX065-Entry` is read from the request and echoed back in the response header.

| request | result |
|---|---|
| no header, `/admin` | 404 |
| `X-DX065-Entry: admin`, `/admin`, `/admin/index/index`, `/admin/login` | **503, empty body**, plus `Access-Control-Allow-Headers: content-type,token` and `P3p` |
| `X-DX065-Entry: zzz / Admin / adminx / administrator` | `400` empty body — invalid entry |
| `X-DX065-Entry: manage / root / sys / panel / houtai` | 404 — accepted value, no admin route |
| `X-DX065-Entry: admin`, `/admin/<any-controller>/index` | 93B `系统错误` → controller does not exist (except index/login/user, which 503) |

503 reproduced identically from four egress points — local HK VPS, bitip HK, bitip US, bitip **mainland China** — so it is not IP allow-listing or geo-fencing; the admin module is disabled server-side on every public host. Subdomain brute over the wildcard-DNS parent produced only noise; no admin vhost exists in public DNS.

## Sibling apps in the same estate

- `api.php` handshake (`/api.php/api/report/index`, unauthenticated) hands out `encryption_key`, `encryption_iv`, `sign_key`, `authentication_key` and the ad-transit URL in clear after one AES-CBC layer whose key sits in the obfuscated front-end tracker bundle.
- Ad sink `b100.<domain>` (4 raw AWS IPs, ports 80/443/15212): `POST /api/eventTracking/batchReport.json` accepts arbitrary events with **no signature validation** — usable to inject fake conversions. Every other path returns `{"code":2,"msg":"数据异常001"}`; module fuzz over 17k words found only `eventTracking`. No redirect/click endpoint exists, so it is not an open-redirect primitive.
- Go-based sibling short-drama app (`bundle-hint-5`, `pkg/response`, source paths leaked in JS comments): GET endpoints authenticate with `?token=`, POST endpoints with `Authorization: Bearer`. `?token=` acceptance is a session-leak surface (CDN logs / Referer) and `GET /api/account/me?token=` returns the full profile.

## Cheap full user-table endpoints

Two shapes worth probing on any UGC platform of this family:

1. `/w2.php/creator/info?id=<N>` — any valid token, **any** user id, no ownership check, no rate limit → `nickname, avatar, sign, is_creator, register_date, fans_num, short_count, long_count, post_count`.
2. `GET /api/users/<N>` (Go sibling) — fully unauthenticated, same field family.

IDs are dense and low-cardinality (one platform: 156,285–283,699 with 99.7% alive; another: 1–203,073 continuous). At 40 threads / ~0.2s per request, 127k users took ~15 min, 203k ~30 min. Usernames frequently *are* phone numbers or QQ numbers (`19136668866`, `a16689777541`, `956123364`), and guest accounts auto-created per visitor IP appear as `ip_<addr>` — usually why the id space starts high.

## CDN signed-URL check (reusable recipe)

Take a freshly issued signed image URL (`...?auth_key=<expire>-0-0-<md5>`), then:

1. request the same path **without** the key → 200 means auth is decorative
2. request a *different* object's path **with** that key → 200 means the signature is not path-bound
3. request `/<other-dir>/<other-file>` with the same key → confirms

If any succeed, the CDN's hotlink protection is upstream-only theater: every object is public and any key works for anything.
