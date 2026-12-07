# OpenIM 白标客服栈 · temp visitor 接入与 WS 契约（2026-11 实测）

目标形态：主站 H5 是自研会员盘，客服挂在第三方 SaaS（`cvsqxemu.<brand>.com`），前端两个包：
`/customer-demo/`（访客）、`/agent-demo`（坐席，常 404）。API 前缀 `${origin}/customer-api`，WS `${origin}/msg_gateway`。

## 1. 免鉴权访客注册（整条链的入口）

```
POST /customer-api/user/register_temp_user
Content-Type: application/json
operationID: <任意 uuid>          # 这个头在这里必须带

{"positionID":"<客服位>","platformID":5,"language":"zh"}

→ {"errCode":0,"errMsg":"","errDlt":"",
   "data":{"userID":"temp_9733527676",
           "conversationID":"sg_customer_1829308482",
           "token":"<JWT 184 chars>"}}
```

- 无 token、无验证码、无邀请码；**每调一次建一个新访客**（三发三个 userID）。
- `positionID` 来源：客服链接 `/customer-demo/chat?positionID=zgmkf`，或主站 `GET /api/common/config` 的 `kefu` 字段。
- `platformID` 固定 5（前端常量 `et={POSITION_ID:"default",PLATFORM_ID:5}`）。

## 2. operationID：REST 被吃，WS 走 query

| 请求 | 结果 | 判读 |
|---|---|---|
| `/customer-api/user/get_users`，无 operationID | `200 {"errCode":1001,"errDlt":"header must have operationID"}` | 路由存在 |
| 同上 + `operationID` 头（任意值） | `404 page not found`（Go 原生 404） | 被前置转到不接 REST 的 upstream |
| `/customer-api/user/register_temp_user` + 头 | `200` 业务 JSON | **该路径在放行名单** |
| `wss://host/msg_gateway?token=&sendID=&platformID=5&operationID=xxx` | **101 Switching Protocols** | WS 只认 **query** |
| 同上但 operationID 放 header | `200` JSON（不升级） | 头被吃掉 |

绕不过的变体（REST 侧全试过）：`OperationId` / `OPERATIONID` / `operation-id` / `operation_id`（被当未知头忽略）、
空值、重复头（`operationID;` 无值 + 真头）、分号、query 传 REST、HTTP/1.0。
**结论：不要写「OpenIM 不存在/被 WAF 挡死」，写「REST 被 operationID 前置规则挡住，temp 注册口与 WS query 两条通」。**

## 2.5 坐席侧（agent）接口形状：只回 total，不回列表

访客 token 能打到、但拿不到内容的几个口（2026-11 二次实测，`positionID=zgmkf`）：

| 请求 | 返回 | 判读 |
|---|---|---|
| `POST /customer-api/position/list` + token | `{"total":18,"positions":null}` | 18 个客服位存在，但访客无权看明细 |
| `POST /customer-api/agent/list` + token | `{"total":17,"agents":null}` | 17 个坐席存在，同上 |
| `POST /customer-api/agent/info {"userID":"agent_1"}` | `NoPermissionError: ownerUserID, agent_1=MISSING` | **agent_ 前缀被识别**，但我的 token 不是 agent |
| `POST /customer-api/conversation/list` + token | `ArgsError: user id must begin with agent id` | 读会话必须用 agent 身份 |
| `POST /customer-api/agent/login` | `NoPermissionError: no permission` | 路由级权限，不是参数问题 |
| `POST /customer-api/admin/login` | `NoPermissionError: no permission` | 同上 |

- **`agent/login` 的 no permission 不是 IP 白名单**：`X-Forwarded-For` / `X-Real-IP` / `X-Originating-IP` / `True-Client-IP` / `CF-Connecting-IP` / `X-Forwarded-For: 10.0.0.1` 六种伪造 + `Referer: .../agent-demo/` + `Origin` 全试，**全部仍 no permission**；换 6 组 body 字段名（account/pwd、agentID、userID、username+platformID、mobile、email）也无变化 ⇒ 权限挂在路由层（可能只允许内网或特定 UA），别再展开字典。
- agent id 猜不出来：`agent_1` / `agent_1661` / `agent_admin` / `agent_test` / `agent_0` 全 `MISSING`（格式对、值不对）。`agent/list` 的 `total:17` 说明坐席数很少，但列表不下发。
- **口径**：`position/list` 的 `total:18` 可以写「客服栈规模 18 位/17 坐席」当资产数据，**不能写「拿到客服列表」**。

## 2.6 报错泄露源码路径（顺手拿厂商与构建链）

`positionID` 里塞一个会破坏 JSON 的引号，服务端把 Go 的解析错误原样回出来：

