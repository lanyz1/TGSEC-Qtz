# 第三方客服 SaaS 的 AES 双密钥与「统计面 ≠ 数据面」

来源：2026-11 yuety2026（习大工会/华夏爱民）所用客服 SaaS `yetu.thdskjkf.com`，站点 key `3uwb2w87`。
此类 SaaS 一整套卖给多个诈骗盘，手法可跨目标复用。

## 0. 入口

访客页：`https://<host>/s/<siteKey>` → **302**，必须 `curl -sSL` 跟跳转。
页面主体是 **URL 编码**的，必须 `urllib.parse.unquote` 后才能 grep 到明文。

服务器指纹：404 页自报 `uWebSockets/20 Server`（Node + uWebSockets.js）。

## 1. 两把密钥，一把不够

| 变量 | 值（实测） | 位置 | 解什么 |
|---|---|---|---|
| `MESSAGE_ENCRYPT_KEY` | `KEFU_MSG_2024_SECURE_KEY_!@#$%` | 访客页 `<script>` 内联 | 业务字段 `_encrypted`（公告 content、欢迎语、消息内容） |
| `API_ENCRYPT_KEY` | `KEFU_API_2024_ENC_KEY_!@#$%` | `/js/api-crypto.js?v=4` | 整个 HTTP/WS **信封** `{_enc:1, v:1, ts, data:"U2FsdGVkX1..."}` |

**踩坑**：先拿到 `MESSAGE_ENCRYPT_KEY` 去解 API 响应 → 全是乱码（字节能出但非 UTF-8 文本）。
看到响应是 `{"_enc":1,"v":1,"ts":...,"data":"U2FsdGVkX1..."}` 时必须去 `api-crypto.js` 找第二把，
而不是怀疑算法写错。`api-crypto.js` 还会顺带告诉你 WS 的封包格式（见 §3）。

抓法：

```bash
curl -sSL -m 20 -k "https://<host>/s/<siteKey>" -o kefu.html
curl -sS  -m 20 -k "https://<host>/js/api-crypto.js?v=4" -o api-crypto.js
grep -oE "ENCRYPT_KEY[^;]{0,80}" api-crypto.js
```

## 2. 解密（CryptoJS OpenSSL 格式，Python 复刻）

```python
def decrypt(data, KEY):
    raw = base64.b64decode(data)
    if raw[:8] != b"Salted__": return None
    salt = raw[8:16]; d = b""; prev = b""
    while len(d) < 48:
        prev = hashlib.md5(prev + KEY.encode() + salt).digest(); d += prev
    pt = AES.new(d[:32], AES.MODE_CBC, d[32:48]).decrypt(raw[16:])
    try: pt = unpad(pt, 16)
    except Exception: pass
    return pt.decode("utf-8", "replace")
```

写一个 `call(base, path)` 包装：GET/POST 后先 `json.loads`，若 `_enc==1` 就解 `data` 再 `json.loads`。

## 3. WebSocket 只收**明文**帧（发加密帧必报错）

```
wss://<host>/ws?guest=true&customerId=<任意>&site=<siteKey>
```

- 能连上，服务端会推 `conversation-joined`（含 conversationId/room/customerId）——但**只推自己房间**，无历史泄露。
- 客户端 JS 用 `ApiPayloadCrypto.packWs()` 加密发送，**服务端解析不了**：发明文 `{"event":"join","data":{...}}` 正常，发 `_enc` 信封回
  `{"event":"error","data":{"message":"Unexpected token 'U', \"U2FsdGVkX1\"... is not valid JSON"}}`。
  → 说明服务端只做 `JSON.parse(raw)`，加密只发生在浏览器侧。别照抄客户端的加密行为。
- 任意 `customerId`（含 `guest_test123`、全零）都能连，但一律新建空会话，横向不了。

## 4. 解密后能拿什么 / 拿不到什么

**无鉴权可读**：

| 路径 | 返回 |
|---|---|
| `GET /api/stats?site=<key>` | 在线用户数 / 在线客服数 / 等待中会话 / **进行中会话** / 排队人数 / 总消息数 / processId / redisConnected / customers / agents / **conversationRooms** / uptime / memory |
| `GET /api/sites/validate/<key>` | `{site_id, name, theme, title, agent_nickname, agent_avatar}` |
| `GET /api/announcement?site=<key>` | 公告（`_encrypted` 字段用 MESSAGE key 解） |

实测一份：进行中会话 **1089**、会话房间 **764**、总消息 **6882**、在线客服 1、uptime 683 小时。

**拿不到**（别烧时间）：

- 会话列表接口**不存在**：`/api/conversations` `/api/rooms` `/api/customers` `/api/messages` `/api/visitors` `/api/history` `/api/chat/list` 全 404。
- `/api/leave-message/replies` 需要 `customerId`（UUID，不可枚举），缺站点标识也回 400。
- 客服后台路径全 404：`/admin` `/kefu` `/login` `/admin.html` `/kefu-admin` `/dashboard` `/console` `/manage` `/agent`。
- 后台登录接口不存在（`POST /api/admin/login` `/api/login` `/api/auth/login` 全 404）。

## 5. `/api/admin/*` 的 JWT 三态判读

`GET /api/admin/sites` 无票 → `401 {"code":401,"message":"缺少认证信息"}`。

试伪造后**错误文案会告诉你验签做到哪一步**：

| 令牌 | 响应 | 含义 |
|---|---|---|
| `alg=none`（空签名） | `500 {"code":500,"message":"获取失败: jwt signature is required"}` | 库强制要求签名，**alg 混淆死** |
| HS256 + 猜的 key（消息 key / API key / `secret`） | `500 ... "invalid signature"` | 真的在验签，密钥不在客户端 |

⇒ 密钥在服务端/数据库，不在页面和 JS 里；这条线除非有弱密钥（`jsonwebtoken` 默认值）否则是死的。
**判据价值**：`signature is required` 与 `invalid signature` 是两种不同的失败，能区分「库配置」和「密钥不对」，比统一 401 信息量大。

## 6. 结论口径

统计面（会话数、消息数、在线数）**不是**数据面。破完这两把 key，能确认这是同一套 SaaS、能量化受害者规模，
但**拿不到单个会话内容**。汇报时写「客服 SaaS 已完全解密，确认 X 个进行中会话 / Y 条消息，但无会话列表接口，横向不了」，
不要写成「客服系统已拿下」。
