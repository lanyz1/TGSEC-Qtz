---
name: mobile-signed-api-proxy-capture
aliases: ["每个请求都带签名", "签名算不出来怎么重放", "改完包签名就报错", "app请求签名怎么还原"]
description: Use when an app signs API calls you cannot replicate. 口语：手机端每个请求都有签名
version: 1.0.0
tags: [mobile, api, signature, proxy, flutter, apk, interception]
---

# Mobile Signed API Proxy Capture

When an app attaches a per-request signature (`x-sign`, `sign`, HMAC over nonce+timestamp+body) and the signer is buried in Dart AOT, a native `.so`, a shield SDK, or a remote config, stop guessing the formula. **Make the app sign for you**: replace its API base URL with your own reverse proxy, let it send real signed requests, log them, and forward them to the real backend.

## When to use

- Every request carries a fresh nonce/timestamp/sign.
- Static extraction of the signer failed (key not in the APK, native SDK, encrypted config).
- Frida/MITM is unavailable (non-rooted device, pinning, native HTTP stack).
- You need real samples to reverse the formula, test what the server binds, or replay within the timestamp window.

## Procedure

### 1. Extract every candidate base URL with its exact byte length

```bash
strings -n 6 libapp.so | grep -oE 'https?://[a-zA-Z0-9._:/-]+' | sort -u
```

For Flutter, also read blutter's `pp.txt`; it lists URLs and the `networkConfig`/`baseUrl` template. Record `len(url.encode())` for each. Multiple URLs are normal: primary, fallbacks, and per-brand hosts.

### 2. Patch only same-length strings

```bash
python3 scripts/patch_dart_urls.py app.apk mapping.json out-unsigned.apk
```

- Dart AOT string objects carry a length prefix; changing the byte count corrupts the snapshot. **Same-length replacement is mandatory.**
- For shorter URLs, use a same-length path variant (e.g. `http://IP/v` instead of `/v1`) and rewrite it server-side; for longer ones add a trailing slash or `:80`.
- If a URL cannot be matched in length, leave that fallback unpatched and patch the others. Do not edit the snapshot layout.

### 3. Re-sign and install

```bash
rm -f META-INF/*.SF META-INF/*.RSA META-INF/*.MF
zip -q -r ../out-unsigned.apk .
zipalign -f -p 4 out-unsigned.apk out-aligned.apk
apksigner sign --ks debug.keystore --ks-pass pass:android --key-pass pass:android --out out.apk out-aligned.apk
apksigner verify out.apk
```

**Uninstall the original app first.** A debug-key build cannot update a production-signed install (`INSTALL_FAILED_UPDATE_INCOMPATIBLE`).

### 4. Expose the proxy where the device can reach it

If cloud security groups block 8080 but port 80 is open, add an **IP-specific** nginx server block (exact `server_name <public-ip>` wins over `default_server`):

```nginx
server {
    listen 80;
    server_name <public-ip>;
    location = /ping { proxy_pass http://127.0.0.1:8080/ping; }
    location /v1/ { proxy_pass http://127.0.0.1:8080; proxy_http_version 1.1; proxy_set_header Host $host; proxy_set_header Connection ""; }
    location /v/  { rewrite ^/v/(.*)$ /v1/$1 break; proxy_pass http://127.0.0.1:8080; proxy_http_version 1.1; proxy_set_header Host $host; proxy_set_header Connection ""; }
}
```

Verify from outside, not with a loopback curl: `curl -sS https://r.jina.ai/http://<public-ip>/ping` returns `pong` only if the public path works.

### 5. Run a logging reverse proxy

Use `templates/logging_reverse_proxy.py` (`TARGET_BASE` = real origin).

- Log method, path, all headers, raw body, and response status/body.
- Drop hop-by-hop headers and `Host`; preserve `x-nonce`, `x-timestamp`, `x-sign`, `token`, `content-type`.
- Forward the body **unchanged** — the signature is over the bytes the app sent.
- If the real API 404s the app's health probe (`GET /v1/`) and the app stalls before login, return a synthetic 200 `{"code":0,"msg":"ok","data":{}}` for that path only.

### 6. Expect the remote config to override your patch

Many apps load `networkConfig.baseUrl` / `signKey` from a config JSON at startup; that value wins over hardcoded strings. The app may send a handful of requests through your proxy (login, profile, wallet) and then switch to the real API. Persist the override through the app's hidden debug page (search `设置接口地址` / `setApiAddressHint` in `pp.txt`) or by patching/serving the config URL. Until then, capture everything possible in the pre-config window.

A native shield (`libcf-msc.so`, `AppVest.init`, QLCK-style `initQLCK`/`qlckServiceUrl`) may map domains in native code and bypass hardcoded URL patches entirely — check for it before assuming the patch failed.

### 7. Use the captured samples

- Test no-key formulas against the **exact** captured body/path/query, never a hand-built body.
- To learn what the server binds, replay a freshly captured signed request to a different **read-only** path with the same nonce/timestamp/sign inside the window. Data back = sign is not path-bound; `签名不一致` = it is.
- Timestamps are usually milliseconds; windows are commonly 30s. Capture and replay in the same second.
- Never mutate the body on a write endpoint; pick a GET for the binding test.

## Pitfalls

- **Length-changing a Dart string corrupts the AOT snapshot.** Same byte count or do not patch it.
- **Uninstall the original before installing the debug-signed build.**
- **Flutter arm64-only APKs do not run on the stock x86_64 Android emulator** (`SIGILL`), and the official emulator refuses arm64 images on x86 hosts. Plan for a real device or a Windows emulator with ARM translation before investing in the patch.
- **A `/v1/` 404 from the real API can stall the app before login.** Return the synthetic health response.
- **Log responses, not just requests.** The server's text says whether the sign, the account, or the body failed.
- **Do not assume the sign covers only nonce+timestamp.** The fresh-sample path-swap is the cheap discriminator.
- **Do not confuse a signature failure with a disabled account.** A 400 with a short JSON body must be read before changing the crypto.

## Files

- `templates/logging_reverse_proxy.py` — JSONL-logging forwarder with `/ping` and synthetic health path.
- `scripts/patch_dart_urls.py` — same-length URL patcher + APK repackager.

## Related

- `mobile-app-api-contract-extraction` — recover endpoints/keys from the APK first.
- `flutter-app-reverse` — blutter / `pp.txt` workflow.
- `offline-api-signer-replication` — when the signer can be lifted and run offline instead.

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `patch_dart_urls.py` | Same-length patch of Dart AOT strings in an APK, then repack. |

```bash
cd /root/.hermes/skills/security/mobile-signed-api-proxy-capture/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
