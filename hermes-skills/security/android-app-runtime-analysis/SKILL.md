---
name: android-app-runtime-analysis
aliases: ["模拟器里跑APK", "ADBKeyboard自动输入", "frida远程连手机", "App跑起来怎么hook"]
description: "Android App 运行时分析:模拟器驱动+ADBKeyboard+frida -H。"
---

# Android App 运行时分析（模拟器驱动 / 输入注入 / frida 挂载 / 取数）

> **分工**：本卡负责**把 App 跑起来**（驱动、输入、挂载、取数）。
> 要找**覆盖度**（组件导出/手势密码/截屏/键盘劫持/更新劫持/会话策略等 12 类逐项 PoC + 风险定级表 + 一键粗筛脚本）走 `android-client-security-checklist`。

## When to Use
静态分析已经挖不到东西，必须让 App **跑起来**才能拿到答案时：
- API 地址 / 主机列表 / 密钥是**运行时下发**的（strings、pclntab、DEX、jadx 全空）；
- 要抓 App 自己的协议（命令号、请求信封、签名）；
- 要把 App 驱动到某个状态（登录、切租户），或直接读它的本地存储；
- 做 App 自动化 / 兼容性验证 / 逆向，卡在"输入不进去""frida 连不上"。

## 铁律：卡在工具用法就先搜标准姿势
"往 Android App 输入文字""frida 17 怎么用 Java 桥"这类问题**都有成熟公开答案**。
自己硬造方案（试 input text、试键码、试点粘贴按钮、试改脚本）会白烧几十轮。

## 1. 输入注入：ADBKeyboard（唯一可靠方式）
`adb shell input text`、硬件键码(`input keyevent`)、界面"粘贴"按钮、宿主剪贴板同步 ——
对 Flutter 等自绘 UI **全部无效**（实测）。正解是装一个**广播式 IME**：
```bash
adb install -r ADBKeyboard.apk          # 17KB，GitHub senzhk/ADBKeyBoard（raw 直链常 000，走 gh-proxy 镜像）
adb shell settings put secure enabled_input_methods \
  "com.android.inputmethod.pinyin/.InputService:com.android.adbkeyboard/.AdbIME"
adb shell settings put secure default_input_method com.android.adbkeyboard/.AdbIME
# 注意：`ime set` 常报 "Unknown input method ... cannot be selected"，直接改 settings 才生效
adb shell input tap <x> <y>            # 先点输入框聚焦
adb shell am broadcast -a ADB_INPUT_TEXT --es msg '<PHONE-REDACTED>'
```
见 `scripts/adbkb_input.sh`。输入框有内容后，底部会显示 "ADB Keyboard (ON)"。
点按钮前先 `input keyevent 111` 收键盘——键盘弹出会顶动布局，旧坐标失效，坐标以最新截图为准。
坐标空间用 `wm size` 核对（截图尺寸=输入坐标空间，LDPlayer 常为 1080x1920）。

## 2. 模拟器驱动（LDPlayer 为例）
```bash
D:/leidian/LDPlayer14/ldconsole.exe launch --index 0
D:/leidian/LDPlayer14/adb.exe connect 127.0.0.1:5555
adb install -r -g app.apk
adb shell am start -n <pkg>/.MainActivity     # monkey 常不存在，别用
adb shell screencap -p /sdcard/s.png && adb pull /sdcard/s.png .   # 用视觉确认页面
adb shell "dumpsys window | grep mCurrentFocus"                    # 先确认 App 在前台
```
- `pm clear <pkg>` 拿全新首启状态；首启常弹隐私/权限弹窗，**关闭按钮(右上X)往往比"确定"按钮更可靠**。
- 取 uid 供 chown 用：`ps -A -o PID,USER,NAME`（如 `u0_a110` → 10110）。

## 3. 读 App 自己的日志 = 最省力的协议 oracle
很多 SDK 会把配置/主机/协议帧打进 logcat：
```bash
adb logcat -c ; # 触发界面动作
adb logcat -d | grep -aE "<Tag>|hosts|线路|connect"
```
实测范例（Go 侧 tag `GoLog`）：直接打印
`hosts ["...", "..."]`、`线路Base检测: ...`、`使用线路: ...`，以及协议帧 `send <命令号> <JSON> seq=<n>`；
失败时打印 `client.Do: Get "https://..." context deadline exceeded`（**出网问题的第一手证据**）。

## 4. 注入本地存储 = 免登录进目标态
App 停掉后直接写它的 prefs（Flutter 为 `shared_prefs/FlutterSharedPreferences.xml`）：
`flutter.enterprise` / `flutter.username` / `flutter.token` / `flutter.uuid` / `flutter.appBaseConfig`，
`chown` 成 App uid，再 `am start` → **直接进已登录界面**，绕过 UI 登录。
- **prefs 不完整（缺 token / 缺关键配置）会让 App 卡白屏或启动图**，不是文件写坏了，是它没有可用会话。
- 拿它做**参数化**：换租户/换账号只改一个字段，重启即生效（自动化多环境验证极有用）。

