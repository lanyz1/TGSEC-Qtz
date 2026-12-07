---
name: flutter-apk-runtime-recon
aliases: ["App装手机上抓接口", "跑起来看它调哪些接口", "抓包看App请求了啥", "手机应用跑起来摸接口"]
description: "Use when a Flutter APK must yield API contract/secrets."
version: 1.0.0
tags: [flutter, apk, blutter, mobile, recon, api]
---

# Flutter APK 运行时侦察（配置 + API 契约 + 精确请求）

目标：只拿到 APK，就要能直接调后端——基址、端点、鉴权头、查询参数、硬编码密钥。静态反编译告诉你“形状”，跑起来的 App 告诉你“值”。两步都要做。

## 0. 快速分诊
```bash
AAPT=$(ls /opt/android-sdk/build-tools/*/aapt2 | head -1)
$AAPT dump badging app.apk | head        # 包名 + launcher activity
unzip -l app.apk | grep -oE 'lib/[^/]+/' # 常见只有 arm64-v8a
unzip -p app.apk | strings | grep -aoE 'https?://[^"'"'"' <>]+' | sort -u
```
- 只有 arm64 时，x86_64 模拟器仍能跑 Dart 到“发出第一条请求”，随后在原生库上 SIGILL 崩溃——**抓包够用**。
- `libnp_protect_res.so` = NP Protect 壳，**不阻止** libapp.so strings/blutter；加密的是 assets 里那个高熵大 blob，不是 Dart 代码。

## 1. blutter 反编译
```bash
apt-get install -y python3-pyelftools python3-capstone libicu-dev
/usr/bin/python3 -c 'import elftools, capstone'   # 必须过，venv python 会缺
unzip -o -j app.apk 'lib/arm64-v8a/*' -d lib/arm64-v8a
/usr/bin/python3 /opt/blutter/blutter.py lib/arm64-v8a blutter_out
```
- 首次跑（下载 Dart SDK + 编译 VM）20–40 分钟；已缓存或小包 30 秒–2 分钟，别以为卡死。
- 产物：`blutter_out/asm/<project>/...`、`blutter_out/pp.txt`（对象池全量字符串）。

## 2. 从 Dart 树读 API 契约
先看 App 自己的 services，不要先翻 UI：
```bash
ls blutter_out/asm/<project>/app/services/
# baseurl_service.dart：基址数组、线路探测请求的参数/头构造
# api_service.dart：get/post 封装、uid/token 注入、?s= 调用点

grep -oE '\?s=[A-Za-z0-9._/]+' blutter_out/pp.txt | sort -u   # 完整端点表
grep -n 'baseUrl' blutter_out/pp.txt                          # 基址数组字面量
grep -rln '<endpoint>' blutter_out/asm/<project>/app/controllers/  # 该动作的 payload 字段名
```
- 控制器里的字符串集合（`register_controller.dart` 等）直接给出注册/登录/提现的 JSON 字段，比从 UI 猜快。
- 非 OpenIM 的普通 Flutter 项目，路径通常是 `app/services/` + `app/controllers/`；OpenIM 系则是 `openim_common/src/apis.dart`/`urls.dart`，按实际包名调整。

## 3. 拿运行时配置（最快出密钥）
Google APIs 镜像可 `adb root`：
```bash
adb root
adb shell cat /data/data/<pkg>/shared_prefs/FlutterSharedPreferences.xml
```
App 常把整个 `getConfig`/`init` 响应缓存进 prefs：`flutter.baseUrl`、支付中继地址 + auth token、实名/KYC 的 AppCode/secret、对象存储 config id、后台内网 host、下载/客服链接。**先看 prefs，再决定打哪个接口**。
- prefs/配置里若有实名/KYC 的 provider host + AppCode/secret，先直接打 provider 校验一对姓名+身份证（多为 POST 表单 `name`/`idNo`）：返回“匹配”(0000) 说明 App 的实名墙会放行，再走注册；假证/样例号只会拿到格式或“不匹配”，别拿它反复试注册浪费次数。
- 需要首启请求时：`adb shell pm clear <pkg>` 再启动（会清 prefs，先 dump）。

