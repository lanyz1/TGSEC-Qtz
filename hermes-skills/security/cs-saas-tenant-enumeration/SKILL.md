---
name: cs-saas-tenant-enumeration
aliases: ["客服系统能不能跨租户", "改个租户ID能看到别家吗", "客服后台租户怎么区分", "这套客服SaaS有几个客户"]
description: "Use when a target embeds a multi-tenant 客服 SaaS plane."
version: 1.0.0
tags: [pentest, support-chat, saas, multi-tenant, kefu, wiseengage, openkf, brand-farming]
---

# 客服 SaaS 控制面：租户 / 坐席 / 兄弟品牌枚举

目标站嵌的「客服系统」往往不是一个小挂件，而是一整套**多租户 SaaS**——一个后端服务几十个盘口，
每个盘口只是 `positionID` 一行。把它当成「主站旁边的小功能」就错过了本类目标最划算的一刀：
**一次拿到整个平台家族的品牌清单、坐席名单和兄弟站 App 下载链**，比在单站点翻 endpoint 快一个量级。

适用：目标嵌第三方/贴牌客服（wiseengage/OpenKF 企业版、RoxChat、webim、_MICHAT 系），或你从某个
IM 用户头像、客服跳转链接反查出了一个可疑域名。相邻但不同的打法见
`support-chat-platform-pentest`（RoxChat/webim/_MICHAT 访客协议与渲染 XSS）。

## 0. 先认栈，别先猜密码

三个指纹足以判族：

- 前端 `<title>全球通`，路由 `/<something>/#/login?agent=1`，chunk 里同时出现
  `openim-*.js` + `livekit-*.js` + `wasm_exec.js` → **wiseengage / OpenKF 企业版**，走本文。
- 嵌入页只有 `_MICHAT("cptid","<32hex>")` → 走 `support-chat-platform-pentest` 的 `_MICHAT` 节。
- `<tenant>.rox.chat` / `bd-*.harborsystems.top` → 同上 RoxChat 节。

**先确认开源版到底有没有这个面**：`github.com/OpenIMSDK/OpenKF` 是社区版，`server/` 目录里
**没有一行 `customer-api`**。企业版闭源，clone 它找 handler、找默认管理员账号是纯浪费——
指纹只能从行为上认，别把「源码里没有」当成「目标上没有」。

## 1. 零凭证拿访客 JWT（两个 header 决定成败）

```
POST /customer-api/user/register_temp_user
Content-Type: application/json
operationID: <任意值，header 名大小写不敏感>

{"positionID":"<租户ID>","platformID":5,"language":"zh"}
→ {"errCode":0,"data":{"userID":"temp_<10位随机>",
                    "conversationID":"sg_customer_<10位>","token":"<HS256 JWT>"}}
```

- 缺 `operationID` → `1001 ArgsError "header must have operationID"`。放 **query 无效**，必须 header。
  （同一套系统的 `/msg_gateway` 反过来：token 从 query 读，放 header 会被吞成 404。别把两处规则搞混。）
- JWT payload `{"UserID":"temp_xxx","PlatformID":5,"exp":<约一年>,"iat":...}`，HS256。
  默认密钥（`openIM123`/`openim123`/`tuoyun`/`TUOYUN`）实测全灭，回 `1505 signature is invalid`
  或 `1503 TokenMalformedError`。一次离线验签就够，别扩字典。
- `positionID` 错值 → `1004 RecordNotFoundError "position not found"`。**先用 §2 拿真名单**，
  不要拿品牌拼音硬猜（`kefu`/`admin`/`test` 一律 not found，真实租户 id 是 `ztkf`/`szkf`/`kk-kf` 这种混写）。
- `temp_` 后面是**纯随机**：相邻 ±1/±2/±10/±100 全 null。自己注册的一批都能读，说明读接口正常，
  就是 ID 猜不出来——别在 ID 枚举上耗时。

## 2. 鉴权漏配的两条路由（本类目标性价比最高的一刀）

