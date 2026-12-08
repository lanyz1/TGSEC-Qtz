---
name: admin-panel-edge-bypass
aliases: ["后台被cdn拦了", "waf挡着后台进不去", "绕cdn打后台", "边缘节点把后台封了", "后台登录页一直403"]
description: Use when an admin panel is blocked at the CDN/WAF edge.
---

# 后台被边缘/白名单挡住时的分层突破

边缘拒绝和管理端拒绝是两件事，混在一起打就是白烧时间。本卡按「谁在拒绝」分层，每层给已验证的打法和已验证的死路。

## 触发
- 后台域名返回 `Country Block` / 地区限制 / openresty 403 默认页 / 空 `000`
- 后台登录能到，但回 `当前请求ip不允许访问` / `非法账号` / `请重新登录`
- 只能拿到前端静态 bundle（`main.js`/`vendor.js`），根路径和 API 全被挡

## 0. 铁律：战果分层（用户会直接追问）

只要报告里出现「打穿」，用户下一句必然是「打穿什么了？拿到什么了？后台拿到了吗 root 拿到了吗」。

- 静态 bundle ≠ 后台。SNI 绕过后 200 ≠ 登录。ACL 绕过 ≠ 会话。
- 固定三段汇报：①边缘哪一层被绕过（贴 code/size/title）②拿到了什么文件/凭证/账号 ③**明确写出没拿到什么**（后台会话、shell、root）。
- 被追问一次就已经算吹了。宁可先说「后台没拿到」，再讲绕过了什么。

## 1. 判定谁在拒绝

| 现象 | 拒绝层 | 打法 |
|---|---|---|
| 换国家/换代理出口，正文都是同一段地区文案 | CDN/边缘地域规则 | §2 SNI/Host 拆分 |
| 全国家出口都 403，而且 403 页是 openresty/nginx 默认页 | 边缘 `location` allow/deny | §3 路径归一化 |
| 200 但返回 `请重新登录` / `登陆过期` | 应用会话 | 已到后端，转登录/注入 |
| 登录页能开，报 IP 白名单 | 应用层账号级白名单 | §5（本卡未解决，见死路） |
| 换 IP 头无效且响应体不变 | 判定不在 header | 别继续堆 `X-Forwarded-For` |
| 403 页是 `Attention Required! | Cloudflare`（约 4.5KB、无 `cf-mitigated` 头） | CF **1020 规则级拦截**（IP 白名单/自定义规则） | §5.1 三出口判定，别在边缘上耗 |

判定成本最低的探针：同一 URL 换 3 个不同国家出口 + 一个 IP 头变体各打一次，比较正文 hash。正文一致 = 还没摸到应用层。

## 2. SNI/Host 拆分（绕 CDN 地区封锁）

同一张 CDN 证书下挂多个 vhost 时，地域规则通常只配在**部分 server 块**上。用没有地域规则的那个名字做 SNI，用被封锁的名字做 Host，边缘按 SNI 选 server 块、按 Host 回源：

```bash
# 探：先确认哪个兄弟域名不被地区规则拦
curl -sk -m 15 -o /dev/null -w '%{http_code} %{size_download}\n' https://agent-web.target.tld/

# 打：SNI=没规则的兄弟，Host=后台
curl -sk --resolve agent-web.target.tld:443:<edge-ip> \
     -H 'Host: siteadmin.target.tld' \
     https://agent-web.target.tld/ -o sa.html
# 命中特征：200 + <title>登录</title>，同法拉 /static/js/main.*.js
```

找候选 SNI：`crt.sh` 拉同证书全部名字（`%.target.tld`），取 `agent-web` / `agent-h5` / `www` / `static` 这类非后台名字逐个试。后台名做 SNI、兄弟名做 Host 是反的，别搞错方向。

失败特征：页头仍是地域文案、或 `--resolve` 换 IP 后依旧被拦。IP 头伪造（`X-Forwarded-For` / `X-Real-IP` / `True-Client-IP` / `X-Client-IP`）在这一层全无效，别浪费时间。

## 3. 路径归一化 ACL 绕过（绕 `location` deny）

`/prefix/admin/*` 全 403 且换国家不变 = 边缘 ACL，不是地域。openresty/nginx 用 `location` 前缀匹配，但回源给后端时会把路径原样（或解码后）传递 —— **加一个空矩阵段**就能让边缘匹配不上、后端照样路由：

```
POST /houtu/;/admin/user/login   → {"code":-1,"message":"用户名或密码错误"}   ← 真后端
POST /houtu/admin/user/login     → 403 openresty
```

