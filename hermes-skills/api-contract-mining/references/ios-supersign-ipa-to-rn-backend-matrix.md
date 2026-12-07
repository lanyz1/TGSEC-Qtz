# iOS 超级签分发 → 原始 IPA → RN bundle → 白标后端矩阵

## 0. 一句话
真系统藏在**企业签名分发平台**后面。分发平台的 API 会把它自己的**对象存储域**和**包路径**明文吐给你；
拿到未签名原始 IPA，`main.jsbundle` 就是完整的后端路由表。

## 1. 入口：超级签 `getinfo` 的 90 个字段

`POST /api/app/getinfo`（需 `X-Sign` 签名，响应 CryptoJS `Salted__` 加密）返回字段里这些是金矿：

```
s3_host                → 真正的对象存储域（不是分发页那个域）
path_ipa_original_up   → apply/<sign_id>/<hash>_<hash>.ipa
path_icon              → apply/<sign_id>/<hash>_<hash>.png
down_host / down_path* → 带签名的下载链（含 Tengine secure_link auth_key）
has_device_v2 / v3 / apk → 该租户开了哪些功能
launch_amount          → 安装量（可当「平台是否还活着」的心跳，实测两小时 +26）
```

**坑：** 直接打 `/public/`、`/ipa/` 全是 403，会得出「存储不可读」的假结论。
真正的可读路径就是 `getinfo` 里那条 `path_ipa_original_up` 原文拼 `s3_host`：

```
https://<s3_host>/apply/<sign_id>/<hash>_<hash>.ipa   → 200 / 9,325,970 B
```

**未签名原包**（`*_original_up`）通常比 `down_host` 那条签名链宽松得多 ——
签名链受 secure_link 保护，原包路径往往只是普通静态路由。

## 2. 解包与定位

`unzip` → `Payload/<App>.app/`，先看三样：

```
main.jsbundle             React Native 的 JS 全量（实测 13 MB 明文，未加密未混淆）
embedded.mobileprovision  12.5 KB，Team ID / 证书 / UDID 白名单
Frameworks/               RN 壳；WebView 的 cookie 持久化在这层
```

RN 的 `main.jsbundle` **要么 Hermes 字节码，要么明文 JS**。文件头出现
`var __BUNDLE_START_TIME__` / `__d(function(` 就是明文，直接 grep，不需要任何工具。

## 3. bundle 里必抓的四样

```bash
# a) 后端域名族（一次拿到 20+ 白标品牌 × 30+ 节点）
grep -oE 'https?://[a-zA-Z0-9._:-]+' main.jsbundle | sort -u

# b) 品牌路由表：找 vstyle / brand / apiUrl 的赋值块
grep -n 'vstyle' main.jsbundle | head
# 结构：{ pay:[url1,url2,...], par:[url], pas:[...], pau:[...], pat:[...], hab:[...] }
# 一个 key = 一套白标；多 url = 多节点（大量裸 IP:port + 明文 HTTP，无 CDN 无 WAF）

# c) 响应解密函数
grep -n 'decryptAES\|x-encrypted\|CryptoJS.AES' main.jsbundle
# 实测：AES-128-ECB / PKCS7，key 硬编码在函数体内；判据是响应头 x-encrypted: true

# d) 请求拦截器：Authorization 与必填头
grep -n 'interceptors.request' -A 20 main.jsbundle
# 实测：Authorization: Bearer <token> + app: 1（缺 app:1 直接 500）
```

再抽端点表：`grep -rhoE '"/api/[^"]+"' main.jsbundle | sort -u`（实测 44 条）。

## 4. 字段名的大小写是**契约**，猜不出来

注册一直 `500 {"code":1001}` 的根因不是参数值，是**字段名**。bundle 里的构造：

```js
Object.assign({ userName, passWord, pwdMoney, addUrl }, { vstyle: 'pay' })
```

- **`passWord` —— 中间大写 W**（不是 `password`）
- **`addUrl` —— 小写 a**
- `vstyle` 是品牌选择器，**必须是品牌表里的 key**（`pay`/`par`/`pas`…）
- 版本号也要带：`Version: "5.4.63"`，缺了报 `1041 App版本太旧`
- 另有 `LoginUrl` 白名单校验，缺了报 `1002`

**纪律：注册/登录报 500 或 `*_EMPTY` 时，先看 bundle 里的 `Object.assign({...})` / 请求体构造点照抄，
禁止猜字段名。**（与主卡「超集键 + 错误差分」互补：超集键用于字段名完全未知的黑盒，
bundle 可达时直接抄更快。）

## 5. 多节点差分：一个节点坏 ≠ 功能关

同品牌 `pay` 实测 4 个后端：`20.200.144.3:4848`、`cmng63a7pii73.*`、`poer92b2gapi8.*`、`20.205.122.150:2470`。

- 节点 A：**任何**注册请求都 `500 code:1001`（补齐字段 + 真验证码票 + 正确 Version 全试过）→ **该节点注册功能坏**
- 节点 B：同一 payload 一次 200，直接出 `userId` + `token`

**判据：** 同一 payload 在多节点上结果不同 ⇒ 不是契约问题、不是验证码问题，是**单节点故障**。
品牌表里每个 url 都打一遍，取第一个活的。别在坏节点上反复调字段。
注册成功后 `userId` 是顺号（实测 727507）⇒ 直接读出会员表量级。

## 6. .NET 后端 `/health` = 架构地图

