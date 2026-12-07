---
name: app-update-channel-mining
aliases: ["热更新通道能不能劫持", "OTA下发地址在哪", "更新包能不能替换", "热更接口有没有验签"]
description: "Use when an app ships a hot-update / OTA channel."
version: 0.1.0
tags: [mobile, hot-update, ota, capacitor, codepush, shorebird, electron, tauri, version-chain, frontend-diff]
---

# 自更新通道 = 未授权的线上代码分发面

应用的版本检查 / 热更新通道是**最好打、最划算、最容易被忽略**的入口。
它通常满足三件事：

1. version-check 接口**未授权**（客户端要能匿名查更新，否则新装机就卡住）
2. 返回的签名**只防篡改、不防下载** —— 签的是「包没被改」，不是「只有官方客户端能拿」
3. 包体下载**完全没有鉴权**（鉴权在 check 之后就断了）

拿到的是**线上正在跑的最新前端**，比你手上那个 APK/安装包新，而且是未加壳的纯前端。

## 为什么优先于反编客户端

| | APK / IPA 反编 | 更新通道 |
|---|---|---|
| 代码新鲜度 | 发布时快照 | **线上当前版本** |
| 保护层 | native 壳、混淆、加固 | 纯前端，无 native 保护 |
| 成本 | jadx/blutter 几分钟到几十分钟 | 一两个 POST，几秒 |
| 补丁可见性 | 看不到 | **补丁、新功能、新接口都先在这里出现** |

新接口上线的最早可见信号就是热更包。先拉 hot 再 diff，比死磕 APK 省事且更新。

## Step 1 — 找端点

在客户端 dist / APK assets 里 grep：

```bash
grep -rn 'app-updates\|appUpdates\|checkForUpdate\|checkUpdate\|CapacitorUpdater\|updateManifest\|latest.json' assets/ | head -20
```

常见形态：

```
POST /api/v1/app-updates/check
GET  /api/v1/app-updates/check?appId=&platform=&version=
GET  /updates/latest.json          (Tauri / 自研)
POST /check-update                  (CodePush server)
```

配置常量一般在：`assets/public/app-update.json`、`app-update.properties`、
`capacitor.config.json`、`build.gradle` 的 `versionCode`。

## Step 2 — 逆向字段契约（逐字段试，别猜）

**关键观念：字段名与它实际接受的语义经常错配。** 唯一可靠的方法是逐字段省略，
读服务端第一个抱怨的字段名 —— 抱怨顺序就是校验顺序。

Capacitor + `@capgo/capacitor-updater` 的典型契约是 **6 个必填字段**：

```
appId     com.vendor.app                    ← APK 里直取
platform  android | ios                      ← 枚举
channel   production | beta | dev            ← 有限枚举，乱填报「选项无效」
runtime   8f7d0944...（build 哈希）            ← app-update.json 里直取
build     139 | "1.3.9"                       ← 数字或版本号，试两次
nonce     32 位 hex                           ← 见下，最容易卡在这
```

### nonce 的坑

**必须是 32 位 hex**。UUID（带横线）、任意串、空值全部报格式错，但错误文案往往
只写「格式不正确」，不会说要求什么格式。试错顺序：

```
uuid4()          → 格式错
uuid4().hex      → 通过   ← 36 字符带横线不行，32 字符纯 hex 才行
```

这是本类接口最容易白跑三趟的地方。第一次就直接上 `uuid4().hex`。

## Step 3 — 解 payload

返回通常是 **Ed25519 签名的信封**：

```json
{"data": "<base64>", "signature": "<base64>"}
```

base64 解 `data` 得到 manifest：

```json
{"label": "1.3.9", "version": "1.3.9", "mode": "hot",
 "id": "a2d9d4f6-ee4b-40fa-901f-20d9452c9be1", "sha256": "..."}
```

签名本身不用管 —— 我们只要读 manifest、拿 id，不需要通过客户端校验。

## Step 4 — 拉包

```bash
curl -sL "https://TARGET/api/v1/app-updates/packages/<id>" -o hot.zip
unzip -o hot.zip -d hot/ && find hot -type f | wc -l
```

**这一步通常完全无鉴权。** 这是这类 updater 的常态（check 通过之后不再校验调用者），
不是偶发配置失误。如果 401/403，先拿响应头的 `WWW-Authenticate` 判是哪类鉴权，
再试 `/packages/<id>.zip`、`/packages/download?id=`、`?token=` 空值等变体。

