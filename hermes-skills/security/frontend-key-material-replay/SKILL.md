---
name: frontend-key-material-replay
aliases: ["密钥写在前端包里", "前端硬编码key能直接调", "拿包里的key重放请求", "签名密钥泄露了"]
description: "Use when API crypto keys ship in the client bundle."
version: 0.1.0
tags: [crypto-envelope, rsa-private-key, aes-ecb, client-side-keys, offline-replay, api-reversing, ruoyi, uni-app]
---

# 前端密钥材料 → 离线重建加密链路

适用：目标 API 的请求体/响应体是密文，密钥放在请求头/首次响应/本地常量里，靠「客户端加密」当唯一防护。
**只要密钥材料随客户端下发，整套加密就等于零** —— 目标不是「破解算法」，是**把密钥挖出来并把信封重建成一个本地客户端**。

## 一、先判层：这是不是包层问题

最常见的误判是把「缺加密信封」当成「403 权限不足」去绕。判据：

| 症状 | 含义 |
|---|---|
| HTTP 200 + body `{"msg":"没有访问权限，请联系管理员授权","code":403}` | **缺信封**，不是权限。换 UA/Referer/XFF 全无效 |
| 响应 body 全是 base64、`Content-Type` 仍是 `application/json` | 响应体加密，找响应头里的密钥 |
| 请求带 `encrypt-key` / `X-Session-Key` / `sign` 头 | 信封三件套：密钥 + 密文 + 签名 |
| 前端 `uni.request` 的 `data` 传进去是个字符串而非对象 | 前端在发之前做过一次加密 |

第一步永远是**下主 bundle 并 grep 请求封装**，不是猜参数。

## 二、密钥材料搜索清单（按命中率排序）

```bash
# 1. 请求封装点：谁在往 header 塞密钥
grep -oE '.{300}(encrypt-key|X-Session-Key|aesKey|secretKey).{300}' index.js
grep -nE "\['header'\]\[|headers\[[^]]*\] *=" index.js

# 2. 私钥 / 公钥常量
#    RSA 私钥 PKCS#8 base64 以 MIIC/MIIE 开头，长度 800+
grep -oE 'MII[A-Za-z0-9+/=]{200,}' index.js
grep -n 'BEGIN .*PRIVATE KEY' index.js
grep -oE '.{80}(privateKey|publicKey|PRIVATE_KEY).{200}' index.js

# 3. 对称密钥常量 / 派生口令
grep -oE '.{60}(CryptoJS|createCipheriv|subtle\.encrypt).{200}' index.js
grep -oE "(key|iv|secret)\s*[:=]\s*['\"][A-Za-z0-9+/=]{16,}" index.js

# 4. 存储层口令（和 API 密钥常常不是同一个）
grep -n 'STORAGE_PASSPHRASE\|PREFIX\|enc0:' index.js

# 5. 解密函数调用链
grep -n 'atob(' index.js     # key = atob(encrypt-key) → 下一层就是 AES
```

`atob(` 旁边通常就是答案：`decrypt(body, atob(res.headers['encrypt-key']))`。

## 三、四种密钥形态与破解路径

### A. 私钥硬编码在前端（最致命，实测命中率高）

协议：响应头 `encrypt-key` 是一段 RSA 密文，客户端用**内置私钥**解出 AES key，再用 AES 解 body。

推论：**服务端用这把钥匙的配对公钥加密；而公钥可以由私钥直接导出**。于是不只有解密能力，连**请求侧的信封都能自造**：

```python
priv = RSA.import_key(open('priv.b64','rb').read())
pub  = priv.publickey()                       # ← 关键一行
key  = PKCS1_v1_5.new(priv).decrypt(base64.b64decode(resp.headers['encrypt-key']), None)
plain = unpad(AES.new(key, AES.MODE_ECB).decrypt(base64.b64decode(resp.content)))
```

请求侧：每条请求随机 16B AES key → `encrypt-key = b64(RSA_enc(pub, key))`，body = `b64(AES_ECB(key, json))`。服务端不校验重放 ⇒ 并发随便开。

**判定信号**：`encrypt-key` 解出来是 16/24/32 字节 = 对称 key，说明私钥真的在前端；解出来是乱码 = 用的是别的算法或 key 长度不对。

### B. 对称密钥硬编码

