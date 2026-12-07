# X-XL Secure Handshake（国梦 / gis20x / webh5）

## 端点
- `POST /api/client/secure/public-key` `{}` → `keyVersion=v1`, `RSA/ECB/PKCS1Padding`, `publicKey`（SPKI base64）
- `POST /api/client/secure/handshake` → `sessionId`, `expireSeconds`, `serverTime`, `keyVersion`
- 业务：任意 `/api/client/*`，body 为加密信封

## 白名单（明文，`secureDisabled`）
`/api/client/auth/login`、`register`、`captcha/init`、`captcha/verify`、`secure/public-key`、`secure/handshake`
（以前端 `Io()`/`ZE()` 数组为准；register 实测仍走加密）

## 签名串（JS `gn`/`xC`）
```
[token||"", METHOD, path, timestamp, nonce, requestId, sessionId, bodySha256, ciphertextSha256].join("\n")
HMAC-SHA256(key=Base64Decode(aesKey), msg).hex()
```

## Captcha body（明文）
```json
{"captchaId":"cpt_...","scene":"register","phone":"186...","deviceId":"...","moveX":129,"dragTrack":[{"x":0,"y":0,"t":0},...]}
```
- `dragTrack[].t` = **相对毫秒**（`Date.now()-start`），不是绝对时间戳
- `moveX` = 画布坐标（`canvasWidth - sliderWidth` 为最大）

## 坑
- RSA 加密对象是 **aesKey 的 base64 字符串**（JSEncrypt），不是 32 裸字节
- 全 X 横扫 captcha 仍 `20007` → 环境/设备校验，不是缺口算法；同栈 guomeng 可过、gis20x/webh5 不过时立刻换栈
- Playwright：拖 `.captcha-thumb`，别拖 `.captcha-piece`（拼图块）
- `import` 含顶层主流程的脚本（如 `wave_continue.py`）会副作用注号——只抽函数或加 `if __name__`
