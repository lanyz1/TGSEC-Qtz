# uni-app wgt (hot-update) specifics

## File layout

A `.wgt` is a plain ZIP of the compiled uni-app frontend:

```
app-service.js        # business logic, all pages compiled (the file to mine)
app-view.js           # rendering layer
app-config.js         # webpack runtime/config bootstrap
app-config-service.js # __uniConfig: page list, router config
manifest.json         # id, name, version.name, version.code
static/               # images, maybe QR codes / customer-service shots
__uniapp*.js          # runtime helpers
```

`manifest.json` is small and tells you the build: `version.code` increasing means newer.

## Finding additional bundles

The platform's `get_setting` JSON usually exposes them directly:

| key | meaning |
|---|---|
| `android_url` | current APK on S3/OSS |
| `hot_file` | current wgt on CloudFront (the one actually loaded) |
| `app_hot_update` / `app_hot_update_lx` | alternate hot-update URLs |
| `invite_url` | APK on a second CDN/mirror |
| `image_domain` / `notify_domain` / `zhibo_url` / `service_url` | additional live hosts |
| `line_list[].url` | API line rotation list |

Fuzz around those hosts too: same bucket, sibling dates/versions.

## CDN object fuzz list

Directory listing is off on CloudFront/S3/OSS, but a known key returns 200:

```
<name>.wgt
app.wgt
app220.wgt
<name>220.wgt
<name><code>.wgt
<name>.apk
backup.zip
www.zip
source.zip
db.sql
database.sql
dump.sql
```

Compare `Content-Length` and `Content-Type`; skip 403/404 and the generic XML error page.

## Mining commands

```bash
# API base (both spellings)
grep -aoE 'API_BASE_URL\s*[:=]\s*"[^"]+"' app-service.js
grep -aoE 'baseUrl\s*[:=]\s*"[^"]+"' app-service.js

# all domains / endpoint set (python avoids shell quoting hell)
python3 - <<'PY'
import re
t = open('app-service.js', encoding='utf-8', errors='ignore').read()
for u in sorted(set(re.findall(r'https?://[a-zA-Z0-9._:-]+', t))): print(u)
for e in sorted(set(re.findall(r'["\'](/api/[A-Za-z0-9_/.-]{2,60})["\']', t))): print(e)
PY

# diff against the APK build
comm -23 <(sort new_eps.txt) <(sort old_eps.txt)   # only in new bundle
comm -13 <(sort new_eps.txt) <(sort old_eps.txt)   # only in APK
```

`app-service.js` may be 2-6MB; grep-only, never pretty-print.

## Reachability rules for a new origin

1. Probe the exact `host:port` from `API_BASE_URL` — not 80/443 only.
2. If the IP is mainland China and port 80 shows a "域名未备案" page, the ISP firewall is host/port selective: it may only pass domestic mobile egress. HTTP proxy pools and foreign SOCKS5 both fail; a domestic proxy may 502 too.
3. Leave a probe: TCP connect every 5 minutes, and on success immediately GET the config endpoint and save it. New instances are frequently WAF-free and share the production DB.
4. Distinguish a real new origin (app content, JSON API) from a mirror host (hosting default page + one redirect script ending in an APK).

## Same-code check

Before auditing the new bundle, compare `app-service.js` md5 and length against the APK's. Identical length + identical endpoint count = same code, stop mining it and spend the time on the new origin instead.
