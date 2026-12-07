# 自研「握手 + 信封 + 签名」API 复现

适用于：H5/uni-app/SPA 会员端，所有业务请求 body 是一坨 `{alg, ciphertext, iv, ...}` 而不是明文 JSON；前端 bundle 里出现 `secure/public-key`、`secure/handshake`、`X-XX-*` 自定义头。

目标：把浏览器里那套加密搬进 Python，之后所有 API 都能脚本化（注册、登录、拖数据、探测越权）。

## 1. 从 bundle 抽契约的三个锚点

```bash
# 找锚点（假设已下载主 bundle）
grep -oE '"/api/[a-zA-Z0-9_./{}-]+"' index-*.js | sort -u      # 全端点
grep -o 'X-[A-Za-z-]\{3,30\}' index-*.js | sort -u               # 自定义头
grep -oE 'secureDisabled|skipAuthRedirect|handshake|public-key' index-*.js | sort -u
```

关键函数通常长这样（压缩后）：

```js
// 握手
const e = await nk({url:"/api/x/secure/public-key", secureDisabled:true});
const t = base64(randomBytes(32));                     // AES key
const o = {keyVersion:e.data.keyVersion, deviceId:SC(), platform:"h5",
           encryptedAesKey:rsaEncrypt(t,e.data.publicKey), clientNonce:uuid()};
const r = await nk({url:"/api/x/secure/handshake", data:o, secureDisabled:true});

// 每请求
const body = {alg:"AES/CBC/PKCS7Padding", sessionId:s.sessionId,
              ciphertext:aesEnc(json, aesKey, iv), iv:b64(iv), bodySha256:sha256(json)};
headers["X-XX-Session-Id"]=s.sessionId; headers["X-XX-Timestamp"]=ts;
headers["X-XX-Nonce"]=uuid(); headers["X-XX-Request-Id"]=uuid();
headers["X-XX-Body-Sha256"]=body.bodySha256;
headers["X-XX-Ciphertext-Sha256"]=sha256(body.ciphertext);
headers["X-XX-Signature"]=sign(...);
```

## 2. 四层参数表

| 层 | 接口 | 入参 | 出参 |
|---|---|---|---|
| 公钥 | `POST <prefix>/secure/public-key` | `{}`（**明文，不加密**） | `{keyVersion, publicKey}`（裸 base64，每 64 字符折行补 `-----BEGIN PUBLIC KEY-----`） |
| 握手 | `POST <prefix>/secure/handshake` | `{keyVersion, deviceId, platform, encryptedAesKey, clientNonce}`（**明文**） | `{sessionId, keyVersion, serverTime, expireSeconds}` |
| 请求 | 任意业务端点 | 信封 `{alg, sessionId, ciphertext, iv, bodySha256}` | 同形状信封 |
| 响应 | — | AES-256-CBC 解 `ciphertext`（key=握手 AES，iv=响应 `iv`） | 明文 JSON；用 `bodySha256` 回校 |

- `serverTime` 是毫秒时间戳：`offset = serverTime - now_ms`，之后每个 `X-XX-Timestamp = now_ms + offset`。不算偏移会在服务端时钟漂移后整批签名失败。
- `deviceId` 一旦握手就是本会话身份的一部分，注册/登录/验证码三处必须用同一个。
- 会话有效期通常 1800s；本地缓存 `{sessionId, aesKey, keyVersion, expireAt, offset}`，提前 10s 重握手。

## 3. 签名两种写法（别混）

会员端（HMAC，key = 握手拿到的 AES key **的 base64 解码字节**）：

```
msg = token + "\n" + METHOD + "\n" + path + "\n" + ts + "\n" + nonce + "\n" + reqId + "\n" + bodySha256 + "\n" + ctSha256
sig = HMAC_SHA256(aesKey, msg).hex()
```

`token` 为空时**保留那个空行**（`"\n"` 开头），不是去掉。

管理端（弱一层，纯哈希）：

```
msg = token + "\n" + METHOD + "\n" + pathAndQuery + "\n" + ts + "\n" + nonce + "\n" + reqId + "\n" + bodySha256
sig = SHA256(msg).hex()
```

然后只需 header `X-XX-Request-Id / -Timestamp / -Nonce / -Body-Sha256 / -Signature` + `Authorization: Bearer <token>`。

**免签不等于免鉴权**：前端把 `/auth/login`、`/common/upload` 放进「不签名」名单，因为它们要么还没有 token、要么走 multipart。它们仍然要过服务端鉴权。

## 4. 最小 Python 骨架

