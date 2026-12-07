# 硬编码 key 的形态对照表(web bundle / SDK / 后台)

## 1. 前端 bundle 里的三种写法

### (a) 字节数组 + btoa 包装

```js
keyBase64 = getBase64()
function getBase64(en = key$1) { let s=''; for(...) s += String.fromCharCode(en[i]); return btoa(s) }
const key$1 = [170,47,244,184, /* 共 32 个 */ ]
```

压缩后数组可能跨行/被别的常量挤在一起。定位法:取数组尾部 5 个数字当特征串 `222,193,219,12,51]`,
`rfind('[')` 往前配平,再 `re.findall(r'\d+', frag)[:32]`。

### (b) 具名 base64 常量

```js
this._secondGcmKeyBase64 = "<44 字符 base64>"      // 32 字节
```

同文件里必有配套 `_decryptAes256Gcm(encryptedBase64, keyBase64)`,照它翻 Python 就不会错:

```js
var n  = base64ToBytes(encrypted);
var iv = n.slice(0, 12);        // 12!
var ct = n.slice(12);           // 密文 + 16 字节 tag
crypto.subtle.decrypt({name:"AES-GCM", iv}, key, ct)
```

### (c) 报错文案反推长度

| 文案 | key 形态 |
|---|---|
| "AES-256 密钥必须是 64 位十六进制字符" | 64 hex → 32 字节 |
| "Key must be 32 bytes for AES-256" | 32 字节原文或 hex |
| "ciphertext too short" | 说明有最小长度校验(通常 28 = 12+0+16) |

## 2. 配置接口下发的 key(不需要逆向)

```
GET /<前缀>/download/report-config?aff_code=<任意>&tpl=<A|B>
→ {"is_encryption":1,"app_name":"...","encryption_key":"<16hex>","encryption_iv":"<16hex>",
   "sign_key":"<32hex>","authentication_key":"<32hex>","click_app_id":"DX-<n>",
   "click_transit_path":"https://.../api/eventTracking/batchReport.json","lasting_data":"<base64>"}
```

- `aff_code` 传不存在的值通常返回**默认渠道**配置(不报错)⇒ 不能靠错误码枚举渠道
- `lasting_data` 用 `_secondGcmKeyBase64` 解,得到 `{adDomainList, domainList, eventList}`
- `eventList` 一份就能看出对方产品线(comic / novel / video / im / ad_sdk)
- **这些 key 只覆盖回传 SDK,不等于业务 API 的 key**;业务 key 通常还在客户端里

## 3. 二进制扫描的取舍

| 情况 | 做法 |
|---|---|
| 密文块对齐且 key 不在 JS | `aes_key_scan.c` 扫全文件 32 字节窗口(16MB ≈ 20s) |
| key 可能是 base64 常量 | 正则 `[A-Za-z0-9+/]{43}=` 收集 → b64decode 后长度==32 的候选 |
| key 可能是 64 hex | 正则 `[0-9a-fA-F]{64}` |
| 全都没有 | key 由运行时派生(设备号/时间/服务端下发)⇒ 只能跑客户端抓,静态到此为止 |

**结论要写清是"静态扫尽未命中"还是"没扫"** —— 前者是结论,后者不是。

## 4. 后台面形态(Vue3 + NaiveUI + Vite / Vben)

```
/admin        302 → officialadmin.<域>        # 后台 SPA
/login        302 → officialauth.<域>         # 登录/注册,常独立域 + 独立证书
/app.config.js       → VITE_GLOB_API_URL_PREFIX / VITE_GLOB_API_URL
/assets/index-*.js   → 路由表 + /admin-api/... 全量端点
```

`VITE_GLOB_*` 命名 = Vben Admin 家族;`proxyPrefixes:[...]` 直接给出后端服务划分。

未授权响应统一为一种(如 `{"code":10,"msg":"login.token.invalid"}`)⇒ **能解开它就是最强的破译证明**。

## 5. 认证闸的观测顺序

同一登录端点,换不同畸形入参就能把校验顺序摸出来:

```
密码 <8 位        → "密码长度必须在8-20位之间"     ⇒ 字段名/格式已对
密码合规、无 captcha → "人机验证不能为空"           ⇒ 到第二层
带假 captcha      → "验证码错误"                  ⇒ 服务端真验
```

- 拿到这三级文案 = 契约完全掌握,只差一个有效 captcha/human token
- 无头浏览器能拿到 reCAPTCHA v3 token,但**分数低会被拒**;不要因为"拿到 token"就宣布过了验证
- 注册端点(`/auth/v1/user/register`)往往用同一套 captcha,不能当绕路
