---
name: android-emulator-webview-recon
aliases: ["模拟器里接管WebView", "点选验证码怎么过", "真机上跑App看WebView"]
description: Use when 跑 APK 真机分析、接管 WebView、解点选验证码。
---

# Android 模拟器 + WebView CDP + 点选验证码自动化

## 触发
- 目标 App 是 Flutter/混合壳，H5 逻辑在 WebView 里，需要读 window 变量/localStorage/路由
- 需要登录撞库但卡在点选验证码
- 需要观察 App 真实请求的域名（DNS hook）

## 一、模拟器能跑起来（最大坑：网络）
```bash
# AVD 启动（x86_64 镜像，KVM 可用）
emulator -avd <name> -no-window -no-audio -no-snapshot -no-boot-anim \
  -gpu swiftshader_indirect -dns-server 223.5.5.5,8.8.8.8

# 关键：AVD 里常预置 http_proxy=10.0.2.2:8080，会让 App 报 LAUNCH_ENDPOINT_UNAVAILABLE
adb shell settings put global http_proxy :0
adb shell settings delete global global_http_proxy_host
adb shell settings delete global global_http_proxy_port

# 默认路由可能缺失 → "Network is unreachable"
adb root; adb shell "ip route add default via 10.0.2.2 dev eth0"
adb shell ping -c1 www.baidu.com   # 必须通
```

## 二、WebView CDP 接管（先走免 frida 路径，绝大多数壳都够用）

**第一步永远是这句**：App 启动后 WebView 的 devtools socket 通常已经在，不需要 frida、不需要 root：
```bash
adb shell cat /proc/net/unix | grep webview_devtools_remote
# 输出形如 @webview_devtools_remote_3659，3659 就是持有 WebView 的进程 pid
adb forward tcp:9222 localabstract:webview_devtools_remote_3659
curl -s http://127.0.0.1:9222/json | head -40
```
`/json` 返回的 `"url"` 字段就是 **WebView 真正加载的地址**——这是整套动态分析里性价比最高的一步。纯壳 App 的业务域名、真实 H5 入口、`?oaid=` 之类的设备参数全在这里，静态反编译永远看不到。

拿到 url 后继续：
- `webSocketDebuggerUrl` 连 CDP，`Runtime.evaluate` 读 `localStorage`/`document.cookie`/`performance.getEntriesByType('resource')`
- 用同一个已知账号在新域名上登录一次，若 user id / 注册 IP 一致即可确认是**同一后端的多前端轮换**，不必重新打

### 何时才需要 frida
只有 devtools socket 不存在（App 关了调试）或要 hook 加密函数时才上 frida：
```bash
curl -L -o fs.xz https://github.com/frida/frida/releases/download/<ver>/frida-server-<ver>-android-x86_64.xz
unxz fs.xz && adb push fs /data/local/tmp/frida-server && adb shell chmod 755 /data/local/tmp/frida-server
adb shell "nohup /data/local/tmp/frida-server -D >/dev/null 2>&1 &"

# WebView 调试口（App 已开调试时直接存在）
adb shell cat /proc/net/unix | grep webview_devtools_remote
adb forward tcp:9222 localabstract:webview_devtools_remote_<pid>
curl -s http://127.0.0.1:9222/json        # 拿到 page 的 webSocketDebuggerUrl
```
- 用 `Runtime.evaluate` + `returnByValue:true` 读 `window.<ns>`、`localStorage`、`document.cookie`、`performance.getEntriesByType('resource')`
- 用 `Network.enable` + 改 `location.hash` 遍历 SPA 路由，抓真实 API 路径/请求体/鉴权头
- 注入 JS 也会被 evalJS hook 抓到（`WebView.evaluateJavascript`），能看到壳注入了什么 token

## 三、点选中文验证码自动解（ddddocr）
AJ-Captcha clickWord：`getCaptcha` 返回 `token/secretKey/originalImageBase64/wordList/expiresInSeconds`
- 坐标空间固定 **320×160**（不管图片实际尺寸，都按 320×160 换算）
- 提交：`{"points":[{"x":..,"y":..},...]}` → **AES-256-GCM**，key=base64url(secretKey)，12字节随机IV前置，整体 base64url → `pointJson`
- `checkCaptcha` 入参：`{phoneCountryCode, phoneNumber, token, pointJson}`，回 `captchaVerificationToken`
- ddddocr 解法：`DdddOcr(det=True)` 检测框 + 每框裁剪放大4x + `DdddOcr()`/`DdddOcr(beta=True)` 多形态投票识别，按 wordList 顺序匹配
- **一次提交定生死**：答错即 `LOGIN_CAPTCHA_INVALID`，token 作废，只能重新取图
- 一个 captchaVerificationToken 通常只够 **2 次**登录尝试；验证码门是 IP+账号双维度
- 多 worker 并行取图可把吞吐拉到 1.3 次/秒（4 worker 约 0.65/s）