`GET /health` 免鉴权，ASP.NET HealthChecks 把**每一个注册的连接名**列出来：

```json
{"status":"Healthy","entries":{
  "VipUserConnection":{"status":"Healthy"},
  "TiDbDefault":{"status":"Healthy"},
  "FinanceConnection":{"status":"Healthy"},
  "LoginLogConnection":{"status":"Healthy"},
  "NewVipGatherConnection":{"status":"Healthy"},
  "ManageSoaConnection":{"status":"Healthy"},
  "OfferOrderConnection":{"status":"Healthy"},
  "Redis":{"status":"Healthy"},"RabbitMQ":{"status":"Healthy"}}}
```

**判读：**
- 连接名 = **库的职责划分**：会员 / 财务 / 登录日志 / 会员汇总 / 管理 SOA / 订单
- `TiDbDefault` ⇒ MySQL 协议兼容的 TiDB 集群，DB 必然在内网，**外层端口扫描找不到 3306**
- `data` 恒为 `{}`，`?verbose=true` / `?detailed=true` / `?showDetails=true` / `?all=true` / `?includeData=true` **实测全被忽略**
- `/healthchecks-ui`、`/health-ui`、`/health-ui-api`、`/healthchecks-ui-api`、`/healthz`、`/health/ready`、`/health/live` 实测全 404

⇒ **`/health` 的产出是「架构情报」不是「凭据」**：知道有几个库、怎么分，才能判断 API 层哪块接口对应哪个库、
值不值得继续投入。（对照主卡 Spring 侧：`/api/actuator` 的 `_links` 才是暴露清单，两者都先读清单再决定爆不爆。）

## 7. 模型绑定 = SQLi 的硬墙

```
pageSize=20;WAITFOR DELAY '0:0:5'--  →  Could not convert string to integer: 20;WAITFOR...
```

Newtonsoft 在**进 SQL 之前**就把参数转成 int，注入字符串到不了数据库。

**判据：** 看到 `Could not convert string to integer` / `Input string was not in a correct format`
⇒ 这是**参数绑定层**报错，不是 SQL 层。该参数**永久判死**，别再试编码变体 / 注释符 / 空白变形。

**同一机制的反面是白盒级情报：** 422 会把 ModelState 原样吐出来
`{"errors":{"EndTime":["..."]}}` —— **PascalCase 的键名就是契约真名**（`EndTime` 而非 `endTime`）。
一次 422 顶十次猜参数。

## 8. 两个「看起来要破了」其实是死路

### 8.1 鉴权错误 → 参数错误 ≠ 快破了

带主站 JWT 打代理子系统，错误码从 `5003 登录失效` 变成 `9998 查询时间不正确`。

**这个变化只证明「鉴权中间件放行了」，不证明「业务面可达」。** 同一服务其余接口仍回 `5003`、
页面只 `Set-Cookie: uid=xxx`（不是 session cookie）、WebView 只传 `uid` ⇒ 该服务要的是
**它自己的 ASP.NET Session**，靠页面流程建立，脚本无法凭空造。

**止损条件（三条同时成立就判死，别再穷举时间格式）：**
1. 同服务其它接口仍回鉴权错误
2. 前端代码 / 页面 HTML 里搜不到 ticket / token 的注入点（`grep -c ticket` 为 0）
3. 该接口有 IP 级 429 限速（`要求等待 3 秒`），穷举成本高

时间格式穷举（`YYYY-MM-DD` / `MM/DD/YYYY` / ISO8601 / Unix 秒 / 毫秒）实测全灭 —— 别复制这条死路。

### 8.2 端口指纹误报

- `nmap -sV` 报 `Ajenti` → 实际是 **nginx 404**。任何面板指纹先 `curl` 拿 body 再信 nmap。
- 端口回 `X-CodePush-Server-Version` 之类字样 → 看 `ETag` / `Last-Modified`。
  **静态占位页也能带这套头**；再打 `/v0.1/apps`、`/v0.1/account`、`/updateCheck`，全 404 就是假服务。

## 9. 假结论自查表（本线踩过的）

| 假结论 | 成因 | 正确做法 |
|---|---|---|
| 存储不可读（`/public/` 403） | 没读 `getinfo` 的 `path_ipa_original_up` | 拼 `s3_host` + 原始路径 |
| `/api/c/*` 是 catch-all | 只比响应长度 | **比 `data_char` 的 md5**；7 个 `sign_id` 全同才是真 catch-all |
| `host_path` 能切租户 | 只看 200 + 密文不同 | 解密后比内容；CryptoJS 每次随机 salt，密文不同是假差异 |
| 注册功能关闭 | 单节点 500 | 品牌表逐节点打 |
| 有 SQLi | 参数报错 | 看报错是不是 `convert to integer` 绑定层 |
| 管理后台在 `ct.<域名>` | 页面 200 | 读 body —— 实测是仿 12371 党建网的**伪装页** |

## 10. 这条线到不了库时的收口

API 层所有接口都是 **self-scoped**（token 决定 `userId`，`getUserByUid()` 在 bundle 里连参数都没有）
⇒ 无 BOLA；SQLi 被模型绑定挡；管理端域名未泄露；DB 在内网 TiDB。
此时**不要再换参数角度**，收口写清：架构拓扑（连接名清单）、真实账号量级（userId 顺号）、
已证伪面的判据，以及剩余三条真路（管理端域名 / WebView 会话持久化逆向 / 独立前端的 token 算法）。
"假否定"写进报告，比"没找到"值钱。