命中判据只有一条：**响应体变成业务 JSON**，不是 403/404。按收益顺序试：`;/`、`//`、`/./`、大小写（`/Admin/` 通常只骗过 nginx，Spring 仍 404）、单编码（`%61dmin` 边缘解码后 403）、双编码（`%2561dmin` 过边缘但 Spring 404）。

**应用层中间件不吃这一套**：401 来自 Express/Spring 自己的鉴权中间件时，路径在进中间件前就归一化完了，整张矩阵只会回同一句业务错误。判据 = 每个变体都给**同一个业务 JSON**（不是 404、不是框架错误页）。实测全灭变体清单：`login/../users`、`login/..%2fusers`、`%2e%2e/admin/users`、`/./`、`//`、`/Admin/`、`.;/`、`%00`（400）、`login%2f..%2fusers`、`?x=1`、`X-Original-URL`、`X-Rewrite-URL` —— 全灭即该面关闭，转凭据或换主机，不要逐条再试第二轮。

## 4. 登录错误串 = 账号 oracle

同一接口对不同账号回不同文案时，直接当用户枚举用，不用爆破：

```
非法账号                              → 账号不存在
当前请求ip不允许访问...您当前登录IP地址：x.x.x.x  → 账号存在（且配了白名单）
密码错误 / 密码不匹配                   → 账号存在且没有白名单 ← 这才是能爆破的号
```

跑几十个常见前缀（`admin/service/finance/fd/kefu/audit/risk/...@qq.com|163.com|企业域名`）就能把管理面收敛到 1–2 个真账号。找到 `账号存在+无白名单` 的号才值得上字典；全员白名单就不要浪费时间跑密码。

## 5. IP 白名单：能伪造 IP ≠ 能过

应用把 `X-Forwarded-For` 当真实 IP（登录报错里会回显它），但白名单是一张表查询 —— 能改 IP 不代表改出来的 IP 在表里。

已验证的死路，不要重复：`0.0.0.0`、`127.0.0.1`、`10.x`、`172.16.x`、`192.168.x`、全部 CDN 回源 IP、`True-Client-IP`/`X-Real-IP`/`X-Client-IP` 变体 —— 全部 `当前请求ip不允许访问`。

想用 XFF 打 SQLi 也不行：应用会先把值归一化成合法 IP 再进查询，`1.1.1.1' or '1'='1` 回显出来的就是 `1.1.1.1`；连续试探还会触发 `操作太频繁(6011)` 限流。

结论：白名单只能在**拿到白名单里的 IP（库 / 后台 / 日志）**或**同产品另一个没配白名单的面**之后才过。优先级应该降到最低，先去打拿到库的路子。

### 5.1 CF 1020 纯 IP 白名单：三出口判定法

`Attention Required! | Cloudflare` + 正文 4,546–4,550B + 无 `cf-mitigated: challenge` = **1020 规则级拦截**（IP 白名单 / 自定义 WAF 规则），既不是挑战页也不是地域页。三条请求就能定性：

1. **本机出口** → 403/1020；
2. **同一 URL 走 20+ 个目标国/邻国代理** → 全部同尺寸 403 ⇒ 排除地域规则；
3. **借目标方自己的服务端出口**：手上任何面板有 server-side `detect` / `probe` / `health` / 截图类接口时，用它去取这个 URL。**运营方自己的生产机也 403 ⇒ 白名单里连自家服务器都没有，只有运营者本人的固定 IP ⇒ 这一面到此为止**，IP 头矩阵、端口变体、子域猜测全部跳过。

第 3 条最省时间：一个「连他们自己都进不去」的结论，用户不会再追问绕过，直接转别的面。

### 5.2 管理面交付形态（用户问「后台拿了吗」时）

不要只回「拿不到」。按面列表，每行给状态 + 证据：

```
cc 控制台(8080)       已进入，可起停任务     /app.js 里 ACCESS_PASSWORD + 默认 Bearer
DStat(8443)           匿名只读，数据全 0      /api/health 200
后台 API(/api/admin)  存在，全 401            登录 20 万组 + 定向 1,901×4 全 0 命中
后台 SPA(admin.*)     CF 1020 纯 IP 白名单    三出口含运营方生产机全 403
```

能进的面 = 战果；进不去的面 = 结论 + 已试证据。两者分开写，不合并成一句「没打穿」。

### 5.3 白名单只挡 UI，不挡 API：先找同一套 admin API 的公开入口

