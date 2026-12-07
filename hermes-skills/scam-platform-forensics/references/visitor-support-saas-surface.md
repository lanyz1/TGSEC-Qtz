# 访客端客服 SaaS 的攻击面（wblchat 类）

诈骗平台普遍不自建客服，而是买一套多租户客服 SaaS。访客端（嵌在诈骗站里的聊天窗口）往往是整套系统里唯一不需要凭据的入口。

## 入口从哪来

1. 诈骗站主 API 的 `GET /api/admin/public-config`（常无鉴权）→ `cs_web_url`
2. 或页面右下角客服 iframe 的 src

形如：`https://visitor.<saas-domain>/c/kf_<22字符>`。`kf_xxx` 是 project_key，写死在前端，改不了也称不出。

## 访客端完整契约

```
POST /api/chat/init
{"project_key":"kf_<22>", "visitor_uid":"anon_<32hex>", "source":2, "referer":"", "lang":"zh"}
```

响应（关键字段）：

```json
{"service_online": false,
 "conversation": {"id": 4516, "status": 4,
   "agent": {"id": 72, "name": "<客服名>", "avatar": "/storage/avatars/<hash>.jpg"}},
 "visitor_token": "vt_<64hex>",
 "visitor": {"id": 2823, "visitor_uid": "anon_<32hex>", "is_blocked": false},
 "project": {"id": 18, "name": "<租户内部名>",
   "welcome_message": "<客服名> \n工作时间 上午8:00到晚上21:00"},
 "default_agent": {"name": "<客服名>"}}
```

之后的调用一律 `Authorization: Bearer vt_...`：

```
POST /api/chat/heartbeat
GET  /api/chat/conversations/{id}
GET  /api/chat/conversations/{id}/messages?per_page=30
POST /api/chat/conversations/{id}/messages   {"type":1,"content":"..."}
POST /api/chat/upload                        multipart file → /storage/chat/{merchant_id}/{date}/{hash}.ext
POST /api/broadcasting/auth                  {socket_id, channel_name}
```

`type` 必填，缺了报 422 `type 不能为空`；文本用 `1`。

## 从响应里能读出的情报

| 字段 | 价值 |
|---|---|
| `visitor.id` | 该商户累计访客数（真实受害者咨询量） |
| `conversation.id` | 全实例累计会话数（多租户合计） |
| `merchant_id` / `project_id` | 租户标识，说明这是 SaaS 的第几个客户 |
| `project.name` | 租户内部代号（常比对外品牌更露骨） |
| `welcome_message` | **客服上下班时间** —— 决定什么时候去钓话术 |
| `agent.avatar` | 客服头像，可直接匿名下载，用于取证 |

## 边界（都验过，别重复撞）

- 会话明细 / 消息列表 / 广播授权全部按 visitor 归属校验，换 id 一律 `数据不存在或已被删除` 或 403。
- 复用旧 `visitor_uid` 重新 init 拿到的是**新会话**，拿不回旧会话。
- `project_key` 不可枚举，错误 key 返回「项目不存在或已关闭」。
- `uid` / `name` / `email` 参数可任意伪造，但只影响聊天窗口显示名，不产生越权。
- `/storage/chat/{merchant}/` 目录列表 403；文件名 32hex 随机，不可枚举。
- 搜不出 `/api/visitor/*`、`/api/merchant/auth/*` 这类路径——不存在的路由统一返回「非法操作」，别把这个当「存在但拒绝」。
- 发咨询消息后可能被风控拉黑（后续请求 403 `非法操作`），换 IP 重新 init 即可拿新访客。

## 消息列表是**倒序**的

`GET /conversations/{id}/messages` 返回的数组第一条是**最新**的。Python 里 `lst[-6:]` 取到的是最早那几条，看起来像「客服一直没回」，实际上新回复在 `lst[:6]`。按 `id` 排序后再读，别靠切片位置判断谁说了什么。

## 抓住 token 后立刻改用脚本直驱