## 四、APK 改 so 重签名（extractNativeLibs=false 必看）
- 改 .so 后直接 zip 重打包会 `INSTALL_FAILED_INVALID_APK: Failed to extract native libraries, res=-2`
- 原因：原始 APK 的 .so 是 **STORED + 4096 字节对齐**，重打包必须保持
- 自己写 zip 写入器：STORED、data offset % 4096 == 0（用 extra 字段填充），再 `apksigner sign`
- 签名变了必须 `adb uninstall` 再装（不能覆盖升级）

## 四·五、纯壳 APK：静态分析是死路，直接上动态
判断标准（三条中两条成立就是纯壳）：
- `classes*.dex` 里 `strings` 只出腾讯 X5 / 友盟 / okdownload 等第三方域，**没有任何业务域名和 `/apid/` 路径**
- `assets/` 只有 `w134.htm`（错误页）+ 混淆的 `.properties` 签名表
- 启动地址由**友盟 deferred deeplink**（`one.umops.com/api/deferredLink`）下发，服务端配置，dex 里不存在

遇到这种包别再花时间 jadx/apktool 翻代码，直接：建 AVD → 装包 → `monkey -p <pkg> 1` 启动 → 抓 webview_devtools_remote（见第二节）。

### 建 AVD 的完整命令（本机实测可用）
```bash
export ANDROID_SDK_ROOT=/opt/android-sdk ANDROID_HOME=/opt/android-sdk
ls /dev/kvm                                         # 没有 KVM 就先解决虚拟化
ls $ANDROID_SDK_ROOT/system-images/android-30/google_apis/x86_64   # 镜像要 x86_64
echo no | $ANDROID_SDK_ROOT/cmdline-tools/latest/bin/avdmanager create avd \
  -n <name> -k "system-images;android-30;google_apis;x86_64" -d pixel --force
$ANDROID_SDK_ROOT/emulator/emulator -avd <name> -no-window -no-audio -no-snapshot \
  -no-boot-anim -gpu swiftshader_indirect -dns-server 223.5.5.5,8.8.8.8 &
ADB=$ANDROID_SDK_ROOT/platform-tools/adb
$ADB wait-for-device; for i in $(seq 1 30); do b=$($ADB shell getprop sys.boot_completed | tr -d '\r'); [ "$b" = "1" ] && break; sleep 5; done
$ADB install -r target.apk && $ADB shell monkey -p <pkg> -c android.intent.category.LAUNCHER 1
```

### 找包名（包名会被混淆成 `s760.d160` 这种）
```bash
adb shell pm list packages | grep -viE "android|google|com.android"
```

## 五、已知硬限制（别浪费时间）
- **x86_64 主机跑不了 arm64 系统镜像**：`FATAL | Avd's CPU Architecture 'arm64' is not supported by the QEMU2 emulator on x86_64 host`
- **libndk_translation 不实现 ARM PMULL**：Flutter/BoringSSL 的 GHASH 循环用 `pmull`，必 SIGILL（`DecodeSimdThreeDifferent`），崩在 `io.worker` 线程
  - NOP 掉可见的几条只会后移崩溃点（整块 PMULL），全 NOP 会破坏 GHASH → TLS 握手失败，无解
  - hook `getauxval`/`android_getCpuFeatures` 拦不到 BoringSSL 的检测路径
  - 结论：带 TLS 的 Flutter App 在 NDT 环境里跑不起来，只能真机
- APK 里 `allowPCAccess:true`、`/api-server-info` 之类调试页通常只显示状态，不含密钥

## Pitfalls
- Frida `-n <name>` 常报找不到进程，用 `-f <pkg>` spawn 更稳
- 模拟器重启后 frida-server 不在了，adb root 也要重来
- `adb shell settings put global http_proxy :0` 是清代理的正确写法
- 撞库前先核对登录字段名（这套是 `phoneCountryCode` 而非 `countryCode`），否则全是 BAD_REQUEST 白跑
- devtools socket 只在 App **启动之后**才出现；`monkey` 拉起后等 15-20s 再 `cat /proc/net/unix`
- 模拟器里 WebView 版本很老（83.x），部分现代 H5 会白屏，但 `performance.getEntriesByType('resource')` 仍能列出已发起的请求域名，够用
- 模拟器默认 DNS 走宿主机；国内域名可能解析失败，`-dns-server 223.5.5.5,8.8.8.8` 必带
