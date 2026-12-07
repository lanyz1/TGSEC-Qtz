# Layering Playbook — concrete tables and readings

## What each layer looks like

| Probe result | Layer reached | Next move |
|---|---|---|
| ~27KB JS challenge HTML, `session_sslproxy_server` cookie | CDN/WAF edge | IP-level ban; rotate egress or find an unblocked edge |
| ~150–600B `403 Forbidden` `<center>` page | origin nginx ACL / deny | header matrix (§ below); check candidate IPs |
| same small 403 but body contains `think_page_trace` / framework trace | app layer | app-level gate (license, module deny, auth) |
| 302 to `/unkonwdomain404/notfound` | CDN Host validation | Host spoofing through this CDN is closed; go for origin IP |
| 302 to a static page like `/api.html` | app guard on the module entry | compat-mode route or entry-file variant |

## Real-IP header matrix

Send one at a time, from a clean egress, same path, same value set:

```
True-Client-IP: <ip>
X-Real-IP: <ip>
X-Client-IP: <ip>
CF-Connecting-IP: <ip>
X-Originating-IP: <ip>
X-Remote-IP: <ip>
X-Remote-Addr: <ip>
X-Forwarded: <ip>
Forwarded: for=<ip>
X-Forwarded-For: <ip>
```

Value candidates, in order of hit probability:

1. the target box's own public IP(s) and private range (.1 / 127.0.0.1 / 192.168.x.1)
2. the IPs seen in the app's own `ip_white` / `allow_domain` style settings
3. CDN edge IPs (from the GeoDNS table)
4. peer hosts already identified in the engagement (mirror, staging, admin panel box)

Reading the result: the header that changes the block from the nginx template to anything else is the `real_ip_header`. If two different values of the same header give different layers, the ACL is per-IP and you have a candidate allow-list entry — enumerate values of that header rather than more headers.

Note: TP5 `Request::ip()` reads `HTTP_X_FORWARDED_FOR` first (first element of the list), then `HTTP_CLIENT_IP`, then `REMOTE_ADDR`. A CDN that overwrites XFF closes the first two; an nginx `real_ip_header` rewrite can still make the app see the injected value through `REMOTE_ADDR`.

## ThinkPHP 5 / FastAdmin route gates

- Standard admin entry: `public/master.php` or `public/admin.php` (renamed per deployment). 403 = exists-but-denied; 404 = missing.
- `deny_module_list` blocks the module through the default entry: `/index.php?s=/admin/index/login` => 404.
- Compat-mode params use the same app but skip the pathinfo module check:
  `/index.php?m=admin&c=index&a=login`
  `/index.php?m=admin&c=index&a=code`
  A 302/200 (instead of 404) confirms the module executed; whatever guard answers after that is app-level, not routing.
- Useful controllers once the module loads: `c=index&a=login`, `c=index&a=code` (Google-Auth secret bootstrap in some FastAdmin builds), `c=ajax&a=...` for upload/select endpoints.

## App license / domain lock

- File names to watch for in traces: `application/extra/appxtc.php`, custom `application/common.php` carrying a host check, `application/admin/common.php`.
- Behaviour: every admin route returns a bare `Forbidden` with `HttpResponseException` in the trace and **0 SQL queries** — the rejection happens before any DB access, which is how you tell it apart from an auth check.
- The licensed host is usually the previous deployment's IP or domain. A relocated copy of the site keeps the old license, so the new domain dies at the admin while the front-end and API keep working.
- `X-Forwarded-Host` works only with TP5 `proxy_server_ip` configured; assume raw HTTP_HOST otherwise.

## check-host quick reference

```bash
# request
curl -s "https://check-host.net/check-http?host=http%3A%2F%2F<ip>%3A<port>%2F" \
  -H "Accept: application/json"
# force region nodes
#   ...&node=hk1.node.check-host.net&node=jp1.node.check-host.net&node=sg1.node.check-host.net
# result (poll after ~15s)
curl -s "https://check-host.net/check-result/<request_id>" -H "Accept: application/json"
# node catalogue
curl -s "https://check-host.net/nodes/hosts" -H "Accept: application/json"
```

Result shape per node: `[ok, time_seconds, status_string, http_code, resolved_ip]`. `ok=0` + `Connection timed out` across all regions = dead host. `http_code` 200/302 on far nodes while your own curl times out = your egress.

## Settings-endpoint mining

When an app exposes a public settings/config endpoint, pull it fully and diff keys against the last known snapshot. High-value keys seen in the wild:

- `line_list` / `lines` — alternate API base URLs (often stale, occasionally live and WAF-free)
- `ip_white` / `ip_black` — admin allow-list / ban list; empty white often means the admin gate moved elsewhere
- `hot_file` / `hot_update` — update bundle host, sometimes a separate CDN with looser rules
- `service_url` / `kf_url` — support-chat tenant URL, another pivot
- invite / download URLs — fresh domains that skip the main CDN
