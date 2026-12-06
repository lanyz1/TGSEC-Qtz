---
name: armored-apk-api-contract-extraction
aliases: ["只有安装包怎么找后端接口", "壳包里面挖接口地址", "APP里翻接口域名", "脱壳后找接口路径"]
description: "Use when only an APK exposes the backend API."
tags: [apk, jadx, reverse, api, contract, mobile]
---

# 装甲 APK → 后端 API 契约

只拿到一个 APK（或只拿到一个「下载 APK」落地页）时，用它把后端的 URL、路径常量、参数名、认证头、客户端常量一次性拿全。这套流程在 69MB / 17 dex / 1 万伪装文件的包上完整走通过。

## 何时用

- 目标只有 App，没有 Web；或落地页只挂一个 `*.apk`。
- 需要接口全集、参数名、签名/加密边界、SDK 常量（appid、baseUrl、版本号）。

## 流程

### 1. 先列真 dex，别信 `unzip -l` 的条目名

装甲包会塞一万个伪装条目：`classes.dex.png`、`classes.dex.xml`、`classes.dex.wav`、`classes.dex.mp4`、`classes.dex.9.png`……目的是让任何按 `*.dex` 通配的解包工具踩坑。

```python
import zipfile
z = zipfile.ZipFile('app.apk')
for i in z.infolist():
    if i.filename.endswith('.dex') and '/' not in i.filename:
        print(i.filename, round(i.file_size/1048576,1), 'MB')
```

**判据**：真 dex 是 zip 根目录下、大小 5–10MB 的 `classesN.dex`。伪装条目是几百字节到几 KB、名字带第二扩展名。

### 2. 用 zipfile 精确解，不要用 unzip

`unzip app.apk "classes*.dex"` 会把伪装条目一起解出来，并且因为伪造目录项与真 `classes.dex` 同名，**真 dex 被写成目录**、后续写入报 `IsADirectoryError`，看起来像「包里没有 classes.dex」。

```python
import zipfile
z = zipfile.ZipFile('app.apk')
for i in z.infolist():
    if i.filename.endswith('.dex') and '/' not in i.filename:
        open(i.filename, 'wb').write(z.read(i))
```

### 3. 先摸字符串定位「有料的那个 dex」，再反编译

对整包 `strings` 是无效的——dex 是 deflate 压缩的，直接扫 APK 只能拿到 SDK 的 URL 常量，拿不到业务路径。

```bash
# 哪个 dex 里有业务路径常量（sys/ im/ app/ system/ 这类前缀）
for d in classes*.dex; do
  echo "$d $(strings -n6 "$d" | grep -cE '^(sys|im|app|system|video|shop|asset)/')"
done
# 只对计数最高的那个跑 jadx
jadx -d out --no-res classes3.dex
```

不落盘的快速摸法（避免解出 100MB dex）：`unzip -p app.apk classes3.dex | strings -n 6`。

### 4. 按固定顺序读反编译产物

这四个文件基本覆盖 API 契约的 90%：

| 文件 | 给你什么 |
|---|---|
| `**/BuildConfig.java` | `BASE_URL`、`SDKAPPID`、`VERSION_NAME`、`APPLICATION_ID` |
| `**/basekit/ApiConstant.java` | **全部端点字符串常量**（`LOGIN`、`USER_INFO`、`UPLOAD_FILE`…）|
| `**/data/net/HttpService.java` | Retrofit 接口：`@GET/@POST` + `@Query("参数名")` |
| 调用点 `**/ui/activity/*.java`、`**/ui/fragment/*.java` | `@QueryMap` 的真实 key、必填字段、请求体结构 |

**`@QueryMap` 的参数名只在调用点可见**——接口签名是 `@QueryMap Map<String,String>`，key 是调用处 `hashMap.put("...")` 写死的。不读调用点就永远在猜参数名。

```bash
grep -rn -B2 -A8 'ApiConstant\.USER_INFO\|ApiConstant\.LOGIN' out/sources --include=*.java | grep -v ApiConstant.java
```

### 5. 用 BuildConfig 的 BASE_URL 起验

拿一个端点打一发，**返回应用自己的错误信封才算通**（例如 `{"success":false,"message":"参数错误","code":500}`）。返回 nginx 的 `404 Not Found` HTML 说明 BASE_URL 不是这个部署的实际后端——白标包同一份 APK 可能对接多个后端。

## 坑

- **`unzip -l` 里真 dex 与伪装条目混排**：用 Python 的 `endswith('.dex')` 精确判，不要用 shell 管道过滤列。
- **包里 1 万条目 / 解压 212MB**：只解 dex（~73MB），别 `unzip -o` 全解；磁盘紧张时用 `unzip -p ... | strings` 完全不落盘。
- **`strings` 拿到的 `/api/...` 多半是 Android/Huawei/Google 的类路径**（`/api/Batch`、`/api/HuaweiApiClient`），不是业务路由。业务路由不带前导斜杠：`sys/user/queryByUserName`。
- **客户端常量 ≠ 服务端实际值**：白标多租户下，APK 里写死的 `SDKAPPID` 可能只是厂商默认，服务端签发 token 用的是每商户自己的。用客户端常量验签失败（如腾讯云 IM 报 `70003`）时，先怀疑这一条，别反复重签。
- **不是所有部署的 UserSig 都是 `base64_url(zlib(json))`**：解不开就说明该部署用了别的格式，别硬套解码脚本；208 字节的二进制 blob 就是另一种格式。
- **`username` 不一定等于手机号**：实测是随机 8 位数字，用手机号当 `userName` 查会回「用户不存在」。先从登录响应的 `userInfo` 里读真实 `username` 再去查。

## 交付

- 端点清单（路径 + 方法 + 参数名 + 认证头）落成表。
- 客户端常量（BASE_URL / APPID / VERSION）单独列，标注「客户端值，服务端可能不同」。
