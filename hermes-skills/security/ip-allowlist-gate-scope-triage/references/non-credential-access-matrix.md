# 非凭据类访问通道清扫矩阵

**用途**：后台已被确认存在、IP 白名单已处理、密码一枪不中且锁定严苛时，用一份清单把
「除密码外还有没有别的门」一次性做实。目标产出是一句可写进报告的结论：
**N 项非凭据通道全部否定，唯一未证伪的是密码本身与会话窃取。**

**执行时长**：熟练后约 10 分钟。散着临时试会烧好几轮对话，且容易漏项。

---

## 0. SPA fallback 基线（不先做这步，后面全部误判）

单个 SPA 会对**所有未匹配路径**返回同一份 `index.html`，状态码 200。
不建基线，你会把每个探测都读成「端点存在」。

```bash
curl -sk -o /dev/null -w '%{http_code} %{size_download}\n' "$BASE/__no_such_$(date +%s)__"
```

记下 `(状态码, 字节数)` 作为基线。之后任何返回与之**完全相同字节数**的响应都是 fallback，
不是命中。实测两个不同后台的基线分别是 **874 字节**（管理端 SPA）和 **37,248 字节**（业务端 SPA）——
大小本身不重要，重要的是每个 200 都要跟基线比。

**同时确认默认错误体**：有些后端对未知路径回统一的 `500 系统繁忙`。
用同一个随机路径确认 500 是默认值之后，「某路径回 500」就不再是「端点存在」的证据。

---

## 1. 方法层

```bash
for m in OPTIONS TRACE PUT DELETE PATCH HEAD; do
  printf '%-8s ' "$m"
  curl -sk -m 6 -X $m "$BASE$LOGIN" -D /tmp/h -o /tmp/b -w '%{http_code} '; head -c 60 /tmp/b; echo
done
curl -sk -X OPTIONS "$BASE$LOGIN" -D - -o /dev/null | head -15   # 看 allow / vary
```

判读：
- `OPTIONS` 200 且 `allow: GET,HEAD,POST,OPTIONS` ⇒ PUT/DELETE 未开放，别再试。
- `vary: Origin` + `vary: Access-Control-Request-Method` ⇒ **有 CORS 中间件**，转去做 CORS 判读（见 §6）。
- `TRACE` 405 ⇒ XST 不存在。
- 方法覆盖头 `X-HTTP-Method-Override` / `X-HTTP-Method` / `X-Method-Override` 三个一起打，
  全部回统一 500 ⇒ 未启用，这条路关闭。

---

## 2. 路径重写头

```bash
for h in "X-Original-URL: $LOGIN" "X-Rewrite-URL: $LOGIN" "X-Forwarded-Prefix: $(dirname $LOGIN)"; do
  curl -sk -X POST "$BASE/" -H "$h" -H 'Content-Type: application/json' -d '{}' -w ' [%{http_code}]\n'
done
```

nginx 前置时这三个通常直接 405（不改写、不转发）。回 200 且 body 变成登录业务错误体才算命中。

---

## 3. 路径规范化与编码

一轮打完，不要拉长：

```
$LOGIN;x            $LOGIN;.js          $(dirname $LOGIN);/auth/login
$LOGIN%3Bx          /%61dmin/...       /admin%2fauth%2flogin
$LOGIN%00           $LOGIN%252e        全角字符（/Ａdmin/）
```

判读：
- 分号变体回**和正常路径一样**的业务错误码 ⇒ nginx 路由变了但应用层过滤器照跑，**不构成绕过**。
- `;.js` 回 200 HTML ⇒ 被当静态文件，根本没进后端。
- `%00` → 400、全角 → 405 ⇒ 无可利用差异。

---

## 4. 参数与请求体

| 试探 | 期望（无绕过） |
|---|---|
| HPP：`$LOGIN?username=admin&password=x` + body 另一个 username | 回正常业务错误码 |
| JSON 重复键：`{"username":"a","username":"b"}` | 回正常业务错误码 |
| 用户名大小写 `Admin` / `ADMIN` / `aDmin` | 三者无差异 |
| `Content-Type: text/plain` / `x-www-form-urlencoded` / `application/xml` | 统一 500（只认 json） |
| form-urlencoded body | 500 |