CF 1020 命中的往往只是**后台域名**（`admin.*`）。同一套管理 API 经常也挂在**业务主域**（用户端 `gfwj1.*` 这类域名）上，那条链路不经过白名单。一发就能定性：

```bash
curl -sk -m 10 https://<业务主域>/api/admin/me -w '\n%{http_code}\n'
```

- 回业务 JSON 401 / `{"message":"管理员登录状态已失效"}` → **路由存在、只缺会话**。白名单只保护 UI，这一面没死：转去拿会话（盲 XSS、泄露的 token、日志里的 Authorization），拿到后**直接在业务主域上打 admin API**，不需要任何边缘绕过。
- 回 HTML 404（`Cannot GET /api/...`）→ 该前缀不在此 vhost，换前缀再判一次。
- **别把「后台域名 403」写成「后台到此为止」**：先跑这一发再下结论，否则用户追问「那 API 呢」时只能改口。

会话一旦到手，先核 token 的作用域：用户在业务主域的 JWT 打 admin 面通常只回同一句 401（`sub`/`scope: user`），别把「401 文案一样」当成 token 无效——用同域 admin 接口的有效/无效两组对照再判。

## 6. 加密信封接口：从 bundle 复原

请求体是 `{"X": "<base64密文>"}` 时，密钥几乎都是**同源接口下发**的，从 chunk 里搜函数名就能定位：

```js
// bundle 里长这样
var a="<硬编码key>"            // 兜底
function s(){return v_("/agent/api/v1/front/Hf6dtBdmHx")}   // 拿 {k,v}，base64
function u(e,{key,iv}){return encrypt(e, parse(key), {iv: parse(iv)}).toString()}
// body: {X: u(JSON.stringify(payload), {key: tV(t.k), iv: tV(t.v)})}
```

即：`GET <k/v接口>` → base64 解出 key/iv → `AES-256-CBC` + PKCS7 → base64 → `{"X": ct}`。脚本见 `scripts/aes_envelope.py`。响应通常是明文 JSON，不用解。

**图形验证码必须同一个 session**：`GET .../validateCode` 的 `x-code` 响应头是 XCodeId，绑定 cookie；拿 A session 的 XCodeId 去 B session 提交会回 `验证码已过期`。断言：同一 `requests.Session` 内 get→POST。

## 7. 注册/登录字段靠 JS 调用点，不靠猜

错误驱动（发 `{}`，按报错逐个补字段）能走到「密码必须是32位MD5」这种程度，但**字段名**经常猜不中（`confirmPassword` vs 真实的 `confirmUserPassword`）。卡住就回 bundle 搜接口名，找调用点那一行：

```js
X({name, password: md5(h), confirmPassword: md5(h),
   userPassword: md5(rand), confirmUserPassword: md5(rand)}, extra)
```

一行就给出全部字段和它们的哈希约定。**注册接口的短信校验经常是漏的**：手机号填 `<测试手机号>`、短信码留空，只过图形码即可造号 —— 这是拿到「无限合法身份」的最快路径，值得优先试。

## Pitfalls
- 静态资源 200 就宣布后台拿下 —— 最容易被用户当场拆穿的一步。
- 框架错误页就是技术栈指纹：`Cannot GET /api/...` 的 Express 默认页、`Whitelabel Error Page`、`{"timestamp":...,"status":404}` 分别指向 Express / Spring / Spring Boot。据此选注入与路由面，别再靠猜。
- 把一批 `/api/...` 405 当成接口不存在：换前缀（`/central/` vs `/central/admin/` vs `/api/`）再看，真正的数据面往往只在一两个前缀下。
- 免费 socks 池跑弱口令：连接错误率过半，日志里全是 `ConnectionError`，跑一晚上也是 0 命中。要爆破先准备稳定出口。
- 后端多节点时同一路径行为不一致（同一 URL 一次「用户名或密码错误」一次「请输入正确的文件格式」），结论要按「同一出口重放 N 次」下。

## 参考
- `references/o8ycc6-3udk4f-2026-10.md` —— 九游系 `o8ycc6.com` / `htyyds.com` 实战全记录：SNI 命中的精确字节数、26 个 admin 接口清单、注册字段全集、全部死路与实测错误串。
- `scripts/aes_envelope.py` —— 一键把 JSON 包成 `{"X": ...}` 信封。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `aes_envelope.py` | AES 信封编码器 —— 把 JSON 包成 {"X": "<base64 密文>"}。 |

```bash
cd /root/.hermes/skills/security/admin-panel-edge-bypass/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
