---
name: phalapi-alias-traversal
aliases: ["static下的php会不会泄露", "静态目录能读到源码吗", "接口框架静态文件报错带路径"]
description: Use when /static/*.php leaks PHP-FPM on a PHP API.
---

# PhalApi / PHP-FPM alias traversal + docs surface

## 参考文件

本卡内容在 `references/`，共 2 件：

- `references/evidence-and-intel-packaging.md`（4.9K）— 资金链、受害者证据包与公开情报核验
- `references/review-queue-xss-seeding.md`（3.8K）— 审核队列存储型 XSS：播种、回连与看门狗

## Trigger
- Unknown paths return the app's JSON 404, but `/static/<x>.php` returns `File not found.` (about 16 bytes, text/html) — that location is PHP-FPM backed and `..` reaches the parent directory.
- The API uses `?s=Controller.method` (PhalApi style) and only a small controller whitelist answers.

## One-level encoded-slash traversal
- Plain `../` is normalized by nginx → 302. `..%2f` (encoded slash) bypasses normalization and reaches FPM/alias.
- `/static/..%2findex.php` executes the parent index.php → confirms traversal.
- `/static/..%2f<name>.php` enumerates the parent directory's PHP entries (the admin entry is often renamed: admin/manage/zngc/...).
- Two levels (`..%2f..%2f`) usually return 400 (alias escape). Probe the boundary before assuming root access.
- Only existing `.php` executes (security.limit_extensions); `.env`/`.git` go through the static location and are usually 400/403.
- Encoding variants normally fail: uppercase `%2F`, double `%252f`, `..;/`.

## Surface map via docs.php
- **`?s=<Class>.getRules` is the faster inventory than docs.php**: it returns every method of that class with its full parameter table (name/type/required/range), including methods absent from the docs page. Dump it for every class before guessing names. It can surface a service name that exists nowhere else (a `Pay.bjh_notify` appeared only here) — but a name in getRules is not proof it is callable: that one still answered `接口服务不存在`, so confirm each with one minimal call.
- Drop the `App.` prefix inside `?s=`: `?s=User.Login` resolves to the User class, while `?s=App.User.Login` is double-prefixed into `App.App.User...` and 404s. A sweep written as `App.<Class>.<Method>` silently tests nothing and reads as "everything is dead".
- `init` and `getRules` are base-class plumbing and answer 200 on every class; they are not exposed endpoints and not findings.
- **Login revokes previously issued tokens.** A harvest pass that stores `uid`+`token` will find, on the next pass, code 700 and empty `userinfo`; a naive `if not userinfo: skip` then reports hundreds of accounts as "already done" without touching them. Re-login inside the worker per account (the weak-password hit gives you the password) and take `name`/`id_number` from the verification record as fallback when `userinfo` is empty. Verify progress by re-reading one submitted record, never by the script's own skip counter.
- PhalApi exposes `/docs.php`: the full service list, including services the app never calls (Sms.GetCode, Game.Login, Pay.Notify, Test.Csation, Live.Create). It is generated from code, so it is the authoritative controller/method inventory.
- `docs.php?service=<Svc>&detail=1&type=fold` renders the parameter table (name / required / default) for one service. When the main domain WAFs the detail page, request the same path on every sibling/backup/H5 alias that shares the codebase — details routinely come back 200 there while the main host 403s. Read the parameter contract from the table, then call the service directly via `?s=`.
- Do not trust the detail page's description: services get copy-pasted descriptions (a game login documented as a payment callback). The parameter names and required flags are the reliable part.
- Controller-name wordlists are a dead end: the dispatcher returns the identical `App.<Name>.Index不存在` whether the controller exists or not. Only a non-404 / valid-parameter response proves existence. The docs list is the reliable controller inventory — spend time there, not on wordlists.
- Hidden services usually still require `uid` + `token` and bind them; verify that a mismatched uid returns 700 (login expired) before investing.
- `Test.*` often answers "debug closed". `Sms.GetCode` typically wants `phone` + `sign` + `timestamp` — a time-based signature whose secret lives only on the server/panel side. Do not brute-force the secret across guesses; the caller is the admin/agent panel, so the contract itself points at the panel, not at more guessing.

## Config dump is the second payload
- `getConfig` is usually unauthenticated but demands the full app param set (`plat`, `platform`, `version`, `device`). A partial call returns 400 "缺少必要参数" — that is a parameter gate, not auth; resend with every field the client sends.
- The body is tens of KB and 100+ keys. Write the whole JSON to disk, then iterate keys and flag values containing `http`, `secret`, `key`, `token`, `appid`, `cert`, `url`, `host`.
- Real secrets sit in plain sight: real-name-verification AppCode + appsecret, RTC certificate, payment-relay auth token, upload host, object-storage bucket + CDN domain, and the customer-service app download URL + invite code. Capture them once, then test each host they name.
- Grep values for internal hosts too: single-label names (`zngcadmin`), `10.`/`192.168.`/`172.16-31.` addresses, and `/upload/` paths embedded in ad/image fields reveal the admin panel's LAN hostname and upload layout. Treat a public `config.json` in an asset bucket as a build-time template (localhost/dev LAN) until a value matches the live panel.
- A config value written by the panel (e.g. an ad image at `http://<panel-host>:8888/upload/...`) leaking into the app's `getConfig` proves the app API and the admin panel share one database. Any panel-side export/backup path is therefore a route to the same rows the API serves.
- When an "upload ticket" endpoint returns an obviously fake credential (`test_authorization_*`-style) but still creates a record (`cor_id`), that record is a valid object reference: submit it wherever the server only checks that the record exists (real-name verification, project/subsidy application, asset registration). A fake credential that persists a row passes review queues; the actual upload never has to happen.
- **A missing required parameter is the top cause of a false "upload chain broken" verdict.** `getUploadToken` requires `filename`; without it the endpoint answers 400 `缺少必要参数filename`, and the whole chain looks dead. With it, the response carries `cosHost` + `cosKey` + `cor_id`, and a raw `PUT https://<cosHost>/<cosKey>` with no auth writes the object. Before writing "链断裂" into a report, pull `getRules` for that class and send every required field exactly once.
- The upload host often enforces its origin check on GET/POST but not on PUT: `GET /` → 401 `来源不正确`, while `PUT /<path>` → 200 `Upload Success`. The written key is then served from the object CDN, so verify by fetching the same key on the CDN host; a 200 there with the uploaded bytes is the proof.
- `.user.ini` / `.htaccess` uploads are not RCE by themselves. `.htaccess` is usually blacklisted (403); `.user.ini` is accepted but only applies to PHP scripts in that same directory, and the upload directory is rarely the script directory, so `auto_prepend_file` silently does nothing. Test by watching whether the application's own response changes; restore afterwards to a harmless `;` (an empty-body PUT is often 403, a one-byte body works). PHP also caches user-ini per directory (`user_ini.cache_ttl`, 300s default), so a same-minute retest proves nothing; if you retest at all, use a relative `auto_prepend_file=<name>` and wait the full TTL — the upload-dir/script-dir mismatch usually still makes it a non-finding.
- Path traversal against the upload host: `..;/` variants answer 302 with a `Location` of the normalized `/tmp/...` path — nginx is rewriting, not traversing. Read the Location before claiming traversal; only 200 `Upload Success` with the traversal path echoed in `updated_file` counts.
- Object-storage buckets named in config are often object-level public even when listing returns 403: fetch known keys directly (`config.json`, `assets/<known>.jpg`). A 451 on the bucket means it is legally blocked, not misconfigured.
- Payment callback samples differ by order state: `notify_raw.sign` is empty on pending orders and a 32-hex MD5 on completed ones. Do not write up "no signature validation" from a pending row; compare a completed row first.
- Services that always answer 500 (a broken `game` module) or "debug closed" are dead ends — one request each, then move on.
- **Parameter injection is a closed class on this codebase; close it with one sweep.** 19 list/detail params (`type`, `date`, `start_time`, `end_time`, `p`, `type_id`, `news_id`, `content_id`, `project_id`, …) all answered in baseline time to `' AND SLEEP(3)-- -` and variants — uniformly whitelisted/intval/ORM. Run one sweep across every param, record the negative, and never re-open it per endpoint.
- **PHP type juggling is closed too**: array/object/null values for `password`, `code`, `uid` hit the framework's parameter filter (400/1002/700) instead of bypassing a comparison. One round suffices; do not rebuild it as a "maybe" finding.
- **Uniform-password uid clusters are an operator fingerprint.** A batch of accounts with contiguous uids, the same password (e.g. `888888`) and real-name records is the operator's fake-engagement farm; their `parent_uid` points at a pool account whose phone number the roster never exposes. Record it as attribution evidence, not as a new login path.
- Every new host from config is fresh surface: resolve it, fingerprint the vhost, and expect source-IP allowlists on upload and payment relays. Header spoofing usually fails there — test one XFF round, then stop.

## Info endpoints are cross-app pivots
- `getCustomerInfo` is the highest-value read: it often returns the customer-service app's download URL, app name and invite code — a second client with its own (usually weaker) backend. Download and reverse that APK before grinding the main app further.
- Pull the signer cert before reversing the second APK: `unzip -p app.apk META-INF/*.RSA | openssl pkcs7 -inform DER -print_certs -text -noout`. The C/ST/L/O/CN fields name the developer or the white-label vendor and are a usable attribution seed.
- If the second APK is a Telegram fork (`assets/*_attheme`, `assets/emoji/v14_*`, `libtmessages*.so`, `libclientcore.so`), read its `BuildVars`: APP_ID/APP_HASH and `dotDomain`/`dotHost`. The `dot*` values are a DoH/DNS config, not a private chat server — the client talks to real Telegram. The operator's group/channel is a social entry, not a database; the invite code from `getCustomerInfo` is the join key. Do not spend turns hunting a "private TG server".
- `getAppInfo`/`getAboutUsInfo`/`getNews`/`getAds`/`getProjects` are content/propaganda. They confirm the scam narrative but rarely carry operator identity; parse them programmatically (catalogs can exceed 100KB) and do not spend turns narrating them.

## 资金链与证据包（把 API 数据变成可交付证据）
- `getPayConfig` 是支付通道清单：按 `type_name`（微信/支付宝/银联）分组，每个 channel 给 `config_id/channel_id/channel_name/amount_options`。拿它和历史充值订单的 `config_id` 做 join，按通道聚合笔数/金额，能看出主力通道与已下线通道；通道名多是「火箭/喜气洋洋/吉祥如意」这类跑分代号，**没有商户号/对公账户**——资金经码商结算，别指望从支付面拿到收款主体。
- 每个账号的三份证据一起抓：`getBuyProjectRecord`（投资项目/金额/时间）、`getUserSubsidyProject`（补贴申请及 `verify_status`）、`getWithdrawRecords`（提现状态与备注）。它们和资产登记共用同一个审核队列，既是被害证据也是 XSS 触发面。
- 产出两张表：`PII_MASTER.csv`（账号×实名×银行卡×地址）与 `victims.csv`（每人一行：充值笔数/金额、提现笔数/金额、投资笔数/金额、身份证照片路径）。按 uid 聚合，金额保留两位小数。
- 平台自称用户数（`gzxl_people_number` 一类）是伪造的；用「团队名册数 / 已知手机号数 / 已接管数」三个数分别汇报覆盖率，不要用平台口径。
- 公开情报必须交叉验证：用平台名搜反诈站和财经媒体，常能拿到立案日期、宣称的收割日、收款账户性质（个人账户/非对公）。与内部订单一时间线对齐——立案后仍在运营即「立案后继续收割」的直接证据。

## WAF behaviour around docs.php
- Assume the WAF rule is per-vhost, not global. The bare list (`/docs.php`) may stay 200 while `?service=`/`?search=` 403 on the main domain, yet the same paths return 200 with full detail pages on backup domains and H5 hosts that share the codebase. Harvest every alternate host from the app config (`apiDomains`, backup domains) and DNS/cert siblings before concluding the docs are blocked.
- The block is also temporal: a 403 can clear on a retry minutes later. Re-test one path on two hosts before writing it off.
- If every host blocks the detail page, the list alone is enough: call each service directly via `?s=` and let the required-param errors reveal the contract.

## Stop rule
Once the traversal, docs and config dump are exhausted, the remaining route to the database is the admin panel — stored XSS planted in review queues, or the operator's own client/community. Every new hidden service (SMS signing, game login, payment callback) tends to converge on that same panel. Do not keep re-grinding parameter fuzzing on the API once these three surfaces are done.

Before writing "no other way", state coverage numerically (accounts held / roster size / known phone numbers) and list every audited surface with its dead reason (auth, injection, server-side, infra, cloud, client, data). This user will push back with "真的一点办法都没有了吗" and expects a full re-audit, not a reassurance.

Seeding recipe (own callback listener, payload variants, per-account re-login loop, cron watchdog): `references/review-queue-xss-seeding.md`.
Evidence and fund-flow packaging (payment channels, per-victim CSV, public-intel cross-check, meeting-audio transcription, admin-vhost discriminator): `references/evidence-and-intel-packaging.md`.

## Why
Method-name fuzzing against one controller misses controllers the app never calls. The generated docs enumerate them; the alias traversal is what makes the docs reachable when the app hides them.
