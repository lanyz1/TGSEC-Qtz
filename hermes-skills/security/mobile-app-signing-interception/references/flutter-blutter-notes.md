# Flutter APK notes

## Identify the stack

- `lib/<abi>/libapp.so` + `libflutter.so` -> Flutter AOT (Dart compiled to a snapshot).
- `assets/app-service.js`, `__UNI__`, `uni-app` -> uni-app; read the bundled JS directly.
- `classes.dex` with no `libapp.so` -> native/Java; jadx first.

Check ABIs before planning runtime work:

```bash
unzip -l app.apk | awk '{print $4}' | grep '^lib/' | cut -d/ -f2 | sort -u
```

If only `arm64-v8a`/`armeabi-v7a` is present, an x86_64 emulator will SIGILL on Flutter and the emulator refuses arm64 system images on x86 hosts.

## Blutter

```bash
python3 /opt/blutter/blutter.py <directory> <output-directory>
```

The directory must contain both `libapp.so` and `libflutter.so`. This build takes positional `indir outdir`; `--arch` is not accepted. Blutter detects the Dart version from the snapshot and builds the matching dumper on first run.

Outputs:

- `pp.txt` — object pool. Best source for URL constants, header names, config templates, and brand metadata.
- `asm/<class>.dart` — per-class Dart pseudo-disassembly. Closure entries frequently show `size: -0x1`, meaning the body was not emitted.
- `objs.txt`, `blutter_frida.js`, `ida_script/addNames.py` — object list and runtime/IDA helpers.

## Reading pp.txt

```bash
grep -nE 'https?://|x-[a-z-]+|signKey|networkConfig|appId|appKey|secret' blutter_out/pp.txt | head -50
```

Empty templates are normal: a `Map` with `"signKey": ""` means the value is fetched at runtime from a remote config. Do not conclude the key is absent from the app until you have checked the runtime config URL.

Practical caution: `buildSignature` can be Android `PackageInfo.buildSignature`, not the API signer. Check the surrounding fields (`version`, `buildNumber`, `installerStore`) before chasing it.

The pinyin/IME tables inside `pp.txt` are enormous. Filter with `grep 'String:'` and exclusions (`grep -v 'SELECT\|UPDATE'`) before printing whole regions.

## Disassembling an un-emitted closure

Blutter leaves closure bodies as `size: -0x1`. The closure trampoline calls the real body; disassemble around the listed address:

```bash
aarch64-linux-gnu-objdump -d --start-address=0x... --stop-address=0x... libapp.so
```

The raw disassembly is Dart AOT with no symbols; string-pool references appear as `[pp+0x...]` comments only in blutter output, not in objdump. Use it to identify call targets and field loads, not to reconstruct the whole algorithm by hand.

## Manifest and cleartext

jadx writes the manifest to `jadx_out/resources/AndroidManifest.xml` (not the root). Check:

- `android:usesCleartextTraffic="true"` — HTTP API bases are allowed.
- `res/xml/network_security_config.xml` — `cleartextTrafficPermitted="true"` and trust anchors.
- exported activities/providers and deep-link schemes for alternate entry points.

## Runtime notes

- jadx output only covers the Java/Kotlin shell; the business logic lives in `libapp.so`.
- Java-layer secrets are commonly third-party SDK keys (push, analytics, maps). Treat them as candidates, not conclusions.
- If the app exposes a hidden server-address setting, prefer pointing it at a logging reverse proxy over emulator or Frida work.
