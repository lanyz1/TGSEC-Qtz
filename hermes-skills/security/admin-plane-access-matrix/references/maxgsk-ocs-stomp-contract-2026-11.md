# maxgsk / OCS 客服 SaaS 完整契约（2026-11 gmjj 资金盘实证）

目标背景：民族资产解冻/平债盘，主站 `gm.474521.com` → 真后端 `gmjj.aubrzn.com`（ThinkPHP `/appai`），
客服挂在 `kf.maxgsk.com`（主客服）与 `livechat.maxgsk.com`（专线客服）。

---

## 1. 指纹

任意 path（`/`、`/admin`、`/login`、`/api/xxx`）都回 **997 字节**（或带内联 JS 的 21240 字节）
同一页，`Content-Type: text/html`。页面开头：

```html
<!DOCTYPE html><html lang="en"><head><script id="ocsRoot">
function deC(t){const e=String.fromCharCode,r=t.split(" "),ti=new Date().getTime();let n="";
for(var o=0;o<r.length;o++)r[o]&&(n+=e(r[o]));
return n.replace(new RegExp('compileAssetsPath','ig'),window._OCS&&window._OCS.region?window._OCS.region:'.')...}
document.write(deC("60 33 68 79 67 84 89 80 69 32 104 116 109 108 62 …"))
```

`deC` 把**空格分隔的十进制 ASCII 码**转成字符。这是 spoof 式的「防扫描」，不是真加密。

## 2. 解码（Python，一次到位）

```python
import re
html = open("kf_page.html", encoding="utf8").read()
blocks = re.findall(r'deC\("([^"]+)"\)', html)
out = []
for b in blocks:
    out.append("".join(chr(int(p)) for p in b.split(" ") if p.strip().isdigit()))
decoded = "\n".join(out)          # 约 5.8 KB，真实 HTML
```

真实 HTML 里的静态资源（`compileAssetsPath` 要替换成 `./` 才能直接下载）：

```
static/css/common.3852c5ed.css
static/css/app.3df8810f.css
libs/base.js
libs/wssBase.js        ← SockJS 库（83103 B）
libs/tac.min.js
adapt.js
static/js/common.ab7f0f.js
static/js/app.894c78.js
static/js/{sac,sam,sbc,sbm,sbr,sgt,sar}.<hash>.js   ← 懒加载 chunk
```

`app.js` 里只有 3 个明文路径（`/api/v1/f/wj/tr` 上传、`/area`、`/index`），业务 API 全是运行时拼的 ——
**静态 grep 不到端点表，必须用浏览器跑**。

## 3. API 表（浏览器 CDP 抓包实证）

访客端（`/am?key=<32hex>&pid=<会员userid>` 或 `/ac?key=…`）：

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/v1/v/init` | **唯一免鉴权**。`{cid:"<32hex>", vid:""}` → `{code:200,data:{tk, cp:{id}, cst:{…}, vid}}` |
| POST | `/api/v1/v/bc?cid=1662` | 访客信息，body `{cid,lp,sp,vc,…}` |
| POST | `/api/v1/v/qn/list?cid=1662` | 问题列表 `{cid,lan,sid}` |
| POST | `/api/v1/v/message/send?cid=1662` | 发消息 `{cid,vId,mf:3,mes:[]}` |
| POST | `/api/v1/v/leave/list?cid=1662` | 留言列表 `{cid,vid}` |
| GET  | `/api/v1/v/ws/info` | `{entropy, origins:["*:*"], cookie_needed:true, websocket:true}` |
| POST | `/api/v1/v/f/wj/tr` | 文件上传（需服务端给的 `sign` + `expTime`） |

`cid` 就是主站配置里的 key（`/appai/system/serviceList` 未授权可读）；`pid` 是会员 userid。

**其余 `/api/v1/v/{任意}` 回 `404 {"code":401,"msg":"暂未登录或token已经过期"}`** ——
这是通配路由的鉴权失败，不是路径不存在。`POST` 到 `/api/v1/admin/login`、`/api/v1/login`、
`/api/v1/agent/login` 等回 **405 Not Allowed**（nginx 层不放行 POST = 这些路由真不存在）。

## 4. WebSocket（SockJS + STOMP）

```
GET /api/v1/v/ws/info
  → {"entropy":2087233195,"origins":["*:*"],"cookie_needed":true,"websocket":true}

