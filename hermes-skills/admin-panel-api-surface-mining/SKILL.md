---
name: admin-panel-api-surface-mining
aliases: ["后台的js里翻接口", "admin子域前端包里找api", "单页后台接口怎么扒", "bundle里翻出隐藏接口", "管理后台接口从哪找"]
description: "Use when 有 admin 子域 SPA 后台需从 bundle 挖 API。"
version: 1.0.0
---

# Admin 子域 SPA 后台：从 bundle 到打通

适用：目标在 `admin.<domain>` / `manage.<domain>` / `panel.<domain>` 挂了 Vue/React 后台，C 端 API 被全局拦截器锁死，但后台 bundle 里 API 全清单、登录加密、请求签名都是明文。

核心判断：**后台面板往往比 C 端好打**——C 端有验证码、有频控、有业务风控；后台只有一道登录，而登录的加密算法和签名配方都写在前端里。

配套明细（实测状态码全表、脚本骨架、踩坑）见 `references/vue-admin-panel-runbook.md`。

## 1. 先定栈，别猜

| 观察 | 结论 |
|---|---|
| `POST /api/<login>` 传错类型 → `JSON parse error ... java.lang.String` | Spring Boot + Jackson |
| 校验报错里字段名重复拼接（`[passWordpassWord不能为空,]`） | 手写校验器，**字段名原样暴露**，照抄做字典 |
| `/actuator/*`、`/api/v1/*` 全返回 SPA HTML | 后端不直连，只有 nginx 代理的 `/api` 前缀可达 |
| 同时存在 `.action` 路径（`/x!list.action`） | Spring 站里混布 Struts2 老接口，单独测 |

## 2. 抓 bundle：登录 chunk 优先

- 登录页单独懒加载，文件名形如 `views-common-login-vue.<hash>.js`、`login_vue.js`、`login-<hash>.js`。先抓它，密钥和加密算法都在里面。
- 业务 chunk 按页抓：`customer-purge`、`funds-center`、`wallet-network`、`finance-v2` 这类命名直接告诉你哪个页最值钱（提现/清洗/资金）。
- 大 bundle 先 `grep -oE '/api/[a-z0-9/_-]+'` 粗筛，再看调用点。

## 3. `adornUrl("...")` 调用点 = admin API 全清单

vue-element-admin 系封装是纯字符串拼前缀：

```js
adornUrl = e => { const t = "/api"; const o = t.replace(/\/$/, ""); return o + e }
```

所以每个 `this.$http({url: this.$http.adornUrl("/x/y")})` 都是一个字面端点。`grep adornUrl("` 一次拿全，比逐个翻 axios 快一个量级。

配套 `adornData` / `adornParams` 会往 body/query 强塞一个 `t` 时间戳——漏了它报「参数错误」，不是端点不对。

## 4. 状态码分诊矩阵（nginx + Spring）——本类目标最容易烧时间的坑

| 响应 | 含义 | 继续？ |
|---|---|---|
| `200` + 十几 KB HTML | SPA fallback，后端无此路由 | 停 |
| `201 / 208` + `{"timestamp","status":...,"path":"/v1/x"}` | **Spring 无 handler，不是成功**；`path` 暴露 nginx 剥掉 `/api` 后的真实路由 | 停 |
| `405`（nginx HTML） | POST 打在静态路径，nginx 不代理 | 换前缀 |
| `403` + 业务 JSON | **端点存活**，只缺 token/签名 | 继续打 |
| `200` + `{"data":{},"succeed":true}` | 接口通但表空 | 换 key 值，别当不存在 |

铁律：**看到 201 不是成功，是「没这个 handler」**。在 201 上换参数名，一整天都是白烧。

## 5. 签名头：是穿透判据，不是鉴权判据

拦截器四件套（名称各家不同，位置固定在 axios 请求拦截器）：

```js
config.headers["Authorization"] = cookie.get("Authorization");
config.headers["Sign"]          = md5(secret + ts + rand).toUpperCase();
config.headers["Systemrandom"]  = rand;
config.headers["Tissuepaper"]   = ts;
```

`secret` 常与前端 `VUE_APP_KEY` 同值，明文在 bundle。

**验证方法（必做）**：同一条路径打两次，一次不带签名、一次带。
- 不带 → `201 Created`（Spring 层没进来）
- 带   → 业务 JSON（`{"code":1,"msg":"账号或密码不正确"}`）

这个 `201 → 业务 JSON` 的跳变就是签名闸放行的证明。**没有这个对照组，后面所有「端点不存在」的结论都不可信。**

## 6. 登录加密：AES 密钥写成默认参数

```js
function d(e, t) { var i = Utf8.parse(t);
  return AES.encrypt(Utf8.parse(e), i, {mode: ECB, padding: Pkcs7}).toString() }
// d(password, <默认密钥>)   ← 默认值就是密钥，16 位 ASCII
```

