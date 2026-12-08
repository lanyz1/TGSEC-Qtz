---
name: mobile-app-signing-interception
aliases: ["app接口签名抓包改不了", "改baseURL把流量导过来", "签名后的请求怎么拦"]
description: "Use when mobile API calls are signed: capture, redirect, or patch the app's base URL."
---

# Mobile App Signing Interception

Scope: getting from "every request returns signature mismatch" to a working API session. For generic APK decompilation and backend chains see `mobile-app-pentest`; this card is the signing/interception playbook.

## Decide the path before touching an emulator

1. **Static first.** Unzip the APK and identify the stack: `lib/*/libapp.so` = Flutter, `assets/app-service.js` = uni-app, `classes.dex` only = native/Java.
2. **Search for a debug server override.** Strings such as `设置接口地址`, `设置服务器接口地址`, `server address`, `http log`, `debug` mean the app can be pointed at your own host. If present, this is the cheapest path: no root, no Frida, no certificate pinning.
3. **If there is no reachable override, patch the hardcoded API base URLs in `libapp.so` to your own host** (same-byte-length replacement, then repack/re-sign; see below). More invasive than the debug menu: the app must be reinstalled under a different signature, and some apps verify it.
4. **Runtime capture next.** A real ARM phone with Frida spawn (rooted) or a rooted device; hook the signer and dump the key and plaintext.
5. **MITM last.** Pinning bypass plus a proxy is the slowest and most fragile option.

Do not start by brute-forcing the signature algorithm. If the key is not in the APK, guessing schemes wastes hours.

## Flutter static recon

```bash
unzip -l app.apk | grep -E 'lib/|assets/'
unzip -p app.apk lib/arm64-v8a/libapp.so > libapp.so
unzip -p app.apk lib/arm64-v8a/libflutter.so > libflutter.so
strings -n 6 libapp.so | grep -Ei 'https?://|x-[a-z-]+|sign|nonce|timestamp|secret|appid|token' | sort -u
```

Blutter (this version takes positional args, **no `--arch`**):

```bash
python3 /opt/blutter/blutter.py <dir_with_libapp_and_libflutter> blutter_out
```

Read `blutter_out/pp.txt` first — it is the object-pool dump and usually contains:

- API base URLs and config URLs (`https://file.<domain>/...json`)
- custom header names (`x-nonce`, `x-timestamp`, `x-sign`)
- the config template with empty values (`signKey`, `baseUrl`)
- brand/UUID/numeric constants and feature flags

```bash
grep -nE 'https?://|x-sign|x-nonce|x-timestamp|signKey|networkConfig' blutter_out/pp.txt | head -40
```

`asm/*.dart` contains functions; closures often show `size: -0x1` (not disassembled). Disassemble the closure body directly:

```bash
aarch64-linux-gnu-objdump -d --start-address=0x... --stop-address=0x... libapp.so
```

jadx only gives the Java shell. The manifest is at `jadx_out/resources/AndroidManifest.xml`; check `android:usesCleartextTraffic` and `network_security_config`. Java-layer secrets are often third-party SDK keys (push, analytics); verify before treating one as the business key.

## Emulator architecture trap

- An x86_64 emulator with `libndk_translation` cannot execute Flutter arm64: `Fatal signal 4 (SIGILL)` immediately after Flutter init.
- The current Android emulator (QEMU2) refuses arm64 system images on an x86_64 host: `Avd's CPU Architecture 'arm64' is not supported`.
- For arm64-only APKs use a real ARM phone, a rooted ARM device, or stay static with blutter. Do not spend a build cycle on an arm64 AVD on x86.
- No-phone option: a Windows Android emulator with ARM translation (MuMu 12 / LDPlayer 9 / BlueStacks 5 64-bit) may run the app; verify it launches before relying on it.

## Hidden server-address override + logging reverse proxy

This is the highest-yield technique when the app ships a debug menu.

1. Trigger the hidden settings: long-press a settings row such as `上传日志` or `关于`, or tap the version number 7 times. Labels to look for: `设置接口地址`, `设置服务器接口地址`, `设置TCP地址`, `http log`.
2. Confirm cleartext is allowed: `android:usesCleartextTraffic="true"` or a network-security-config with `cleartextTrafficPermitted="true"`.
3. Set the API base to `http://<your-public-ip>/v1`.
4. Run `scripts/forward_proxy.py` locally; expose it on port 80 through nginx with an **IP-specific** `server_name` so the default site is untouched.
5. The app sends signed requests to you; the proxy logs headers and body and forwards them unchanged to the real origin. The app is now a signing oracle, and every `x-nonce`/`x-timestamp`/`x-sign` and plaintext body is captured.

```nginx
server {
    listen 80;
    server_name <your-public-ip>;
    location = /ping { proxy_pass http://127.0.0.1:8080/ping; }
    location /v1/ {
        proxy_pass http://127.0.0.1:8080;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header Connection "";
        client_max_body_size 50m;
    }
    access_log /var/log/nginx/app_proxy.log;
}
```

- Keep nginx logs under `/var/log/nginx`; the worker cannot write `/root`.
- Verify external reachability before asking the user to test: `curl https://r.jina.ai/http://<ip>/ping` fetches from Jina's network, or use a port checker.
- Cloud security groups commonly allow 80/443 and block high ports; port 80 is the reliable exposure.

If the sign covers the Host or full URL, forwarding fails with a signature mismatch. Capture the request and replay it to the real origin within the timestamp window, or move to Frida to dump the key.

## No debug override: same-length base-URL patching

