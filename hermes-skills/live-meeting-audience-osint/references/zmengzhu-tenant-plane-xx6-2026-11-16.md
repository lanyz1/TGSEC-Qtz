# 租户平面复测：xx6/relieves.org 53 场会议的实测（2026-11-16）

目标站只给出裸播放链接（`meeting` 接口），形如
`https://app1mzz08.ruizaiyun.com/play/<playid>?i=<uid>`，53 场。

## 0. 播放页 = 纯 SPA，没有 pageInfo

`GET /play/<playid>?i=<uid>` → **200，25,962 字节**，但：

- 没有 `var pageInfo`、没有 `ticket_id`、没有 `chat_api`；
- **连 `<playid>` 字面都不出现在 HTML 里**（数据全靠 JS 之后拉）。

⇒ §1 的「从 HTML 内联 pageInfo 抠 ticket_id」在这个租户上不成立（与本卡 §6 的 xx6 备注一致）。

## 1. 拿会话：用户面登录

```
POST https://u.zmengzhu.com/home/user/login
     phone=<目标站会员手机号>&password=123456&jump=&from=1
```

实测：30 个 xx6 会员手机号试 `123456` → **4 个登录成功（13%）**，拿 `Set-Cookie: MZSID=<sid>; login_auth=1`。
（同批号在 `app1mzz08.ruizaiyun.com/user/login` 上全部「手机号不存在」——**租户站与 u.zmengzhu.com 不是同一个账号库，只有后者能吃**。）

## 2. 租户主机上两个此前未记录的会话态接口

带 `Cookie: MZSID=<sid>; login_auth=1` + `Origin/Referer: https://app1mzz08.ruizaiyun.com`：

| 接口 | 结果 |
|---|---|
| `GET /p-business/wap/live/member_list?ticket_id=<playid>` | `{"code":200,"data":{"summary":{"total":0,"online":0,"offline":0,"total_amount":"0"},"list":[]}}`；**53 场全 0 行** |
| `GET /wap/channel/getWebinarInvitationsRank?ticket_id=<playid>` | `code:200`，**4 行/场**，字段 `uid`/`nickname`/`num`；53 场合并 **191 行** |
| `GET /p-b/web/livedata/getMyPlayData?ticket_id=<playid>` | `code:200`，回 `ticket_name`（会议标题）⇒ 证明 **`ticket_id` = URL 里的 `<playid>`** |
| `GET /wap/channel/getRank` | `406 频道ID不能为空` ⇒ 要的是 **`channelId`**，与 ticket_id 是两个 ID |

参数名坑：`ticketId` → `4005 参数错误`；`ticket_id` 才对（与商家端 `exportViewUserList` 同款）。

## 3. `/home/user/info` 再次证伪（不是 IDOR）

91 个不同的 uid 逐个请求，91 条全部 `code:200` 且字段肥（`phone`/`idcard`/`idcard_photos`/`register_ip`）：

```
distinct(uid)      = 1
distinct(phone)    = 1
distinct(nickname) = 1
```

⇒ 服务端**完全忽略 uid**，恒回登录者本人。判据：批量后先 `len(set(...))`，见 `pentest-finding-verification` §5.3。

## 4. 聊天历史：接口活、room 未中

```
GET https://chat11-api.zmengzhu.com/room/history/msg?room=<playid>&limit=100&offset=0
→ {"code":200,"data":[]}
```

`chat-api.zmengzhu.com` 同路径回 `{"code":404,"msg":"请求的文件不存在"}`。
**`room` ≠ `ticket_id`**：playid 能喂 `member_list`/`getWebinarInvitationsRank`，但喂 chat 恒空；room 是另一个 ID（大概率绑 `channelId`）。本卡 §6 的「API 活着但房间未中」判据在这里再中一次。

## 5. 产出：这条线的真实收成

- 191 条昵称里抠 `1[3-9]\d{9}` → **11 个手机号**；
- 拿这 11 个撞目标站 `check_phone` → **0 命中**。

⇒ 结论：**当目标站只给裸 play 链接、且该租户播放页无 pageInfo 时，zmengzhu 这条线对目标站会员扩张是零收益**。要么先解出票务/频道接口拿 `channelId`，要么走 §1.5 的 SSO 链（需要目标站提供 `live_broadcast_link` 一类带 appid/sign 的入口）。
