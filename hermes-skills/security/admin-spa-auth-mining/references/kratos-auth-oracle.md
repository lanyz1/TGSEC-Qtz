# go-kratos 指纹与 JWT 算法族探针

## 1. 识别 go-kratos v2

不要因为前端叫 `pon-admin` 就假定后端是 GoFrame。以下响应逐字命中即 go-kratos（v2.x）：

| 现象 | 例子 |
|---|---|
| 统一错误信封 | `{"code":401,"reason":"INVALID_TOKEN","message":"Token cannot be empty","metadata":{}}` |
| 请求体解码错 | `{"code":400,"reason":"CODEC","message":"body unmarshal proto: ... invalid value for string field ..."}` |
| 未注册 Content-Type | `message: unregister Content-Type: ...` |
| 未匹配路由 | 纯文本 `404 page not found`（DefaultServeMux 兜底） |
| gRPC/HTTP 混合 | 路径前带 `/v1/` 前缀、错误码用 kratos errors |

配套：kratos 的参数绑定（protojson）发生在鉴权中间件之前，所以**未授权也能触发 400 CODEC**，并从报错里拿到内部字段名/路径参数名。

## 2. JWT 算法族：用 refresh 当免费验签器

找一个**不挂 JWT 中间件、但会验签并原样回显 Go 错误**的端点（常见 `POST /api/v1/refresh`）。送不同 `alg` 的 token：

| alg | 回显 | 结论 |
|---|---|---|
| HS256/384/512 | `key is of invalid type` | keyfunc 返回的不是 `[]byte`，不存在 HMAC 密钥 |
| ES256/384 | `key is of invalid type` | 不是 `*ecdsa.PublicKey` |
| RS256/512、PS256 | `crypto/rsa: verification error` | keyfunc 返回 `*rsa.PublicKey`，只差签名 |
| none | `'none' signature type is not allowed` | golang-jwt v5 硬拒 |
| 空/未知 alg | `signing method (alg) is unavailable.` | 有 `WithValidMethods` 白名单 |

**规则**：没跑这个表之前不要跑 HS256 弱密钥字典。RS* 部署下 HS256 结构上不可能命中。

## 3. refresh 契约

前端调用形式（从 bundle 反混淆）：

```js
v1.refresh({label: ce.label, requestId: this.requestId},
           {headers:{Authorization:"Bearer "+ce.token}})
```

- body：`{"label":"<str>","requestId":"<str>"}`，缺一返回 `401 VALIDATOR`；
- token 只从 `Authorization` 头取；先 `ParseUnverified` 再验签；
- 验签通过后签发新 token，claims 取自旧 token——**拿到任一合法 token 就是续命/改 claim 点**；
- 不同服务的 RSA 密钥对可能不同：成员 API 的 token 在后台 refresh 上报 `crypto/rsa: verification error`，说明两套独立密钥，换签无效。

## 4. debug 端点（kratos CVE-2026-6993 类）

无鉴权可访问：

```
GET /api/debug/vars          # expvar：cmdline、memstats
GET /api/debug/requests      # x/net/trace 请求页
GET /api/debug/events        # x/net/trace 事件页
```

`/api/debug/vars` 常见只暴露 `cmdline` + `memstats`，但 `cmdline` 会给出**服务器上的源码/二进制绝对路径和 `--conf` 目录**，是后续找源码/配置的锚点。`/api/debug/pprof/*` 常常没注册（404），别假定 heap dump 可得。

## 5. 信息泄露面

- `401` 前参数绑定 → 内部字段名/路径参数名；
- `refresh` 500 原样回显 `golang-jwt` 原始错误；
- 尾斜杠 `301` 泄漏内部路由前缀；
- 不同错误文案构成用户名枚举 oracle。

## 6. 无鉴权扫描优先级

1. `debug/*`、`metrics`、`healthz`、`openapi.json`、`swagger`
2. 公开白名单：`captcha`、`encrypt`、`fc-language`、`refresh`、`login`
3. 全路由方法变体（GET/POST/PUT/DELETE/PATCH/OPTIONS）
4. 重点关注 200、400 CODEC、500；405 只说明方法存在