## 5. frida：连法与红线
```bash
# frida-server 必须 root 跑，否则报 "need Gadget to attach on jailed Android"
adb push frida-server /data/local/tmp/ && adb shell chmod 755 /data/local/tmp/frida-server
adb shell /data/local/tmp/<改名后的server>          # 前台起，或用后台进程托管；别再叫 frida-server
adb forward tcp:27042 tcp:27042
frida -H 127.0.0.1:27042 -p <pid> -l hook.js        # ★ 稳定姿势
frida -U -p <pid> -l hook.js                        # USB 模式在本环境反复 connection is closed
```
- **frida 17 移除了 GumJS 的 `Java`/`ObjC` 全局**：只有 REPL/CLI 内置桥。
  python API 注入的脚本里 `Java is not defined`、`require is not defined` 都是这个原因
  （要打包 bridge 得用 frida-compile）→ **别改脚本，直接走 CLI**。
- CLI attach 慢/报 `Failed to load script` 但**脚本其实已执行** → 以落盘文件为准（脚本里 `new File(...,"w")` 写 App 自己的 cache 目录，App 对 `/data/local/tmp` 无写权限），别只看 stdout。
- **反 frida 自毁**：attach 后立刻 `Process terminated`、或一调方法就崩 → 改 server 二进制/进程名，并"只观察不调用"。
- **gomobile 桥接**（`RegisterNatives` 动态注册，无 `Java_xxx` 静态导出）：
  `enumerateExports` / `Interceptor.attach(Java_...)` / `Java.use().implementation` 全无效，
  但**可以调用**：`Java.use("<module>.<Class>")` 后直接调方法并取返回值。
- **绝不用猜的参数调 native 方法**：参数类型/含义不明时（如 `http(String×4, long)` 的第 5 个 long
  可能是句柄而非超时），传错**直接把 App 打崩**。先用签名确定的简单方法摸清用法。

## 6. 出网问题会伪装成"App 卡死"
App 启动常做**出口 IP 探测**（`api.ipify.org` / `api.ipify.cn` / `api-ipv4.ip.sb` /
`ipv4.icanhazip.com` / `api.myip.la`）。这些域名不可达时，App 会**卡在「正在获取配置…」**，
日志里是 `context deadline exceeded`。
诊断三步：① 宿主直接 curl 目标 API（应通）② 宿主 curl 那些 IP 服务（可能不通）
③ `adb shell "echo | toybox nc -w 4 <目标主机> 443"` 确认 guest 到目标本身通。
- `adb shell ping` 对 CDN 主机失败是**正常的**（常丢 ICMP），别据此判断"没网"；看 HTTPS 超时。
- **Go 不认 Android 系统代理**（`settings put global http_proxy` 对 Go/Flutter 里的 Go 侧无效）
  → 要让 guest 走干净出口，需要 **VpnService 级透明代理 App**，或在宿主侧改路由。
- LDPlayer 的 `/system` **只读且 remount 失败** → `/etc/hosts` 改写用不了；
  但 guest 内 **iptables 可用**（含 `-m string --algo bm`，可按 TLS SNI 关键字 REJECT，
  把"超时挂死"变"秒失败"——思路可行，效果需按目标实测）。

## 7. 静态分析的三个高价值点（给运行时打配合）
- **硬编码 RSA 私钥**很常见：搜 `b'MIIJ'` / `b'MIIJKAIBA'`。**多为多行 base64，正则别排除 `\n`**，
  否则整天匹配不到；提取后转 PEM 备用。
- **Dart/Flutter 字符串直接可抓**：`re.findall(rb'[\x20-\x7e]{5,300}', open('libapp.so','rb').read())`，
  找 `package:<app>/core/base/http/...` 与 `.../websocket/req/...` → **真实路由名与模型字段名**。
- **唯一免鉴权的 bootstrap 接口**（如 `/v2/app/base`）往往能按标识读到服务端配置，
  是横向枚举的起点；其余接口报同一句错时别再枚举变体。

## Pitfalls
- 别信"上一轮已逆向/已打穿"的结论，**先验证产物是否真的是那个东西**（例：下回来的 APK 只有几百字节 =
  `AccessDenied` XML，不是 APK；`file` 一下就知道）。
- 别在 HTTP 层枚举"上下文参数"：所有变体返回**同一句错误**就说明该校验在 body 解析**之前**、
  在客户端信封层——立刻转去抓客户端自己的请求。
- 跨账号/跨租户**令牌通常隔离**（换个主体会让底层直接拒绝，如 `CON_NO`），别默认能横向复用。
- 模拟器里 App 反复重启会让 PID 变化，脚本要**每次重新取 PID**再 attach。

## Verification
- 输入链路：广播后截图能看到目标文字 = 通。
- 日志链路：`logcat` 里出现 App 自己的配置/协议帧 = 通。
- 免登录链路：注入 prefs 后 `am start`，日志出现业务帧（非登录页）= 通。
- frida 链路：能 `Java.use(类)` 并拿到**方法返回值**（不是报错字符串）= 通。

## 支撑文件
- `scripts/adbkb_input.sh` — 安装/设默认 ADBKeyboard + 文本输入封装（给 Flutter 输入的唯一可靠方式）

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `adbkb_input.sh` | ADBKeyboard 文本输入封装 —— 给 Flutter/自绘 UI 输入文字的唯一可靠方式 |

```bash
cd /root/.hermes/skills/security/android-app-runtime-analysis/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