```python
import json, os, time, uuid, hmac, hashlib, base64, requests
from Crypto.PublicKey import RSA
from Crypto.Cipher import AES, PKCS1_v1_5
from Crypto.Util.Padding import pad, unpad

class SecClient:
    def __init__(self, base, device_id):
        self.base, self.dev = base, device_id
        self.sid = self.key = self.kv = None
        self.off = 0; self.exp = 0
        self.token = None

    def _post(self, path, obj, headers=None):
        h = {"Content-Type": "application/json"}; h.update(headers or {})
        r = requests.post(self.base + path, json=obj, headers=h, verify=False, timeout=20)
        return r.json()

    def handshake(self, force=False):
        if not force and self.sid and self.exp > time.time() + 10:
            return
        pk = self._post("/<prefix>/secure/public-key", {})["data"]
        body = "".join(pk["publicKey"].split("\n"))
        pem = "-----BEGIN PUBLIC KEY-----\n" + "\n".join(body[i:i+64] for i in range(0, len(body), 64)) + "\n-----END PUBLIC KEY-----"
        self.key = os.urandom(32)                      # 原始 32B，签名用它
        enc = base64.b64encode(PKCS1_v1_5.new(RSA.import_key(pem)).encrypt(self.key)).decode()
        hs = self._post("/<prefix>/secure/handshake", {
            "keyVersion": pk["keyVersion"], "deviceId": self.dev, "platform": "h5",
            "encryptedAesKey": enc, "clientNonce": str(uuid.uuid4())})["data"]
        self.sid, self.kv = hs["sessionId"], hs["keyVersion"]
        self.off = hs["serverTime"] - int(time.time() * 1000)
        self.exp = time.time() + hs.get("expireSeconds", 1800)

    def call(self, path, data=None, token=None, _retry=1):
        self.handshake()
        pt = json.dumps(data or {}, separators=(",", ":"), ensure_ascii=False)
        iv = os.urandom(16)
        ct = base64.b64encode(AES.new(self.key, AES.MODE_CBC, iv).encrypt(pad(pt.encode(), 16))).decode()
        bsha = hashlib.sha256(pt.encode()).hexdigest()
        csha = hashlib.sha256(ct.encode()).hexdigest()
        ts, nonce, rid = str(int(time.time() * 1000) + self.off), str(uuid.uuid4()), str(uuid.uuid4())
        msg = "\n".join([token or "", "POST", path, ts, nonce, rid, bsha, csha])
        sig = hmac.new(self.key, msg.encode(), hashlib.sha256).hexdigest()
        env = {"alg": "AES/CBC/PKCS7Padding", "sessionId": self.sid,
               "ciphertext": ct, "iv": base64.b64encode(iv).decode(), "bodySha256": bsha}
        h = {"X-XX-Session-Id": self.sid, "X-XX-Key-Version": str(self.kv),
             "X-XX-Timestamp": ts, "X-XX-Nonce": nonce, "X-XX-Request-Id": rid,
             "X-XX-Body-Sha256": bsha, "X-XX-Ciphertext-Sha256": csha, "X-XX-Signature": sig}
        if token or self.token:
            h["Authorization"] = "Bearer " + (token or self.token)
        r = self._post(path, env, h)
        code, d = r.get("code"), r.get("data")
        if code in (20010, 20011, 20012) and _retry:      # 安全会话失效
            self.handshake(force=True); return self.call(path, data, token, 0)
        if isinstance(d, dict) and "ciphertext" in d:
            raw = unpad(AES.new(self.key, AES.MODE_CBC, base64.b64decode(d["iv"]))
                        .decrypt(base64.b64decode(d["ciphertext"])), 16).decode()
            if hashlib.sha256(raw.encode()).hexdigest() != d.get("bodySha256"):
                raise RuntimeError("response body hash mismatch")
            d = json.loads(raw)
        return {"code": code, "message": r.get("message"), "data": d}
```

响应解密失败先查 `iv`/`ciphertext` 是否被 base64 解错，再看 key 是不是握手时那个（每次重握手换 key，旧 key 解不了新响应）。

## 5. 错误码与行为映射

| 码 | 含义 | 动作 |
|---|---|---|
| 20015 / 「缺少安全请求头」 | 明文请求打到加密端点 | 套信封，不是参数错 |
| 20010/20011/20012 | 安全会话失效 | 强制重握手一次后重放 |
| 400 未登录 | 鉴权前置，先于路由 | 带 token 再探；此态**不能**用来判断路由存在性 |
| 10006 「XX 不能为空」 | 字段缺失 | 读文案补字段名，是唯一可靠的参数名 oracle |
| 500 系统繁忙 | 全局异常 | 先核安全头再核 body，别当端点不存在 |

**「未登录」是全局中间件，不是路由存在性判据**：所有未定义路径也回 400 未登录时，路由枚举必须带 token 做，否则整批假阴性。

## 6. 复现顺序（照做，别跳）

1. 抓主 bundle + 全部懒加载 chunk（**URL 要补 `assets/` 前缀**）
2. 抽全部 `/api/...` 路径 + 自定义头 + `secureDisabled` 白名单
3. 用**明文**接口（公钥/握手/验证码）先跑通，确认 base64 与 PEM 折行没错
4. 跑 health / 无参配置接口验证信封与签名
5. 再上带参数的接口（注册/登录），字段名从「XX 不能为空」逐轮补
6. 登录拿 token 后，全端点矩阵扫一遍（未授权/越权/对象越权）

第 4 步不过就别往下走 —— 签名错和 body 错在服务端回同一句「系统繁忙」，分不清会白耗很多轮。用 health（body 恒为 `{}`）当第一根探针，它过就说明信封+签名+时间戳全对。
