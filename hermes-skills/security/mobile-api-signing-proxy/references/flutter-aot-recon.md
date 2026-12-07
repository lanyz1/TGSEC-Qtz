# Flutter/AOT recon for signed APIs

Goal: get the API base URLs, header names, config URLs, and hidden debug entries out of an APK before deciding whether to patch the base URL.

## 1. ABI and packaging

```bash
unzip -l app.apk | grep 'lib/'
```

- Only `arm64-v8a` (and maybe `armeabi-v7a`) means an x86_64 emulator will throw `SIGILL` on Flutter arm64 code. The Android emulator also refuses an arm64 system image on an x86 host (`Avd's CPU Architecture 'arm64' is not supported ... on x86_64 host`). Do not sink time into that path; use a real ARM device, a Windows emulator with ARM translation, or hand a patched APK to the user.
- `lib/*/libapp.so` = Dart AOT application code. `lib/*/libflutter.so` = engine.
- `assets/flutter_assets/` may contain `AssetManifest.bin`, JSON, or plugin assets, but release builds usually have no readable Dart source.

## 2. Strings first

```bash
unzip -p app.apk lib/arm64-v8a/libapp.so > libapp.so
unzip -p app.apk lib/arm64-v8a/libflutter.so > libflutter.so
strings -n 6 libapp.so | grep -E 'https?://|x-(sign|nonce|timestamp)|signKey|/v[0-9]/|appid|secret'
strings -n 6 libapp.so | grep -E '设置接口地址|设置TCP地址|服务器接口|开发者|http log'
```

Look for:

- API base URLs (`https://app.example.com/v1`, direct origin IPs, backup domains).
- Auth header names (`x-sign`, `x-nonce`, `x-timestamp`, `token`, `appid`, `noncestr`).
- Config URLs (`https://file.example.com/tat.json`) and `signKey`/`baseUrl` templates.
- Hidden debug settings: Chinese apps often ship a `设置接口地址` / `设置服务器接口地址` dialog. If the user can open it, no APK patch is needed; otherwise patch the base URL.

## 3. jadx vs blutter

- `jadx -d jadx_out app.apk` only recovers the Java/Kotlin shell. For Flutter, that is plugin registration, push SDKs, and native-loader glue — not the Dart API client.
- Use blutter for `libapp.so`:

```bash
python3 /opt/blutter/blutter.py <dir-with-libapp.so-and-libflutter.so> blutter_out
```

Then search:

```bash
grep -nE 'String: "(.*/v[0-9]|x-sign|x-nonce|signKey|设置接口地址)' blutter_out/pp.txt
ls blutter_out/asm | head
```

`pp.txt` is the object pool (strings, maps, closures); `asm/` has per-class pseudo-disassembly. Interceptor closures (e.g. a Dio `onRequest`) often show as `[closure] ... size: -0x1` and are not fully disassembled; the strings and surrounding class names still identify the layer.

## 4. Manifest and cleartext

After jadx, the manifest may be at `jadx_out/resources/AndroidManifest.xml` (not always the root). Check:

```bash
grep -i 'usesCleartextTraffic' jadx_out/resources/AndroidManifest.xml
cat jadx_out/resources/res/xml/network_security_config.xml
```

`usesCleartextTraffic="true"` or `<base-config cleartextTrafficPermitted="true">` is required for a plain-HTTP capture proxy. If cleartext is blocked, use HTTPS with a trusted certificate or a rooted-device route.

## 5. Host-side surface

Before/while reversing the client, map the server:

- `crt.sh` for `%.target.com` gives admin/pay/tcp/sitemap subdomains.
- Full TCP scan the admin/API IP; a 403 on the admin host is often an IP allowlist, and an alternate port may expose the same API with permissive CORS.
- `OPTIONS` on the API + `Access-Control-Allow-Headers` reveals the real auth header names (`x-admin-password`, `appid`, `noncestr`, `sign`, `timestamp`).
- Missing-header ladders reveal the required auth headers one at a time (`缺少x-nonce` -> `缺少x-timestamp` -> `时间差超过30秒` -> `数据签名不一致`). Timestamps are often milliseconds with a ~30s skew.
