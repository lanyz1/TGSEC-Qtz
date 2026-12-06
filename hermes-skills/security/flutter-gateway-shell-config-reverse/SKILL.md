---
name: flutter-gateway-shell-config-reverse
aliases: ["这包就是个壳子", "壳里配置写死了网关", "App只是个网关跳板", "从壳里抠出后端地址"]
description: Use when an APK is a Flutter gateway shell.
---

# Flutter 网关壳：从 APK 到真后端

黑产/资金盘的常见形态：几十 MB 的 Flutter「壳」，里层只有一个 WebView + 远程配置。
**别急着 blutter** —— 密钥和解密链基本都在 assets 里，纯静态就能走通。

## 1. 识别

- `aapt dump badging` 看出包名/版本；Flutter 特征：`lib/arm64-v8a/libapp.so` + `assets/flutter_assets/`
- 壳模板标志：`assets/flutter_assets/assets/config/bootstrap.json`、
  `assets/config/build-secrets.json`、Dart 包名 `app_gateway_mobile`
- 壳本身没有登录页：它只注入 `window.<brand>` / `window.AppGateway` 然后加载 H5

## 2. 配置链（三层，逐层解）

**① bootstrap.json**（明文）

```json
{"app_id":"<app>","environment":"production","shell_template_version":"1.4.0",
 "config_nodes":[{"url":"https://<bucket>.cos.<region>.myqcloud.com/cfg/apps/<app>/production/latest.json"}],
 "signature_public_key":"<base64url ed25519 pub>","minimum_config_revision":13}
```

**② build-secrets.json → 解密钥匙就在这**

```json
{"encryption_key_id":"key_1","encryption_key":"<base64url 32B>"}
```

`latest.json` 结构：

```json
{"format_version":1,"type":"encrypted","encryption":"AES-256-GCM",
 "encryption_key_id":"key_1","nonce":"<base64url 12B>","ciphertext":"<base64url>"}
```

解开得到 `{"type":"signed","payload":"<base64url>","signature":"..."}`，
**payload 再做一次 base64url 解码** 才是明文配置（两层，别漏）。

**③ api-server/config.json → RC4，但 key 是派生出来的**

```json
{"envelopeVersion":1,"keyId":"prod-2026-08","encoding":"rc4-base64url",
 "signatureAlgorithm":"RSA-PSS-SHA256","nonce":"<b64url>","payload":"<b64url>"}
```

RC4 密钥 **不是** `base64decode(rc4KeyBase64)`，而是：

```python
k = hmac.new(base64decode(rc4KeyBase64), base64decode(nonce), hashlib.sha256).digest()
plain = rc4(k, base64decode(payload))
```

（`rc4KeyBase64` 由上一层明文配置的 `runtime.variables.apiServerConfigKeys[keyId].rc4KeyBase64` 给出。）
试直接当 key 会解出随机字节 —— 这是最容易卡住的一步。

## 3. 解出来之后看什么

- `apiServerConfigUrl` 的桶 → 节点列表（`baseUrl`，即真 API 域名）
- `bridge.allowed_origins` / `launch_url.allowed_hosts` → H5 域名全家桶（绕过 WAF 的备选入口）
- `launch_url.allowed_schemes` → 支付方式（`alipay`/`weixin`/`upwallet`/`upaywallet`/`ecoinsunal` 等）
- `runtime.variables.apiServerConfigKeys` → 下一层的 RC4/RSA 材料

## 4. 拿 H5 → 提 API 面

1. H5 域名的 `/assets/index-*.js` 只是入口，真正业务在**懒加载 chunk**（`bootstrap-*.js` 往往 1–2 MB），
   把整串 `assets/xxx.js` 全下下来
2. 正则提路径：`/api/v1/[a-zA-Z0-9_./-]+`，再逐个打
3. **404 oracle**：Go 后端对未知路径返回 `404 page not found`（18 字节），存在的路由返 200 + JSON 信封
   （`{"success","data","error{code,message}","requestId"}`）→ 低成本枚举路由
4. 注册关闭类（`LOCAL_REGISTER_DISABLED`）说明账号由运营方后台开；转 IDOR/越权前必须先拿到任何一个号

## 5. 归属（顺手就有）

`.cn/.cc` 域名 whois 常露实名：`Registrant: 张三 / 邮箱 / 手机`。
把这些当线索（同名域名、同邮箱反查、密码猜测），比盲打有用。

## Pitfalls

- **别一上来 blutter**：壳是纯网关，密钥在 `assets/config/build-secrets.json` 明文里；
  blutter 对混淆 Dart（类名 AAo.dart）产出很差，这里也用不上
- payload 是双层 base64（AES 外层 + signed 内层），只解一层会得到一坨 base64 字符串
- RC4 key 必须 `HMAC(base64decode(key), nonce)`，不是裸 key
- 静态域名的 `/api/config/*.json` 常是**同域静态文件**（nginx 直接给），不是业务 API
- 对象存储自定义域名（COS/OSS CDN）通常只允许读、禁止 LIST/PUT；拿到 bucket 名不等于拿到数据
- 点选验证码（clickWord）：`getCaptcha` 返回 `wordList`+`secretKey`+图，坐标要 AES-GCM(secretKey) 加密后提交；
  字符定位可用 medianBlur 背景相减 + 多参数 tesseract 部分命中，但**未完全跑通**，别当稳定解法
