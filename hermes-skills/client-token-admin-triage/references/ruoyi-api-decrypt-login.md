# RuoYi-Vue-Plus `api-decrypt` 登录信封

## 触发条件

- `<prefix>/prod-api/` 返回「欢迎使用RuoYi-Vue-Plus后台管理框架,当前版本:vX.Y.Z」
- `POST <prefix>/auth/login` 明文 body → `{"code":400,"message":"加密数据格式无效"}`
- 带 `encrypt-key` 头 → `{"code":400,"message":"请求数据无效: Failed to decrypt request body"}`

## 契约(前后端源码逐行核对)

前端 `plus-ui` 分支 `6.X-Vue`:

- `src/utils/crypto.ts`:`generateAesKey()` 返回 **32 个十六进制字符**(不是 16 个随机字节);`encryptWithAes` = AES/ECB/PKCS7 → base64。
- `src/utils/request.ts`:`encryptHeader = 'encrypt-key'`;只有 `isEncrypt: true` 时才把 body 换成密文、写头。
- `src/api/login.ts`:`/auth/login` 带 `isEncrypt: true`。
- 响应:`res.headers['encrypt-key']` → 前端私钥 RSA 解 → base64 解 → AES 解 body → JSON。

后端 `ruoyi-common/ruoyi-common-encrypt`:

- `filter/CryptoFilter.java`:POST/PUT 且带 `headerFlag` 头 → `DecryptRequestBodyWrapper`;未带头但方法有 `@ApiEncrypt` → 403。
- `filter/DecryptRequestBodyWrapper.java`:`decryptByRsa(header, privateKey)` → `decryptByBase64(...)` → `decryptByAes(body, aesPassword)`。
- `utils/EncryptUtils.java`:AES key 长度必须是 16/24/32 **字符**;`SecureUtil.aes(key)` = AES/ECB/PKCS5Padding,入参 base64;`decryptByRsa` = Hutool RSA/PKCS1。

## Python 复现(唯一容易错的是 key 长度)

```python
key_str = secrets.token_hex(16)              # 32 字符,不是 16
raw     = json.dumps(payload, separators=(',', ':')).encode()
ct      = AES.new(key_str.encode(), AES.MODE_ECB).encrypt(pad(raw, 16))
body    = base64.b64encode(ct).decode()
ek      = base64.b64encode(PKCS1_v1_5.new(server_pubkey).encrypt(
              base64.b64encode(key_str.encode()))).decode()
# POST <prefix>/auth/login
# headers: {'encrypt-key': ek, 'Content-Type': 'application/json;charset=UTF-8'}
# data: body
```

- `server_pubkey` = 后端 `api-decrypt.privateKey` 的**公钥半身**,不是配置里的 `publicKey`。
- 响应解密:取响应头 `encrypt-key` → 前端 `VITE_APP_RSA_PRIVATE_KEY` 解 → base64 → AES 解 body。

## 默认密钥对 vs 生产

- 后端 `application.yml` 的 `publicKey` 与 `privateKey` 是**两把独立钥匙**,不是一对。
- 前端 `.env`:`VITE_APP_RSA_PUBLIC_KEY` = 后端 `privateKey` 的配对公钥;`VITE_APP_RSA_PRIVATE_KEY` = 后端 `publicKey` 的配对私钥。
- 框架自带的样例密钥对可以用来验证自己的实现写没写对;生产目标通常已换 —— 换过 key 长度/格式后仍回 `Failed to decrypt request body` ⇒ **密钥是自定义的,停止调参**,转找前端或别的面,别继续猜。

## 判据表

| 现象 | 含义 | 动作 |
|---|---|---|
| 明文 body、无头 → `加密数据格式无效` | 端点要信封 | 加头 + 加密 body |
| 有头 → `请求数据无效: Failed to decrypt request body` | RSA 或 AES 任一步失败,**同一句不区分** | 换公钥来源;先确认 key 是 32 字符 |
| 200 + 响应头 `encrypt-key` | 信封通过,响应被加密 | 用前端私钥解 |
| 200 + 明文 JSON | 该端点没开 `@ApiEncrypt` | 直接读 |

## 公钥来源(按性价比)

1. 后台前端 SPA bundle:搜 `MIGfMA0` / `MFww` 开头的 base64 —— `VITE_APP_RSA_PUBLIC_KEY` 会被编译进 JS。
2. 同前缀下其他接口返回的加密响应,可用前端私钥试解(只有默认 key 才解得开)。
3. 拿不到前端又没有默认 key ⇒ 这条登录路封死,转别的面。

## 源码取证地址(复核用)

- `https://raw.githubusercontent.com/dromara/RuoYi-Vue-Plus/master/ruoyi-common/ruoyi-common-encrypt/src/main/java/org/dromara/common/encrypt/filter/CryptoFilter.java`
- `.../filter/DecryptRequestBodyWrapper.java`
- `.../utils/EncryptUtils.java`
- `https://raw.githubusercontent.com/CrazyLionCat/plus-ui/6.X-Vue/src/utils/crypto.ts`(同分支 `src/utils/request.ts`、`src/api/login.ts`、`.env.production`)
