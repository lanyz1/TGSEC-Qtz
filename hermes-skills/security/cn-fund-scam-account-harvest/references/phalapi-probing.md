# PhalApi backend probing (CN app APIs)

PhalApi (2.x) powers a large share of Chinese member/relief/game apps. Its dispatcher is `?s=<Class>.<method>`, and it leaks its own contract more readily than any fuzzer will.

## Service resolution

- `?s=User.login` → class `App\Api\User`, method `login`. The `App.` prefix is added by the framework; writing `?s=App.User.login` produces `App.App...` and a 404.
- Unknown class/method → `{"ret":404,"msg":"非法请求：接口服务不存在"}` (a 404 inside a 200 body — check `ret`, not the HTTP code).
- Known method, missing param → `{"ret":400,"msg":"非法请求：缺少必要参数X"}`.
- Enum violation → `{"ret":400,"msg":"非法请求：参数type应该为：public/private/timing"}` — the error enumerates the accepted values.
- All methods require `plat/platform/version` even when the docs table shows no params.

## getRules — the full contract dump

`?s=<Class>.getRules&plat=1&platform=android&version=<v>` returns every method of that class with type/require/range per parameter, including methods missing from `docs.php` (hidden callback handlers are the usual find). Iterate over a class-name list: User, Pay, Sms, Token, Live, Game, SignIn, HelpProject, Recommend, Test, Common, Admin, Manage, System.

A class that returns only `init` and `getRules` has no hidden surface; a class returning an unlisted method name is worth a direct call.

`/docs.php?type=expand` lists the registered service catalog (count them — the list is authoritative), `/docs.php?service=<Svc>&detail=1&type=fold` renders one service's parameter table.

## Upload gateways (self-hosted `cosHost`)

Pattern: `getUploadToken` returns `{cosHost, cosKey, authorization, securityToken, cor_id}`.

| Probe | Typical result | Meaning |
|---|---|---|
| GET `/` | 401 `来源不正确` | referer/source gate on reads |
| POST `/` multipart | 401 same | gate on form uploads |
| PUT `/<path>` | 200 `Upload Success` | **no auth on PUT** |
| PUT `.php` / `.PHP` | 401 `php后缀名不允许上传` | extension blacklist |
| PUT `.phtml/.php5/.phar/.pht` | 200 | blacklist is not a whitelist, but CDN is static → no execution |
| PUT `/..;/..;/tmp/x` | 302 to `/<flattened>` | nginx normalization, **not** a traversal |
| direct IP + `Host: <gateway>` | 403 for `.php`, 401 for traversal | vhost gate: PUT only via the right Host |

`filename` is required on `getUploadToken`; without it the stub `test_authorization_*` values are returned but a `cor_id` is still allocated, which makes the chain look dead when it is not.

## Bulk XSS seeding into the review queue

Objective: make the admin open a profile page, since the panel renders free-text fields and the payload only fires there.

1. `submitAssetRegistration` / `submitVerification` / `HelpProject.apply` each create a review row; `remarks` and `area` are the free-text fields (name/id_number/phone usually have strict validators — Chinese-name regex, 2-16 chars — so do not waste a payload there).
2. One row is a lottery ticket. Hundreds of rows is a queue the admin cannot avoid: iterate every harvested account, submit the same payload with a per-uid tag (`?u=<uid>`), 4-6 concurrent, re-login per account.
3. After the run, re-read 3-5 rows via `getAssetRegistration` and confirm `status` is pending and `remarks` is stored raw. A `code:0` on submit is not verification.
4. Payload must fit ~255 chars; use `new Image().src=` rather than `fetch()` to avoid CORS/mixed-content issues, and host the listener yourself on port 80 of a public IP (nginx `location ^~ /xss` with a dedicated access_log) instead of a public webhook service.

## Token lifecycle warning

Login revokes the account's prior token. Any batch that reuses stored tokens will read `code:700 登录已过期` and — if the code treats an empty `info` as "nothing to do" — silently skip every account. Re-login inside the worker, and treat a suspiciously uniform skip count as a bug, not a finding.
