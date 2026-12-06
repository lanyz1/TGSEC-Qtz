---
name: app-center-config-decryption
aliases: ["配置中心里的密文怎么解", "app配置是AES加密的", "密钥藏在客户端哪里", "解出来还是乱码"]
description: "Use when an app's center config is AES-encrypted."
version: 1.0.0
license: MIT
---
# App Center-Config Decryption (H5-shell white-label apps)

## Trigger
- The H5 is only a shell; the native app fetches a "center config" from `GET /?code=<siteCode>` returning `{"status":true,"data":{"data":"<urlsafe-base64>"}}`.
- A blob fails to decrypt with a key you already hold (`ValueError: MAC check failed`), or the admin panel domain is in no API response.
- The APK download page (`android_url` from `get_setting`) 302s to a `/pan4/<random>.apk` or similar rotating filename.
- Goal is the full line list (center/site domains) for a white-label family, or a hidden admin host.

## Procedure
0. **Dump `get_setting` fully and extract every URL.** A site config is 200–300 items; filter the values for `http(s)://` and for `admin/manage/panel/static/cdn/wgt/apk`. This surfaces the live APK download page, static CDN hosts, and admin image domains that no normal API returns.
1. **Get the CURRENT APK, not an old one.** `curl -k -sSL -D- '<android_url>' -o app.apk`; follow the 302 and note the final `/pan4/<random>.apk` URL + size. The filename rotates per release.
2. **Decompile.** `unzip -o app.apk 'classes*.dex' -d dex/`; `for d in dex/classes*.dex; do jadx -d out "$d"; done`; then `grep -rn 'decryptCenterData\|GCMParameterSpec\|AES/GCM\|Authorization' out/sources | head`.
3. **Read `decryptCenterData` in `MainActivity` (or the security-bridge class).** The REAL key and a FIXED IV are inline:
   - key = 32 hex chars (AES-256), IV = 12 ASCII bytes (e.g. `825ae5d814da`);
   - `AES/GCM/NoPadding`, `GCMParameterSpec(128, iv)`, `decrypt_and_verify(ct[:-16], ct[-16:])`;
   - decode: replace `-`/`_` with `+`/`/`, pad base64 to a multiple of 4 with `=`.
   - **The APK carries several 32-hex constants.** Only the one passed to `SecretKeySpec`/`Cipher.init` is the key; the first `strings` hit (or a key from an older build) will MAC-fail.
4. **Fetch the endpoint on the SITE ROOT**, not the API vhost: `GET https://<edge-or-site>/?code=xx4` (add `Host: <edge>` when hitting an IP). The API vhost returns 404/HTML here. `fix.<domain>/?code=` is an alternate host for the same blob; try it when the site root is dead or blocked.
5. **Enumerate site codes** (`xx1..xx8` on the observed family). Invalid code -> `{"status":false,...,"message":"站点不存在"}`. Only fuzz a small code list (`admin/root/gl/...`) if you suspect a hidden site; a hidden admin code is rare.
6. **Use the output.** The JSON has only `center_domain` and `site_domain` (line lists). It expands attack surface; it does NOT contain DB or admin credentials.

## Pitfalls
- **Keys rotate per APK release.** A key from an older APK decrypts the old blob then MAC-fails on the current one. Re-download the live APK from the download page and re-read `decryptCenterData`; never reuse a key because it worked before.
- **The dynamic `Authorization` IV is NOT the center-config IV.** The app generates a random 12-byte IV (`Base64.NO_WRAP|URL_SAFE|NO_PADDING`) for the WebView/domain check. The center config uses the fixed IV compiled into `decryptCenterData`. Sending your own IV and decrypting with it always MAC-fails.
- **`?code=` lives on the site root**, not `/api/...`. `https://<edge>/?code=xx4` works; `https://<api-host>/?code=` returns 404/HTML.
- **The code is a whitelist key, not a SQL parameter.** Invalid codes return `站点不存在`; do not sink time into SQLi/LFI on this parameter.
- **Config scope is line lists only.** If the goal is the user DB, this config will not carry DB creds. Treat it as domain/attack-surface expansion.
- **Admin domains often live only in rich-text config values** (`gy_guize`, notices) as image URLs and are frequently dead; DNS-check A/AAAA/CNAME before chasing.
- **Line domains usually wildcard-resolve to CDN edges.** If every subdomain incl. `db/ssh/origin/direct` resolves to the same CDN IPs, AXFR is closed, and AAAA/MX/TXT are empty, the origin is reachable only via CDN back-to-source — stop and say so.
- **`storage/proxy?code=` is not a token oracle.** It is a postMessage localStorage bridge with no origin check, but it only stores `settingInfo` (public site config); the session token lives on the member origin. Do not claim account takeover from it.

## Data boundary (交付口径)
- When the user demands "all users", enumerate the batch-export surface first (`ranklist`, `withdrawscroll`, `sing_user_list`, `lower_user`, `team`, every `/api/` path). If there is no bulk endpoint and the DB is localhost, state the partial count with evidence (accounts, ID-card photos, tables) and name the three real ways to full data: origin shell/SSRF, DB/backup credential, insider.
- Never present N stolen accounts as "all member data", and never invent an entry point to satisfy "keep digging".

## Related
The family-recon and crypto playbooks are user-owned; consult, do not edit: `whitelabel-gambling-pentest`, `gambling-api-crypto-reversal`, `mobile-app-api-contract-extraction`.
