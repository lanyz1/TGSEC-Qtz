# 实测案例：zglw / 国投六网 的换线开关与上传面（2026-10-27）

## 1. 从 H5 bundle 里挖出换线域

站：`webdom.rzcoz.com`（H5 主站，2,623 B 的 index + `assets/index-C7LebB5u.js` 548,887 B）。

entry 里直接躺着：

```js
const Fw = {
  API_BASE_URL: "",
  TIMEOUT: 15e3,
  DNS_ENABLED: false,
  DNS_TARGET_DOMAIN: "zglwxiow.ofssi.com",
  DNS_BACKUP_DOMAINS: ["https://gis20x.zglw-ops.top", "https://webh5.rzcoz.com"]
};
let Nw = "https://gis20x.zglw-ops.top";
const jw = "pg03_auth_token", qw = "pg03_auth_account";
```

以及线路切换器：`new class{ ... dnsResolveUrl = "https://dns.alidns.com/resolve" ... }`，
解析函数 `resolveTXTRecord()` 拼 `?name=<target>&type=TXT&_t=<ts>&_r=<rand>`，
取 `Answer` 里 `type===16` 的 `data`，去首尾引号。

## 2. 取线路表

```
GET https://dns.alidns.com/resolve?name=zglwxiow.ofssi.com&type=TXT
{"Status":0,"Answer":[{"name":"zglwxiow.ofssi.com.","TTL":600,"type":16,
  "data":"\"aHR0cHM6Ly9naXMyMHguemdsdy1vcHMudG9wLGh0dHBzOi8vd2ViaDUucnpjb3ouY29t\""}]}
```

base64 -d：

```
https://gis20x.zglw-ops.top,https://webh5.rzcoz.com
```

`ofssi.com` 本身：NS = `pro01/pro02.dnspod.com`，apex **无 A 记录**，只有这条 TXT。
`zglwxiow` / `www` 也都没有 A —— 纯开关域。

结论：换线机制 = 运营方改 TXT → 客户端启动拉 TXT → 按序探活。**盯 TXT = 拿到他们以后所有域名**。

## 3. 上传接口三探（`/api/client/common/upload`）

请求形态从 uni-app bundle 里读出来：`uni.uploadFile({url, filePath, name:"file", formData:{folder}, header:{Authorization}})`
—— 普通 multipart，**没有签名层**。

| 探针 | 返回原文 | 结论 |
|---|---|---|
| `folder=test` | `folder 仅允许：withdraw-alipay, misc, kyc, avatar, usdt-voucher` | 白名单自曝业务 PII 面 |
| `x.html` | `图片仅允许以下后缀：.png, .jpg, .jpeg, .webp, .gif, .bmp` | 不能托管 HTML/SVG |
| 1x1 假 PNG | `图片内容读取失败` | 服务端真解析图像 |
| `../x.png` | 同内容错误 | 没到路径拼接就被挡 |

## 4. 结果侧：公网只读桶 + UUIDv4 key

KYC 详情接口回的图床 URL：

```
https://gtgmtong.kkyfl.com/kyc/20261027/9f7642293038438a848e427837f06e7c.png
GET → 200 image/png 36,917 B（无 Cookie / 无 Referer / 无签名）
```

- 桶级：`GET /?prefix=kyc/` → 403 AccessDenied；`PUT /misc/probe-x.html` → 403；对象 GET → 200。
- key 拆位 `9f764229-3038-438a-848e-...`：第 13 位 `4`、第 17 位 `8` ⇒ UUIDv4，122 bit 随机。
- 结论口径：**图床无鉴权（拿到 URL 即读）**，但**不可枚举**；价值在找 URL 泄漏面，不在爆破。

## 5. 全量 chunk 扫描的产出

117 个 chunk（4.0 MB）下完后：`v-html` 0 处、`innerHTML` 仅出现在 vendor（element-plus/wangeditor），
无硬编码 `AKID`/`LTAI`/secret 赋值 ⇒ 管理端前端无 HTML 注入面、无云凭据。
**这一步的价值是“证伪”，不是“挖到”**：能干净地把 XSS 与密钥两条线一次掐掉。
