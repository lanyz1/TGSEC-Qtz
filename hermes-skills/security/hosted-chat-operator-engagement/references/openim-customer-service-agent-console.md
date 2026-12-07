# openim-chat 企业版客服：从一张头像走到坐席控制台

来源：2026-11-12 tyyxj431（中国梦/民族资产解冻）+ `cvsqxemu.nzxwqk.com` / `z49eavq6.tjwlk.com`。
当目标 IM 是 OpenIM / openim-chat（`/msg_gateway`、`/api/user/get_users`、`customer-api`）时，客服不是第三方 SaaS，
而是他们自建的「客服企业版」：独立前端 + 独立后端 + 独立 credential，和 IM 的 token 体系完全分开。

---

## 1. 拿真人坐席 userID：读转接消息，不要枚举

坐席 ID 形如 `agent_<10位随机>`，**不可枚举**（`agent_1`/`agent_1000`/`agent_6161526545±N` 全 MISSING）。
但它会自己出现在**你自己会话的消息流**里：

```
POST /api/msg/search_msg
{"userID":"<自己 temp_xxx>","conversationID":"sg_customer_xxx","pageNumber":1,"showNumber":50}
```

命中 `sendID=imAdmin`、`contentType=110` 的那条，`content` 是双层 JSON 字符串：

```json
{"data":"{\"customType\":1001,\"data\":{\"data\":{\"fromAgentID\":\"chatbot_1450323233\",
  \"toAgentID\":\"agent_6161526545\"},\"text\":\"Transferring you to another agent, please wait...\",\"type\":10}}"}
```

- `toAgentID` = 真人坐席 userID（转接目标）
- `fromAgentID` = 机器人/上一手（通常是 `chatbot_<10位>`）
- 拿 `toAgentID` 打 `get_users_info ["agent_xxx"]` → 昵称 + `faceURL`，一次就够

**注意**：`get_all_conversations` / `get_joined_group_list` 传这个坐席 ID 会回
`NoPermissionError ownerUserID, agent_xxx=MISSING` —— 这不是「ID 错了」，是**你没有该坐席的会话上下文**。
坐席的会话列表属主是本机/本实例，访客 token 读不到。别把它当假 ID。

---

## 2. faceURL → 对象存储域 → 坐席控制台 302

```
get_users_info → faceURL: http://<rst>.tjwlk.com/object/agent_6161526545/1793599133162jpg
GET /object/*            → 302  Location: /customer-agent/#/login?agent=1
GET /customer-agent/     → 200  855B  <title>全球通</title>
```

那个「OSS 域名」根本不是 OSS，是 OpenIM 企业版的 `ThirdApi.ObjectRedirect()`：

```
GET /object/          → 404 3926B
Error: 1004 RecordNotFoundError | -> client.GrpcClientErrorConvert.func1()
 /data/jenkins/kefu/cache/gopath/pkg/mod/github.com/openimsdk/tools@v0.0.50-alpha.103/mw/grpc/client/error.go:54
 ... third.(*thirdClient).AccessURL() .../src/open-im-server-enterprise/pkg/protocol/third/third_grpc.pb.go:135
 -> api.(*ThirdApi).ObjectRedirect()
```

**这个 404 比什么都值钱**：它同时给出 Jenkins 工作目录、企业版仓库名、OpenIM 版本、以及
「对象请求会被重定向」这个行为。任何 `/object/<anything>` 都 302 到前端路由。

---

## 3. 三态 oracle（customer-api）

```
POST /customer-api/agent/login       → {"errCode":1002,"errMsg":"NoPermissionError","errDlt":"no permission"}  70B
POST /customer-api/agent/list        → {"errCode":1502,"errMsg":"TokenInvalidError","errDlt":"header must have token"}  79B
POST /customer-api/organization/info → 404 page not found   18B (Go 原生)
```

| 响应 | 含义 | 该怎么办 |
|---|---|---|
| `1002 no permission` | 路由存在，**路由层拦**（要内部/白名单出口） | 停手。不要跑字典、不要换 account 名字。公网这条分支是死的 |
| `1502 header must have token` | 路由存在，要 token | 先把 token 搞到手 |
| `404 page not found` 18B | 不在这个网关下 | 去 `/api/*` 那套里找 |

`/customer-api/admin/login` 也是 `1002`，说明坐席端和管理端各有一个登录口，**两个都过不去**。
`cvsqxemu.nzxwqk.com/customer-api/*` 与 `z49eavq6.tjwlk.com/customer-api/*` 逐字节一致 → 同一后端双入口，
换域名没有意义（已经验证过一次就够，不要再换第 3 个域名试）。

---

## 4. `operationID` 头是硬前置，不是鉴权

