# Flutter App 运行时抓包与「App 当签名机」

适用：`X-Sign` 类签名网关静态啃不动（拼接爆破 0 命中）、`libflutter.so` 符号被剥、
或者只是想看一个 App 到底调了哪些接口。**核心不是 hook TLS，是把设备变成可信出口。**

## 0. 为什么这条路比逆向快

Dart AOT 把字符串塞进对象池，静态 xref 全是 0；签名函数体常被优化到不可导出。
而**把 App 跑起来，它自己就会把每个请求签好发出去**。40k 组合爆破的时间，够把整条链搭完并抓完一轮。

## 1. 宿主准备

```bash
ls /dev/kvm                      # 没有 KVM 就别指望 x86_64 镜像能跑
# cmdline-tools（约 154MB）
unzip commandlinetools-linux-*.zip -d ~/android-sdk/cmdline-tools
sdkmanager "platform-tools" "emulator" "system-images;android-30;google_apis;x86_64"
```

- **必须选 `google_apis`，不要 `google_apis_playstore`**：playstore 镜像不给 `adb root`，
  没有 root 就装不了系统 CA、改不了 iptables。
- **磁盘要 ≥7.4G 空闲**，否则 boot 直接报空间不足（实测 7.2G 是硬线）。

## 2. 建 AVD：data 分区大小来自设备档案，不是 config.ini

```bash
avdmanager create avd -n im2 -k "system-images;android-30;google_apis;x86_64" -d "Galaxy Nexus"
```

- `config.ini` 里手改 `disk.dataPartition.size` 会被设备档案覆盖回去 —— **选一个小档位的 device profile
  （Galaxy Nexus）比改配置管用**。
- 启：`emulator -avd im2 -no-snapshot -no-audio -no-boot-anim -gpu swiftshader_indirect -memory 2048`
- 2G 内存下 **System UI 会 ANR**，弹窗点 `Wait`（坐标点击）就过去了，不是模拟器坏了。

## 3. 装包 / 认包名 / 认 ABI

```bash
adb install -r app.apk
adb shell pm list packages -3          # 只列第三方，直接拿真包名（别信配置文件里写的）
adb shell am start -n <pkg>/.MainActivity
unzip -l app.apk | grep 'lib/'         # 看带了哪几个 ABI
```

坑：`extractNativeLibs=false` 时安装后 `adb shell ls /data/app/*/lib/` 是空的，
**但 APK 里带着 .so**（本例 21 个，含 x86_64）→ 模拟器里真原生跑。
反过来说：**arm64 的偏移绝不能套到 x86_64 的 libapp.so 上**，Frida 里的模块基址也全不一样。

## 4. 注入系统 CA（/ 是 dm-verity 只读时的唯一解）

```bash
adb root
adb shell mkdir -p /data/local/tmp/cacerts
# CA 文件名必须是 <subject_hash_old>.0
openssl x509 -inform PEM -subject_hash_old -in mitm.pem | head -1   # → c8750f0d
adb push c8750f0d.0 /data/local/tmp/cacerts/
adb shell mount --bind /data/local/tmp/cacerts /system/etc/security/cacerts
adb shell ls /system/etc/security/cacerts | wc -l     # 确认条数涨了（本例 139）
```

- `mount -o rw,remount /system` 在 dm-verity 下**必然失败**，`adb disable-verity` 会换来 `adb offline` 且要重开实例。
  **`--bind` 是可写副本挂上去，一步到位。**

## 5. Flutter 不读系统代理 → DNAT + SNI 中继

`adb shell settings put global http_proxy ...` 对 Flutter/Dart 无效（Dart 的 HttpClient 自己读环境变量，
Android 上通常读不到）。实测系统代理设了之后 privoxy 只有 2 行日志。正解：

```bash
# 模拟器内：所有 443 改道到宿主（10.0.2.2 = 宿主）
adb shell su 0 iptables -t nat -A OUTPUT -p tcp --dport 443 -j DNAT --to-destination 10.0.2.2:9443

# 宿主：SNI 中继 → mitmproxy
python3 scripts/sni_relay.py --listen 9443 --upstream 127.0.0.1:8080 --log sni.log
mitmdump -p 8080 --mode upstream:http://127.0.0.1:8119 -s addon.py
# 8119 = privoxy → forward-socks5t / 127.0.0.1:9191 (Tor)
```

