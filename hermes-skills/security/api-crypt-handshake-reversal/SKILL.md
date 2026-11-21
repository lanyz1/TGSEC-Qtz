---
name: api-crypt-handshake-reversal
description: "Use when an API returns crypt:true or fixed ciphertext."
---

# API 加密层逆向（服务器下发密钥型）

自研 PHP/APP 双端站最常见的"加密 API"其实是**服务端把密钥发给客户端**的信封协议。这类目标不需要硬啃算法：先找那只送钥匙的手。

## 触发条件
- 响应体是裸 base64、或 `{"data":[],"status":0,"msg":"系统错误","crypt":true}`
- 任何参数都回**同一个定长块**（例如恒 3180~3200 字节）
- 前台 bundle 里 `grep CryptoJS` 命中 0，但接口明显不是明文
- 入口脚本风格：`index.php` / `w2.php` / `api.php`，路由 `/<module>/<action>`，前台 ZUI + requirejs + Handlebars

## 第一步：找握手端点（最高优先级）
- 从 JS 里 `grep -oE '/api\.php/[A-Za-z0-9_/]+'` 拿候选，逐个 POST `{}`：**真存在的模块回密文，不存在的回固定 JSON 错误**（响应长度是唯一判别器）。
- 找到后直接解外层。握手通常**完全不认证**，明文长这样：
  ```
  is_encryption=1  app_name=<站点名>  click_app_id=<厂商代号>
  encryption_key / encryption_iv / sign_key
  authentication_key=<32hex>  authentication_time=3600
  click_transit_path=https://<内部域名>/api/eventTracking/batchReport.json
  encrypted_data=<另一段密文>
  ```
- ⇒ **定性：加密层形同虚设**——未认证下发全套密钥 + 1h 令牌，任何脚本都可复刻客户端调用。报告按「未授权密钥下发 / 加密机制失效」写，不要写成"解不开"的技术难题。
- ⇒ **顺手拿资产**：`click_transit_path` / `app_id` 往往指向运营方内部的**广告转化回传系统**（`/api/eventTracking/batchReport.json` 是巨量引擎回传格式），那里握着投放账户 token，价值高于业务站本体。

## 第二步：外层 key 去哪找
- 前台 `js_http.js` 走明文 JSON ≠ 全站没加密。**埋点/tracker bundle 是第二套协议**：`web_tracker*.js`、`tracker.js`、`web-sdk*.js`，常是 obfuscator.io 混淆 70KB+，只有它里面才有 `CryptoJS.AES.decrypt`。
- 别静态还原整份混淆文件，直接跑（见下节）。

## 第三步：obfuscator.io 字符串表提取
把整份混淆文件丢进 node `vm` 沙箱，DOM/window/navigator/atob 全 stub。**eval 抛 `Cannot read properties of undefined (reading 'getAttribute')` 是正常的**——IIFE 死了，但解码函数已挂到全局。

```
node scripts/obfuscator_string_table.js tracker.js 0x245
```

要点：
- 解码函数名形如 `_0x3f41`，内部做 `arg - 固定偏移` 再取数组；**直接传原索引**（十进制/十六进制均可），不用手算偏移。
- 先看 `CryptoJS.AES.decrypt({ciphertext}, A, {iv: B, mode: CBC, padding: Pkcs7})` 里 A/B 各是哪个解码调用：`A=_0xXXX(0x245)` 是 key，`B` 常是**明文字符串**（16 位）。
- 拿不准就扫表：`for i in 0..3000` 调解码函数，正则 `^[0-9a-zA-Z]{16}$|^[0-9a-fA-F]{32}$` 筛候选（同表的 `data-click_position` 类会被一起筛出，人眼一秒区分）。

## 第四步：解密与内层判断
- AES-128-CBC + PKCS7，密文 base64，`unpad` 后就是 JSON。
- ★ **key/iv 搞反的症状是 `Padding is incorrect`**——不是 key 找错了。先按(解码串=key, 字面量=iv)试，失败立刻对调，两次都错才怀疑 key。
- ★ **内层 `encrypted_data` 常常是另一套算法**：先看字节数，**不是 16 的倍数就一定不是块密码**。依次试 RC4 / CFB / OFB / CTR；多组 key/iv 组合全失败 ⇒ 算法只在 **APP 客户端**里，web 包没有。**到此停手**，转去要 APK/抓包，别在服务端参数上继续烧时间。

