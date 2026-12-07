# APK base-URL patching

Use when a mobile app signs its API requests and no debug server-address override is reachable. The goal is to make the app send its signed requests to a logging reverse proxy you control, without root, Frida, or TLS interception.

## Preconditions

- The APK uses a mutable, uncompressed string constant for its API base (Flutter `libapp.so`, some uni-app bundles). Obfuscated or encrypted strings need runtime capture instead.
- `android:usesCleartextTraffic="true"` or a network-security-config permitting cleartext; otherwise use an HTTPS endpoint with a trusted certificate.
- A public host with port 80 (or 443) reachable from the device.

## Find the candidates

```bash
unzip -p app.apk lib/arm64-v8a/libapp.so > libapp.so
strings -n 8 libapp.so | grep -E 'https?://[^ ]+/v[0-9]?'
# Flutter: also grep the blutter object pool
grep -nE 'https?://' blutter_out/pp.txt | head -40
```

Patch every base URL, including raw-origin fallbacks.

## Length rule

Dart AOT strings are length-prefixed. The replacement must be byte-for-byte the same length:

```python
assert len(old.encode()) == len(new.encode())
```

A one-byte difference can corrupt the snapshot and prevent the app from starting.

### One-byte-short case

If `old` is 23 bytes and your host URL is 24, do not pad or truncate. Use a one-byte path alias:

```text
old: http://198.51.100.7/v1        # 23 bytes
new: http://203.0.113.10/v         # 23 bytes
```

Then rewrite in nginx before the logging proxy:

```nginx
location /v/ {
    rewrite ^/v/(.*)$ /v1/$1 break;
    proxy_pass http://127.0.0.1:8080;
    proxy_set_header Host $host;
    proxy_http_version 1.1;
    proxy_set_header Connection "";
}
```

The app signs the original `/v` path; the real origin receives `/v1`. If the sign covers the path, this will mismatch — check the response and fall back.

## Repack and re-sign

```bash
sdkmanager 'build-tools;33.0.2'
BT=/opt/android-sdk/build-tools/33.0.2
# extract, patch libapp.so, remove old signatures
zip -q -r app-patched-unsigned.apk .
$BT/zipalign -f -p 4 app-patched-unsigned.apk app-patched-aligned.apk
keytool -genkeypair -keystore debug.keystore -alias androiddebugkey \
  -keyalg RSA -keysize 2048 -validity 10000 -storepass android -keypass android \
  -dname 'CN=Android Debug,O=Android,C=US'
$BT/apksigner sign --ks debug.keystore --ks-pass pass:android --key-pass pass:android \
  --out app-patched.apk app-patched-aligned.apk
$BT/apksigner verify app-patched.apk
```

Remove `META-INF/*.SF`, `*.RSA`, `*.DSA`, `*.EC`, `*.MF` before zipping; otherwise the old signature blocks the new one.

## Install and verify

- Uninstall the original app first; the debug key differs and the installer rejects the update with a signature conflict.
- Start `scripts/forward_proxy.py` with `TARGET=http://<origin>` and expose it through nginx with an IP-specific `server_name`.
- Add a static location to that server block (for example `location /tat/ { root /var/www/html; }`) and place the APK there; otherwise the download returns 404.
- Verify the host is externally reachable: `curl https://r.jina.ai/http://<host>/ping`.
- Success gate: a login or registration request appears in `proxy.log` with `x-nonce`, `x-timestamp`, `x-sign`, and a plaintext body. Until then, do not claim capture.
- If the app crashes immediately after re-signing, suspect signature verification or a corrupt snapshot. Fall back to the debug menu, a rooted device with Frida, or a runtime hook.

## After capture

- Replay the captured headers with a different body inside the 30-second window. A business error instead of `signature mismatch` means the sign does not cover the body — test the auth boundary.
- A disabled account still yields a valid signed request; the ban blocks the session, not the sample.
