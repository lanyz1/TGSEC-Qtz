# 同后端双 mount：证明、跨越、回放

一个 Spring Boot 应用同时挂 `/api/client/**`（带请求体签名过滤器）和 `/admin/**`（带 token 鉴权）时，两条 mount 的检查是两套。跨过去能拿到什么、拿不到什么，必须先分清。

## 1. 证明两条 mount 在同一台后端

```bash
curl -sk -o /dev/null -w '%{http_code}\n' https://<ip>/ -H 'Host: <member-host>'
curl -sk -o /dev/null -w '%{http_code}\n' https://<ip>/ -H 'Host: <admin-host>'
```

两个都 200 且各自返回对应 SPA，即同机。再看 `dig +short`：一条直连 IP、另一条走 CDN，说明直连那条就是管理端 —— 它对公网裸奔，只是被 IP 白名单挡着。这条结论值得单独写进报告。

## 2. 跨 mount 的路径矩阵

目标：让前置按客户端前缀路由（避开签名过滤器），而框架规范化后落到 `/admin/**` 的 controller。

Tomcat 把 `..;` 当路径参数分隔符且不按 `..` 规范化；nginx 会规范化 `..`。这个差异是入口：

```bash
/api/client/auth/login/../../admin/system/admin/current
/api/client/auth/login/../admin/system/admin/current
/api/client/auth/login/..;/admin/system/admin/current
/api/client/;/admin/system/admin/current
/api/client/a/../admin/system/admin/current
/api/client//../admin/system/admin/current
/api/client/..%252fadmin/system/admin/current
```

判定看**响应体形状**，不是状态码：

| 响应 | 含义 |
|---|---|
| `{"code":20015,"message":"缺少安全请求头"}` / 20016 / 20019 | 仍在客户端 mount 的签名过滤器里 |
| `{"code":400,"message":"未登录"}` | **已跨到管理端 controller**，只差 token |
| 整页 SPA HTML | 被前端 fallback 吃了，没到后端 |

GET 能过是因为签名过滤器只校验有 body 的请求；POST 会被要求加密体。

## 3. 签名覆盖原始路径时的坑

HMAC 型签名的待签串常含 request path。**必须按客户端实际发出的原始路径计算，不能用规范化后的路径**，否则服务端用规范化路径重算得 `20016 安全请求签名无效`。

把加密体换成明文体会直接撞 `20019 安全请求体无效`（过滤器强制解密）。绕开过滤器只有两条：让请求在它眼里没有 body 需要解（GET），或者命中过滤器自己的免签前缀白名单。

## 4. 客户端加密门的样子（RSA 握手 + AES 体 + HMAC 头）

同族平台的通用形态，按此复现即可：

1. `POST <prefix>/secure/public-key` → RSA 公钥 + keyVersion
2. 随机 32 字节 → base64 作对称密钥；RSA/PKCS1 加密后即 `encryptedAesKey`
3. `POST <prefix>/secure/handshake`，体 `{keyVersion, deviceId, platform, encryptedAesKey, clientNonce}` → 返回 `sessionId`、过期秒数、服务器时间（拿去算时钟偏移）
4. 之后每个请求：明文 `json.dumps(obj, separators=(",",":"))` → AES-256-CBC + 随机 IV → 体 `{alg, sessionId, ciphertext, iv, bodySha256}`，`bodySha256` 是**明文**的 sha256
5. 头签名 = `HMAC-SHA256(aesKey, "\n".join([token, METHOD, PATH, ts, nonce, requestId, sessionId, bodySha256, ciphertextSha256]))`
6. 响应体同样带 `ciphertext/iv/bodySha256`，用同一把 aesKey 解

三个易错点：`bodySha256` 算明文不算密文；`PATH` 用原始路径；`ts` 用本地毫秒加上 `serverTime - 本地毫秒` 的偏移。

## 5. 这条路的边界

跨 mount 到 controller **不等于**绕过应用层风控。IP 白名单检查若在 controller/过滤器里对已认证请求照样执行，跨过去仍然只会拿到 10014。它能证明「鉴权边界长什么样」，不是「已经进去了」—— 别在报告里把前者写成后者。
