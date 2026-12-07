---
name: admin-spa-auth-mining
aliases: ["单页后台的接口怎么挖", "spa后台登录逻辑藏在哪", "前端包里找鉴权接口", "后台单页应用接口全扒出来", "spa后台的token怎么发"]
description: Use when an admin SPA hides its API and auth gate.
---

# 后台 SPA 接口挖掘与登录门突破

适用：授权渗透中拿到一个后台前端（UmiJS / ant-design-pro / `pon-admin-build` 构建标记），需要从 bundle 还原全部管理 API、还原登录加密流程、判断 JWT 算法族、找无鉴权面与后认证利用链。

## 0. 执行顺序

1) 找后台真身（CT + 全关联网域）→ 2) 下 index + 主 bundle → 3) 还原 chunk 映射并全量下载 → 4) 抽路由/参数/方法 → 5) 逆登录 chunk（加密方式、额外因子）→ 6) 用错误文案建 oracle → 7) 密码尝试（差分检测）→ 8) JWT 算法族指纹 → 9) 无鉴权面扫描 → 10) 后认证链 → 11) 并发子代理分面深挖。

---

## 1. 找后台真身：CT 打全部关联网域，不信通配符

后台子域常常不在主域，而在运营方同批注册的兄弟域上；泛解析会把爆破结果全部指向同一个 403 IP，真正的后台在另一台机。

```bash
# 对资产图里每一个域都查，不只主域
curl -s 'https://crt.sh/?q=%25.<domain>&output=json' \
  | python3 -c "import sys,json;print('\n'.join(sorted({x['name_value'] for x in json.load(sys.stdin)})))"
# 每个 CT 名字单独解析，和泛解析 IP 对比
for h in <ct_names>; do echo "$h $(dig +short $h A | head -1)"; done
```

关键点：
- 泛解析 `*.domain -> X` 时，DNS 爆破无意义；**CT 里解析到不同 IP 的名字才是真 vhost**。
- 特别关注 `adminapi.*`、`admin-*`、`*-<随机串>.domain`、`api-<随机串>`、`web-<随机串>` 这类命名；测试环境常用随机后缀，同一套代码部署在另一台机。
- 对每个候选 Host，用 `--resolve host:443:<ip>` 打到它自己的 IP，再比 `Host` 与 IP 的组合；同一 IP 上不同 vhost 鉴权可能完全不同。
- Host 级 403 的 IP 与其泛解析 IP 可能不是同一个；open 的后台 vhost 在另一台机是常态。

## 2. 下 index + 主 bundle，认构建标记

```bash
curl -sk https://<admin_host>/ -o index.html
grep -oE 'src="[^"]+"|pon-admin-build[^>]*' index.html
curl -sk https://<admin_host>/umi.<hash>.js -o admin.js
```

`pon-admin-build` 只说明前端模板是 umi/antd，**不代表后端是 GoFrame 或某个同名框架**；后端指纹要从 API 错误信封单独判定（见 §7）。

## 3. 还原 chunk 映射并全量下载

UmiJS 的 `m.u` 里有两张表：数字 chunk id → `p__<Route>__index` 名称，id → 8 位 hash。用正则同时抓两张表，拼出 `/<name>.<hash>.async.js`。

工作脚本见 `references/umi-chunk-extraction.md`。要点：
- 先抓主 bundle 里的 `p__[A-Za-z0-9_]+` 与 `[0-9a-f]{8}` 映射；
- 逐个下载，404 的跳过；
- chunk 里的业务代码会带出**主 bundle 没有的 item 级路由**（`/status`、`/rollback`、`/incBalance`、`/decBalance`、`/google-auth/reset`、`/force-logout`、`/isPush`、`/hidden` 等 action 子路由）。

### Vite 构建（`__vite__mapDeps`）

Vite 后台的入口 chunk 第一行就是完整清单，把每个懒加载页面的文件名点名列全：

```js
const __vite__mapDeps=(i,m=__vite__mapDeps,d=(m.f||(m.f=["assets/LoginView-BftB40Gd.js",
"assets/element-plus-Bn5aSMcR.js","assets/DashboardView-BIUZWeiv.js", …])))=>i.map(i=>d[i]);
```

**入口 chunk 自己往往只有几十 KB，且完全不含 `path:` 路由表**——路由、页面、全部业务 API 都在这些异步 chunk 里。只 grep 入口会得出「这个 SPA 没有 API」的错误结论；正确动作是先用文件名正则一次拿全，再逐个下：

