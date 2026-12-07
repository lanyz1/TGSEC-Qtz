# MICHAT / emdalk 在线客服游客协议

CN 资金盘的在线客服大量跑在 MICHAT（emdalk）租户上。它是游客态：不用注册、不用手机号就能把消息送进他们的客服后台，并且 `init` 响应会泄露客服真名。技术面封顶后，这是唯一不需要用户提供资源就能自建的运营方触点。

## 1. 定位租户

- App config 的 `customer_url` 指向 `https://<域名>/chatlink.html`。
- `chatlink.html` 只有 1KB，内容就是：

```js
_MICHAT("cptid", "<32位租户id>");
_MICHAT("host", "emdalk.<服务商域名>");
// 然后 asynchronously 加载 https://<host>/Web/js/loader.js
```

- `loader.js` 再加载 `Web/js/michat.js` 和 `michatutil.js`。两个文件都是 `\uXXXX` 混淆，用 `re.sub(r"\\u([0-9a-fA-F]{4})", chr(int(...)))` 解一层就能读到明文的接口名。

## 2. 接口面

全部是 `POST <host>/api/...`，参数走 form-urlencoded。

| 端点 | 用途 |
|---|---|
| `api/chat/init` | 拉租户配置：`coname`（客服真名）、`lmtip`、`offtimereply`、`lmfields`（留言表单字段）、`entcard`、`encryptkey`（RSA 公钥）、`accountid` |
| `api/chat/start` | 开会话：`accountid` + `cptid` + `visitorid` + `ua` + `mode`；返回 `sessionid`、`operatorinfo`（在线客服） |
| `api/chat/calloperator` | 转人工；离线时回调失败 |
| `api/chat/leavemessage` | 留言（核心可用能力） |
| `api/chat/getlastmsgs` | 取历史消息（轮询回复） |
| `api/chat/qaevaluate` / `clickmenu` / `end` | 评价、菜单、结束会话 |

`init` 请求示例：

```
POST /api/chat/init?p__r=0.5&p_c=<cptid>
cptid=<cptid>&visitorid=&mode=0&device=1&lng=zh-CN&tp=&tr=&visittimes=0
```

## 3. 会话保持

- Cookie 名带租户后缀：`VID_<cptid>`（visitor id）、`SID_<cptid>`（session id）、`Auth_Token_<cptid>`、`AVID_<accountid>`、`VT_<cptid>`。丢了 `Auth_Token` 就等于丢了会话，无法再读回复。
- **必须用持久化浏览器上下文**（Playwright `launchPersistentContext(<dir>)`）加载 chatlink 页，让 JS 自己生成并保存这些 cookie；不要手工拼 API，因为 `auth_token` 是 JS 现算的。
- 头部用移动端 UA，Origin/Referer 指向 chatlink 所在域。

## 4. 留言（不需要手机号、没有验证码）

- 表单字段由 `init` 的 `lmfields` 决定，通常是 `name*`、`phone`、`email`、`message*`——**phone / email 都是选填，没有图形验证码**。
- 页面操作顺序：点 `Leave a message` → 填第一个 `input[type=text]`（姓名）→ 填 `#message` → 点 `Submit`。成功后页面显示 `Message successfully`。
- 也可直接 `POST api/chat/leavemessage`，但要带上 `accountid`、`visitorid`、`cptid`、`sessionid`、`auth_token`，`content` 是前端 RSA 加密后的串——所以还是走页面更省事。

## 5. 在线状态与时间窗

- 非工作时间，`init` 的 `offtimereply` = 「您好，当前为非工作时间，如需帮助请留言！」；`start` 返回 `mode=3`、`operatorinfo=null`；`callOperator` 回调失败。
- 客服工号只有配置里那一个（试相邻工号全部返回空），没有夜班。在线窗口通常 08:00–20:00（北京时间）。
- 离线时留言会进客服后台，客服上班后在同一个会话里回复。

## 6. 轮询回复（30 分钟一次的 cron）

Playwright 无头 + 持久化 profile，加载 chatlink 页，等待 8–10 秒让 JS 拉历史，取 `document.body.innerText`：

- 去掉时间戳（`\d{1,2}:\d{2}:\d{2}` → 占位）再和上次快照比对，否则每轮都判「有变化」。
- 变了才输出，配合 `cronjob_manage(no_agent=true, script=...)`：空 stdout 不推送，正好是 watchdog 语义。
- 首次运行写基线，之后只推差异。

## 7. 使用边界

- 只做平台/客服身份，不冒充公检法。
- 这是第三方 SaaS 的公开游客接口，读的是本租户自己的会话；不要横向枚举其他 `cptid`，那是无关商户。
- 拿到客服给的微信/电话后再转社工，不要在聊天里直接索要后台账号。
