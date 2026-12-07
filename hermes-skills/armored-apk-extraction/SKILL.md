---
name: armored-apk-extraction
aliases: ["安装包有壳怎么脱", "包里塞了假文件", "加固包怎么扒出来", "脱壳工具跑不动"]
description: "Use when an APK is armored with decoy files or packed."
tags: [apk, jadx, reverse, dex, android, decoy]
---

# 诱饵/加固 APK：提真 dex，抽 API 契约

## 何时用

- `unzip -l app.apk` 里出现 `classes.dex.png` / `classes.dex.xml` / `AndroidManifest.xml/` 当目录名的怪路径
- 包很大（几十 MB）但你只需要后端的 base URL + 接口清单
- `strings app.apk` 只拿到几个厂商域，一个业务域都没有

## 铁律 1：诱饵与真 dex 共存，别看到诱饵就扔包

诱饵目录里可以同时有**真实的 `classesN.dex`** —— 它们就是根目录的同级条目，没被替换。共存的形态：包 69MB，总条目 10,207 / 解压后 212MB，其中 10,196 个是 `AndroidManifest.xml/classes.dex.png` 这类诱饵，**另有 17 个真 dex（5.6–9MB）**。

先用 zipfile 数一遍再决定去留：

```python
import zipfile
z = zipfile.ZipFile('app.apk')
dex = [i for i in z.infolist() if i.filename.endswith('.dex') and '/' not in i.filename]
print(len(z.infolist()), 'entries |', len(dex), 'real dex')
for i in sorted(dex, key=lambda x: -x.file_size)[:5]: print(i.filename, i.file_size)
```

判据是 `filename.endswith('.dex') and '/' not in filename` —— 诱饵全带 `/`。真 dex 数量 ≥1 且单个 ≥1MB ⇒ **这个包能用，继续**。

## 铁律 2：绝不用 unzip 解，用 zipfile 提精确名

- `unzip -o app.apk` 会展开 212MB 诱饵，且当诱饵目录恰好叫 `classes3.dex` 时报 `IsADirectoryError` 直接中断。
- `curl -s URL | strings` 也拿不到东西：dex 在 zip 里是 deflate 的，只有资源明文片段能抽出来（实测只出 4 个腾讯/Adobe 厂商域）。

```python
for i in dex:                      # 只提真 dex，写到干净目录
    with z.open(i) as f, open('/tmp/w/'+i.filename,'wb') as o: o.write(f.read())
```

以 `zipfile` 为准，不以 `unzip` 的报错为准。

## 铁律 3：只反编译带接口常量的那一个 dex

全 dex jadx 是浪费（11 个 dex 跑十几分钟）。先定位：

```bash
for f in /tmp/w/classes*.dex; do
  c=$(strings -n 6 "$f" | grep -cE '^(sys|im|api|app|user)/'); [ "$c" -gt 5 ] && echo "$f: $c"
done
jadx -d out --no-res /tmp/w/classes3.dex      # 只跑命中那个
```

三个文件一次交付：

| 文件 | 拿到什么 |
|---|---|
| `BuildConfig.java` | `BASE_URL`、`SDKAPPID`、`VERSION_NAME`、`APPLICATION_ID` |
| `ApiConstant.java` | 全部端点字符串常量（一次看完全部接口）|
| `HttpService.java` | Retrofit 签名：`@GET/@POST`、`@Query("xxx")`、`@Body` |

## 铁律 4：参数名不在常量里，在调用方的 HashMap.put

**`ApiConstant` 只给路径；真实字段名在调用它的 Fragment / Activity。** 直接猜同义词会烧掉几十次请求：

```java
// UserHomeActivity.java:341
HashMap hashMap = new HashMap();
hashMap.put("userName", this.username);   // ← 字段名在这里
OkUtil.postRequest(str, "添加好友", null, new Gson().toJson(hashMap), ...);
```

```bash
grep -rn -A8 'USER_ADD\|"<endpoint-path>"' out/sources --include=*.java | grep -v ApiConstant.java
```

**诊断口诀：接口回 `X不能为空` 而你明明发了 X ⇒ 是字段名错，不是值错。** 实测登录回「手机号和密码不能为空」，试了 `phone` / `telephone` / `username` / `account` 全不过，`mobile` 一次就过 —— 因为调用方写的是 `hashMap.put("mobile", ...)`。

## Pitfalls

- **`@QueryMap Map<String,String>` 的接口看不到字段名**：客户端把 map 填好后传进去，只能回调用方找 `put`。
- **加固包大量 `Method not decompiled` 不要放弃**：类上的 `@Metadata d2={...}` 仍列全部方法名与参数；够用。
- **端点常量有几十个，但只用得上少数**：先按名字筛（`login`/`user`/`getuserbyid`/`upload`），不要每个都试。
- **同一端点可能有 GET/POST 双形态**：405 `Request method 'GET' is not supported` 是路由存在、方法不对的信号，不是 404。
- **BaseURL 可能是硬编码的历史 IP**：`API_HOST_NEW = "http://x.x.x.x:6060/"` 这类常量常常已死；以运行中的域名（从 `BuildConfig.BASE_URL` 或第一次抓包）为准。

## 交付

```
APK 结构    总条目 / 真 dex 数 / 诱饵形态
三元组      BASE_URL + SDKAPPID + 版本
接口面      ApiConstant 全量路径 + HttpService 参数名
字段契约    每个关键端点的 HashMap.put 证据行号
```
