# devicepro 栈：路径混淆 + CryptoJS OpenSSL AES（2026-11 实测）

CN 资金盘/民族资产类 H5（Vue2+vant，title `demo`，noscript `devicepro doesn't work properly`）的整套客户端加密。
实测目标：`oq73z4ew5ywr7eck.yuety2026.mom` / API `{rand}.yuety2026web.mom`（泛解析，任意前缀可用）。

## 指纹

- 响应为 `U2FsdGVkX1...`（CryptoJS `Salted__`）
- bundle 里同时出现 `Date.now()` 拼 URL、`btoa(encodeURIComponent(...))`、`AES.decrypt(t.data,B)`
- 请求路径形如 `/{ts}yetruibfvdxj/{rand}?{rand6}={base64}`

## 请求构造

```js
const o = r1 + r2 + originalPath + r3   // r1..r3 各 8 字符随机
t.url = `${Date.now()}yetruibfvdxj/${r4}?${randKey}=${btoa(encodeURIComponent(o))}`
```

服务端解 base64 → 去掉前后各 8 字符 → 得到 Express 路由。业务参数当额外 query 追加即可生效（`?{rand}={b64}&username=..&password=..`）。

```python
import base64, time, random, string, urllib.parse, requests, hashlib
from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad
KEY = "a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6"   # 32 字符 = AES-256，CryptoJS 字符串 key
rnd = lambda n: ''.join(random.choice(string.ascii_lowercase+string.digits) for _ in range(n))

def enc_path(p):
    s, i, c = rnd(8), rnd(8), rnd(8)
    return base64.b64encode(urllib.parse.quote(f"{s}{i}{p}{c}", safe="").encode()).decode()

def build(base, p, extra=None):
    u = f"{base}/{int(time.time()*1000)}yetruibfvdxj/{rnd(6)}?{rnd(6)}={enc_path(p)}"
    return u + ("&" + urllib.parse.urlencode(extra) if extra else "")

def dec(ct, key=KEY):
    raw = base64.b64decode(ct); salt = raw[8:16]
    d, prev = b"", b""
    while len(d) < 48:
        prev = hashlib.md5(prev + key.encode() + salt).digest(); d += prev
    return unpad(AES.new(d[:32], AES.MODE_CBC, d[32:48]).decrypt(raw[16:]), 16).decode()
```

## 关键 oracle：拦截器条件泄露端点分类

```js
if (t.data && !t.config.url.includes("admin")) { t.data = AES.decrypt(t.data, B) }
```

- 说明同一 axios 封装被**管理端复用** ⇒ 后端一定存在 admin 路由。
- 也说明 admin 路径响应是**明文**，可直接读，不必解密。
- 实战价值：靠这一行就知道该去 grep/扫哪类路径，不用盲扫全部路由。

同族还有：`if (!url.includes("adminLogin"))`、`skipDecrypt: true` 标志、`/openApi` 白名单数组 —— 都等于把端点分类表写在了客户端。

## 验证顺序（这次踩过的）

1. `GET /captcha` → `{tokensvg, svg}`（SVG 直接可渲染，不需要截图）
2. `GET /user/deviceRegisterNonce` → `{nonce, ts, signingRequired}`；`signingRequired:false` 时跳过设备签名
3. 业务错误码形如 `{"code":403,"msg":"..."}`；`code:404` 才是路由不存在（空 body）
4. 管理登录实测 `GET /admin/login` 200 / `POST` 404 —— Express 只注册了 GET，**每路径必须 GET+POST 双测**

## 驱动时的两个反作用力

- **验证码 token 绑出口 IP**：换代理后旧 `tokensvg` 立即「验证码错误或者过期」；同 IP 内可复用 4 发。代理轮换与验证码复用互斥。
- **登录 5 错 → 15 分钟 IP 锁**（`{"locked":true}`），轮换出口时每个 IP 最多 4 发。

## 配套字段

- 注册：`phone/password/confirmPassword/payPassword/invite_code/captcha/tokensvg/agreement`；`invite_code` 必填且可为邀请人手机号，NoSQL 操作符（`$ne/$gt/$regex`）会回 500「邀请码验证失败」——对象类型被显式挡。
- 设备签名（若 `signingRequired:true`）：`HMAC-SHA256(`${nonce}|${fingerprint}|${ts}`, secret)`。
