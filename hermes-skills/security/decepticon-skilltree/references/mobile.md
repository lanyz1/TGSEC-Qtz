# Decepticon 战术层 · mobile（5 张）

> 蒸馏自 BitterSecurity/Decepticon `skills/` 目录。每节保留触发条件、章节骨架与首条可执行命令。


## dynamic
**用途**: iOS dynamic instrumentation on jailbroken device — Frida/Objection setup, SSL Kill Switch pinning bypass, jailbreak-detection bypass, keychain dump, biometric/LAContext bypass, and ObjC runtime method hooking.
**触发词**: ios dynamic frida objection jailbreak ssl kill switch pinning bypass keychain dump biometric faceid touchid lacontext jailbreak-detection palera1n unc0ver checkra1n cycript
**章节**: Prerequisites | Path A: SSL Pinning Bypass | SSL Kill Switch 2 / 3 | Objection pinning disable (preferred for on-demand toggle) | Frida codeshare scripts (NSURLSession / AFNetworking / TrustKit) | Manual Frida script for custom pinners | Path B: Jailbreak-Detection Bypass | Objection built-in | Common detection patterns to hook manually | Liberty Lite / A-Bypass (tweak-side) | Path C: Keychain Dump | Objection keychain dump | Frida hook on SecItemCopyMatching | `kSecAttrAccessible` misconfig findings
```bash
# SSH to device (default Cydia SSH cred: alpine)
ssh root@<device-ip>
# Verify jailbreak + SSH works
id   # should return uid=0(root)
uname -v
```
```bash
frida-ps -U   # lists processes on USB-connected device
```
<!-- src: standard/mobile/ios/dynamic/SKILL.md · 10018B -->

## flutter
**用途**: Flutter app reversing and SSL pinning bypass — reFlutter Dart-AOT patching, BoringSSL bypass, libapp.so static analysis in Ghidra/radare2, Dart snapshot dump, and iOS Flutter.framework notes.
**触发词**: flutter dart aot libapp.so libflutter reflutter boringssl ssl pinning bypass snapshot dump cross-platform jadx-useless tunproxy uber-apk-signer
**章节**: Prerequisites | Step 1: Identify a Flutter App | Step 2: reFlutter Workflow — Patch BoringSSL Pinning | Flutter <= 3.23.x (hardcoded proxy IP) | Flutter >= 3.24.0 (no hardcoded proxy IP — breaking change) | iOS Flutter.framework patching | Step 3: BoringSSL Bypass Mechanism | Step 4: Static Native RE — libapp.so in Ghidra / radare2 | Step 5: Dart Snapshot Dump (Hit-or-Miss) | Step 6: Flutter Plugin Identification | Evidence | ZFP | OPSEC Notes | Severity Table
```bash
# Unzip APK, look for the telltale Flutter artifacts
unzip -o base.apk -d /tmp/apk-out/
ls /tmp/apk-out/lib/arm64-v8a/
# Flutter app: libflutter.so  libapp.so
# Present:     flutter_assets/   kernel_blob.bin (optional, debug)
# jadx shows only the Java bootstrap:
jadx -d /tmp/apk-java /tmp/base.apk
# Expect: ~1 class, LoadLibrary("app"), nothing useful
# Confirm with strings:
strings /tmp/apk-out/lib/arm64-v8a/libflutter.so | grep -i "flutter"
```
```bash
# Patch: supply your Burp listener IP
reflutter base.apk
# reFlutter prompts for IP — enter your Burp machine IP (e.g. 192.168.1.100)
# Output: release.RE.apk (patched, unsigned)
# Sign with uber-apk-signer
java -jar uber-apk-signer.jar --allowResign -a release.RE.apk -o /tmp/
# Install on device
adb install /tmp/release.RE-aligned-signed.apk
# Configure Burp proxy listener on 0.0.0.0:8083 (reFlutter default port is 8083)
# Launch app — HTTPS traffic appears in Burp
```
<!-- src: standard/mobile/flutter/SKILL.md · 9861B -->