为什么需要中继：DNAT 出来的是**裸 TLS**，mitmproxy 常规端口期待 HTTP。
中继先把 ClientHello 读出来拿 SNI，再 `CONNECT host:443` 进 mitmproxy，之后原样 splice —— 
SNI 对了，证书才对；证书对了，App 才不报 pin 失败。

**先单元验证再上全链**：起中继 + mitmdump 后，用 App 做一次任意请求，确认 `flows.jsonl` 里
出现了那个 host、且 `sni.log` 里是正确域名——中继与 mitmproxy 的 CONNECT 握手只在这一步验证，
别等全套搭完才查是谁没接住。

## 6. mitmproxy addon：记 flows + 改响应

```python
def response(flow):
    rec = {"url": flow.request.pretty_url,
           "req_headers": dict(flow.request.headers),
           "req_body": flow.request.get_text(),
           "resp_body": flow.response.get_text()}
    open("flows.jsonl", "a").write(json.dumps(rec) + "\n")
    # 强制更新墙：改小 min_version
    if "/app/version" in flow.request.path:
        j = json.loads(flow.response.get_text())
        if isinstance(j.get("data"), dict):
            j["data"]["min_version"] = "0.0.1"; j["data"]["force_update"] = 0
            flow.response.set_text(json.dumps(j))
```

**`flows.jsonl` 就是全部证据链**：真实头名、真实签名、真实响应。后面所有判断都以它为准，
别拿 `curl` 手搓的结论去覆盖它。

## 7. UI 驱动（要它发出它自己的请求时）

```bash
adb shell uiautomator dump /sdcard/q.xml && adb shell cat /sdcard/q.xml
# 解析 content-desc / text 的 bounds → 算中心点 → input tap
```

- **先 dump 一次拿到坐标，之后同一页面用固定坐标**：每步都 dump 太慢（本例慢到验证码过期）。
- 填完一个输入框用 `keyevent 4` 收键盘，不然下一个 tap 会点到键盘上。
- 判定当前页用 `content-desc` / `text` 关键词，不要用截图。

## 8. Frida 的四个坑

1. **CLI `frida -U -f pkg -l s.js` 会立刻退出**（stdin EOF），`setTimeout` 里的逻辑一行都不跑。
   改用 Python API：`device.spawn()` → `session.attach()` → `script.on('message')` → `device.resume()`，进程保活。
2. **Frida 17 移除了 `Process.enumerateModules()`**，用 `Process.findModuleByName('libapp.so').enumerateExports()`。
3. **整段 `Memory.scanSync` 遇到空洞会抛 access violation**：按 4–8MB 分块，每块 try/catch 包住。
4. **短命字符串抓不到**：签名构造用的中间串生命周期 <1.2 秒（实测 `SCAN ms 1232 hits 0`），
   轮询扫描命中率极低。**与其追 canonical string，不如在 §7 让 App 自己发请求。**

## 9. 产出与判据

| 拿到什么 | 判据 |
|---|---|
| 真实签名头 | `x-timestamp` 13 位毫秒 + `x-nonce` + `x-sign` 64 hex（=32B=SHA-256 族） |
| 签名覆盖范围 | 换 path 重放回 `签名校验失败`；同包重放回 `请求重复` |
| 启动配置面 | `/api/v1/app/config` 的 `share_url`/`download_url`/`sms_enabled`/`invite_required`/`hotfix.enabled` |
| 可复用请求集 | `flows.jsonl` 行数（本例 205 条） |

## 10. 一键复现清单

```
[ ] /dev/kvm 存在；空闲 ≥7.4G
[ ] google_apis（可 root）镜像 + 小档位 device profile
[ ] adb root + CA bind-mount + 证书数确认
[ ] iptables DNAT 443 → 10.0.2.2:9443
[ ] sni_relay.py + mitmdump(upstream) + privoxy + Tor
[ ] addon 记 flows + 改 version 绕强制更新
[ ] unzip -l 认 ABI，再决定反编译哪个 libapp.so
```
