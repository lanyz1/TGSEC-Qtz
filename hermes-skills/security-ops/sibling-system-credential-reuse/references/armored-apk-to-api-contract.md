# 壳化 APK → 全量 API 契约

## 识别：伪装 dex

`unzip -l app.apk | grep '\.dex$'` 看着正常。但真解的时候会发现：

- 出现大量 `classes.dex.png` / `classes.dex.xml` / `classes.dex.9.png` / `classes.dex.wav` 这类条目；
- `classes.dex`、`classes2.dex`、`classes3.dex` 解出来是 0 字节，或者干脆是乱码目录；
- 条目总数上万（实测 10,207 条 / 212MB 解压后），总大小是真实体积的 3 倍。

这是把真 dex 藏在同名伪装项后面的反分析手法。`unzip` 遇到同名冲突会静默跳过或解成目录，**不能用它**。

## 解：用 Python zipfile 按文件名精确取

```python
import zipfile
z = zipfile.ZipFile('app.apk')
dex = [i for i in z.infolist() if i.filename.endswith('.dex') and '/' not in i.filename]
dex.sort(key=lambda i: -i.file_size)
for i in dex[:3]:                      # 先取最大的几个
    with z.open(i) as f, open(i.filename, 'wb') as o:
        o.write(f.read())
```

只解 dex，不要 `unzip` 整个包。69MB 的 APK 里 dex 约 70MB，其余是资源。

## 静态扫一遍再上 jadx

```bash
for f in classes*.dex; do strings -n 6 "$f"; done | grep -oE 'https?://[a-zA-Z0-9._-]{4,60}' | sort -u
```

先剔掉 SDK 噪声（`w3.org` / `schemas.android.com` / `google` / `apache` / `okhttp` / `tencent` / `mozilla` / `adobe`），
剩下的自有域名就是后端。同时抓 10 位数字（腾讯云 SDKAppID 形如 `1400xxxxxx`）：

```bash
grep -oE '\b1400[0-9]{5,8}\b'
```

**先定位哪个 dex 是主业务**：

```bash
for f in classes*.dex; do c=$(strings -n 6 "$f" | grep -cE '^(sys|im|app|user|api)/[a-z]'); echo "$f: $c"; done
```

端点最多的那个就是业务层（实测 classes3.dex 有 34 个，其余 0–8 个）。

## jadx 只要一个 dex

```bash
jadx -d out --no-res classes3.dex      # 8MB dex ≈ 2–3 分钟，输出 ~34MB
```

`exit=1` 且日志尾 `finished with errors, count: 2` 仍算成功 —— 看输出目录有没有 java 文件，别被退出码骗了。

## 三件套：BuildConfig / ApiConstant / HttpService

```bash
find out -name 'BuildConfig.java' -o -name 'ApiConstant.java' -o -name 'HttpService.java'
```

- **`BuildConfig.java`** —— `BASE_URL`、`APPLICATION_ID`、`SDKAPPID`、`VERSION_NAME`。后端的真地址就在这。
- **`ApiConstant.java`** —— 全部端点字符串，一行一个，带语义名（`LOGIN` / `USER_INFO` / `CIRCLE_MY_LIST`）。
- **`HttpService.java`** —— Retrofit 接口，**每个 `@Query("xxx")` 就是真实参数名**。黑盒猜参数名会一直吃「参数错误」，这里是免费的契约。

参数名不在 `HttpService` 里时，去调用点读 `HashMap`：

```bash
grep -rn -A8 'CIRCLE_MY_LIST' out --include=*.java | head -20
# → hashMap.put("pageNo"…), put("pageSize"…), put("id"…), put("userName"…), put("isMy","true")
```

## 拿第三方 IM 身份

登录响应里出现 `userSig` / `imToken` / `sdkAppId` 即说明背后挂着腾讯云 TIM / 环信 / 融云：

- `userSig` 280 字节左右，是第三方 IM 的用户签名；
- `txUserName`（base64）是 IM 侧 userID；
- `BuildConfig.SDKAPPID` 用来识别供应商，**不能直接当 REST 签名参数**（服务端可能用另一个 appid，回 `70003 UserSig illegal`）。

先确认这个 appid 能不能用，再决定要不要投入 —— 不能就止损，转去挖业务后端自己的接口。