When the hidden settings dialog has no reachable entry, or the app has none, redirect its hardcoded API bases to your proxy by editing `libapp.so`.

1. Collect every base URL from `pp.txt` and `strings` — primary, alternates, and raw-origin fallbacks.
2. Replace each with a URL of **exactly the same byte length**. Dart AOT strings are length-prefixed; one extra byte corrupts the snapshot. Assert `len(old) == len(new)` before writing.
3. If a URL is one byte shorter than your host URL, do not pad it. Point it at a one-byte path alias (for example `http://<host>/v`) and add an nginx rewrite in front of the logging proxy: `rewrite ^/v/(.*)$ /v1/$1 break;`
4. Patch **every** base URL. The app may silently fall back to an unpatched origin; a real business error while `proxy.log` stays empty is the tell.
5. Repack and re-sign:
   - delete `META-INF/*.SF`, `*.RSA`, `*.DSA`, `*.EC`, `*.MF`
   - `zip -r`, `zipalign -f -p 4`, `apksigner sign` with a debug keystore
   - `sdkmanager 'build-tools;33.0.2'` supplies `zipalign` and `apksigner`
   - `apksigner verify`
6. Host the APK on the same nginx (add a static location such as `location /tat/ { root /var/www/html; }` to the IP-specific server block). Tell the user to **uninstall the original app first**: the debug signature differs and installation fails with a signature conflict.
7. Success gate: do not claim capture until a signed request appears in the proxy log. If the app crashes immediately after re-signing, suspect signature verification or a corrupted patch; fall back to the debug menu, a rooted device, or Frida.

After a sample is captured, test whether the sign covers only nonce and timestamp: replay the same headers with a different body or account inside the 30-second window. A business error instead of `signature mismatch` means the sign does not cover the body — an auth-bypass primitive. Do not test this against a production account you do not own.

## Sign-header ladder

Send the request with no auth headers, then add one at a time; well-built middleware names the next missing item:

```
missing x-nonce -> missing x-timestamp -> time delta over 30s -> data signature mismatch
```

- Timestamps are usually milliseconds: `date +%s%3N`; the window is commonly 30s.
- Once the ladder reaches "signature mismatch", the remaining unknown is the key or the exact canonical string. Get a runtime sample; do not brute hundreds of schemes.
- A disabled/banned account still yields a valid signed request: send one login and capture it before pivoting. The ban blocks the session, not the signature capture.
- A 32-hex or UUID string near a URL block may be a brand ID or config key, not the sign key. Test it; do not assume.

## Config-domain and shield pitfall

- A config domain such as `file.<domain>` can have **no public DNS** while the app still fetches it. Native shield SDKs (for example QLCK-style `com.cf.msc.sdk.AppVest` plus `libcf-msc.so`) map business domains inside the app.
- Grep `libapp.so` and every `.so` for `[QLCK]`, `AppVest`, `qlckServiceUrl`, `initQLCK`; the config URL is often in `pp.txt`.
- The config JSON commonly holds `signKey`, `baseUrl`, OSS keys, and the shield URL — it is the crown jewel. If it is unreachable, pivot to runtime capture instead of guessing.
- Do not ask the user to open the config domain in a browser: the shield maps it only inside the app, so their browser fails too. Ask for a signed request or patch the app's base URL instead.

## Admin/API surface discovery

- `curl 'https://crt.sh/?q=%25.<domain>&output=json'` and parse `name_value` — this finds `admin.`, `pay.`, `tcp.` subdomains that DNS brute force misses.
- If `admin.<domain>` returns 403 on every path, it is nginx allow/deny, not a routing bug. `X-Forwarded-For`, `X-Real-IP`, and `True-Client-IP` only work when proxy trust is misconfigured.
- Full-port scan the admin IP: `nmap -sS -Pn -p- --min-rate 3000 --open <ip>`. Admin and API services often sit on a high port without the whitelist.
- `OPTIONS` and the CORS `Access-Control-Allow-Headers` on a Go API reveal custom auth headers (`x-admin-password`, `appid`, `noncestr`, `sign`) even when every path returns 404.

## While blocked

Do not end the engagement at the first wall. Pivot to another surface (admin discovery, alternate ports, subdomains, the app's TCP service) and keep the proxy or listener running so a user-provided artifact can be used immediately.

## Reporting a blocker

When the only missing piece is a runtime artifact, ask for the smallest one: one login request, the config JSON, or a network vantage point. Name the single cheapest action and what it unlocks; do not present a menu of generic options.

## Cleanup hygiene

- Do not `pkill -f '<pattern>'` when the pattern appears in the pkill command line itself — it kills the shell. Use the PID or `pkill -x <name>`.
- Remove emulator AVDs and data images before creating a different-architecture AVD; they consume several GB and the emulator will not boot without free space.

## Support files

- `scripts/forward_proxy.py` — logging reverse proxy with `/ping` health endpoint and JSON-line capture.
- `scripts/patch_apk_urls.py` — same-length `libapp.so` URL patcher with repack and re-sign.
- `references/flutter-blutter-notes.md` — APK layout detection, blutter outputs, closure disassembly, manifest paths.
- `references/apk-base-url-patching.md` — exact patch/repack/sign commands, the one-byte alias case, and signature-verification fallbacks.

---

## 脚本清单

本卡自带 2 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `forward_proxy.py` | Logging reverse proxy for signed mobile API requests. |
| `patch_apk_urls.py` | Patch same-length URL constants in an APK's libapp.so, then re-sign. |

```bash
cd /root/.hermes/skills/security/mobile-app-signing-interception/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
