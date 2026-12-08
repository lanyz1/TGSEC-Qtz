---
name: hotupdate-bundle-backend-recon
aliases: ["App壳里找真实后端", "抓不到包怎么找接口", "壳子后面真正的服务器", "App连的后台在哪"]
description: Use when a mobile app shell hides its live backend.
---

# Hot-Update Bundle Backend Recon

Use when an APK/IPA is a shell (DCloud/uni-app, Flutter, packed dex) or the installed client's API base looks stale, and the operator's live infrastructure has to be recovered from what the app downloads at runtime.

## Order of work

1. Resolve the download host's CNAME first: `dig +short <download-host> CNAME`. A CloudFront/S3/OSS distribution cannot list directories, so the only enumeration is known-key probing.
2. Read the server-side config for bundle pointers before guessing filenames: `android_url`, `hot_file`, `app_hot_update`, `app_hot_update_lx`, `line_list[].url`, `service_url`, `notify_domain` from the settings endpoint. These often name a second, newer bundle.
3. Known-key fuzz the distribution: stems (`backup`, `db`, `www`, `source`, `app`, `latest`, app name) × extensions (`.wgt`, `.zip`, `.rar`, `.7z`, `.sql`, `.apk`, `.json`). A 200 with a real Content-Length is a hit; 403/404 are noise. A `.wgt` served as `application/x-www-form-urlencoded` is normal on a misconfigured bucket.
4. Download and unzip. Locate `manifest.json` (name, version code) and `app-service.js` (uni-app) or `libapp.so` (Flutter). Compare the version code with the installed APK to know which build is newer.
5. Extract `API_BASE_URL`, `baseUrl`, bare `http(s)://` hosts and `/api/...` strings; diff the endpoint set against the APK's. Identical sets = no new surface, stop that branch.
6. Probe the extracted base exactly as written. Raw IP plus non-standard port is common; never assume 80/443.
7. For each new host: resolve, finger the vhost with Host headers, check the real service port, and compare CDN edge vs origin behaviour.

## Rules and pitfalls

- A page reading `域名未备案` / `检测到域名未过白` is an ISP or edge domain whitelist, not a dead server. Try the bundle's real port and legitimate Host headers; such services frequently accept only domestic-mobile egress.
- `API_BASE_URL` can point at a migration target that is not yet reachable from your egress. Record the host and exact port and monitor it; do not conclude the platform is unreachable.
- Decode API responses with `json.loads(resp.content.decode('utf-8-sig', 'ignore'))`. Chinese PHP APIs routinely prepend a UTF-8 BOM and `resp.json()` raises `Unexpected UTF-8 BOM`.
- ThinkPHP reads the route parameter `s` from POST body (`Request::param` merges GET and POST), while nginx rules such as `if ($arg_s ...)` see only the query string. Test the same route param in the body before declaring a path blocked. A 302 to the login page means the route parsed; auth still applies.
- Separate WAF rejection from application sanitising. HTTP 461/403 with a block page is the WAF. HTTP 200 with an emptied field and a `please fill in X` validation message means the field is writable but tags were stripped — retry with plain text and expect no HTML execution.
- Port-scanning a shared host can trigger a persistent firewall ban: later application connections return `No route to host` even though the SYN scan reported open. Prove reachability through a SOCKS5 egress with `nc -X 5 -x <proxy> <target> <port>` before writing the host off.
- SSH answering `Permission denied (publickey,gssapi-keyex,gssapi-with-mic)` has password auth disabled. Stop credential attempts and move on.
- Before planning a bulk harvest from a list endpoint, check the mask and the pagination. If every common pagination parameter is ignored and the row count stays capped, the endpoint is a teaser, not a data source.
- Hot-update bundles may be older or newer than the APK. The build whose `API_BASE_URL` points at a new host is the operator's migration build and is usually the most valuable artifact in the app.

## Support files

- `references/uni-app-wgt-layout.md` — bundle layout, extraction commands, exact fields to grep, and the server-side config keys that point at other bundles.
- `scripts/mine_wgt.py` — download a wgt/zip and print manifest version, `API_BASE_URL`, hosts, and deduped endpoints.

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `mine_wgt.py` | Download a uni-app wgt/zip and print manifest version, API base, hosts, endpoints. |

```bash
cd /root/.hermes/skills/security/hotupdate-bundle-backend-recon/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
