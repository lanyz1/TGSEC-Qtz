# 分发链上四种“成品形态”

按遇到的顺序，每种都给出识别要点。看到其中一个，就知道下一步该往哪走。

## 1. 签名跳转式下载（APK 入口）

`GET /ffapk/<appno>` 直接返回：

```html
<script>
    window.location.href = decodeURIComponent('%2Fffapk%2Fdown%3Fip%3D<出口IP>%26app_no%3D<appno>%26time%3D<unix-ms>%26sign%3D<md5>')
</script>
```

- 总长 ~180–200 字节，`Content-Type: text/html`，HTTP 200 —— 用状态码判下载成功会拿到 HTML。
- `sign` 与 `ip`+`time` 绑定，换出口/过时都可能失效，最稳的是一次性取新签名再紧跟下载。
- 移动 UA 直请原路径也可能直接给包；两个都试。

## 2. iOS 描述文件（mobileconfig）

`GET /<something>.mobileconfig` 是 `application/x-apple-aspen-config`，内部结构：

```xml
<plist version="1.0"><dict>
  <key>PayloadContent</key><array><dict>
    <key>FullScreen</key><true/>
    <key>Label</key><string>另一个品牌名</string>
    <key>URL</key><string>https://<bucket>.s3.<region>.amazonaws.com/index.html</string>
    <key>IsRemovable</key><true/>
    <key>IgnoreManifestScope</key><true/>
    <key>Icon</key><data>iVBORw0KG...（base64 PNG）</data>
  </dict></array>
  <key>PayloadDisplayName</key><string>...</string>
</dict></plist>
```

- 首部可能带 CMS/PKCS#7 签名（二进制），但 plist 明文段就在后面，`grep -a 'URL' file` 就能抽出来。
- `Label` 与 Android 包名品牌不一致是常态：这是白标多品牌的直接证据。
- `URL` = 云存储上的跳板页 —— 全链的最关键一跳。

## 3. 云存储跳板页（loader）

S3 / COS 上的 `index.html`，典型 ~2 KB，标题「系统加载中」或「正在安全连接，请稍候...」：

```html
<title>系统加载中</title>
<div class="loader"></div><div class="tip-text">正在安全连接，请稍候...</div>
<script>
  // 直接写死你最终要去的 Vue 前端网址
  const TARGET_URL = 'https://www.<盘口>/';
  window.onload = function() {
    setTimeout(function() { window.location.replace(TARGET_URL); }, 500);
  };
</script>
```

- `TARGET_URL` 明文，是运营方忘记混淆的产物；变体还有 `location.href='...'`、base64 常量、`atob()` 包裹。
- 对象名多为 `index.html`；若匿名 list 被拒（AccessDenied），可撞近义名（a/b/h5/app/1..z），但不要盲猜上千个 —— 单桶一般就一个 loader。
- 同一桶可能按 `?brand=` / 路径分品牌，但匿名访问无法枚举，别在这上面耗。

## 4. bootstrap 域名配置（客户端里的三元组）

```json
[{"api": "https://api.<域>", "ws": "wss://ws.<域>", "dl": "https://dl.<域>"}]
```

- 位置：客户端字符串里硬编码 1–2 个云存储 URL（COS + OSS 双备），文件名形如 `<brand>-im-domain.json`。
- 作用：把「同一个运营方」的指纹定下来 —— 之后看到 `www/api/ws` 三件套同根的另一个域，高置信度并案。
- 客户端还常内嵌 Getui / 联通一键登录 / 腾讯 COS / 阿里 OSS SDK 域，全部过滤，不算业务资产。

## 组合判据

| 现象 | 结论 |
|---|---|
| APK 只有 api/ws/dl，无任何 H5 | IM 端；盘口在别处，查 mobileconfig |
| mobileconfig Label ≠ Android 品牌 | 双品牌同运营方，继续跟 `URL` |
| loader 页有 TARGET_URL | 这就是盘口 H5 域名，立刻 CT + whois |
| 目标域 CT 出 www/api/ws | 与 IM 同构，同源确认 |
| 三套都指向同一个 IP/ASN | 同基础设施，另记 |
