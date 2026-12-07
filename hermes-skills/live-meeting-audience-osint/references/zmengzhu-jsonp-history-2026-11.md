# zmengzhu 历史消息：JSONP 才是真口（2026-11）

## 页内配置
- `pageInfo.service.chat_api` → `https://chat11-api.zmengzhu.com`（历史）
- `pageInfo.msgConf.msg_srv` / `pub_url` → `https://chat-api.zmengzhu.com/pub/index`（发消息）
- `msgConf.room` / `playInfo.ticket_id` / `channelInfo.ticket_id` → roomId
- `msg_token` / `jwt_key`：发消息用；**读历史不需要**
- **转义坑**：HTML 里常写成 `https:\/\/chat11-api.zmengzhu.com`。正则原样捕获 → URL 含反斜杠 → 历史全空。先 `html.replace('\\/', '/')` 再取 host。
- **双 host**：页内同时出现 `chat-api` 与 `chat11-api` 时，历史口在 **chat11-api**；`chat-api/room/history/msg` 常 `404 请求的文件不存在`。两个都试，404 换 host 不换 room。
- **pageInfo 非严格 JSON**（无引号 key）→ 字段级正则抽 `ticket_id`/`chat_api`，别 `json.loads` 整块。

## 前端真调用（liveSocket.js）
```js
utils.jsonp(pageInfo.service.chat_api + "/room/history/msg", "callback", {
  room: pageInfo.webinarInfo["ticket_id"],
  offset: (page-1) * limit,
  limit: limit,
})
```

## 探针
```bash
# 1) 还原转义后取 chat_api / room
# 2) JSONP（必带 callback + Referer=直播域）
curl -sk "https://chat11-api.zmengzhu.com/room/history/msg?room=ROOM&offset=0&limit=100&callback=cb" \
  -H "Referer: https://appXXXX.ruizaiyun.com/"
# → cb({"code":200,"data":[...]})
# limit 上限 100；offset 翻页直到 data=[]
```

## 廉政/清廉系实测（2026-11-06）
- `config.meeting_link` → `https://app1nmocg.ruizaiyun.com/play/46573265?i=39689152`（title 清廉中国全员会议）
- room=`46573265`；`chat11-api` JSONP 单场 **3000+** 条可拉
- 手机稀：3000 条抽 13 号 → 主站 `selectUser` 命中 6（pids 落 888 线）→ 再低 attempts 试密（`123456` 命中叶子）
- 昵称多为 `数字~姓名~姓名` / `游客\d+`；口号多，价值在昵称手机与团队前缀

## 下游
手机号喂主站 `selectUser`；用户要「全站注册库」时会议表本身不算交付（见 userdata-grab / invite-tree §9.5 口径）。
