---
name: mobile-api-signing-proxy
aliases: ["app签名怎么中转改包", "请求带sign改不了包", "密钥不知道签名怎么过"]
description: Use when an app signs API requests and key is unknown. 口语：怎么中转着把包改掉再发出去
---

# Mobile API Signing Proxy

## 脚本清单

本卡的可执行件在 `scripts/`，直接调，不用自己拼：

- `scripts/patch_apk_baseurl.py`（4071B）— python3 patch_apk_baseurl.py app.apk out.apk \ 'https://api.example.com/v1=http://1.2.3.4/v1' \ 'https://api2.
  `python3 scripts/patch_apk_baseurl.py` ｜ 参数 --keystore --ks-pass --alias
- `scripts/signing_capture_proxy.py`（4837B）— Transparent logging reverse proxy for signed mobile-API capture. Listens on HTTP, writes every request (method
  `python3 scripts/signing_capture_proxy.py` ｜ 参数 --port --target --log --health-path --health-body --probe-path --probe-log

占位符 `<host>` / `<token>` 按现场替换；带 `-h` 的先跑一遍看全参。

## When to use

- The app sends `x-sign` / `x-nonce` / `x-timestamp` (or `sign`/`noncestr`/`appid`) and you do not have the key or algorithm.
- The signing key is loaded from a config URL that is dead, DNS-split, or otherwise unreachable from your host.
- Static analysis (jadx/blutter) gave you the header names but not a usable signer.
- You need **valid signed traffic** and a working session, not just a reverse-engineering exercise.

## Core idea

Do not fight the signer. **Redirect the app's hardcoded API base to a server you control, and run a transparent logging reverse proxy to the real origin.** The app keeps working, signs every request with its real key, and you capture the exact headers and bodies. You can then replay/probe with fresh signatures.

## Procedure

1. **Recon the binary** — follow `references/flutter-aot-recon.md`. Extract `libapp.so`, list API base URLs, header names, config URLs, and any hidden debug strings (`设置接口地址`, `signKey`, `http://`/`https://`).
2. **Confirm cleartext HTTP is allowed** — `usesCleartextTraffic="true"` or `network_security_config` with `cleartextTrafficPermitted="true"`. Without it, plain-HTTP proxying fails; use HTTPS with a trusted cert or another route.
3. **Patch every hardcoded API base with a same-length URL** — Dart AOT strings are length-prefixed, so `old` and `new` must have identical byte length. Use `scripts/patch_apk_baseurl.py`. If the original is 23 bytes and your URL is 24, do **not** change the length: use a 23-byte alias path (e.g. `http://YOUR_IP/v`) and add an nginx `rewrite ^/v/(.*)$ /v1/$1 break;`.
4. **Repack and sign** — unzip, replace `lib/arm64-v8a/libapp.so`, drop `META-INF/*.SF|RSA|DSA|EC|MF`, zip, `zipalign -p 4`, `apksigner sign` with a debug keystore, `apksigner verify`. The script does all of it.
5. **Host on port 80, not 8080** — provider security groups often filter 8080. Add an nginx `server` block with `server_name YOUR_IP;`, `location /v1/` proxying to the local capture proxy, and a `location /v/` rewrite if you used the short alias. Serve the patched APK under `/tat/` so the user can download it. Verify external reachability with `curl https://r.jina.ai/http://YOUR_IP/ping` (Jina fetches from its own network).
6. **Run the capture proxy** — `scripts/signing_capture_proxy.py` logs method/path/headers/body as JSONL, forwards to the real origin preserving method/path/body, returns the real response. Special-case the app's health check (often `GET /v1/`) with a synthetic `200 {"code":0,"msg":"ok"}` when the origin 404s it; otherwise the app stalls before the login page.
7. **Hand the patched APK to the user** — they must **uninstall the original first**; a debug-signed APK conflicts with the release signature. Have them log in (even a disabled account produces valid signed samples) or register a new account. All requests land in the capture log.
8. **Analyze** — the session token is in the `token` header. Try offline sign formulas against the samples (MD5/SHA1/HMAC over nonce, timestamp, path, query, body, token). If no formula hits, the key is still unknown; do not conclude the sign is uncrackable.
9. **Probe what the signature covers** — use the proxy's one-shot probe: on the next signed GET, immediately replay the same `x-nonce`/`x-timestamp`/`x-sign`/`token` to a **different read-only path** within the 30-second window. If the origin returns data, the path is not signed and you can enumerate GETs with a fresh captured sign; if it returns a sign-mismatch error, the path is covered. Repeat for body on a POST.

## Pitfalls

- **Same-length only.** Changing a Dart AOT string length corrupts the snapshot. Count bytes before patching; if the replacement is longer, shorten the path/alias or leave that URL unpatched.
- **Uninstall the original app first.** A debug-signed APK will not install over the release build (`INSTALL_FAILED_UPDATE_INCOMPATIBLE`), and the user may silently fall back to the old app — no traffic reaches your proxy.
- **Health-check 404 stalls the app.** If the app calls `GET /v1/` and the origin returns 404, it may never reach the login page. Synthesize a 200 with the expected JSON shape.
- **Empty `x-sign` on pre-login requests is normal.** The interceptor adds the headers before the sign key/config is loaded. Judge signing only on business requests after login/config.
- **Timestamp is milliseconds and the server enforces a ~30s skew.** A captured request is only replayable immediately. Run the probe from inside the proxy, not minutes later.
- **Do not assume the sign covers the body or path.** Prove it with a fresh-sample probe before building an enumeration plan on that assumption.
- **Do not burn time on arm64-only Flutter in an x86 emulator.** An x86_64 emulator throws `SIGILL` on Flutter arm64, and the Android emulator refuses an arm64 system image on an x86 host (`Avd's CPU Architecture 'arm64' is not supported ... on x86_64 host`). Use a real ARM phone or a Windows emulator with ARM translation (MuMu 12 / LDPlayer 9 / BlueStacks 5 64-bit), or give the patched APK to the user.
- **Signature checks may crash a repacked app.** If it dies on launch, fall back to a rooted emulator and edit the app's SharedPreferences/API base directly, or ask the user for a phone-side capture.
- **Full-port scan the admin/API host.** A 403 on `admin.example.com` is often just an IP allowlist; alternate ports (e.g. 14443) may expose the same API with permissive CORS. `Access-Control-Allow-Headers` frequently lists the real auth headers (`x-admin-password`, `appid`, `noncestr`, `sign`, `timestamp`).
- **Runtime config may live outside the APK.** If `signKey`/`baseUrl` are fetched from a dead domain, the app gets them through a native shield/proxy layer. Patching only the API base is still enough to capture signed traffic; do not block on recovering the config file.

## Files

- `scripts/patch_apk_baseurl.py` — same-length `libapp.so` URL replacement + zipalign + apksigner pipeline.
- `scripts/signing_capture_proxy.py` — JSONL logging reverse proxy with synthetic health response and one-shot sign-coverage probe.
- `references/flutter-aot-recon.md` — APK/Flutter recon: strings, blutter, pp.txt, manifest checks, hidden debug settings.
