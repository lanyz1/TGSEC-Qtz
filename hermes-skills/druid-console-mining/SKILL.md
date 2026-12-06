---
name: druid-console-mining
aliases: ["druid监控台暴露了", "druid那页面能翻到啥", "监控台里扒内网地址", "druid页面没登录就能看"]
description: Use when an exposed Druid monitor console is found.
---

# Druid Console Mining

Class: Alibaba Druid `StatViewServlet` exposed on a Java target (`/druid/index.html`, `/druid/login.html`). Gives reconnaissance that usually beats blind directory brute force — but only if you read the right fields.

## Step 1 — get in

`POST /druid/submitLogin` with `loginUsername` / `loginPassword`. Default deployments keep `ruoyi/123456`, `admin/123456`, or the app's own admin creds. A JSON `{"ResultCode":1,...}` on any `/druid/*.json` endpoint means the session cookie is live.

Persist the cookie jar — the session expires and every later JSON call silently returns an HTML login page instead of JSON, which `json.load` reports as a decode error rather than an auth error.

## Step 2 — datasource

`/druid/datasource.json` → JDBC URL, username, pool stats, cumulative logical-connect count. Recent Druid versions **strip the `Password` field**; do not spend time looking for it. The URL is still the prize: it names the DB host, schema, and whether SSL/`serverTimezone` is set.

## Step 3 — the endpoint list, filtered correctly

`/druid/weburi.json` returns every URI the WebStatFilter has seen — this includes every 404 from someone else's dictionary run, so raw URI count is meaningless.

**Filter on `JdbcFetchRowCount > 0`.** A URI only accumulates fetched rows if it actually hit the database, which proves the route exists. On a typical target this cuts a ~1,000-entry list to ~280 real endpoints, and the top entries by fetch count are the ones holding data:

- highest `JdbcFetchRowCount` with high `RequestCount` → the hot list/profile endpoints
- low `RequestCount` but non-zero fetch → rarely-called paths someone tested once, often privileged or forgotten

Also extract the digit-tailed patterns (`/api/x/getY/{id}`) — that gives you the ID-space shape for IDOR sweeps without guessing.

## Step 4 — SQL statement mining

`/druid/sql.json`:

- `SQL` + `ExecuteCount` + `FetchRowCount` reveals which tables are read and how many rows per call — a huge single-call fetch means an unfiltered list query exists
- `LastSlowParameters` sometimes carries **actual bound parameters**, including admin search keywords, user ids, and date ranges. That is reconnaissance gold: it tells you what the admin panel searches by and therefore which columns are queryable
- table names harvested from `FROM` / `INTO` / `UPDATE` give the schema map, and the presence of framework tables (`sys_config`, `sys_dict_data`) proves the admin panel shares this database
- `WITH RECURSIVE` statements expose the exact hierarchy query and its parameters, which usually reveals a full-field recursive lookup behind a depth-limited API

`/druid/webapp.json` → request totals and concurrency; `/druid/websession.json` is usually null unless session monitoring was enabled — do not conclude anything from null.

## Step 5 — pivot

- datasource host:port → test whether the DB is reachable from your position; often it is not (internal-only), in which case record it and move to the app surface
- table list + SQL parameters → aim IDOR and search probes at the exact endpoints the filter in Step 3 surfaced
- if `druid/**` is exempt from the auth interceptor while other paths are not, that tells you the interceptor's whitelist is path-prefix based and the console is your most reliable read-only channel

## Pitfalls

- Druid's `StatViewServlet` is read-only. There is no SQL execution endpoint; `/druid/sql.html` inspects statements, it does not run them. Stop looking for an RCE there.
- `/druid/api.json`, `/druid/spring.json` commonly return `Do not support this request` / null — absence of content is not evidence the app is locked down.
- Session expiry looks like malformed JSON. Re-login and retry once before concluding an endpoint is gone.
- Request counts on an endpoint are not proof the endpoint exists (404s are counted). Only `JdbcFetchRowCount > 0` distinguishes a live route.