Python 侧：`base64(AES-128-ECB(pad(pw)))`，body `{"userName":"admin","passWord":enc}`。

**验证码常常是纯装饰**：`/captcha/get` + `/captcha/check` 只挡按钮，登录 body 里根本没有 `uuid`/`captcha`/`code`。判据是 grep 登录函数的请求体构造。确认不提交就直接脚本打接口，别去解滑块。

## 7. 请求编码陷阱（本类目标最高频、最伤时间的坑）

同一后端里 `postFormData`（`application/x-www-form-urlencoded`）和 `post`（JSON）并存。

**用 JSON 打 form 端点**，字段绑不上，服务端掉进默认分支，吐出**策略类报错**：

- 「仅支持电子邮箱注册和登录」
- 「该地区暂不支持」
- 「请使用 App 客户端登录」

这些文案看着像功能开关或地区封锁，实际只是编码不对。**判据：换 form 编码后同一接口立刻返回「用户不存在」而不是「仅支持邮箱」，说明之前全是编码问题。**

字段名也随之分叉：form 路径认 `username`/`password`（小写），JSON 路径认 `userName`/`passWord`（驼峰）。**先定编码，再定字段名**，顺序反了会同时踩两个坑。

正确姿势：先 grep `function login(e){return Axios$1.postFormData(` 确认封装，再动字段名。

## 8. 未授权豁免面：打通一条，枚举一族

全局拦截器一定有白名单。找到一条免登录的，同前缀兄弟往往一起豁免：

| 端点 | 响应 | 价值 |
|---|---|---|
| `GET /api/user/getImageCode` | `{code: base64 jpg, key: uuid}` | 图形码可 OCR（ddddocr） |
| `GET /api/user/getUserNameVerifTarget?username=X` | `用户名不存在` / 其他 | **用户名存在性 oracle** |
| `POST /api/user/login`（form） | `用户不存在` / 密码错误 | 定向撞库入口 |
| `POST /api/user/resetPsw`（form） | `密码不能为空` → `验证类型不能为空` | 未授权改密链 |
| `GET /api/syspara!getSyspara.action?code=X` | `{"data":{},"succeed":true}` | 系统参数读取 |

**字段名反推法**：每条端点先**空参**打一次，报错的中文句子直接点名必填字段（「用户名不能为空」→ `username`）。一层喂一个字段，按状态机推进。

**收手判据**：连续几十个命名变体（驼峰/下划线/拼音/中文/数组）都返回同一句「X不能为空」→ 这个值由前一步服务端下发的 token 注入，不是客户端参数。此时真正的卡点是**缺一个真实存在的用户名**，转去搞身份（客服话术/下载页说明/备案信息/兄弟系统导出的邮箱），别在名字上继续烧时间。

## 9. 用户名空间：先判形态，再铺字典

先花 100 次请求判断空间长什么样：

- 127 个候选（`admin/root/test/kefu/service` + 9 个邮箱域名 × 9 个前缀）全「不存在」→ 空间是**邮箱且非通用名**，别铺大字典，去搞真实邮箱。
- 有 1–2 个命中 → 空间是短账号，值得上字典。
- 全部候选返回**同一句非「不存在」的报错** → oracle 失效（可能全走同一分支），重判。

## 10. 运维坑（会静默吞结果）

- `python3 script.py | head -30`：head 提前关闭管道触发 SIGPIPE，脚本在 `json.dump` 之前就死了，**输出文件静默不存在**。一律 `> run.log 2>&1` 落盘再 read_file。
- `pkill -f "script.py"`：匹配到发起命令的 shell 自身命令行，把自己 SIGTERM 掉。用 PID 精确杀。
- CSV 整列为空：先 dump `fieldnames`。这类系统导出表常用**中文列名**（`用户ID`/`手机号`/`打码手机号`），按英文键读会静默全空。
- 多 token 并联测配额：N 个 token 各打 1 次全 200 **不能**证明 token 级配额。判据是**线性度**——固定并发、增加 token 数，看总吞吐是否同比上升。实测 12→317 token 吞吐从 2.4 掉到 1.5 req/s、429 暴涨 = 出口 IP 封顶，token 池再大也没用。

## 11. 收尾判据

什么时候算「这条线打完」：

1. 管理登录的加密+签名全复刻，`201 → 业务报错` 对照组拿到 → 认证层已破，只缺账号。
2. 未授权豁免面枚举完，每条都空参验过字段名。
3. 用户名 oracle 打过一轮，空间形态已判定。

三条齐了还进不去，卡点不在技术面而在**身份面**（缺一个真实账号/邮箱）。把这句话写进报告，转去挖身份，别回来重复扫端点。
