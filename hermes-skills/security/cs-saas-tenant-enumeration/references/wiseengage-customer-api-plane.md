# wiseengage / OpenKF 企业版 —— 实测全量（2026-11 中国梦家族）

目标：`cdn.tyyxj431.com`（「中国梦」民族资产解冻 H5）。客服面入口从坐席头像反查得到：
`http://<随机子域>.<brand>/object/agent_6161526545/1793599133162jpg`。

## 端点矩阵（`/customer-api/*`，访客 token）

| 路径 | 方法 | 响应 | 判读 |
|---|---|---|---|
| `user/register_temp_user` | POST | `errCode 0` + temp userID/conv/token | 零凭证开放 |
| `agent/list` | POST | `errCode 0` total=17 | **鉴权漏配** |
| `position/list` | POST | `errCode 0` total=18 | **鉴权漏配** |
| `position/create` | POST | `1002 user <uid> is not admin userID` | 需 admin |
| `agent/info` | POST `{userID}` | `1002 ownerUserID, <id>=MISSING` | 需会话属主 |
| `agent/info` | POST `{agentUserID}` | `1001 user id not agent` | 参数名不对 |
| `agent/set_status` | POST | `1002 ownerUserID, =MISSING` | 需 ownerUserID |
| `admin/info` | POST | `1002 user <uid> is not admin userID` | 需 admin |
| `admin/login` | POST | `1002 NoPermissionError` | 凭证错（非拦截） |
| `agent/login` | POST | `1002 NoPermissionError` | 凭证错（非拦截） |
| `conversation/list` | POST `{userID}` | `1001 user id must begin with agent id` | HasPrefix 墙 |
| `conversation/count` | POST | 同上 | 同上 |
| `quick_replies/position/list` | POST | `1502 TokenInvalidError invalid user id` | 需 agent token |
| `reply_template/groups/get` | POST | `1002 ownerUserID, =MISSING` | 需 agent |
| `organization/*` | POST | `404 page not found`（18B） | 不在这层 |
| `marketing/*` | POST | `404 page not found` | 不在这层 |
| `user/find/full`、`user/search/full` | POST | `404 page not found` | 在 `/api/*`，不在 `customer-api` |
| `user/login`、`admin/list`、`config/get` | POST | `404 page not found` | 不存在 |

两个入口的响应字节级一致（`cvsqxemu.nzxwqk.com/customer-api/*` vs `<random>.<brand>/customer-api/*`）
→ **同一后端双入口**，不用当两个系统分别打。

## 18 租户（`positionName` = 品牌）

```
default    內部測試      kk-kf   可酷          ztkf    智天        zckf    中慈
szkf       神州          zgmkf   中国梦        hqkf    环球        mckf    民藏
njkf       农界          ymkf    悦目          zhzgkf  智慧中国    htkf    宏图
a05a87c8-bf6f-4983-a417-17179b9be6f2  云联（UUID 形态的租户 id）
ylkf       云联客服      cxkf    慈心          yjkf    云济
jykf       建元          hfkf    汇付天下
```

字段：`{positionID, positionName, status, createTime}`。只有部分 positionID 能注册访客——
实测该部署下 `zgmkf` / `default` 可注册，其余盘口在别的实例上（同接口回 `position not found`）。
**别把「本实例 position 不全」当成「租户表不全」**，租户表本身是完整的。

## 17 坐席（`agent/list`）

字段：`{userID, name, nickname, faceURL, positionID, status, createTime,
maxProcessing, enable, serviceStartTime, serviceEndTime}`

```
agent_4169312775  內部測試坐席      default  1
agent_9600180118  可酷音乐在线客服  kk-kf    3
agent_2991180090  可酷音乐在线客服  kk-kf    2
agent_3971220302  可酷音乐在线客服  kk-kf    1
agent_4428102569  客服1             ztkf     1
agent_6586285822  客服2             ztkf     1
agent_3972726058  青黛              zckf     1
agent_2055641104  新质神州客服1号   szkf     1
agent_6161526545  梦梦              zgmkf    1   ← 目标盘
agent_5941991911  丹妮              hqkf     0
agent_6993911787  客服666           cxkf     1
agent_5972343290  云济会客服        yjkf     0
agent_5149596240  建元客服          jykf     0
agent_1109184186  汇付天下客服      hfkf     0
agent_9793656117  客服01            ylkf     3
agent_8747047256  客服02            ylkf     1
agent_8214095640  汇付天下客服      hfkf     1
```

`name` 才是登录名（可重复），`nickname` 是显示名。`status` 1=在线 0=离线 2/3=异常态。

## 欢迎语原始报文（每租户两条系统消息）

`POST /api/msg/search_msg {userID, conversationID, pageNumber:1, showNumber:10}`：

