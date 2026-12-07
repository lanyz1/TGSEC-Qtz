# 目标站源站/CDN 溯源 + APK 动态分析分诊（2026-11-11 国经盘 aubrzn 系）

## 1. 多层 CDN 图谱（实测）

`gm.474521.com` / `gmjj.aubrzn.com` / `gmapi.aubrzn.com` / `gmweb.aubrzn.com` / `gmjj.srdaik.com` / `gmpay.skinsplayer.com` 全部是同一个会员站的不同前端，**源站完全藏在 2–3 层国内 CDN 后**。

解析到的 IP（全 `Server: cdn`）：

```
gmjj.aubrzn.com   122.10.115.131 / 156.234.32.173 / 23.235.185.163
gmapi.aubrzn.com  156.247.47.203 / 66.212.58.62
gmweb.aubrzn.com  156.234.119.203      ← hostsearch 才挖到的新子域
gm.474521.com     156.234.43.140 / .199.147
```

端口矩阵（全端口 nmap `-p- --min-rate 3000`）：

```
122.10.115.131    80/443/9999/10050(zabbix)/42617
156.247.47.203    80/443/10050
156.234.119.203   80/443/10050
23.235.185.163    80/443/10050/42617
103.199.100.155   80/443/10050
112.121.188.180   80/443/2147/2152/2176/5150/10198/13467/20558/21977/23232/30524/33767/44864
```

9999/42617 回「请使用域名访问」，带目标 Host 打过去全是 `530 Error`（回源错误）——**这两个端口是别的客户的，不是目标的**。

`10050` zabbix-agent 在**每一台** CDN 节点上都有，全部回 `Connection reset by peer`（TLS PSK 或 Server 白名单），plaintext `agent.ping` 一律进不去。

112.121.188.180 的 6 个 unknown 端口（10198/20558/21977/30524/33764/44864）`-sV` 全识别不出（静默），只有 23232 回裸 nginx 404（任意 Host 都 404）。

## 2. 41.109（实为 43.109）误判复盘

`43.109.179.15` 曾被当成「目标管理疑似面」：cPanel/WHM 全套端口开（2082/2083/2086/2087/2095/2096/8080/8443/8880），`Server: ESA`，`Via: ens-cache32.de14`。

**实际绑的 5 个域（rapiddns sameip）全都不是目标**：`1dex.com` / `myra2.com` / `project.ycwb.com.cn.a2.initac.com` / `www.ribencun.com.a1.initaq.com` / `www.shiatzychen.com.a1.initmm.com`。

后续无效功（全部白烧）：
- 七种伪造 IP 头（`X-Forwarded-For` / `X-Real-IP` / `True-Client-IP` / `CF-Connecting-IP` / `X-Client-IP` / `Ali-CDN-Real-IP` / 组合）→ 全 403
- 200 个国内住宅代理（dmdaili，~10% TCP 可达）→ 全 403
- TLS 证书 SAN → 空（ESA 通用证书）

**判据写成一条：反查结果里没有目标的任何域 ⇒ 停手。**

## 3. gmweb 子域的后续

`gmweb.aubrzn.com` 是 hostsearch 挖出的新子域，回同一份 1026 字节 SPA。

路径探测结果：

```
/admin /manage /houtai /sys /system /backend /console /login  全 404（520 字节 nginx 404 页）
/appai/admin /appai/manage /api/admin                          404
/index.php                                                     200 16798B（Sfdump 渲染库）
/admin.php /manage.php /system.php                             200 18B  "tg with me jimguys"
```

`/index.php` 那 16KB **只是 Sfdump 的 var_dump 前端库**，不是 ThinkPHP debug 数据页，没有 `APP_PATH`/`controller`/`DOCUMENT_ROOT` 泄露——别当发现。

## 4. APK 动态分析分诊（重要：先看 ABI 再决定要不要搭环境）

### 4.1 环境（本机已就绪）

```
/opt/android-sdk/emulator/emulator          存在
/opt/android-sdk/platform-tools/adb         存在
AVD: ~/.android/avd/dzzz  (android-30, google_apis, x86_64)
/root/.local/bin/frida                       CLI v17.17.0
/root/.local/bin/objection
```

启动：

```bash
export PATH=/opt/android-sdk/platform-tools:$PATH
cd /opt/android-sdk && ./emulator/emulator -avd dzzz -no-window -no-audio \
  -no-snapshot -gpu swiftshader_indirect -no-boot-anim -accel auto -memory 4096 &
# boot 约 60s；轮询 adb shell getprop sys.boot_completed == 1
```

frida-server：

```bash
curl -sL -o fs.xz https://github.com/frida/frida/releases/download/17.17.0/frida-server-17.17.0-android-x86_64.xz
xz -d fs.xz && adb root && adb push fs /data/local/tmp/fs && adb shell chmod 755 /data/local/tmp/fs
adb shell "nohup /data/local/tmp/fs -D >/dev/null 2>&1 &"
# 校验：adb shell "netstat -tlnp | grep 27042"
```

### 4.2 分诊铁律：先看 `lib/` 的 ABI

```python
import zipfile
z = zipfile.ZipFile('target.apk')
print([n for n in z.namelist() if n.startswith('lib/')])
```

- **只有 `lib/arm64-v8a/`** ⇒ x86_64 模拟器跑不了 Flutter/Cocos 这类强依赖 `libapp.so` 的包（`libflutter.so` 加载失败直接崩）。本机没有 arm64 system image（`/opt/android-sdk/system-images/` 只有 android-30/google_apis/x86_64），**不要为此去下 arm64 镜像全软件模拟**，太慢。
- **DCloud（uni-app）包例外**：`io.dcloud.PandoraEntryActivity` 是 WebView 壳，原生库只是可选加速器。实测 `nmgb.kjjeyby`（国经 APK，同样 arm64-only）在 x86_64 模拟器上**正常启动并渲染出登录页**。

**结论：DCloud 壳包不要做动态分析** —— 它的业务逻辑 100% 在 `assets/apps/__UNI__*/www/` 的 H5 bundle 里（静态已能全拿 118 个 JS / 88 个 `/appai/` 路径），`assets/39285EFA.dex` 是 DCloud 运行时自己的加密 dex（jadx 报 `No classes for decompile` 属正常），不是业务代码。**投入产出比：静态挖 H5 bundle ≫ 搭模拟器 dump dex。**

### 4.3 什么时候动态分析才值得

- Flutter/RN 包（业务在 `libapp.so`，静态只能抽字符串），**且有 x86_64 或 arm64 镜像**；
- 需要抓签名算法（Hook `javax.crypto.Mac` / `MessageDigest`）而不是 dump dex；
- 需要绕 root/模拟器检测（`android-kernel-hook-and-detection-bypass`）。

## 5. dmdaili 代理的一个数据点

用户给的入口是独立 host:port（`need1.dmdaili.com:7771`），不是 `api.dmdaili.com`。`getnum=200` 返回 200 条 `ip:15001`，**TCP 可达仅约 10%**（其余 Connection refused / timeout）。拿到列表先 `socket.create_connection(timeout=5)` 预筛再用。活口是国内住宅（如 `180.105.32.196` 江苏电信），但打 `43.109.179.15` 仍 403 —— 见 §2，目标本身是误判。
