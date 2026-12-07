# 应用层白名单后台：非凭据类绕过矩阵

适用：Spring Boot + nginx 前置 + 统一鉴权 Filter + IP 白名单的管理后台。
目的：一次性确认「除密码之外还有没有路」，避免第二轮重复试。

**判据基线（先做，否则全部误判）**：先请求一个必然不存在的路径（如 `/api/xxx-random-nonexist`），记下它的状态码与 body。只有**不等于基线**的响应才是候选。

实测基线：`{"code":500,"message":"系统繁忙"}` 是默认错误页，`{"code":400,"message":"未登录"}` 是统一鉴权拦截 —— 所以「500 = 路由不存在」「400 = 路由存在但要 token」才是正确读法；不知道基线时很容易把这两个当成命中，白高兴一场。

---

## A. 认证层

| 手段 | 实测结果 | 判定方法 |
|---|---|---|
| 会员/低权 JWT 直打管理端 | `401 token无效或已过期` | 验了 typ 或密钥不同，JWT 伪造线结束 |
| 会员 JWT + 路径穿越打管理端 | `500` | 穿透成功但 token 仍被拒 |
| JWT 弱密钥爆破 | 未命中 | 先看 payload 是否有 `typ` 字段区分身份域（会员常为 `typ:"client"`，管理端预期另一个值） |
| `alg:none` / `kid` / `jku` 注入 | 全 401 | 库版本较新则无 |
| 空密码 / null 密码 | 参数校验错误 | 参数校验在 IP 检查之前 |
| `loginType` 分支（google/agent/admin） | 无差异 | 闸门读账号角色，不读请求参数 |

## B. 网络层

| 手段 | 实测结果 | 判定方法 |
|---|---|---|
| 来源 IP 头（XFF / X-Real-IP / True-Client-IP / CF-Connecting-IP / Forwarded …） | 全回「不在白名单」 | 先比对错误体回显 IP 与 `curl ifconfig.me`，相等即证明读 remote_addr |
| Host 头伪造（localhost / 127.0.0.1 / 裸 IP / 候选兄弟域） | 全部落到同一后端 | 响应与正常 Host 完全一致 = 无独立 vhost |
| 证书 SAN 枚举兄弟域 | 证书只有单个 CN | 无兄弟域可打 |
| 代理池三态探测 | 见 SKILL.md §4 | `10002` = 白名单命中 |
| IPv6 | 需先确认本机有 v6 出口 | 无 v6 出口时 `000` 是环境问题不是目标问题；目标 AAAA 用 8.8.8.8 复验，避免解析器缓存/污染给出假记录 |
| 请求走私 CL.TE | nginx `400 Bad Request` | nginx 有防护 |
| 请求走私 TE.CL | nginx `400 Bad Request` | 同上 |

## C. 路径层

| 手段 | 实测结果 | 关键说明 |
|---|---|---|
| `//`、`;`、`%3B`、`./`、`x/../` 规范化 | 与正常路径同码 | 无差异即无绕过 |
| `..;/` 前缀穿越 | 撞签名过滤器（`缺少安全请求头`） | 过滤器按**原始 URI** 匹配前缀 |
| `../../` 前缀穿越（GET） | 到达管理端，回 `未登录` | GET 无 body → 绕过签名过滤器；Spring 按**规范化路径**路由 |
| 同穿越 + POST | 签名类错误 | POST 有 body → 被过滤器拦 |
| **分号路径参数** `/admin/auth/login;x`、`/admin/auth;/login` | **与正常路径同码** | nginx 路由变了，但 **Spring 的 IP Filter 照常执行** —— 分号绕不过白名单，这是本类目标最常见的误判 |
| **分号伪装静态** `/admin/auth/login;.js` | **200 + HTML** | nginx 当成静态文件直接返回，**根本不进后端**；看到 200 不等于到达 handler |
| Unicode / 编码变体（`/%61dmin/`、`%2f`、`%69`） | 与正常同码 | 无绕过；全角字符 → 405；`%00` → 400；`%252e` → 500 |
| 兄弟端点（`/api/admin/`、`/prod-api/`、`/admin-api/`、`/internal/`、`/manage/`、`/sys/` …） | `500` 或 `405` | **`500` 是默认错误页 = 路由不存在**，先跑随机路径基线 |
| 大小写变体 `/Admin/` | 405 | 无 |

