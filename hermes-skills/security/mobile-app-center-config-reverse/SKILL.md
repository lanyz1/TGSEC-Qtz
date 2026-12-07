---
name: mobile-app-center-config-reverse
aliases: ["app拉配置带个加密code", "配置接口code参数加密", "app中心配置解不开"]
description: Use when an app fetches an encrypted ?code= config.
tags: [cod, fetches, encrypted]
---

# Mobile App Center Config Reverse

Use when a hybrid/native app (uni-app shell, gambling/scam platform) fetches an encrypted "center config" from `?code=<site>`, and the goal is to enumerate every site/line or to find an admin/origin endpoint.

## Procedure

1. **Pull the current package, not an old case copy.**
   - `curl -k -sSL '<download-page>' -D- -o app.apk`; a 302 to `*.apk` is common. Record size/hash.
   - Old APKs may use a rotated key; always re-pull from the live download page.
2. **Unpack and decompile every dex.**
   - `unzip -o app.apk 'classes*.dex' -d dex/`
   - `for d in dex/classes*.dex; do jadx -d jadx_out "$d"; done`
   - `grep -rn 'decryptCenterData\|Cipher.getInstance\|GCMParameterSpec\|SecretKeySpec' jadx_out/sources`
3. **Read the decrypt method; do not guess from strings.**
   - The real key/IV are literals in the method: `new SecretKeySpec("<32-byte-key>".getBytes(), "AES")` and `new GCMParameterSpec(128, "<12-byte-iv>".getBytes())`.
   - **Other 32-hex strings in the dex are decoys.** Test them only after the method's literals fail.
4. **Fetch and decrypt the server config.**
   - `GET https://<edge>/?code=<site>` (site codes from `get_setting` / H5 `window.siteCode`). The CF `service` vhost root may 404; use the site root on the direct edge IP with `Host: <ip>:<port>`.
   - Body: `{"status":true,"data":{"data":"<base64url>"}}`. base64url-decode, AES-GCM with the extracted key/IV, strip the 16-byte tag.
   - `fix.<domain>?code=<site>` and the random `storagesproxy`/`cent*` hosts return the same encrypted line list.
5. **Interpret the plaintext.** Usually only `center_domain` + `site_domain` — a line list of API hosts and brand domains. It does **not** contain DB/admin credentials.

## Pitfalls

- **Do not use the app's `Authorization: base64(iv)` domain-check protocol for the center config.** The center config uses the fixed IV from `decryptCenterData`; sending a random IV gives `MAC check failed` every time.
- **The config is a line list, not a data source.** It enumerates brands/edges; it does not reach the user table. Do not present it as member data.
- **A `?code` response that changes length per request and returns no IV header is not decryptable with a guessed key.** Extract the key from the current package.
- **When every line domain resolves to the same 3-4 CDN IPs (wildcard), DNS brute/history is dead.** See `references/cdn-edge-vs-origin.md`.
- **If the user demands "all users", keep attacking but separate controlled accounts from the full DB.** See `references/member-data-chain.md`.

## Egress

- A direct edge IP may ban the source after heavy scanning; use benchmarked CN proxies and the `Host: <ip>:<port>` header to keep the edge vhost.
- Cloudflare vhosts rate-limit a burst after ~2k requests; move to the direct edge via a proxy instead of waiting.
- Benchmark proxies against the real login endpoint and keep only <2 s responders; round-robin over dead/slow proxies stalls the queue.

## References

- `references/cdn-edge-vs-origin.md` — edge vs origin, wildcard DNS, why the origin is hidden.
- `references/member-data-chain.md` — account takeover chain, PII fields, hard limit and reporting rule.
