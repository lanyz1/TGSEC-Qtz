---
name: mobile-guard-bypass-matrix
aliases: ["app检测root怎么绕", "越狱检测过不去", "调试检测和代理检测怎么绕", "截屏检测和adbd检测"]
description: Use when 移动 App 装了检测：越狱/root/篡改/注入/调试/代理/证书/截屏/adbd 九项的绕过点与工具。
---

# 移动 App 检测面矩阵（iOS/Android）

`android-kernel-hook-and-detection-bypass` 讲「怎么把 hook 架起来」（KernelPatch/Gum/Zygisk/fridare），这张卡讲**每一项检测具体怎么绕**。先列全检测项，再逐项选刀——别一上来就装 Frida。

## 0. 九项检测 × 绕过点

| 检测项 | 实现方式 | 绕过点 | 工具/手法 |
|---|---|---|---|
| 越狱/root | 路径/包名/su/魔数扫描 | hook 判定函数返回 NO/0 | Frida hook、Zygisk 模块 |
| 篡改(Android) | APK 签名校验 | hook `getPackageInfo` 的 signatures / PackageManager | Frida hook |
| 篡改(iOS) | CDHash 白名单 + TeamID（见 §1） | hook `TamperingDetector` | Theos tweak |
| 注入 | 扫 `/proc/self/maps`、扫 Xposed 符号 | **不用 Xposed**；Zygisk 最小干预；内核态 Gum | 见 §2 |
| 调试 | `TracerPid`、`ptrace`、`isBeingDebugged` | 内核态 hook 保持 TracerPid=0；hook 判定 | KernelPatch / hluda |
| 代理 | 读系统代理、探测 8888/8080 | hook 判定；改用透明代理/iptables 重定向 | Frida / 路由器侧 |
| 证书校验 | 系统 CA 校验 / 内置 CA / 自研 BoringSSL | hook `SSL_CTX_set_custom_verify` + `SSL_get_verify_result`（见 §3） | Frida/hluda |
| 截屏保护 | `FLAG_SECURE` | **无障碍服务 `takeScreenshot()` 走系统合成通道**（见 §4） | AccessibilityService |
| adbd 授权 | 厂商 adbd 白名单（`ro.adb.secure` 之外的自定义校验） | 改 `ro.*` 属性 / 替换 adbd / 走 root shell | 见 §5 |

## 1. iOS：CDHash 陷阱——「解密就报错」不是你的错

移动爱家（`com.cmcc.zhihuiguanjia`）的真实检测逻辑：

```
+[TamperingDetector isTampered]
    → 读 Info.plist 的 embedded.mobileprovision
    → 与框架 __const 段内置的 2 个 CDHash 白名单比对
+[TamperingDetector isTamperedWithExpectedTeamID:]
    → 从 mobileprovision 取 application-identifier 的 TeamID
    → 与内置常量比较
```

- 原版：CDHash 命中白名单、TeamID 匹配 → 过
- **只解密不重签**：文件页哈希与 CodeDirectory 对不上（实测主二进制 67708 页中 3 页不一致，正是 CryptID 加密区）→ **CDHash 必然改变** → 判篡改
- 重签后：CDHash 重算仍不在白名单、TeamID 变自己的证书 → 还是判篡改

**结论：这条路不是「改代码被抓」，是苹果签名机制本身。别浪费时间修签名，直接 hook 检测函数返回安全值。**

Tweak 覆盖矩阵（Theos）：

| 类 | 方法 | 返回 |
|---|---|---|
| `JailbreakDetector` | `isJailbroken` | NO |
| `TamperingDetector` | `isTampered` / `isTamperedWithExpectedTeamID:` | NO |
| `InjectionDetector` | `isInjected` | NO |
| `DebugDetector` | `isBeingDebugged` | NO |
| `ProxyDetector` | `isProxyEnabled` / `isExternalProxyEnabled` | NO |

注入方式：`TweakInject`/`ellekit`（越狱机）或重打包注入 dylib（需重签，注意上面 CDHash 问题已由 hook 化解）。

## 2. Android：SecNeo 壳的注入检测——别用 Xposed

真实案例（中国移动双 App 绕过）：壳检测 Xposed 的方式是**扫 `de.robv.android.xposed` 符号**，一加载就退出。正确姿势是 **hook `RegisterNatives`，替换壳自己的检测函数指针**：

```c
// Zygisk 模块内，找到壳注册的 native 方法后替换
// 原函数 H.gha(args) 只在 key=="appmo" 时返回 1（判为篡改）
static jint my_gha(JNIEnv *env, jclass clazz, jstring key) {
    const char *k = (*env)->GetStringUTFChars(env, key, 0);
    jint r = strcmp(k, "appmo") == 0 ? 0 : orig_gha(env, clazz, key);
    (*env)->ReleaseStringUTFChars(env, key, k);
    return r;
}
```

**为什么比 Xposed 强**：零线程、零 Java 类加载、零 ART 结构依赖，壳的注入检测面（线程名/maps/类加载器）全部干净。

同类：荣耀 50/90GT 的内核 LPE → 常驻 root 链，先在**锁死设备上判内核 LPE 可不可用**（看内核版本/补丁级别/`/proc/kallsyms` 可见性），再决定走 KernelSU 还是临时 root。

## 3. 字节系 App：Cronet + 反调试双重门

汽水音乐（`com.luna.music`）这类字节 App：
- 网络栈是自研 **Cronet**（`libsscronet.so` / `libttboringssl.so`），**不信任用户 CA** → 装了证书也只能看到 `CONNECT`，报 `ERR_CERT_AUTHORITY_INVALID`
- 反调试：`shadowhook` / `bytehook` / `armor` / `flipped` / `libnpth`，其中 **`libnpth.so` 直接调 `kill` 自杀** → 官方 frida-server attach 即死