## D. 方法层

| 手段 | 实测结果 | 关键说明 |
|---|---|---|
| OPTIONS | 200 + `allow: GET,HEAD,POST,OPTIONS` | 顺带暴露允许方法与空 `accept-patch` |
| TRACE | 405 | 禁用 |
| PUT / DELETE / PATCH | 405 / 500 | 未开放 |
| `X-HTTP-Method-Override` / `X-HTTP-Method` / `X-Method-Override` | `500` | Spring 未启用方法覆盖 |
| `X-Original-URL` / `X-Rewrite-URL` / `X-Forwarded-Prefix` | nginx `405` | 边缘不认这些重写头 |
| Authorization 格式变体 | 无 Bearer → `400 未登录`；`BEARER` 大写 → `400`；`Basic` → `400` | 只认严格 `Bearer <token>`，大小写敏感 |
| Cookie 形式 token（`accessToken` / `token` / `Authorization`） | 全 `400 未登录` | 只认 Authorization 头 |
| HPP（query 重复参数）/ JSON 重复键 | 与正常同码 | 无绕过；顺便是测试账号锁是否被绕过的快速手段 |

## E. 信息层

| 手段 | 实测结果 | 关键说明 |
|---|---|---|
| `.env` / `config.js` / `runtime-config.js` / `settings.json` | 404 或 SPA fallback | 判断是否真文件看 **body 与字节数**，SPA 会对所有路径回同一个 index.html |
| `/actuator/*`（env/heapdump/mappings/beans/configprops/httptrace/loggers） | 全 404 或全 `未登录` | 被 Filter 覆盖则无 |
| `/v3/api-docs` / `/swagger-ui.html` / `doc.html` | 404 | 无 |
| `.git/HEAD` / `.svn` | 鉴权拦截或 404 | 无 |
| sourcemap `*.js.map` | 200 但实为 SPA fallback | 比对字节数，别被 200 骗 |
| 备份文件 `/backup.zip` `/db.sql` `/admin.zip` `/admin.tar.gz` | 404 或 `未登录` | 无 |
| GraphQL `/graphql` `/admin/graphql` | SPA fallback 或 `未登录` | 无 |
| 调试端点 `/admin/debug` `/debug` `/admin/trace` | `未登录` 或 SPA | 无 |
| 平台信息 `/admin/version` `/admin/ping` `/admin/healthz` | 全 `未登录` | 无 |

## F. 泛化判断（最重要的一条）

如果 `/admin/**` 下**所有路径**（含随机不存在路径）都返回完全相同的 `{"code":400,"message":"未登录"}`：

- 鉴权 Filter 是**前缀级全覆盖**的；
- 你**无法**用响应差异判断端点是否存在；
- 未授权面基本为零；
- **不要再逐条刷 200 多个 API** —— 那是纯无效功。

此时唯一还活的只剩两条：拿到有效 token（密码 / 重置 / 会话窃取）、或借管理员浏览器（XSS 反连）。

## 交付口径

被问「除了爆破还有没有别的手段」时：给**否定清单 + 基线判读逻辑**，一句话收口「N 项实测，无一条绕过密码」，再给剩余两条非技术路径。

不要把「我还想到一个」当成进展汇报 —— **想到 ≠ 测过**。也更不要在被追问后补测几项就宣称「零遗漏」：诚实的说法是「已测 N 项全否，但框架级 0day 与需真实会话的支付/逻辑面不在矩阵覆盖范围内」。