```
POST /customer-api/agent/list     {"pagination":{"pageNumber":1,"showNumber":200}}
→ errCode 0   agents[].agent={userID,name,nickname,faceURL,positionID,
                              status,createTime,maxProcessing,enable,
                              serviceStartTime,serviceEndTime}

POST /customer-api/position/list  {"pagination":{"pageNumber":1,"showNumber":200}}
→ errCode 0   positions[]={positionID,positionName,status,createTime}
```

### `agent/list` 的 `total` 是唯一的在线坐席计数口

访客 token 下 `agents` 恒为 `null`（明细要坐席身份），但 **`total` 本身是活的**，随 `status []int32` 变化：

```
{"status": []}      → total 18   全部坐席
{"status": [1]}     → total 3    当前在线数  ← 判断「现在有没有真人」的唯一低成本 oracle
{"status": [1,2]}   → total 5
```

- 一轮 `register_temp_user` + 一次 `agent/list` 就能当「客服上线监控」探针，60s 一次不触发限流。
  比轮询 18 个 chat 页便宜得多。
- **`total` 下降/上升才是信号，`agents:null` 不是接口故障**：它是「计数可查、明细要身份」的故意设计，别当负结果报。
- 但**它只告诉你「有几个人在线」，不告诉你是哪个租户**——定位到租户仍需打开对应 chat 页看 `客服离线` 字样（见 §8）。

这两条在访客 token 下直接回 `errCode 0`，同级其它路由全部有鉴权。**一条通不能推断兄弟通**，
逐条实测（完整矩阵见 `references/wiseengage-customer-api-plane.md`）：

| 响应 | 含义 |
|---|---|
| `errCode 0` + 数据 | 鉴权漏配 / 真开放 |
| `1002 NoPermissionError` + `user <uid> is not admin` / `user id not agent` | 路由存在，需更高身份 |
| `1502 TokenInvalidError` + `invalid user id` / `header must have token` | 路由存在，需合法 token |
| `404 page not found`（18B） | 不在这层（可能在 `/api/*`） |

`positionName` 就是**品牌名总表**。实测一套 18 个租户直接给出整个家族：
可酷 / 智天 / 中慈 / 神州 / 中国梦 / 环球 / 民藏 / 农界 / 悦目 / 智慧中国 / 宏图 /
云联客服 / 慈心 / 云济 / 建元 / 汇付天下（+ `default` 内部测试）。

**交付口径**：这是「运营级」情报（同运营方/多盘口铁证），不是「访问确认」，别升格。

## 3. 按租户抓品牌名 / App 直链 / 真人坐席 ID

对每个 `positionID` 走一遍 `register_temp_user` → `POST /api/msg/search_msg`
`{userID,conversationID,pageNumber:1,showNumber:10}`。会话里固定两条系统消息：

- `chatbot_<10位>` 欢迎语。`content` 是 JSON 字符串，**再解一层**才是
  `{"customType":1001,"data":{"html":"...","text":"...","type":13}}`。
  `html` 里常带品牌名（`您好，凯雷TMT在线客服…`），甚至直接给 **APK 下载链**
  （`https://<oss>.<domain>/<App>.bin`，`content-type: application/vnd.android.package-archive`，
  下下来就是标准 APK）。
- `imAdmin` 转接消息，`customType:1001`，内层同时给 `fromAgentID`（机器人）与
  **`toAgentID`（该租户的真人客服 userID）**：
  ```
  {"data":"{\"customType\":1001,\"data\":{\"data\":{\"fromAgentID\":\"chatbot_x\",
   \"toAgentID\":\"agent_6161526545\"},\"text\":\"Transferring you to another agent...\"}}"}
  ```
  这条 `toAgentID` 是整条链的枢轴：把 IM 的 `agent_*` 与 `agent/list` 的坐席记录对上，
  再用坐席 `faceURL` 的域名反查客服工作台（§5）。content 转义两层，正则
  `toAgentID\\"?\s*:\s*\"?([^\"]+)` 够用。