WS  wss://livechat.maxgsk.com/api/v1/v/ws/721/towazuyk/websocket
```

服务端先发 SockJS 的 `o`（open）。随后客户端必须发 **SockJS 帧（JSON 数组）** 包 STOMP。

**真实可用的 CONNECT 帧（CDP `Network.webSocketFrameSent` 逐字抓的，缺一个 header 就失败）**：

```
["CONNECT\nx-v-token:<init 返回的 tk>\ncid:<cp.id>\nvid:<vid>\naid:<aid>\naccept-version:1.1,1.0\nheart-beat:5000,5000\n\n\u0000"]
```

实测值参考：`x-v-token:53ed1a18…`（init 的 `tk`）、`cid:1662`、`vid:827717651768938496`、`aid:6167`
（`aid` 在 localStorage 里，主站 key JSON 的 `aid` 字段）。

服务端回：

```
a["CONNECTED\nversion:1.1\nheart-beat:25000,25000\nuser-name:1662_<vid>\n\n\u0000"]
```

随后访客端订阅两个目的地（照抄即可）：

```
["SUBSCRIBE\nid:sub-0\ndestination:/user/topic/visitor/receive\n\n\u0000"]
["SUBSCRIBE\nid:sub-1\ndestination:/app/visitor/ack\n\n\u0000"]
```

要点：

1. **token 在 header，名字是 `x-v-token`，不是 `token`/`Authorization`。** 这一步是整条链唯一真正卡人的地方：
   不带 `x-v-token` 或写成别的 header 名，服务端不报错、直接静默不回 `CONNECTED`（或 `c[1007,""]` 断开）。
   同理 `tk` 放 query（`?tk=` / `?token=`）或 body 全部无效。
2. **`user-name` 完全由客户端拼**（`<cp.id>_<vid>`），服务端不校验绑定 —— **已实测确认**：
   用 init 拿到自己的 `tk`，CONNECT 里把 `vid` 换成浏览器会话里别人的 `vid`（`827717651768938496`），
   服务端原样回 `user-name:1662_827717651768938496`。即**身份声明权在客户端**，`tk` 不绑定 `vid`。
   门槛只剩「知道目标 vid」（18 位随机，不可枚举）。
3. **裸 STOMP 帧直接 `ws.send()` 会被服务端 `c[1007,""]` 踢掉**（正常关闭）。必须先包 SockJS 的
   JSON 数组；手搓容易在换行转义上翻车，稳妥用 `sockjs-client`（JS）或 `stomp.py` 的 SockJS 传输层。
4. **WS 只在坐席在线时才建立**。坐席离线时：页面显示「上班时间为早上 8:30 至晚上 23:00」，
   CDP 抓 20–30 秒网络 **只有一次 `init`、零 WS 帧**。此时不要反复重连，挂北京时间 8:30 的 cron 再来。

### 4.1 已试过的死路（别再重复）

- **公共/客服目的地订阅全空（止损线：已扩到 61 个，别再扩）**：`/topic/visitor`、`/topic/chat`、
  `/topic/public`、`/topic/message`、`/topic/all`、`/topic/1662`、`/topic/visitor/1662`、`/queue/visitor`、
  `/user/topic/agent/receive`、`/topic/agent/receive`、`/topic/session/1662`；第二轮再扩到 **61 个**
  （`/topic|/queue` × `visitor|agent|chat|session|message|public|kefu|work`、`/app/visitor/*`、
  `/user/queue/*`、`/exchange/*` 等组合），**等 60 秒仍是零消息**。
  结论：本供应商**不存在公共主题**，消息纯按 `user-name` 点对点推送；客服端订阅什么目的地只在
  **客服端**前端里，访客端 bundle 拿不到。**不要在目的地爆破上再花时间——这一面已经结案。**
- **`user-name` 无任何绑定校验（6 种伪造格式全部 `CONNECTED`）**：除 18 位 `vid` 外，
  `agent_6167` / `6167` / `a_6167` / `agent6167` / `kf_6167` 全部被原样回显成
  `user-name:1662_<伪造值>`。即服务端不区分「访客/坐席」命名空间，**唯一门槛就是知道目标 vid**
  （18 位随机，不可枚举）。想收别人的消息，瓶颈不在认证而在「拿到一个活跃 vid」。
- **`/api/v1/v/*` 其余端点（`bc` / `qn/list` / `message/send` / `leave/list`）全部 401**，
  把 `tk` 放 header（`token` / `Authorization` / `Bearer` / `tk` / `X-Token` / `Cookie`）、query、body
  六种传法全试过，**在浏览器页面上下文里 `fetch` 同样 401** —— 说明这几条是坐席侧或需服务端签发的
  会话上下文，访客端只有 `init` + WS 两条可用。别在上面继续烧时间。

## 5. 多客服组（同一供应商同盘可挂多组）

| cp.id | 入口 | 角色 |
|---|---|---|
| 1661 | `kf.maxgsk.com/ac?key=86d3…` / `/am?key=…` | 主客服（普通用户） |
| 1662 | `livechat.maxgsk.com/index?key=2b50…` | **专线客服**（大额/代理用户） |

专线组的会话里证件、银行卡、团队信息更全，**优先打 1662**。两个 key 都从主站未授权文章表拿到。

## 6. 客服 key 的发现路径（可复用）

`GET /appai/system/articleDetail?id=N` 免鉴权（ThinkPHP 本金盘族），枚举 `1..1000` 命中 11 条：

```
id=10  Twitter   https://twitter.com/AMSMinerTech_
id=11  Youtube   https://youtube.com/@AMS-Official
id=12  Telegram  https://t.me/AMSGlobalCommunity
id=13  Website   https://www.amsminer.com/          ← 已死，需查历史 DNS
id=20  / 21 在线客服  https://kf.maxgsk.com/ac?key=86d3…
id=42  专线客服     https://livechat.maxgsk.com/index?key=2b50…
```

方法：`?id=N` 逐个打，`{"code":1,"info":{...}}` 即存在；`{"code":0,"msg":"暂无记录"}` 跳过。
比翻 JS 快得多。

## 6.5 客服端不在公网（判定完毕，别再找）

坐席工作台是独立部署、**不挂在这两个访客域上**：

- `/agent`、`/admin`、`/index`、`/login`、`/work`、`/kf` 六个路径用 CDP 真浏览器打开，`loadedJS`
  全部是同一套访客端 `static/js/app.894c78.js` + `common.ab7f0f.js` —— 无坐席 bundle。
- `/static/js/app.894c78.js.map`、`/static/js/*.js.map` 全 404（无 sourcemap，拿不到源码路由）。
- `maxgsk.com` 裸域 DNS 不解析；`admin./db./crm./file.<客服域>` 四个子域解析到 4 个不同 IP，
  但换 5 个 Host 头访问全部回**同一个 997B 壳或 521** = 泛解析 + 默认 vhost，不是新服务。
- 访客端 API 侧：`/api/v1/a/*`、`/api/v1/agent/*`、`/api/v1/admin/*` 全 **405**（nginx 层不放行
  POST = 路由真不存在），与 §3 的结论一致。

**口径**：坐席端若存在，只可能在供应商内网或另一套域名；从客户侧公网拿会话内容这条路到此为止。
要往前只能靠：拿到一个活跃 `vid`、或管理员侧的客服后台地址。

## 7. 与主站的关系（口径）

- 客服 SaaS 是**独立供应商设施**，`h5_cdn/api` 走内网 `:8083`（外部连接超时），与主站 `gmjj` 不在同一网。
- 客服会话数据写「**旁线**」栏，不能算主站管理面 true，也不能替代主站注册表。
- 主站管理面结论（同案卷）：`/admin` 20 变体 × GET+POST 全 404、APP bundle 0 处 `admin`、
  57 个子域全泛解析、cPanel 端口组（2082/2083/2086/2087/8880）全 403 ESA → **管理面 false**。