## 4. 抓精确请求（Dio 不走系统代理）
Dart `Dio`/`HttpClient` 默认忽略 Android 系统 HTTP 代理，mitmproxy 看不到。用模拟器网络层：
```bash
emulator -avd <avd> ... -tcpdump /tmp/emu.pcap
tcpdump -A -s 0 -r /tmp/emu.pcap 'tcp port 80' | grep -a -B8 -A30 'getConfig'
```
- 逐字抄请求行、`User-Agent`、自定义头（常见 `X-App-UA: Channel/<渠道码> DeviceId/<uuid>`）和 `plat/platform/version/device` 参数。
- **不要用 Dart 常量重建 query**：App 可能发 `plat=1` 而不是 `plat=android`；猜错得到 500，看起来像 WAF，其实只是参数不对。
- `adb logcat -d | grep 'flutter :'` 常直接打印线路探测结果（`检查线路 http://... => 状态码: 200`），确认可达。

## 5. 重放与扩展
- 用抓到的原样请求先拿 200；再按 `pp.txt` 的端点表逐个带上 token 打。
- 头缺失会被 Cloud Armor/nginx 403，**每个重放都带齐自定义头**。
- 若 `getUploadToken` 只返回 `test_authorization_*` 且上传域恒 401“来源不正确”，说明该部署的对象存储处于测试态：上传/实名照片/提现审核链是死的，别耗时间，转 API 与 prefs。
- 拿到 token 后的鉴权/越权/业务逻辑检查清单：见 `references/api-auth-checks.md`。

## 4b. 硬编码基址已死 → 加密远程配置取活基址
Flutter 包里的 `https://api.example.com` 常只是过期兜底；真基址来自启动时拉取的加密远程配置。
1. `strings -n 8 lib/arm64-v8a/libapp.so | grep -aoE 'https?://[^"'"'"' <>]+'`，找 2–3 个**同 hash 的镜像**配置 URL（常见 COS/S3/Gitee 三份）。下载后往往只有 96 字节 base64 密文，不是 JS。
2. blutter 的 `pp.txt` 搜该 hash，附近常有成对的 16 字符常量——一个 key 一个 IV（如 `yrrVvbxH5X4wAeeR` / `488n3RaiXxsn3rUU`），同段还伴随 `AES/`、`cbc`、`PKCS7`。
3. 按 `AES-CBC/PKCS7` 解：`unpad(AES.new(key, AES.MODE_CBC, iv).decrypt(b64decode(blob)), 16)`；输出常是逗号分隔的多个基址 `https://a,https://b,...`。
4. 逐个探 `/v1/ping` 或等价健康端点确认活口，再打业务端点。

- 主域名 NXDOMAIN 不等于 App 已死：主域名死、远程配置活是常见反封配置，先解配置再下结论。
- key/iv 可能只用于**请求**加密；响应不一定同一套。先试同 key/iv 的 CBC，再 CFB/OFB/GCM；都失败时先怀疑响应只是错位包装（见 4c），不要一头扎进密钥爆破。

## 4c. 响应不是标准 JSON：base64 错位 / 随机前缀
Flutter 后端常把响应 `data` 做成 `base64(随机前缀 + base64(JSON))`，直接 `b64decode` 得到二进制，长度不对齐 16。
- 判据：`b64decode(data)` 头部是 8–32 个随机可打印字符，随后出现 `eyJ` / `Nsi` / `{"` 片段。
- 解法：遍历 `pre in 0..3`，`b64decode(b"A"*pre + raw + b"===")`，在结果里 `find(b'{"')` 后 `json.loads`；成功一次后整个平台复用。
- 不要先把它当 AES 密文硬解；先做纯错位解码，解不开才往加密方向走。

## Pitfalls
- blutter 的 CLI 是位置参数 `blutter.py <含 libapp.so/libflutter.so 的目录> <输出目录>`；传 `--arch` / `-o` 会直接报 unrecognized arguments。
- `strings` 扫 `classes*.dex` 只有 SDK 噪声；主战场是 `libapp.so` 和 `assets/`。
- venv python 跑 blutter 报 `ModuleNotFoundError: elftools`——apt 装了也要用 `/usr/bin/python3`。
- 模拟器默认 userdata 6–7GB：磁盘紧时在 `~/.android/avd/<avd>.avd/config.ini` 设 `disk.dataPartition.size = 2147483648`，并加 `-partition-size 2048`，否则报 “Not enough space to create userdata partition”。
- arm64 库在 x86_64 上首请求后 SIGILL 是常态，不是 App 坏了；抓包已经拿到就够。
- prefs 是 per-package 的，`pm clear` 会清空；先 dump 再清。
- 登录成功可能轮换并吊销旧 token：之后所有重放必须换最新 token，否则一律“登录已过期/700”，看起来像越权被拦，其实只是会话轮换。