## il2cpp
**用途**: Unity IL2CPP game reversing — Il2CppDumper metadata recovery, global-metadata.dat decryption, IDA/Ghidra symbol restore via generated scripts, Frida method hooking, IAP/license bypass, and zygisk-il2cpp-dumper for obfuscated metadata.
**触发词**: unity il2cpp libil2cpp.so global-metadata.dat il2cppdumper il2cppinspector mono game reversing anti-cheat license iap inapp purchase ghidra ida symbol restore zygisk
**章节**: Prerequisites | Step 1: Identify Unity IL2CPP App | Step 2: Recover Symbols with Il2CppDumper | Step 3: Apply Symbols in Ghidra / IDA | Ghidra (via MCP ghidra server — batch mode) | IDA (host-side) | Step 4: Frida Runtime Hooking | Hook via RVA from dump.cs | Static libil2cpp.so patch (persistent, no Frida needed) | Step 5: Encrypted / Obfuscated global-metadata.dat | Detect obfuscation | Common obfuscation patterns | zygisk-il2cpp-dumper (runtime dump, bypasses all static obfuscation) | Step 6: Il2CppInspector (Alternative — Richer Output)
```bash
unzip -o base.apk -d /tmp/apk-out/
# Confirm IL2CPP backend
ls /tmp/apk-out/lib/arm64-v8a/
# Must contain: libil2cpp.so
ls /tmp/apk-out/assets/bin/Data/Managed/Metadata/
# Must contain: global-metadata.dat
# If only libmono.so present → Mono backend (smali/jadx works; this skill N/A)
# If libil2cpp.so present but no global-metadata.dat → encrypted/obfuscated (go to Step 5)
file /tmp/apk-out/lib/arm64-v8a/libil2cpp.so
# output: ELF 64-bit LSB shared object, ARM aarch64
```
```bash
# Extract libs from APK
cp /tmp/apk-out/lib/arm64-v8a/libil2cpp.so /tmp/
cp /tmp/apk-out/assets/bin/Data/Managed/Metadata/global-metadata.dat /tmp/
# Run Il2CppDumper (mono CLI on Linux/macOS)
mono Il2CppDumper.exe /tmp/libil2cpp.so /tmp/global-metadata.dat /tmp/dump-output/
# Windows .NET:
# Il2CppDumper.exe <libil2cpp.so> <global-metadata.dat> <output-dir>
```
<!-- src: standard/mobile/android/il2cpp/SKILL.md · 10360B -->

## mobile-android
**用途**: Android APK pentest workflow — apktool/jadx static, Frida dynamic instrumentation, SSL pinning bypass, root detection bypass, intent fuzzing, keystore extraction.
**触发词**: android apk apk-extract jadx apktool frida objection mobsf ssl pinning root detect intent webview
**章节**: 1. Static — decompile + inspect | Pull APK | Decompile | MobSF automated triage | Manifest review | Secrets sweep | 2. Dynamic — Frida + Objection | Setup | Bypass SSL pinning (Frida codeshare scripts) | Bypass root detection | Intercept TLS | Hook arbitrary functions | 3. Common Android-specific attack surface | 3.1 Insecure deeplinks / intents
```bash
# Listed apps on connected device
adb shell pm list packages -3            # third-party only
adb shell pm path com.target.app         # find APK path
adb pull /data/app/.../base.apk /tmp/
# Or from Google Play
gplaycli -d com.target.app -f /tmp/      # CLI Play store dump
# Or from third-party APK mirrors (apkpure / apkmirror)
```
```bash
# Smali (low-level)
apktool d base.apk -o /tmp/apk-smali
# Java pseudo-code (jadx)
jadx --output-dir /tmp/apk-java base.apk
# Or jadx-gui for interactive
# Combine for full picture
```
<!-- src: standard/mobile/android/SKILL.md · 7341B -->

## mobile-operator-specialist-methods
**用途**: Evidence-led mobile operator technical methods and evidence interpretation for the relevant environment.
**触发词**: mobile_operator investigation methodology technical evidence handoff
**章节**: Static and runtime analysis | Dynamic evidence interpretation
<!-- src: standard/mobile/specialist-methods/SKILL.md · 1756B -->