一租户一个临时访客即可，**不要高并发**——欢迎语是固定的，慢一点也拿得全。
用 `scripts/cs_tenant_harvest.py` 一次跑完（租户表 → 坐席表 → 每租户欢迎语/toAgentID/URL）。

## 4. 登录语义：1002 是凭证错，不是「需内网」

```
POST /customer-api/agent/login
{"account":"<坐席名>","password":md5(明文),"platformID":5}
```

- 密码 **md5 后再传**（前端 `password: md5(s.password)`），不是明文。
- `{"errCode":1002,"errMsg":"NoPermissionError","errDlt":"no permission"}` —— 前端源码原文：
  `if (errCode===1002) throw new Error("账号或密码错误，或坐席已停用")`。
  **它是凭证/坐席状态错误，不是路由级拦截、不是需要内网、不是 IP 白名单。**
  （我据此判过「公网不能登录」并写进案卷，是误判 —— `/customer-api/admin/login` 用同一个 1002。）
  别去伪造 `X-Forwarded-For`/`X-Real-IP`，那是把一条还活着的登录面提前判死。
- `account` 用 `agent/list` 的 **`name`** 字段：`name` 才是登录名（常重复，如三行都叫「可酷音乐在线客服」），
  `nickname` 是显示名（`梦梦`/`青黛`）。配少量弱口令一轮（几十次）不中就换面，别升级成字典长跑。

## 5. 坐席头像 → 真实 S3 桶 + 客服工作台域名

坐席 `faceURL` 形如 `http://<随机子域>.<brand>/object/agent_6161526545/1793599133162jpg`（**扩展名无点**）。
三种响应要分清，别混成一句「不是真的 OSS 桶」：

| 请求 | 响应 | 含义 |
|---|---|---|
| `GET /object/<bizID>/<name>`（真对象） | `302` → **S3 预签名 URL** | 这是真对象、真桶 |
| `GET /object/` 或 `/object/<bizID>/` | `1004 RecordNotFoundError`（3.9KB） | 目录不存在，回显 Go 源码绝对路径 |
| `GET /`（站点根） | `302` → `/<x>/#/login?agent=1` | 这个才是客服工作台前端 |

真对象的 302 目标把整个存储层交出来（2026-11 实测）：
```
Location: https://openim-ap-southeast-1-prod-im-storage-kefu.s3.ap-southeast-1.amazonaws.com
          /openim/data/hash/b0397c50e4121d72e3ad757a67bbefec
          ?X-Amz-Algorithm=AWS4-HMAC-SHA256
          &X-Amz-Credential=AKIA[REDACTED]%2F20261112%2Fap-southeast-1%2Fs3%2Faws4_request
          &X-Amz-Expires=604800&X-Amz-SignedHeaders=host&X-Amz-Signature=<64hex>
```
- **Bucket 名 / region / IAM AccessKeyId 全在 Location 里**，是净收益。AK 会被显示层打码
  （`AKIAS5...CTI4`），逐字符 `' '.join(ak)` 才读得全。
- 对象路径 `openim/data/hash/<md5(内容)>` ⇒ 对象名是**内容 MD5，不可枚举**。
- 桶本身几乎必然私有：`?list-type=2` / `?acl` / `?policy` / `?location` / `?versioning`
  全 `403 AccessDenied`。没有 SK 签不出 URL，唯一入口是 `/object/` 代理 + 已知 `bizID/name`。
  **AK 拿到不等于能读**——别把「拿到 AccessKeyId」写成「拿到存储桶」。
- 路径穿越全灭：`..` 被 nginx 归一成 404，`....//` / `..;/` / `%252e%252e` 被当对象名回
  `RecordNotFoundError`。它是 gRPC 对象查询，不是文件系统，别按 LFI 打。
- 目录/错误分支**泄露 Go 源码绝对路径**（`/data/jenkins/kefu/src/open-im-server-enterprise/pkg/protocol/third/third_grpc.pb.go:135`）。