```python
names = sorted(set(re.findall(r'assets/[A-Za-z0-9_\-\.]+\.(?:js|css)', entry_js)))
# 逐个 GET https://<admin_host>/ + name，落到 assets/
```

一轮 150+ 个 chunk（含 element-plus/vue vendor，占多数体积但无业务）。**文件名本身就是业务地图**：`user-*.js`、`finance-*.js`、`agent-*.js`、`vipLevel-*.js`、`taskPack-*.js` 直接指出该先读哪个；读完再按端点归并。

## 4. 抽路由、方法、参数

```python
import re
s = open("admin.js", encoding="utf-8", errors="ignore").read()
# UmiJS 风格：path 声明
paths = sorted(set(re.findall(r'path:"(/[a-zA-Z0-9_/{}.-]+)"', s)))
# 普通 fetch 包装器风格（api("admin/xxx") / fetch(`$\{BASE\}/admin/xxx`)）：正则是下面这条
paths2 = sorted(set(re.findall(r'["\'`](admin/[A-Za-z0-9_\-/{}.$:]+)["\'`]', s)))
# 相对路径可能写成 api("auth/login")，拼上前缀
paths3 = sorted({"admin/" + p for p in re.findall(r'["\'`](auth/[A-Za-z0-9_\-/{}.$:]+)["\'`]', s)})
# axios 实例方法（Vite/Element-Plus 后台最常见）：I.get("/users") / I.post("/admins") / I.put(`/admins/${id}`)
# 这一条命中率最高，因为 method 与 path 成对出现，直接得到「方法+路径」两列
calls = sorted(set(re.findall(r'\.(get|post|put|patch|delete)\(\s*[`"\'](/[^`"\']{2,80})', s)))
```

同时 grep：`url:`、`request(`、`export`、`download`、`upload`、`backup`、`sql`、`debug`、`token`、`secret`、`[PWD]`、`role`、`permission`。产出「方法 + 路径 + 路径参数 + 调用点参数键 + 引用 chunk」四列表，后续扫描直接用这张表。

**读请求自动追加的追踪参数不是绕过面，是请求指纹。** 实测管理端 `api()` 对 `admin/users?` 和 `admin/ledger-entries?` 两类读请求自动拼 `&_admin_trace=<32hex>`（`crypto.randomUUID().replaceAll("-","")`），并在读超时错误里把它当「诊断码」回显给操作员。它不参与鉴权；但拿到 admin 会话后，任何日志/审计端点若回显 trace，就能用它把「哪条 SQL/哪次导出」与具体会话对上。先记下来，别拿它当注入点。

## 5. 逆登录 chunk：加密方式与额外因子

登录页 chunk（`p__User__Login__index.*.async.js`）通常只有几百字节，真正逻辑在共享模块：

- 找 `password:` 赋值处的变换函数，例如 `(0,g.dh)(G, password)`；
- `dh` 若是 `setPublicKey(...).encrypt(...)`，就是 **JSEncrypt / RSA PKCS#1 v1.5**；
- 公钥来源看同模块的 `encryptKey` 请求（常见 `/v1/encrypt`）；
- 表单字段里可能还有 **`googleCode`（GA/TOTP）** 等第二因子，先记录，不要假定必填。

RSA 登录复现：

```python
key = RSA.import_key(requests.get(host + "/api/v1/encrypt").json()["key"])
enc = base64.b64encode(PKCS1_v1_5.new(key).encrypt(password.encode())).decode()
requests.post(host + "/api/v1/login", json={"username": u, "password": enc})
```

## 6. 错误文案 = 免费 oracle

登录接口的文案差异要逐条建表，不要只看状态码。典型语义：

| 文案 | 含义 |
|---|---|
| `账号不存在，或冻结` | 用户名不存在（**可枚举**） |
| `账号或密码错误` | 用户存在，凭证不匹配 |
| `密码错误` / `密码解析错误` / `登录密码解析错误` | 解密/解析失败，前端会换 key 重试 |
| `谷歌验证码错误` / `GOOGLE_CODE_ERROR` | 密码已通过，进入 GA 分支 |
| `CODEC` / `body unmarshal proto` | 请求体类型错误，绑定发生在鉴权前 |

先测「存在用户 + 错密码」「不存在用户 + 任意密码」「明文密码」「RSA 密码」四种组合，确定密码比较路径和枚举 oracle，再开始撞库。

**登录 chunk 里 body 直接进 `JSON.stringify({username, password, code})` = 明文提交，没有前端加密。** 这时不要去找 `encrypt`/`RSA`/`md5` 函数——它们不存在；直接按明文构造请求。配套判据：**全库只有一种失败文案**（「账号或密码不正确」）时无枚举 oracle，用户名空间只能靠字典撞，别在 oracle 上再耗一轮，把预算全压到定向字典 + 多通道。

## 7. JWT 算法族：先指纹，再决定撞什么

**不要在没证明算法族之前跑 HS256 弱密钥字典**——RS256 部署下结构上不可能命中，白烧几十万请求。

找一个**公开的、会原样回显 Go JWT 原始错误**的端点（常见 `POST /api/v1/refresh`、`/api/auth/refresh`），送不同 `alg` 的 token，看错误：

| 回显 | 结论 |
|---|---|
| `key is of invalid type` | keyfunc 返回的不是 `[]byte`，HMAC 密钥不存在 |
| `crypto/rsa: verification error` | RS*/PS*，keyfunc 返回 `*rsa.PublicKey`，只差签名 |
| `signature type is not allowed` / `signing method (alg) is unavailable` | 有 `WithValidMethods` 白名单 |
| `That's not even a token` | 解析层拒绝（段数/claims 类型） |
| `Couldn't handle this token:` | 三段结构 + 签名失败/claims 强类型不匹配 |

配套：`kid`/`jku`/`x5u` 未被解析时不要继续在这些头上下功夫；RS256 下没有私钥就伪造不了，转向「拿合法 token」的端点。

## 8. 无鉴权面扫描

1. 把 §4 的全量路由表逐条无 token 打（GET/POST/PUT/DELETE/PATCH）；
2. 路径变体（尾斜杠、`//`、`/./`、大小写）多半被 Go mux/nginx 归一化，别投入太多；
3. 重点看 **401 之外**：`200`（公开）、`400 CODEC`（鉴权前绑定，泄漏内部参数名/字段类型）、`500`（原始错误/堆栈）、`405`（方法存在）；
4. 单独测公开白名单：`captcha`、`encrypt`、`fc-language`、`refresh`、`login` 这类；
5. 记录任何 `path` 参数在鉴权前被解析的报错，它证明路由存在，不等于绕过。

### 8b. 401 与 403 混出 = 中间件顺序差异，先做顺序指纹再谈绕过

同一套 admin 路由上同时出现 `401 UNAUTHENTICATED` 和 `403 ORIGIN_INVALID`，不是「有的端点更弱」，而是 **Origin 门与会话门挂载顺序/挂载范围不同**。固定四发探针打到任一已知受保护端点：

```bash
P=/api/v1/admin/uploads            # 任意受保护端点
for O in "" "$BASE" "https://evil.example" "null"; do
  if [ -z "$O" ]; then H=(); else H=(-H "Origin: $O"); fi
  curl -s -o /tmp/o -w "Origin=${O:-<none>} %{http_code}\n" "${H[@]}" \
    -H 'Content-Type: application/json' -d '{}' -X POST "$BASE$P"
done
# 再用同一组 Origin 各带一次低权 Cookie（会员票 / 过期 admin 票）
```

读法：

| 观测 | 结论 |
|---|---|
| 缺 Origin → 401，本域 Origin → 401，异地 Origin → 403 | Origin 门是「有则校验」，会话门在后面；**缺 Origin 不是绕过**，只是跳过了这层 |
| 同一路由随 Origin 在 401/403 之间摆动 | 路由同时挂两道门，顺序由后端装配决定；换序不产生鉴权绕过 |
| 端点 A 异地 Origin → 403，端点 B 同条件 → 401 | A 挂 Origin 门、B 没挂；这是**路由级差异**，B 仍要会话 |

**白名单即资产图**：把镜像域、兄弟域、源站 Host 逐个当 Origin 打一遍。返回 401（而非 403）的域 = 被 admin 面接受，证明它与主站共用同一管理面与会话命名空间；这比子域爆破更快画出「哪些发布域名属于同一个后台」。

**403 的路由记进后认证清单**：`403 ORIGIN_INVALID` 说明路由存在且已过前置门，只被 Origin 拦下；拿到任一 admin 会话后第一个打它。上传/导入类（`admin/uploads`、`admin/import`）排最前，会话 + 上传通常等于代码执行。

## 9. 后认证链（拿到任一 admin token 后）

后台 SPA 的 chunk 里通常会暴露这些高价值 action，拿到 token 后按序验证：

- `GET /sys-admin/{id}` → 是否明文返回 `googleAuthSecret` / `googleAuthUri`；
- `POST /sys-admin/{id}/google-auth/reset` → `confirm:false` 是否免旧码下发新种子；
- `PUT /sys-admin/{id}` → 是否能关闭 `googleAuthEnabled`；
- `POST /sys-admin/{id}/force-logout`、`z-user-password/{id}`、`z-user-wallet/{id}/incBalance|decBalance`、`z-withdraw-log/{id}/rollback`、`blob-s3-sign` 预签名直传、导出/批量接口。

## 10. 并发子代理分面深挖

用户明确要求深挖时，默认**多个子代理并发**，不要单线串行。按独立性切面，每面一个子代理：

1. 定向密码字典（品牌/新闻/注册人/日期/中文弱口令）；
2. 全量 chunk 逆向（隐藏路由/参数/硬编码）；
3. JWT/kratos/鉴权绕过研究；
4. staging/测试环境；
5. OSINT + 基础设施（CT/反查/全端口）；
6. GA/第二因子逻辑；
7. 全路由鉴权穷尽扫描。

每个子代理的 context 必须给全：主机、路径、已知账号/token、脚本路径、**禁止 kill 其他子代理/主进程**、输出文件路径、语言（中文）、禁止编造。子代理的结果是自报，关键结论要自己复测。

**轮次纪律（用户连着说「继续深挖」时最容易犯的错）**：开工先把案卷里的「已测矩阵」读出来，本次分面必须与它**求差集**；路径变体、方法矩阵、头覆盖、端点字典这些已跑过的面不得重跑——不产生新结论、烧限流额度，并且会让用户以为在原地打转。每轮收尾追加一行 `平面 | 结论 | 判据 | 封死？`；封死要写**机制**（如「SSH 只 publickey」「admin session 为 43 字符 session-store 随机令牌，非 JWT」），不写「试过没用」，否则下一轮会重新怀疑、重新试。

## Pitfalls

- **泛解析下 DNS 爆破无效**：CT 名字逐个解析、逐个 Host 打，后台常在另一台 IP。
- **`pon-admin-build` 只是前端标记**：后端可能是 go-kratos、GoFrame、自研 Go；错误信封才是判据。
- **先证明 JWT 算法族再撞密钥**：RS256 下 HS256 字典是纯浪费；`refresh` 的原始错误是最好的免费探针。
- **撞库检测器绝不能只认 200/token**：正确密码可能因 GA 返回另一种 401，必须把「非已知失败文案」全部记为 ODD 并落盘。
- **正序+倒序双线**：词表命中位置未知，正序和倒序各开一条，用不同进程/用户名；不要等一条跑完再跑另一条。
- **staging 接受生产 token ≠ 共用用户库**：只证明共用签名密钥；用「写一条地址/记录再看另一环境是否可见」验证数据隔离。
- **`/api/debug/vars` 可能只有 cmdline/memstats**：能拿内部源码路径，但不保证有密钥；pprof 常常没开。
- **明文密码与 RSA 密码可能走不同错误分支**：两种都测，别把「密码错误」误判成真实凭证不匹配。
- **多通道扫描器必须按通道设置 Origin**：一个脚本轮换边缘域/镜像域/源站时，若把 Origin 固定成主域，镜像域与源站通道会对 Origin 门返回 `403 ORIGIN_INVALID`，看起来像「扫到了新端点」。Origin 必须等于**当前通道自己的域**；否则那个 403 是脚本自己造出来的假命中。
- **不要用 `kill -9` 清理自己还在读结果的后台进程**：先 poll/收尾，再停；否则丢掉 ODD 命中。

## 参考

- `references/umi-chunk-extraction.md` — chunk 映射解析与全量下载脚本
- `references/vite-chunk-extraction.md` — Vite `__vite__mapDeps` 全量提取、axios 调用点扫描、文件名→业务模块对照表、两段式登录契约
- `references/kratos-auth-oracle.md` — go-kratos 指纹、refresh 契约、JWT alg 探针、debug 端点
- `references/login-gate-oracles.md` — 登录错误文案表、RSA 流程、差分撞库检测器、GA 后认证链