```
POST /customer-api/user/register_temp_user {"positionID":"zgmkf\" OR \"1\"=\"1",...}
→ errDlt: Error: invalid character 'O' after object key:value pair | ->
   jsonutil.JsonUnmarshal() /data/jenkins/kefu/src/wiseengage-enterprise/server/pkg/tools/utils/jsonutil...
```

- 拿到三样东西：厂商（**wiseengage-enterprise**，WiseEngage 客服栈）、构建方式（**Jenkins**，路径 `/data/jenkins/kefu/src/...`）、源码目录结构。
- 顺路径试 `/jenkins/` `/data/jenkins/` `/jenkins/script` `/ci/` `/deploy/` → 全 404，Jenkins 不外露；但厂商名可用于搜该栈的已知漏洞/默认口令。
- 通用手法：**任何把后端错误串回显的接口，优先塞「破坏其解析格式」的字符**（引号、裸 `{`、超长 string），错误栈里的绝对路径比目录扫描值钱。

## 2.7 兜底：Chrome CDP + socks5 代理打开访客页

API 全被前置规则挡住时，访客聊天页本身是活的（2026-11 实测成功）：

```bash
google-chrome --headless=new --remote-debugging-port=9222 --no-sandbox --disable-gpu \
  --proxy-server="socks5://127.0.0.1:9060" \
  --user-data-dir=/tmp/chrome_kf \
  "https://<kefu-host>/customer-demo/chat?positionID=<pos>"
```

- 页面 title `Intelligent Chat`，`document.body.innerText` 里能看到：客服助手的自动问候、**当前排队位次**（实测「正在排队（第205位）」「前面还有 204 人」）、输入框与 Send 按钮。
- CDP 检查（`ws://127.0.0.1:9222/devtools/page/<id>`，`Runtime.evaluate` + `returnByValue:true`）：
  `document.body.innerText.slice(0,800)` / `localStorage.length` / `Object.keys(localStorage)` / `document.querySelectorAll('input,textarea,button').length`。
  `localStorage` 里只有 `loglevel`、`app-store`（仅 theme），**token 不在 localStorage** —— 它是 `register_temp_user` 的返回，别去前端翻。
- 用途：**这是唯一不依赖 operationID 规则就能和坐席说话的通道**。排队数百位 = 坐席离线/极忙，挂住等位再发话术，不要反复重连。


## 3. JWT 语义

```
header  {"alg":"HS256","typ":"JWT"}
payload {"UserID":"temp_3453818874","PlatformID":5,"exp":1802193690,"iat":1794417685}
```

- **没有 role / appMangerLevel / userType 字段** —— 身份完全由 UserID 决定。
- 用上游默认 `openIM123` 自签 `{"UserID":"imAdmin"}` / `admin` 连 WS → **仍回 200 JSON**（拒绝），生产 secret 已换。
  这一步只需一次就能判死，别展开字典。

## 4. WS 帧：protobuf，不是 JSON

SDK 源码（`openim-*.js`）里的发送路径：

```js
sendReqWaitResp({ data: v.encode().finish(), operationID, reqIdentifier: re.SendMsg })
```

- 发 `{"reqIdentifier":1001,"data":{...}}` 这种 JSON 帧 → 服务端直接断连（`WebSocketConnectionClosedException`），
  会被误判成「token 无效」，实际是编码不对。
- reqIdentifier 枚举（同 bundle 抽出）：
  `GetNewestSeq=1001`、`PullMsgByRange=1002`、**`SendMsg=1003`**、`SendSignalMsg=1004`、`PullMsgBySeqList=1005`。
- 要用访客身份真发消息，得按 OpenIM 的 proto 编 `MsgData`（sendID/recvID/content{sessionType,contentType:101,content}/platformID/msgFrom）。

## 5. 口径

- 访客 token 只能和自己的 `sg_customer_*` 会话交互 → **社工入口**（问实名审核进度、套后台链接），
  **不是数据面**，不得写进「管理面 true」或「拿到客服库」。
- 坐席端 `/agent-demo` 常 404：客服端独立部署，与主站不在同一 vhost。
- 该栈 REST 侧另有会员站自己的接口（`/api/payapi/payList` 回支付渠道表），与 IM 无关，别混谈。

## 6. 本轮未打通的部分（记录以免重复烧）