```json
{"chatLog":{"sendID":"chatbot_1698341236","recvID":"customer_x","groupID":"customer_x",
 "senderNickname":"客服助手","groupName":"wiseengage","sessionType":3,"msgFrom":200,
 "contentType":101,"content":"{\"data\":\"{\\\"customType\\\":1001,...\\\"html\\\":\\\"<p>客服工作时间...\\\"}\"}"}}
```

- `contentType 101` = 纯文本；`110` = 自定义（`customType:1001`，再解一层才有 `html`/`text`/`type:13`）。
- 实测带品牌名/下载链的样本：
  - `kk-kf` 欢迎语 html 里直接给 `https://<oss>.<domain>/KuwoCha.bin`（APK，52MB）
  - `ymkf` 欢迎语文本：`您好，凯雷TMT在线客服，有什么可以帮助您的？` ← 品牌名
  - `szkf` 是排队提示；`cxkf` 是「请回复对应数字」菜单；其余是通用问候
- 转接消息（`sendID: imAdmin`，`msgFrom:200`）：
  ```json
  {"customType":1001,"data":{"data":{"fromAgentID":"chatbot_1450323233",
   "toAgentID":"agent_6161526545"},"text":"Transferring you to another agent, please wait...","type":10}}
  ```
  实测能拿到的 toAgentID：`ztkf→agent_6586285822`、`szkf→agent_2055641104`、
  `cxkf→agent_6993911787`、`ylkf→agent_8747047256`、`default→agent_4169312775`。

## `chat.<brand>` 三套 URL 的 bundle 定位

客服工作台 `assets/index-*.js`（1.4MB）里：

```js
Ts=()=>Eo("wsUrl","wss://chat.<brand>/msg_gateway","ws")
Ns=()=>Eo("apiUrl","https://chat.<brand>/api","api")
nm=()=>Eo("chatUrl","https://chat.<brand>/chat","chat")
```

`Eo(key, default, ns)` 优先读 `localStorage[key]` —— 客户端配置可被覆盖（XSS/本地访问后可导流）。

登录组件单独 chunk（实测 `index-ff312bc2.js` + `login-b59bb934.js`），后者才是契约所在：

```js
const o = ["localhost","127.0.0.1"].includes(location.hostname)
        ? "http://127.0.0.1:18001" : `${location.origin}/customer-api`;
await p.post(`${o}/agent/login`, {...t, platformID:5},
             {timeout:15000, headers:{operationID: d(), "Content-Type":"application/json"}});
// t = {account, password: md5(明文)}
if (data?.errCode === 1002) throw new Error("账号或密码错误，或坐席已停用");
```

其它从同一 chunk 拿到的：`/account/code/send`、`/account/system_config/get`、`/account/captcha/get`、
`/account/code/verify`、`/account/register`、`/account/password/reset`、`/account/password/change`，
以及 `/client_config/get`（`{invitationCode}` → `config.registerQuestions`，动态注册问卷）。
`operationID` 由 `crypto.randomUUID()` 生成，但服务端不校验格式（`op1` 也过）。

## 坐席头像的 302 链路

```
GET http://<随机子域>.<brand>/object/agent_6161526545/1793599133162jpg
→ 302 Location: /customer-agent/#/login?agent=1
GET /c/<...>/  (目录形态)
→ 1004 RecordNotFoundError | -> client.GrpcClientErrorConvert.func1()
   /data/jenkins/kefu/cache/gopath/pkg/mod/github.com/openimsdk/tools@v0.0.50-alpha.103/mw/grpc/client/error.go:54
   ... third.(*thirdClient).AccessURL() /data/jenkins/kefu/src/open-im-server-enterprise/pkg/protocol/third/third_grpc.pb.go:135
   → api.(*ThirdApi).ObjectRedirect() /data/jenkins/kefu/src...
```

源码路径本身就证明是 **open-im-server-enterprise**，不是社区版。

## 失败/误判记录（避免重走）

- 看到 `1002 no permission` 就判「需内网」并写进案卷 —— **错**。前端源码自己把它翻译成
  「账号或密码错误，或坐席已停用」，是凭证层。
- 拿 `agent_6161526545` 当 `account` 试登录 —— 它是 IM userID，不是登录名；`name` 才是。
- 试 `agent/info` 时反复换参数名（`userID`/`agentUserID`/`ownerUserID`）——返回的 ArgsError 在
  换名字，说明服务端只认其中一种，应该先读 bundle 确认调用方式，而不是穷举。
- 猜 `{positionID}.<brand>` 子域 17 个全 NXDOMAIN —— 租户不走子域区分。
- clone `OpenKF` 找 `customer-api` handler —— 社区版没有，白费。
- 7 个坐席名 × 7 个弱口令（`123456/888888/111111/520520/abc123/admin123/123456789`，md5 后传）
  全灭 —— 定向一轮不中就换面，别升级成字典。