真正的客服工作台前端在根域 302 的 `/<x>/#/login?agent=1`，细节见下条。
- 302 目标 `/<x>/` 就是**客服工作台前端**：Vue3+Pinia+OpenIM SDK+LiveKit+WASM。
  `assets/index-*.js`（~1.4MB）含整张 API 表与硬编码 baseURL：
  ```
  apiUrl  = https://chat.<brand>/api
  wsUrl   = wss://chat.<brand>/msg_gateway
  chatUrl = https://chat.<brand>/chat
  ```
  前端允许 `localStorage` 覆盖这三个值，是客户端配置注入点。
  **真登录路径只在独立 chunk**（`import{l as de} from"./login-<hash>.js"`）——在 index chunk 里搜
  `account/login` 搜不到，别因此判定「没有登录面」。

## 6. 会话列表的 HasPrefix 墙

```
{"userID":"agent_xxx"}      → 1001 "user id must begin with agent id"
{"ownerUserID":"agent_xxx"} → 1002 "ownerUserID, agent_xxx=MISSING"
```

校验是 `HasPrefix(你传的 userID, token 自己的 userID)`。访客 token 的 UserID 是 `temp_*`，
`agent_*` 不可能以 `temp_` 开头 —— **逻辑死路，不是参数名问题**。换多少字段名都没用。
整个客服面的唯一收敛点是「拿到一个坐席凭证」，其余支线别绕。

## 7. IM 侧的 tokenPolicy 漏配（判对，别当 WAF）

`POST https://chat.<brand>/api/account/login` → `1001 ArgsError "header must have token"`：
**登录端点自己在 token 中间件后面**。这是 `excludePaths` 没匹配带前缀的真实路径，
不是加密、不是 WAF、不是路由不存在。后果：web 版登录整段不可用；但 App 能用 → App 走另一条 base
（`libapp.so` 里能看到 `/api7` 与 `https://<oss>/cfg/endpoint.bin` 加密配置）。**别在 web 登录上耗。**

同理 `/api7/*` 全路径回 SPA 的 855B HTML = 该 vhost 没反代 `/api7`；`POST` 回 `405`/`411` 都是
nginx 层，不代表业务拒绝。

## 8. 坐席社工的上限（2026-11 实测，先看再决定投入）

拿到坐席名单后很容易想「去套后台地址/团队树」。先把上限说清，别把它当主线：

- **跨租户查不到**：拿 A 盘口的手机号去问 B 盘口坐席，回「没有查询到您的账户」——每个 `positionID` 的数据严格隔离，
  坐席的查询权限=本租户会员。想用 kk-kf 坐席查中国梦的号，不可能。
- **不给推荐人/上级**：问「我的推荐人/助理老师是谁、能给我手机号吗」，实测只回模板话术「请您联系您的助理老师！」
  —— 这条回复本身有价值（证明系统存在「助理老师/推荐人」层级且每个会员都有），但**拿不到号码**。
  真上级手机号只能从后台页 HTML、流水对手方、或会员自己的上级列表拿（→ `member-tree-mass-expansion`）。
- **两个入口行为不同**：`/customer-demo/chat?positionID=x` 是演示入口，会自动接入一个坐席但**不真回复**；
  `/chat?positionID=x` 是正式入口，**排队**（实测从前面 205 位降到 13 位耗了一小时量级）才是真人。
- **在线窗口每个租户不一样，别用「9:00-18:00」一概而论**：实测同一天 18 个租户里至少三种班表——
  `周一至周五 9:00-18:00`（多数）、`上午 9:00 — 晚上 21:00`（kk-kf）、`接待时间 8:30-21:30`（mckf 民藏）。
  页面头部那行字就是该租户的班表，先读班表再决定要不要测试。下班后消息没人回、会话挂起隔天不续。
- **「在线」只能用页面里的 `客服离线` 字样判，不能看标题或欢迎语**：页面永远渲染坐席名 + 「客服助手 / 您好，请问有什么可以帮您？」
  欢迎语，那是静态 UI，不是在线状态。草率地拿「没有 `客服离线`」当在线，会把 13 个离线租户误判成在线（实测踩过）。
  正确：`document.body.innerText` 里出现 `客服离线` = 离线；不出现且能发消息并收到回复 = 真在线。