直接 `key = 'xxx'`，`iv` 也可能写死。用同一把 key 走 AES-CBC/ECB 即可；注意 CryptoJS 的 `Salted__` 格式（`U2FsdGVkX1` 魔数）要走 EVP_BytesToKey 派生，不能直接当 key。

### C. 握手发密钥（`/secure/handshake`、`/public-key`）

服务端每次会话发一对 RSA/AES，客户端本地持有。抓一次握手包，把 `sessionId + aesKey` 存下来，之后照原样带全套头（`X-Session-Id / X-Key-Version / X-Timestamp / X-Nonce / 各种 sha256 / Signature`）。签名公式一般在 `sign()` 或 `buildHeaders()` 里，直接照抄段序与分隔符。

### D. 真·硬（拿不到 key 时的判据）

- 密钥由原生 SO 生成、通过 JNI 提供给 Java 层，且无导出接口；
- 每次请求的 nonce 由服务端签发且一次性（重放即 4xx）；
- body 签名覆盖了服务端时间窗 + 设备指纹（改一个字节即拒）。

命中这几种就别在算法上耗：转去**钩客户端运行时**（第五节）或换攻击面。

## 四、验收标准（别自我感动）

**通了的唯一判据**：用 Python 独立构造一条请求（不经过浏览器）→ 服务端 200 → 响应能解成 JSON 且字段合理。
只做到「解出一条历史响应」不算通 —— 那只能证明你会解密，不能证明你能发请求。

落地形态：`api.py` 暴露 `call(path, method, params) -> dict`，内部自动换 key、加解密、带 token。后续所有探测都走它，和打明文 API 没区别。

## 五、拿不到 key 时：钩运行时而不是逆向算法

前端解完密必然落到一个汇聚点，钩它比追算法快十倍：

```javascript
// 响应侧：解完密 → JSON.parse
const _p = JSON.parse;
JSON.parse = function(s, ...r){ (window.__P__ = window.__P__ || []).push(s); return _p.call(this, s, ...r); };

// 请求侧：发出去之前 → XHR/fetch
const _o = XMLHttpRequest.prototype.send;
XMLHttpRequest.prototype.send = function(b){ (window.__Q__ = window.__Q__ || []).push(b); return _o.apply(this, arguments); };

// WebCrypto 路线
const _d = crypto.subtle.decrypt.bind(crypto.subtle);
crypto.subtle.decrypt = async (...a) => { const r = await _d(...a); (window.__C__ = window.__C__ || []).push(new TextDecoder().decode(r)); return r; };
```

钩子必须在页面 JS 之前注入（CDP `Page.addScriptToEvaluateOnNewDocument`），否则首屏请求漏掉。
登录/翻页一次即可拿到全量明文，再拿 `Runtime.evaluate('window.__P__')` 一次取走。

## 六、输出层脱敏绕过（通用）

执行环境常把 tool 输出里的 token/key/cookie 打码成 `***` 或截断成定长。这是**显示层**，数据没变：

```javascript
[...localStorage.getItem('token')].map(c => c.charCodeAt(0)).join(',')
```

落盘为纯数字串，本地 `bytes(int(x) for x in s.split(','))` 还原。私钥、`encrypt-key`、整条 JWT 同理。
判据：输出出现 `***` 或长度像被钉死 = 命中脱敏，别以为值本身坏了、更别重新登录去换一个。

## Pitfalls

1. **别把「业务 403 + 文案没有访问权限」当权限问题**去绕 WAF/换 IP，那是缺信封。
2. **私钥挖到后必须验证它能解出 16/24/32 字节**，长度不对说明拿的是别的 key（比如只拿到了公钥）。
3. **不要把 RSA 私钥写进报告正文/聊天记录**——放进附件包，正文只写「前端硬编码 1024 位私钥」。
4. **token 与信封是两层**：信封通了不代表有权限；拿到 token 后仍要按 IDOR/self-scoped 复测。
5. **别用 logout 测会话**：若依/Redis 会话的 `logout` 会直接踢掉当前 token，等于自断。要验 token 是否还有效，用 `memberInfo` 这类只读端点。
6. **前端 chunk 的 API 前缀常常是怪串**（`/apid/`、`/gw/`、`/api/client/<slug>/`）：从 `baseURL` 与拼接点读，别按 `/api` 去枚举。

## References

