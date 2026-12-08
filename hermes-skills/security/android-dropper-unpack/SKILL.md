---
name: android-dropper-unpack
aliases: ["APK是个壳里面藏东西", "脱壳看真实payload", "壳里加密的dex怎么拿出来", "安装包只有薄薄一层壳"]
description: "Use when an APK is a thin shell with encrypted payload."
version: 1.0.0
tags: [android, apk, dropper, shell, xor, jadx, accessibility-service, clipboard-hijack, thin]
---

# Android dropper: 解壳 + 能力画像

落地页伪装成「语言包 / 性能优化助手 / 防闪退插件」分发的 APK，九成是「极小的壳 DEX + 一个随机命名资产里的加密载荷」。静态解开就够拿能力清单和收款地址，不需要装到任何手机或模拟器上跑。

## Triggers

- APK 里 `classes.dex` 只有几 KB，`assets/` 下同时存在「一个小指针文件 + 一个随机名目录/文件」
- 同一个下载 URL 两次请求返回的 APK **大小不同**（服务端每次重建壳并随机化资产路径）
- 端点直接回 `Content-Type: application/vnd.android.package-archive`
- DEX 里搜不到任何 URL / 域名 / 钱包地址（字符串被加密在资产里，不是混淆）

## 1. 拿包并确认壳形态

```bash
curl -sk -o a.apk '<lure-base>/xxx/apk'
unzip -l a.apk | head
dir=$(mktemp -d) && cd "$dir" && unzip -q /path/a.apk
ls -l classes*.dex                     # 几 KB = 壳
find assets -maxdepth 2 -type f | head
```

壳的通用形态：单个类 `...LoaderApp extends Application`，`attachBaseContext()` 里 `DexClassLoader` + 反射把 `dexElements` 插到 `pathList`。它先从 `assets/<指针>` 读一行路径，再读该路径的二进制、解密、写成 `filesDir/d/a.jar` 加载。

## 2. 判断载荷加密形态（按顺序试，不要跳）

1. **首字节即 XOR key**（最常见，本卡脚本覆盖）：`key = p[0]; plain = p[1:] ^ key`，产物头是 `dex\n035`
2. 首字节是长度/版本，后面 zlib：`zlib.decompress(p[k:])`
3. 整包 AES，key 硬编码在壳 dex 里：jadx 壳后搜 `SecretKeySpec` / `IvParameterSpec` / `Cipher.getInstance`

```bash
python3 scripts/unpack_xor_shell.py /path/a.apk --out payload.jar
file payload.jar        # 期望: Dalvik dex file version 035（不是 zip，属正常）
jadx -d payload_src --no-res payload.jar
```

## 3. 能力画像（解密后必做，按此顺序读源码）

先只找「非库」包：`find payload_src/sources -name '*.java' | grep -viE 'com/google|androidx|kotlin|okhttp|okio'`。混淆包里应用自己的类是短包名（如 `bwd.mdfnnt.cueunmpyl`）+ 一堆 `defpackage/*`。

| 组件 | 看什么 | 结论 |
|---|---|---|
| `AccessibilityService` 子类 | `Pattern.compile(...)` 的正则、`ClipboardManager` / `onAccessibilityEvent` | 剪贴板地址劫持。典型三条：TRON `^T[1-9A-HJ-NP-Za-km-z]{33}$`、ETH `^0x[0-9a-fA-F]{40}$`、BTC `^(bc1[a-zA-HJ-NP-Z0-9]{25,62}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})$` |
| `SharedPreferences` 读写 | key 名（`cfg`/`t`/`k`/`e`/`b`）与 `xorEncode/decode` | 替换目标地址运行时加密存储，`k` 是随机 key |
| `MainActivity` | `getStringExtra("addr"/"eth"/"btc")`、`readAssetAddress()` | 每份分发包可定制地址的入口 |
| `BOOT_COMPLETED` / `MY_PACKAGE_REPLACED` receiver | 重启前台 Service | 常驻能力 |
| 前台 Service 的通知文案 | 通知标题/正文 | 伪装话术原文，可直接进报告 |
| `assets/target.txt`（或同类） | 单行地址 | 默认收款地址 |

## 4. 验证「分发参数」是否真的生效

落地页常用 `?a=<addr>` / `?eth=` / `?btc=` 声称按分发定制。**不要读代码就下结论**：同一 URL 下两次不同参数的包，直接比对 `assets/target.txt`。

- 两次内容相同 ⇒ 参数被服务端忽略（可能只做了格式校验：非法 TRON 地址回 404、合法值仍写默认地址）。
- 两次不同 ⇒ 真注入，记录注入点（`assets` 还是 Intent extra）。

## 5. 资金链 follow-up

```bash
curl -sk 'https://api.trongrid.io/v1/accounts/<TRON_ADDR>'
curl -sk 'https://api.trongrid.io/v1/accounts/<TRON_ADDR>/transactions?limit=50'
```

余额接近 0、只有 2/4/8.888888 这类小额测试转账、对手地址余额也全 0 ⇒ 这是**测试地址**，不是主收款地址。报告写「测试地址 + 可重新生成」，不要写成「已定位主收款钱包」。

## 6. 交付口径

壳/载荷两份 hash、解密脚本调用、组件能力清单（逐条对到类名）、硬编码地址、`target.txt` 默认值、分发参数是否生效的结论、链上判定。**不要把「载荷解开了」写成「C2 拿下了」**——剪贴板劫持类木马通常没有回连 C2，它就是本地的地址替换器。

## Pitfalls

- **两次下载大小不同不等于载荷不同。** 壳每次重建会随机化资产目录名和压缩结果，payload 往往一模一样；按 `payload[1:]` 解密后比 hash 再下结论。
- `file payload.jar` 报 `Dalvik dex file version 035` 是对的，别因为「不是 zip/jar」以为解错了。
- jadx 反编译壳 dex 只会出 `LoaderApp` 一个应用类，属正常；真正的业务类在解密后的 DEX。
- **不要在 `AndroidManifest.xml` 里找注入点。** 这类壳 manifest 只有 launcher/accessibility/boot/permission，地址注入在 `assets` 或启动 Intent extra，manifest 里没有 `meta-data`。
- 指针文件可能没有扩展名（如 `.p`），按「内容是一行存在的相对路径」去找，不要按文件名猜。
- 源码里搜 URL 一无所获不代表没网络行为：先搜 `HttpURLConnection`/`OkHttpClient`/`Retrofit`，再确认是否真的纯本地木马。
- 只做静态分析。不要为了「看它跑起来」把样本装到真机或用户设备上；能力清单从源码就能写全。

## Support files

- `scripts/unpack_xor_shell.py` — 自动定位指针文件、试首字节 XOR、校验 `dex\n` 头并落盘。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `unpack_xor_shell.py` | Unpack an XOR-first-byte-shelled Android dropper payload. |

```bash
cd /root/.hermes/skills/security/android-dropper-unpack/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
