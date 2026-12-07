# Flutter request capture (when the proxy sees nothing)

Use when blutter gives you the endpoint but every header/param guess returns 500, or mitmproxy records zero flows.

## Why the proxy is empty

Flutter's Dio/HttpClient often ignores the Android system proxy. mitmproxy on `10.0.2.2:8080` sees nothing even though the app is online. Capture at the emulator's link layer instead.

## Sequence

1. Create the AVD with enough disk and RAM; the default userdata can exceed free space:
   - edit `~/.android/avd/<name>.avd/config.ini`: `disk.dataPartition.size=2147483648`, `hw.ramSize=2048`
   - or launch with `-partition-size 2048`.
2. Start with packet capture:
   `emulator -avd <name> -no-window -no-audio -no-snapshot -gpu swiftshader_indirect -no-boot-anim -writable-system -partition-size 2048 -tcpdump /root/cases/<case>/emu.pcap`
3. Wait for `sys.boot_completed=1` (poll `adb shell getprop`; `adb wait-for-device` can time out).
4. `adb install -r app.apk`; `adb shell pm clear <pkg>`; launch `am start -n <pkg>/<activity>`.
5. Give it 10-20 s, then `adb emu kill` and read the pcap:
   `tcpdump -A -r emu.pcap 'tcp port 80' | grep -B5 -A15 '<endpoint>'`
6. Copy the exact query string and headers into your client; do not normalize them.

## Notes

- arm64-only apps crash with SIGILL on an x86_64 emulator after the first request. That is enough: the first request (config/login) is already in the pcap. Do not spend time making the whole app run.
- The real request may use `plat=1` rather than `platform=android`, and an empty `Channel/` in `X-App-UA` even when the invite code is non-empty. Guessing `Channel/<code>` produces 500s.
- `FlutterSharedPreferences.xml` (via `adb root`) caches the config response; read it after the first launch for keys/tokens even if the app crashes later.