```
{"errCode":1001,"errMsg":"ArgsError","errDlt":"header must have operationID"}
```

`customer-api` 和 chat 服 `/api/*` **每个请求都要**，值随意（`op1` / 时间戳 / uuid 都行）。
**这个报错先于 token 校验**，所以看到它别以为是鉴权问题，也别当成「接口挂了」。
`register_temp_user` 漏了它直接回这个，会让整批探测误判成服务不可用。

正确的访客注册请求（拿到 temp userID + conversationID + token）：
```
POST /customer-api/user/register_temp_user
Headers: operationID: op1, Content-Type: application/json
Body: {"positionID":"zgmkf","platformID":5,"language":"zh"}
→ {"errCode":0,"data":{"userID":"temp_xxx","conversationID":"sg_customer_xxx","token":"eyJ..."}}
```

---

## 5. 多租户 `positionID` oracle

```
zgmkf / default      → 200 310B  (有效，两个都能注册，ID 随机)
kefu/admin/test/1/2  → {"errCode":1004,"errMsg":"RecordNotFoundError","errDlt":"position not found"}  77B
```

按字节数分：**310B=有效，77B=不存在**。`position not found` ≠ 接口坏了，也 ≠ 租户关停。

---

## 6. 坐席登录接口（从 `login-*.js` 反混淆，名字猜不到）

```js
const o = ["localhost","127.0.0.1"].includes(location.hostname)
        ? "http://127.0.0.1:18001"                    // ← 内网开发端口，顺手记下
        : `${location.origin}/customer-api`;
await p.post(`${o}/agent/login`, {...t, platformID:5},
             {headers:{operationID: "<uuid>", "Content-Type":"application/json"}});
// t = {account, password: md5(明文)}                  ← 密码是 MD5，不是明文
```

`errCode===1002` 时前端抛的是「账号或密码错误，或坐席已停用」，但**服务端 1002 是路由层**，
两者不是一回事 —— 不要把 1002 当作「账号存在但密码错」的 oracle。

登录成功后返回 `{userID, token}`，前端把它写进 `localStorage` 的 `IM_TOKEN` / `IM_CHAT_TOKEN` / `IM_USERID`。

---

## 7. 坐席端完整 API（反混淆 `index-7ab514b3.js`，1.4MB）

前端技术栈：Vue3 + Pinia + OpenIM SDK + LiveKit + WASM，`title=全球通`。
调用封装两种：`Ye(path, body)` 和 `Tt.post(path, JSON.stringify(body), {headers:{token}})`。

```
/agent/{info,list,set_status,transferred}
/conversation/{list,count,customer_profile,position_list,position_messages,assist_reply,customer_block}
/conversation/internal_notes/{create,list}
/marketing/{dashboard,merchants,start,target/search,transfer}
/organization/{info,department/child,user/department}
/user/{find/full,search/full,search/organization/full,update,stop_consultation,activity/last,activity/touch}
/quick_replies/position/{create,delete,list}    /reply_template/{groups,items}/get
```

一旦拿到坐席 token，这三条是全量数据面：
- `/organization/department/child` 递归 + `/user/search/organization/full` → 按组织树拉全站用户
- `/marketing/merchants` → 商户名单
- `/conversation/position_list` + `/conversation/position_messages` → 全部会话

---

## 8. 顺带挖出的兄弟资产

同一运营方常并行几套：

```
chat.<brand>.xyz         ← 客户端 App（Electron/Web，title 也是「全球通」）
                            apiUrl=/api   wsUrl=/msg_gateway   证书 CN=chat.<brand>.xyz
<rst>.<domain>           ← 「对象存储」实为 ThirdApi.ObjectRedirect 的重定向入口
tjwlk.com                ← 运营主体官网（备案号 / 公司全名 / A 记录与主站同 IP 时直接并案）
```

`chat.<brand>/api/account/login` 也回 `header must have token` = tokenPolicy 的 `excludePaths` 与
实际路由前缀不匹配。**这种部署必有一条路径是放行的**（否则前端也登不上）；找它的办法是从前端
bundle 读真实请求前缀，不要从源码猜。

---

## 9. 判定：什么时候停

- `agent/login` / `admin/login` 都 `1002`，且 Origin/Referer/UA/IP 伪造头全试过 → **公网这条线关闭**。
  写进报告要注明「管理面存在（路由可达 + 完整 API 契约已取），公网不可登录（路由层 no permission）」。
  这两句话必须一起写，只写 `false` 会掩盖「资产面已测绘」这个事实。
- 访客 JWT 能读的只有：任意**已知** userID 的昵称头像、自己会话的消息。不会因此变成坐席。
- 再往前只有两条：内部/白名单出口，或从 bundle 里找被 tokenPolicy 放行的那条路径。
