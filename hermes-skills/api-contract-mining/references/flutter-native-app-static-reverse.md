# Flutter 原生 App：静态挖 API 契约与签名线索

适用：APK 只有 arm64、模拟器跑不起来，或需要从 `libapp.so` 里拿 API 域名、配置模板、签名拦截器。

## 0. 先看 ABI，决定路线

```bash
unzip -l app.apk | grep 'lib/'
```

- 只有 `arm64-v8a`：x86_64 Android 模拟器会在 Flutter 引擎初始化时 SIGILL（NDK translation 不覆盖全部 NEON 指令）；当前 Android emulator（QEMU2）在 x86_64 宿主上还会直接拒绝 arm64 系统镜像（`Avd's CPU Architecture 'arm64' is not supported ... on x86_64 host`）。
- 路线优先级：**真机/用户手机抓包 > 静态 blutter > ARM 硬件**。不要在 x86 模拟器上反复重建 AVD。

## 1. 提取与 blutter

```bash
unzip -p app.apk lib/arm64-v8a/libapp.so > libapp.so
unzip -p app.apk lib/arm64-v8a/libflutter.so > libflutter.so
python3 /opt/blutter/blutter.py . blutter_out
```

- 该版本 blutter 的用法是 `blutter.py <indir> <outdir>`，没有 `--arch`；`Permission denied` 时用 `python3` 显式执行。
- `indir` 必须同时有 `libapp.so` 与 `libflutter.so`；Dart 版本自动识别（输出 `Dart version: ... Snapshot: ...`）。

## 2. 先读对象池 `pp.txt`，不要先啃汇编

`blutter_out/pp.txt` 是字符串/对象池，直接 grep：

```bash
# API/配置/资源域名
grep -oE 'https?://[^" ]+' blutter_out/pp.txt | sort -u
# 认证头与签名配置模板
grep -n 'x-sign\|x-nonce\|x-timestamp\|signKey\|appId\|appKey\|secret' blutter_out/pp.txt
# 32+ 位 hex、UUID、数字 ID —— 候选 key / 租户 ID
grep -oE 'String: "[0-9a-fA-F]{32}"|String: "[0-9a-f-]{36}"' blutter_out/pp.txt | sort -u
```

`Map<String,dynamic> { "token": "", "x-nonce": "", ... }` 这类模板就是请求头注入点；值可能为空，等远程配置填充。`objs.txt` 可能不含字符串，以 `pp.txt` 为准。

## 3. 闭包定位

- `pp.txt` 的 `AnonymousClosure: (0x...)` 给出闭包地址；asm 里 `[closure] ... size: -0x1` 表示 blutter 没展开函数体。
- 用 `aarch64-linux-gnu-objdump -d --start-address=0x... --stop-address=0x... libapp.so` 手工看；`bl` 目标按 `PC + (imm26 << 2)` 计算。
- `class ... implements QD` 这类 Dio interceptor 是签名注入点；onRequest 闭包常只是 trampoline，真实逻辑在它 `bl` 到的函数。

## 4. 运行时的替代证据

- `adb logcat` 里 Flutter 的 `print` 会带出 SDK 行为（例如 HTTP 钩子安装、盾映射模式），即使 UI 崩溃也可能已经打印。
- 若 `pp.txt` 里的配置模板值为空，`signKey` 等值通常在**远程配置**或运行时注入，不在 APK；**但远程配置本身常可静态解**（见 §6），先试 §6 再转 `client-signature-scheme-reversal.md`，不要直接判「静态路线到此为止」。

## 5. 坑

- `assets/flutter_assets` 里通常只有字体/图片/lottie，不要指望 `config.json`；配置多在 Dart AOT 的字符串池或远程 JSON。
- `strings libapp.so` 能拿到域名和键名，但拿不到**值**（Dart 字符串是长度前缀对象）；值在 `pp.txt` 的对象图里。
- **blutter 打印 `Analysis error at line ...` 不代表失败**：只要 `pp.txt`/`objs.txt` 已生成、`Dart version` 已打印，就继续用；不要因为一行分析错误重跑几十分钟。
- **后端域名可能没有 scheme**（`api.example.com` 这种裸域），只 grep `https?://` 会漏。补一条裸域正则：
  `grep -aoE '[a-zA-Z0-9.-]+\.(com|net|org|top|cc|vip|xyz|cn|io|app|space|site)' pp.txt | sort -u`
- 同一份 `pp.txt` 再 grep `/v1/`、`/user/`、`/wallet/`、`/config/`、`amazonaws.com|myqcloud.com`：白标 IM 的 API base 与对象存储常一起暴露；`/v1/config/all` 可能未授权 200。
- 清理模拟器/抓包进程时不要用 `pkill -f <pattern>`：模式会匹配到执行命令的 shell 自身，整条清理命令会被 SIGTERM 截断。用 `kill <pid>`，或 `pgrep -af '[q]emu-system'` 的括号技巧避免自匹配。

## 6. 远程加密配置 → 真 API 基址（静态可解，不要停在「密钥在远程配置」）

- 现象：APK 里的 API 域是 NXDOMAIN 诱饵（`api.<random>.cn` 只 CNAME 到 EdgeOne/CDN 且不解析），App 仍能工作 → 真实基址来自启动时拉取的**加密远程配置**。
- 远程配置通常有 3 个镜像（Gitee raw / 腾讯 COS / AWS S3），文件名是同一个 hash：`pp.txt` 里 `grep -n '<hash>'` 会命中 `List<String>(3) [...]`。
- 同一段对象池附近找 `AES/`、`CBC`、`PKCS7` 和两个 16 字符常量（本案 `yrrVvbxH5X4wAeeR` / `488n3RaiXxsn3rUU`）；它们就是远程配置的 key/iv。
- 解码：
  ```python
  raw = base64.b64decode(open('remote.js').read().strip())
  pt = unpad(AES.new(key, AES.MODE_CBC, iv).decrypt(raw), 16)
  ```
  明文常是逗号分隔的 **4 个真实 API 基址**（IP + 域名混排），直接替换掉死域；4 个基址逐个打 `/v1/ping` 验活。
- 判据：远程配置只有几十~几百字节、base64 长度 %16==0 = AES 密文；key/iv 两种顺序都试，`pp.txt` 里最近的 16 字符常量优先。
- 同一套 key/iv 也可能用于请求体加密；响应体若仍是「随机前缀 + base64」，按 `references/encrypted-envelope-api-reversal.md` §2b 的错位规则解，不要继续 AES 硬解。