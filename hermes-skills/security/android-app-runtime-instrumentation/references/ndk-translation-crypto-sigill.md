# PMULL / GHASH SIGILL on x86_64 emulators - full diagnosis walkthrough

Reference case (2026-10): a Flutter+TIM-SDK IM app (`com.imapp.gzfc`, arm64-only) crashed ~2 s after launch on an
Android 11 x86_64 AVD. UI thread came up; the crash was always in `io.worker.N`.

## 1. Symptom

```
E ndk_translation: Undefined instruction 0x0ee4e065 at 0x0000704517bcbdec
F libc          : Fatal signal 4 (SIGILL), code -6 (SI_TKILL) in tid 4772 (io.worker.2)
F DEBUG         : backtrace:
  #01 pc ... libndk_translation.so (Decoder<...>::DecodeSimdThreeDifferent()+408)
  #02 pc ... libndk_translation.so (Decoder<...>::DecodeDataProcessingSimdAndFp()+1944)
```

`io.worker.*` = Dart IO thread. The UI (`main`) thread was alive; the app simply could not do TLS.

## 2. Map fault address to module (ASLR: same run only)

Frida script (spawn mode, dump at several timestamps):

```js
function dump(tag) {
  Process.enumerateModules().forEach(m => {
    if (m.path.indexOf('/data/app') >= 0 || /libapp|flutter|realm/.test(m.name))
      console.log('APPMOD ' + tag + ' ' + m.name + '|0x' + m.base.toString(16) + '|' + m.size + '|' + m.path);
  });
}
[200,600,1000,1400,1800,2200,2600,3000].forEach(t => setTimeout(() => dump('t'+t), t));
```

If the module list does not contain the crashing lib (fuse-mounted / late-loaded), fall back to scanning the APK's
`.so` files for the raw instruction bytes - that is how `libflutter.so` was fingered here:

```python
open('/tmp/libflutter.so','rb').read().find(bytes.fromhex('65e0e40e'))   # 0x0ee4e065 little-endian
```

## 3. Offset to VMA to disassembly

```
llvm-readelf -S libflutter.so | grep ' .text '
  [14] .text PROGBITS 000000000043d680 42d680 5a1688 ...   # VMA 0x43d680, file off 0x42d680
```

```
VMA = 0x43d680 + (5983724 - 0x42d680) = 0x5C4DEC
llvm-objdump -d --start-address=0x5c4d80 --stop-address=0x5c4e40 libflutter.so
```

```
5c4dec: 0ee4e065  pmull   v5.1q, v3.1d, v4.1d
5c4df0: 0ee4e046  pmull   v6.1q, v2.1d, v4.1d
...
5c4e04: 4ee4e063  pmull2  v3.1q, v3.2d, v4.2d
```

Classic **GHASH** loop (GHASH uses carry-less multiply; BoringSSL picks it when CPU features advertise PMULL).

## 4. Why the "obvious" fixes fail

| Attempt | Result |
|---|---|
| NOP the 3 pmull instructions | crash moves to the next pmull in the same block (`0x0ee4e046`); NOPing the whole block corrupts GHASH, TLS handshake fails |
| Hook `getauxval`, clear HWCAP AES/PMULL bits | hook installs, never fires on AT_HWCAP - BoringSSL's capability probe does not take that path here |
| Hook `android_getCpuFeatures` | symbol not present in the process |
| Download arm64 system image, boot with `-accel off` | `FATAL | Avd's CPU Architecture 'arm64' is not supported by the QEMU2 emulator on x86_64 host` |

## 5. Decision rule

If the fault is inside a **crypto extension** path (PMULL / AES / SHA) and the app is arm64-only:

- x86_64 emulator: dead end. Do not sink time into patching.
- Options: real ARM device, or drop runtime analysis and go static (strings/blutter for API contract) and test the
  server directly.

Crashes in **non-crypto** SIMD (image/video codecs) are different: NOPing those usually only degrades output and
the app may keep running - worth one iteration, not ten.
