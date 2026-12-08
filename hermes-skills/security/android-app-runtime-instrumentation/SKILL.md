---
name: android-app-runtime-instrumentation
aliases: ["现成APK要跑起来hook", "装好的App怎么插桩", "手机上跑App抓hook", "给个包直接上hook"]
description: Use when a shipped Android APK must be run and hooked.
tags: [android, emulator, frida, cdp, webview, apk repack, flutter, ndk_translation]
---

# Android App Runtime Instrumentation

静态逆向回答“代码里有什么”，这一卡回答“把它跑起来能看见什么”：真实 API 调用、注入到 H5 的 token、
只在真机上才出现的分支。2026-10 实战跑通（Flutter 壳 + TIM SDK 的 IM 类 App，以及同壳的 H5 业务 App）。

## 0. 先判断值不值得跑

- App 是 **arm64-only** 且必须走 TLS → 见 §3，大概率在 x86_64 模拟器上跑不通，先别投入
- App 有 x86_64 库（Flutter 壳常见三架构齐备）→ 直接跑，性价比最高
- 目标只是拿 API 契约 → 先静态（bundle / libapp.so 字符串）往往更快

## 1. 模拟器起机

```bash
ls /dev/kvm                      # 没有 KVM 就别想跑得动
/opt/android-sdk/emulator/emulator -avd <avd> -no-window -no-audio -no-snapshot \
  -no-boot-anim -gpu swiftshader_indirect -dns-server 223.5.5.5,8.8.8.8
adb wait-for-device; adb shell getprop sys.boot_completed   # 直到 1
```

## 2. 网络：90% 的“App 打不开”都是这一层

| 症状 | 原因 | 修 |
|---|---|---|
| App 显示“暂时无法打开 / ENDPOINT_UNAVAILABLE” | 模拟器继承了全局代理 `10.0.2.2:8080`（历史 mitmproxy 残留） | `adb shell settings put global http_proxy :0` |
| `ping: Network is unreachable` | user-mode 网络缺默认路由 | `adb shell ip route add default via 10.0.2.2 dev eth0` |
| DNS 全失败 | 宿主机走 systemd-resolved(127.0.0.53) | 起机时加 `-dns-server 223.5.5.5,8.8.8.8` |

修完必须 `adb shell ping -c1 www.baidu.com` 验证再继续，否则后面所有“App 崩溃/白屏”判断都是错的。

## 3. ARM-only 库在 x86_64 上：NDT 的加密指令黑洞

x86_64 镜像靠 `libndk_translation` 翻译 ARM。它**不实现 ARMv8 加密扩展**（PMULL / AES / SHA）。
BoringSSL 的 GHASH 在有 PMULL 时走 `pmull v5.1q,...` 向量实现 → 翻译器 `DecodeSimdThreeDifferent` 直接 SIGILL。

判据：logcat 出现 `E ndk_translation: Undefined instruction 0x........ at 0x........`，崩溃线程通常是 `io.worker.*`
（Dart IO / 网络线程），而 UI 线程可能已经活了。

诊断三步（`references/ndk-translation-crypto-sigill.md` 有完整算例）：
1. `adb logcat -d | grep "Undefined instruction"` 拿指令字 + 故障地址
2. 同一次运行里用 Frida `Process.enumerateModules()` dump 基址（ASLR：不同进程的基址不可混用）
3. `llvm-readelf -S` 拿 `.text` 的 VMA/文件偏移，`VMA = .text.vma + (file_off - .text.fileoff)`，
   再 `llvm-objdump -d --start-address/--stop-address` 看上下文

**不要**把 pmull 位置 NOP 掉当解法：GHASH 算错 → TLS 握手失败 → 网络全断，等于把 App 阉了。
**也不要**指望 arm64 系统镜像：Google emulator 在 x86_64 主机上直接拒（`FATAL | Avd's CPU Architecture
'arm64' is not supported by the QEMU2 emulator on x86_64 host`），下载几个 G 也不会有用。
结论：crypto-extension 触发的 SIGILL 在 x86_64 模拟器上是死路 —— 换真机，或换打法（纯静态 + 服务端测试）。

## 4. 重打包：改 .so / 改资源后还能装上

`extractNativeLibs=false` 的 APK 要求 `.so` 是 **STORED 且 4096 字节对齐**，否则
`INSTALL_FAILED_INVALID_APK: Failed to extract native libraries, res=-2`。
zipalign 不在时用 `scripts/repack_apk_aligned.py`（手写 local header，用 extra 字段补对齐）。

```bash
python3 scripts/repack_apk_aligned.py in.apk out.apk lib/arm64-v8a/libapp.so 12345:1f2003d5
apksigner sign --ks debug.keystore --ks-pass pass:android --key-pass pass:android --out s.apk out.apk
adb uninstall <pkg> && adb install -r s.apk      # 签名变了必须卸载重装
```

## 5. WebView / H5 接管（CDP）—— 最高性价比的一步

```bash
# 1) 打开调试（App 未开时用 Frida attach 调一次）
frida -U -n <pkg> -e 'Java.perform(()=>Java.use("android.webkit.WebView").setWebContentsDebuggingEnabled(true))'
# 2) 找 socket，转发
adb shell cat /proc/net/unix | grep devtools        # @webview_devtools_remote_<pid>
adb forward tcp:9222 localabstract:webview_devtools_remote_<pid>
curl -s http://127.0.0.1:9222/json                   # 拿 webSocketDebuggerUrl
```

然后用 CDP `Runtime.evaluate` 直接读页面状态：

```text
JSON.stringify({ls:Object.entries(localStorage), t:window.<injectedObj>, ua:navigator.userAgent, href:location.href})
location.hash='#/home'                 # 导航；配 Network.enable 抓 App 真实发出的 API（含 postData）
```

用途：抓 App 实际调用的业务 API（比静态扫全）、读注入的 JS 对象、按路由看未登录/已登录的权限差异。

**坑**：很多壳根本**不注入** token（`window.xxx` 是 undefined）。先 eval 确认，再决定是否围绕它设计打法；
别把“壳会注入 token”当成前提写进方案。

## 6. Frida 常用件

- `frida-server` 版本必须和 CLI 完全一致；push 到 `/data/local/tmp`，`chmod 755`，`nohup ... &`
- 模拟器重启后 frida-server 会没，重起一次
- `frida -U -f <pkg> -l hook.js` 是 spawn 模式，能在 App 代码前布 hook
- hook `getauxval` 清 crypto 位来关掉 PMULL 路径**通常无效**（BoringSSL 的探测路径未必经过它），别当解法

## 7. 坑清单

- 改签名后不卸载会 `INSTALL_FAILED_UPDATE_INCOMPATIBLE`
- ASLR：模块基址和 fault 地址必须来自同一次运行，否则地址映射全错
- 模拟器 `settings put global http_proxy` 是持久的，排查网络先看它
- 跑通 App 不等于拿到账号：注册被关/账号由内部人开的平台，App 只能帮你拿契约和接口，不能变出凭据

## 配套文件

- `scripts/repack_apk_aligned.py` — 保持 4096 对齐的 APK 重打包（改 .so / 换资源）
- `references/ndk-translation-crypto-sigill.md` — PMULL SIGILL 完整诊断算例（logcat → 模块 → 反汇编）

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `repack_apk_aligned.py` | Rebuild an APK keeping STORED .so entries 4096-byte aligned (extractNativeLibs=false). |

```bash
cd /root/.hermes/skills/security/android-app-runtime-instrumentation/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