- ~~`conversation/get_conversations`、`message/send`、`user/get_users` 带 token+operationID 全 404~~ **← 这条结论已被 2026-11-11 复查推翻，别再按它放弃**：那些 404 只发生在 `/customer-api/` 下，因为 **OpenIM IM API 的真实前缀是 `/api/`**（`/customer-api/` 是 wiseengage chat 业务服的 nginx location，只登记了 `register_temp_user` 等少数路由）。**同一个访客 JWT + `operationID` 头换打 `/api/*`，全部有业务回包：**

  | 路由（POST，带访客 token + operationID） | 回包 | 判读 |
  |---|---|---|
  | `/api/user/get_users` | `{"errCode":1002,"errDlt":"user temp_xxx is not admin userID"}` | 路由活，需 admin |
  | `/api/user/get_all_users_uid` | 同上 | CVE-2026-69115 面，本版已修 |
  | `/api/user/get_users_info {"UserIDs":["imAdmin"]}` | `{"usersInfo":[{"userID":"imAdmin","nickname":"superAdmin"}]}` | **不需 admin，读任意已知 ID** |
  | `… {"UserIDs":["chatbot_1450323233"]}` | `{"nickname":"客服助手"}` | 同上 |
  | `/api/conversation/get_all_conversations {"ownerUserID":"temp_xxx"}` | `{"conversations":[{"conversationID":"sg_customer_xxx","groupID":"customer_xxx","conversationType":3,…}]}` | 传真实 ID 才回数据 |
  | `… {"ownerUserID":"imAdmin"}` | `ownerUserID, imAdmin=MISSING` | 该用户无会话/非 owner |
  | `/api/msg/search_msg {}` | `{"chatLogs":[{"serverMsgID":"…","sendID":"chatbot_xxx","recvID":"customer_xxx","contentType":101,"content":"{…}"}]}` | self-scoped；`keyword:"138"` 回 0 条 ⇒ 过滤生效，不是全库 |
  | `/api/msg/newest_seq {}` | `ownerUserID, =MISSING` | 需真实 ownerUserID |
  | `/api/group/get_group_member_list {"groupID":"customer_xxx"}` | `{"total":2,"members":[{"userID":"chatbot_xxx","roleLevel":100},{"userID":"temp_xxx","roleLevel":20}]}` | 必须在群内 |
  | 同上换 `customer_1` / `customer_999999999` | 都回 `op user not in group` | **判不了群存在性** |
  | `/api/group/join_group {"groupID":"customer_1","joinSource":1}` | `RecordNotFoundError` | 群不存在；`joinSource:2` 另需 `inviterUserID` |
  | `/api/group/get_groups` | `user temp_xxx is not admin userID` | 需 admin |
  | `/api/group/get_joined_group_list {"fromUserID":"<自己>"}` | `{"total":1,"groups":[{"groupID":"customer_xxx","groupName":"wiseengage","ownerUserID":"chatbot_xxx","memberCount":2}]}` | 他人 fromUserID 回 `ownerUserID …=MISSING` |
  | `/api/v1/admin/*`、`/customer-api/user/system_user/uids` | nginx `404 Not Found`（146B） | 没有 location，不是 WAF |

  **可枚举性结论**：`temp_<10位随机>`、`customer_<10位随机>`、`chatbot_<10位随机>` 全部不可枚举 ⇒ `get_users_info` 只能读「已知 ID」，`get_all_conversations` 只能读「已知 owner」。**全站注册表仍然拿不到**，别把「打通了 7 条 IM 路由」写成「拿到用户库」。

  **前缀归属速查**：`/api/*` = OpenIM IM API（Go，回 `errCode`）；`/api/payapi/*`、`/api/common/*`、`/api/login/*` = 主站 ThinkPHP（回 `code/msg/time/data`）——两者共用 `/api/` 字面但完全不是同一个后端，判据是回包顶层字段名。
- `/customer-api/debug`、`/healthz`、`/metrics`、`/swagger`、`/api-docs` 全 404。
- Firefox 式「大小写混写绕过」在 nginx 层无效（nginx 头名大小写不敏感）。
- `agent/login` / `admin/login` 路由级 `no permission`（IP 伪造 ×6 + Referer/Origin 全无效），见 §2.5。
- 客服 APK（SafeW/闪聊 类 Telegram 内核）里的 Firebase 配置：`google_app_id = 1:<project-number>:android:<hash>` + 两个 `AIza[0-9A-Za-z_-]{35}` key 都能从 `resources.arsc` / dex 提到，但 `POST https://firebaseremoteconfig.googleapis.com/v1/projects/<num>/namespaces/firebase:fetch?key=<key>` 回 **403 PERMISSION_DENIED**（「method …FetchRemoteConfig are blocked」）—— 这条路 Google 侧已封，不要拿它当「下一步能拿 IM 服务器地址」的承诺。
- `s.sfz.cc`（SafeW 邀请链）不可达；`sfw.vc` 与 `suposq.com` 共用 `/official/app/downurl` 一套分发后端，只回安装包 URL，无管理面。