任何一项回**不同于基线**的成功结构才算命中。

---

## 5. 认证载体

拿一个**已知无效但格式正确**的 token 试各个位置，看后端在哪儿读凭据：

```bash
for h in "Authorization: $TOK" "Authorization: BEARER $TOK" \
         "Authorization: Bearer  $TOK" "Authorization: Basic YWRtaW46YWRtaW4="; do
  curl -sk "$BASE/admin/current" -H "$h" -w ' [%{http_code}]\n'
done
for c in "accessToken=$TOK" "token=$TOK" "Authorization=$TOK"; do
  curl -sk "$BASE/admin/current" -H "Cookie: $c" -w ' [%{http_code}]\n'
done
```

判读：
- 缺 `Bearer` 前缀 / 大小写不符 ⇒ `400 未登录`（说明**格式严格**，解析器在）。
- 双空格或多空格后仍被解析 ⇒ `401 token无效`（说明确实进了解析，只是 token 假）。
- Cookie 形式全 `400` ⇒ **只认 Header**，没有 cookie 会话可打。

---

## 6. vhost 与应用面

```bash
# 证书 SAN 是最快的 vhost 清单
echo | openssl s_client -connect $IP:443 -servername $DOMAIN 2>/dev/null \
  | openssl x509 -noout -subject -ext subjectAltName

# 拿候选 Host 打同一 IP，看是否落到不同后端
for h in <目标主域> <目标后台域> admin/api/ops/manage/backend/test/dev localhost 127.0.0.1; do
  curl -sk -X POST "https://$IP$LOGIN" -H "Host: $h" -H 'Content-Type: application/json' \
       -d '{"username":"__nobody__","password":"x"}' -w ' [%{http_code}]\n'
done
```

- 证书 SAN 只有一个名字 ⇒ **没有兄弟 vhost**，不必再爆破。
- 所有 Host（含 `localhost`/`127.0.0.1`）回同一个业务错误码 ⇒ 默认 server，无独立站点。

其余应用面一并发完（全部 404 / 400 即止）：
`/graphql` `/admin/graphql` `/api/graphql`、`/debug` `/admin/trace`、
`/admin/backup.zip` `/backup.sql` `/admin.zip` `/admin.tar.gz`、
`/actuator` `/actuator/env` `/actuator/heapdump`、`/v3/api-docs` `/swagger-ui.html`、
`/config.js` `/env.js` `/runtime-config.js` `/.env`、`index-*.js.map`。

**注意**：`/admin/**` 下如果连**不存在的路径**都回同一个 `400 未登录`，说明鉴权 Filter 覆盖完整，
此时**无法用响应差异判断端点存在性**，不要再逐条猜路径。

### CORS 判读

```bash
curl -sk -X OPTIONS "$BASE$LOGIN" \
  -H 'Origin: https://evil.com' -H 'Access-Control-Request-Method: POST' \
  -H 'Access-Control-Request-Headers: content-type,authorization' -D - -o /dev/null \
  | grep -i access-control
```

只有 `vary: Origin` 而**没有任何 `Access-Control-Allow-Origin`** ⇒ 不反射，CORS 关闭。
回显 `ACAO: https://evil.com` 且 `ACAC: true` 才是可利用。

---

## 7. 结论写法

把实际跑过的项数写进报告，例如：

> 40 项非凭据通道实测全部否定，`/admin/**` 统一 Filter 拦截，无第二条入口。
> 唯一未证伪：密码本身、管理员会话被动触发。

并**显式列出不在本矩阵能力范围内的三类**（否则会给出虚假的「零遗漏」承诺）：
1. 框架级未知漏洞（0day / 特定版本未公开问题）；
2. 需要真实管理员会话才能验的面（XSS / CSRF / 业务逻辑）；
3. 数据库侧的配置值（如白名单完整列表），需 token 才能读。