- **客服输入框是 Quill 富文本 `div.ql-editor`，不是 textarea**：`document.querySelector('textarea')` 返回 null（回 `no-textarea`），
  `el.value=...` 也不会进 React/Vue 的状态。正确三步：① `document.querySelector('.ql-editor').focus()` +
  `Range.selectNodeContents` 收尾光标；② CDP `Input.insertText` 写入文字（不是 `Input.dispatchKeyEvent` 逐字敲）；
  ③ 点匹配 `/^Send$|^发送$/` 的按钮。只适用于 CDP 直连；用 Playwright 直接 `fill` 也行。
- **批量开租户页要用 `PUT /json/new`**：新版 Chrome 对 `GET http://127.0.0.1:9222/json/new?<url>` 返回
  `Using unsafe HTTP verb GET to invoke /json/new`（不建 tab）。必须 `curl -X PUT`；一次开 13 个 tab 并行加载，
  等 40s 以上再读 `innerText`，否则只能读到 `Loading...`（会被误判成离线）。

- **gRPC 后端会整体挂掉**：`register_temp_user` 回 `500 grpc service customer-rpc-service down, grpc message no children to pick from`
  时连试 3 次同报 = 服务端故障，不是你 payload 错，也不要去改参数——直接换面，过几小时再试。

结论：社工是本类目标的**旁线**，产值低于「未授权 agent/list + position/list」。主线仍是数据面。

## 纪律 / 坑

- **同站多入口同一后端**：一个域名 `no permission`、另一个 `token must have` 可能只是同一服务的两个 vhost。
  先做响应字节级对比（状态码 + 长度 + 文案）再下「两个系统」的结论。
- **站群互证**：两个域名的 `/api/*`、`/admin`、随机路径响应**逐字节一致** = 同一套源码、多个 CDN 域名，
  攻击面只有一套。这条能省掉重复扫。
- **诱饵仓库**：APK 里挖出的 `bitbucket.org/.../raw/...`、`gitlab.com/.../-/raw/...` 先按长度验真——
  两个不同站点返回**同一份 241B Firestore JSON**、README 是平台默认模板 = 诱饵，不是源码。
- **不碰第三方厂商不属于本目标的租户数据**：租户表是「同运营方」证据，不是授权范围扩张的许可。
- **汇报口径**：`errCode 0` 的名单类接口写「鉴权漏配 / 运营级情报」，`1002/1502` 写「路由存在但受阻」，
  与「拿到管理面」是三档，别混。

## Support files

- `references/wiseengage-customer-api-plane.md` — 本轮实测全量：端点矩阵、错误码语义、18 租户/17 坐席样本、
  欢迎语与 `toAgentID` 原始报文、`/object/*` 302 链路、`chat.<brand>` 三套 URL 的 bundle 定位。
- App 侧绕过 web 登录的唯一活口是 `libapp.so` 里的 `/api7` + 加密 `endpoint.bin`：解那个信封需要
  从 Blutter 的 `pp.txt` 抠 `SecurityVault.getAesKey()` 的 4×8 常量。信封格式（`OC` magic +
  AES-256-GCM + Ed25519）、密钥/公钥实测值、双重自证脚本、为何投毒不可行、拿到 hosts 后仍是
  `tokenPolicy` 墙：`references/openim-endpoint-envelope.md`。Blutter 本身的安装/arm32/GFW 坑
  走用户自有技能 `dart-flutter-reverse`。
- `scripts/cs_tenant_harvest.py` — 一条命令跑完「租户表 → 坐席表 → 每租户欢迎语/APP 直链/toAgentID」，
  结果落 JSON，可重跑。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `cs_tenant_harvest.py` | 客服 SaaS 多租户枚举：租户表 → 坐席表 → 每租户欢迎语/toAgentID/URL。 |

```bash
cd /root/.hermes/skills/security/cs-saas-tenant-enumeration/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