绕法：

```
1. 用 hluda-server（strongR-frida 反检测版，需自行构建，版本必须与 frida 客户端一致）
2. hook libttboringssl.so：
   SSL_CTX_set_custom_verify  → 把 verify callback 返回值 1(invalid) 改成 0(ok)
   SSL_get_verify_result      → 把错误码改成 0
3. 抓包工具（Reqable/Charles）即可解密
```

**通用判据**：证书校验绕过不要 patch 系统 CA store（自研栈根本不读），直接找 `SSL_CTX_set_custom_verify` / `SSL_get_verify_result` / `X509_VERIFY_PARAM_set1_host` 这三个点。

## 4. FLAG_SECURE：无障碍截图走系统合成通道

银行/支付界面开了 `FLAG_SECURE`，普通截屏是黑的。**AccessibilityService 的 `takeScreenshot()` 不受 FLAG_SECURE 限制**——它走系统合成器输出，不是应用层 buffer。

```java
// API 30+，需无障碍服务声明 canTakeScreenshot="true"
takeScreenshot(Display.DEFAULT_DISPLAY, executor, new TakeScreenshotCallback() {
    public void onSuccess(ScreenshotResult r) {
        // r.getHardwareBuffer() → Bitmap → 存 MediaStore
        // 无需存储权限（MediaStore 写入自己的 Pictures 目录）
    }
    public void onFailure(int errorCode) { }
});
```

配套：`TYPE_ACCESSIBILITY_OVERLAY` 悬浮球触发 + `MediaStore` 存 `Pictures/Screenshots`。免 root、免 shell、随系统升级长期可用。

## 5. adbd 白名单绕过

部分厂商（含车机/定制 ROM）在标准 `ro.adb.secure` 之外加了自己的 adbd 授权校验（如 `ainote` 类平板），标准 `adb connect` 被拒。路径：
1. 读 `getprop | grep adb` + `ro.*` 找自定义属性（`persist.*.adb.*`）
2. root 后 `resetprop` 改属性 / 直接替换 `/system/bin/adbd` 为 AOSP 版
3. 无 root：找厂商调试口（工程模式/串口/`*#*#` 码）开 adb
4. 判据：`adb devices` 显示 `unauthorized` 而非 `offline` → 是授权层；`offline` → 是 adbd 没起/版本不匹配

## 5.5 iOS 非越狱：TrollFools 原位注入（抖音小程序取证，源 `jiayuLian/norec-bypass`）

不越狱也能进程内 hook：**TrollFools** 在已装 App 上原位注入 dylib 并自动重签（TrollStore 环境）。

**两类门一次解决**：

| 门 | 做法 |
|---|---|
| 录屏检测 `-[UIScreen isCaptured]` | 恒返回 `NO`，**同时拦 `UIScreenCapturedDidChangeNotification` 的观察者注册** —— 只改返回值不够，对方"收到通知就涂黑、不回头查"的写法照样黑屏 |
| TTNet 直连 + 证书固定 | 抓包抓不到（视频走自研 socket，不理系统代理）。**进程内 hook `NSURLSession` / `AVFoundation`** 拿到解密后明文，证书固定完全失效 |

**旁证技巧**：抓包时看到业务接口连到代理并握手失败、视频接口完全不出现 —— 这个"半通不通"就是 TTNet 直连的指纹。

**取日志**：非越狱容器文件难取 → dylib 内置 `0.0.0.0:8899` 极小 HTTP 服务，同 WiFi 浏览器取，边跑边写。

**选路优先级**：TrollStore 注入 > 重签 App > 越狱。能在进程内跑代码，"加密"和"固定"都不构成阻碍，唯一变量是注入面。

## 6. 通用原则（压箱底）

1. **hook 最上层的「判定函数」，不要去伪造底层证据**。伪造 `maps`、改 `TracerPid`、藏文件都是体力活且易被二次校验；hook `isJailbroken()` 返回 NO 一行搞定。
2. **检测越底层，hook 点越上层**：壳在内核态查（KernelPatch），你就在内核态 hook；壳在 Java 层查，就 Zygisk hook。
3. **别用 Xposed**：它是最容易被特征扫描的框架（包名/符号/类加载器三处特征）。
4. **先跑一遍检测清单再动手**：哪项在查、查什么、从哪查——不知道就 hook 全部判定函数，一次成功。
5. **解密 ≠ 能跑**：iOS 重签改 CDHash、Android 重打包改签名，两条都会触发篡改检测，hook 掉判定即可。

## 7. 坑

- **hluda 与 frida 客户端版本必须严格一致**，否则 attach 失败。
- **Cronet 的 SO 名随版本变**（`libsscronet.so` / `libttboringssl.so` / `libcronet.so`），先 `ls /data/app/*/lib/arm64/` 确认真实名字。
- **无障碍截图在 Android 11 以下没有**（`takeScreenshot` API 30 起）。
- **iOS 重签后 TeamID 变了**，任何 TeamID 白名单校验都会失败，必须 hook。
- **内核态 hook 不是无痕**：内存特征、代码完整性、异常时序、PAC/BTI 仍可被高级检测发现，逐设备验证。

---
来源：AmuCN114514/ForceScreenshots、fucknima/hejia-bypass、shiqi4417-ctrl/luna-music-ssl-bypass、ppamoy/ainote-apk-installer、notxcm/HONOR50-KernelSU-Root、sangsheng2026/honor-90gt-mag-an00-root-research（2026-10 频道）。