浏览器每重连一次就换一个 `anon_*` 访客身份，页面驱动会不断丢会话。拿到 `vt_...` + `conversation_id` 之后，全部读写改走 python/curl：轮询新消息、发消息、接上下文都稳。浏览器只在「需要重新 init 拿 token」时用一次。

## 向客服要授权码：她给的第一串大概率不是这个平台的

比「能不能骗到码」更重要的是**骗到码之后立刻验**：

1. 由头用「有支付意愿但没账号，注册要授权码」，比「我是谁介绍来的」有效得多。
2. 拿到码立刻打真实注册接口。**把接口的原始报错原样回给她**（如 `Invalid authorization code`），不要自己转述成「不行」——原话能让她判断是填错位置还是会去问上级。
3. 同一团伙常有多条业务线，客服给的码属于另一条线，在目标平台上必然无效。**这不算失败，是情报**：两条线的码系独立，要找分管那条线的人。
4. 顺带把她给的每一个码都记进案卷——码本身能反查推荐关系。

## 拿全量聊天记录的现实路径

访客端拿不到别人的会话。要全量只有两条：

1. **客服/管理端登录**（`admin.<saas-domain>`）。这类系统的默认口令可能极弱（`123456`），撞上「密码对但账号已被禁用」就是密码策略的实证，说明其他账号也在用弱口令，值得按用户名维度再试。
2. **钓鱼**：用自己的访客号在客服在线时段发咨询，把整套话术一句句抄下来当证据。客服通常按「先给小甜头 → 要求报备 → 加钱解锁提现」推进，这些原话比任何后台截图都有说服力。

## CDP：抓「首次请求」必须提前注入

访客端创建 visitor 的 `POST /api/chat/init` 发生在页面加载最早期。页面加载完再 `js()` 注入拦截器会完全错过它。

```python
src = """(() => {
  window.__reqs = [];
  const of = window.fetch;
  window.fetch = function(...a){
    try { window.__reqs.push({t:'fetch',u:(a[0]&&a[0].url)||String(a[0]),m:(a[1]&&a[1].method)||'GET',b:(a[1]&&a[1].body)||null}) } catch(e){}
    return of.apply(this,a);
  };
  const oo = XMLHttpRequest.prototype.open, os = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.open = function(m,u){ this.__m=m; this.__u=String(u); return oo.apply(this,arguments) };
  XMLHttpRequest.prototype.send = function(b){
    try { window.__reqs.push({t:'xhr',u:this.__u,m:this.__m,b:b?String(b).slice(0,300):null}) } catch(e){}
    return os.apply(this,arguments);
  };
})()"""
cdp('Page.addScriptToEvaluateOnNewDocument', source=src)   # 先注册
# 清 localStorage 再重载，才会触发一次全新的 init
goto_url(url); wait_for_load()
js("localStorage.clear(); sessionStorage.clear(); 'cleared'")
goto_url(url); wait_for_load()
```

`localStorage` 里会留下 `wblchat_token_kf_<project_key>` 和 `wblchat_uid_kf_<project_key>`，token 就是 `vt_...`，明文可读。

## 前端 chunk 命名会骗人

Vite 打包的站点里，业务逻辑经常不在名字最像的那个文件里。`i18n-CN-*.js` 可能是 1.5MB 的纯文案包（没有 API），真正的调用散在 `ChatPage-*.js` 里，且只有 Pusher/laravel-echo 的框架路径。**不要在 chunk 名字上做假设，按 `fetch(` / `XMLHttpRequest` / `broadcasting/auth` 这些关键字搜，或者直接上 CDP 抓真实流量。** 抓一次网络比读十个 chunk 快。

## 同族识别

- `broadcaster === 'reverb'` + `authEndpoint: /broadcasting/auth` → Laravel + Reverb 自建 WS，不是 Pusher 云服务。
- WebSocket 频道名形如 `private-conversation.<id>` / `private-visitor.<visitor_id>`；授权接口对别人的频道返回 403 是正常的归属校验。