## 陷阱
- **定长密文 = 同一条固定错误**。不同参数回同样长度，说明没进业务分支；换一个必填参数再取，长度变了才是新分支（长度差本身就是盲注 oracle）。
- **换 key 后仍 padding 错**：检查 base64 是否被 `\/` 转义污染、是否 URL-safe 字母表、是否少了一层 `base64decode`。
- **别把 `authentication_key` 当万能票**：实测拿去打业务 API（body `token` / `Authorization: Bearer` / 同名头）全部 403，它只在握手同族接口里有效。三种形态各试一次即可收手。

## 第五步：客户端自生成 AES + RSA 包裹 + HMAC 头（X-XL 族，国梦/gis20x）

与「服务端下发密钥」相反：客户端自己造 32B AES key，用服务端 RSA 公钥包上去，之后业务请求整包 AES，并用 AES key 做 HMAC-SHA256 签名头。

### 识别
- 登录/注册返回 `20015 缺少安全请求头` / `20019 安全请求体无效` / `20010~20012` 会话失效
- JS 里出现 `/api/client/secure/public-key` + `/api/client/secure/handshake`
- 请求头家族：`X-XL-Session-Id` / `X-XL-Key-Version` / `X-XL-Timestamp` / `X-XL-Nonce` / `X-XL-Request-Id` / `X-XL-Body-Sha256` / `X-XL-Ciphertext-Sha256` / `X-XL-Signature`
- 加密 body：国梦常见 `{alg:"AES/CBC/PKCS7Padding", sessionId, ciphertext, iv, bodySha256}`；**H5/muxinzx 抓包常只有 `{ciphertext, iv, bodySha256}`**（无 alg/sessionId）——按抓包形状发，签名串仍是九段 HMAC

### 复现顺序
1. `POST /api/client/secure/public-key` `{}` → `{keyVersion, algorithm:"RSA/ECB/PKCS1Padding", publicKey}`（裸 SPKI base64，需自行包 `BEGIN PUBLIC KEY`）
2. 本地 `aes_key = random(32)`，`aes_b64 = b64(aes_key)`；**JSEncrypt 加密的是 aes_b64 字符串**（不是裸字节）→ `encryptedAesKey`
3. `POST /api/client/secure/handshake` `{keyVersion, deviceId, platform:"app"|"h5", encryptedAesKey, clientNonce:uuid}` → `{sessionId, expireSeconds, serverTime, keyVersion}`
4. `serverTimeOffset = serverTime - Date.now()`；后续 Timestamp = `Date.now()+offset`
5. 业务请求：明文 JSON → AES-CBC(iv=16B random, key=aes_b64 解出) → ciphertext base64；`bodySha256=SHA256(明文)`，`ciphertextSha256=SHA256(ciphertext_b64字符串)`
6. Signature = `HMAC-SHA256(key=aes_b64解码, msg=join("\n", [token||"", METHOD, path, ts, nonce, reqId, sessionId, bodySha256, ctSha256])).hex()`

### 关键分流
- **`secureDisabled:!0` 白名单**（captcha init/verify、public-key、handshake、有时 login）走**明文**；register/业务走加密。把 scene 塞进加密体再打 captcha → 服务端读不到 → `10006 scene 不能为空`
- DNS TXT 里的 `DNS_TXT_AES_KEY/IV` **只解域名池**，不是业务会话密钥；别拿去打 API
- 同族多前端（gis20x / webh5 / guomeng）握手协议相同，**token 不互通**；滑块通过率也可能不同（环境校验）
- captcha `dragTrack[].t` = 相对毫秒；全 X 仍 `20007` = 环境校验，换同族可过栈，别死磕缺口算法

### 支持文件
- `references/x-xl-secure-handshake.md` — 国梦/gis20x 头字段与签名串原文摘录

## 支持文件
- `scripts/obfuscator_string_table.js` — 混淆文件字符串表提取器（vm 沙箱 + 扫表筛 key）
- `references/91porna-dx065-handshake.md` — 91porna/dx065 实战：完整密钥、端点形态、同族站路由 oracle 与死路清单
- `references/x-xl-secure-handshake.md` — 客户端 AES + RSA wrap + X-XL HMAC 族