### Step 4b — 顺手拉 manifest：免费的完整文件树

同一个 id 还挂着一条**并列的清单路由**，同样无鉴权，KB 级，比 67MB 的包轻得多：

```bash
curl -s "https://TARGET/api/v1/app-updates/resources/<id>/manifest" -o manifest.json
# 本次返回 594 条 {file_name, file_hash, size, path}
```

路由不用猜 —— 客户端校验逻辑自己写明了：`path.replace("/packages/","/resources/")+"/files/"+file_hash`，
且要求清单必须含 `index.html` 与 `app-update.json`、总大小 ≤400MB、`file_hash` 为 64 hex。
先看扩展名分布再决定下不下包（本次 594 = 437 png + 142 webp + **11 js** + 1 json + 2 css + 1 html）；
11 个 js 才是目标，图片全跳过。

**新版本 = 新接口。** 每次回访都重跑一次 check：本次 1.0.22 / label 1.3.10 比手上的 1.3.9 多出 9 条接口
（`/v3/me` 聚合 4.9KB、`/account-verifications/status|orders`、`/v3/recharges`、`/fund-subscriptions/*`、
`/v3/partner-purchases`、`/recharges/{id}`）。热更包是对接方「后端刚上线的新面」的免费情报源，
隔几天就重拉一次，别只拉一次就完事。

## Step 5 — 多版本差分

手上应该同时有三个版本：最新 hot 包、APK 内置的旧前端、iOS 包内置的前端。

```bash
# 路由差分
grep -oE '"/(v[0-9]+/)?[a-z-]+(/[a-zA-Z{}/-]+)?"' hot/assets/main-*.js | sort -u > new.routes
grep -oE '"/(v[0-9]+/)?[a-z-]+(/[a-zA-Z{}/-]+)?"' apk/assets/main-*.js | sort -u > old.routes
comm -23 new.routes old.routes        # 只在新版出现
```

新拿到的每一条路由都回线上 API 打一遍未授权 / IDOR / 越权。热更包里的路由
**一定是对着当前后端写的**，命中率远高于从旧包里挖的。

## 各框架字段速查

| 框架 | 端点 | 关键字段 | 备注 |
|---|---|---|---|
| Capacitor + @capgo/capacitor-updater | `POST /app-updates/check` | appId, platform, channel, runtime, build, **nonce=32hex** | 6 个全必填；Ed25519 信封 |
| React Native CodePush | `/v1/checkForUpdate` 类 | appVersion, deploymentKey, packageHash | deploymentKey 常硬编码在 JS |
| Flutter Shorebird | `/api/v1/patches/check` | app_id, release_version, patch_number | |
| Electron autoUpdater | `latest.yml` / `latest-mac.yml` | — | **静态文件，直接 GET** |
| Tauri updater | `/updates/latest.json` | target, arch, current_version | 响应里带 `url` + `signature` |
| 自研 app-update.json | 任意 | 看客户端源码 | 常见 `/api/app/version` |

Electron 和 Tauri 那两行是最好吃的：**manifest 本身就是静态文件，连 POST 都不用**，
里面直接写着包体 URL。

## Pitfalls

- **`nonce` 要求 32 hex，不是 UUID。** UUID 带横线会报格式错，错误文案不告诉你格式。
  这是本类接口的第一个坑，浪费的三次尝试都在这。
- **`channel` 是有限枚举。** 别用 `stable`/`release` 乱猜，用 APK 配置里那个值（如 `production`）。
  报「选项无效」就是枚举错了，不是字段错了。
- **签名通过 ≠ 授权通过。** 不要因为看到 Ed25519/RSA 签名就认为这条路封了 ——
  签名保的是完整性，我们要的是可读性，两者无关。
- **热更包和 APK 里的前端可能是两套。** 版本号相同不代表 hash 相同（重新构建过）。
  比对以文件树和路由集为准，不以版本号为准。
- **别忘了 iOS 包**。iOS 前端往往比 Android 旧，能给出更多「历史版本」差分基线。
- **包里可能带 sourcemap。** 解包后先 `find hot -name '*.map'`，有的话直接拿到原始源码，
  比从压缩 JS 反推快一百倍。

## Files

- `references/capacitor-gateway-case.md` — 完整实战：六字段契约逐次试错、nonce 32hex、
  未授权拉 594 文件 hot 包、31 条新路由差分结果。
