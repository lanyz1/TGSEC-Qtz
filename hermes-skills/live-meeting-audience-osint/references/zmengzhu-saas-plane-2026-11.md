# zmengzhu SaaS 控制面 & 国经盘实测记录（2026-11）

本文件记录 2026-11 「国民经济发展服务平台」（`gm.474521.com` / 后端 `gmjj.aubrzn.com`）一役中，**直播 SaaS 侧**暴露的面，以及目标站自身的防护矩阵。后者是负面结果清单——用来快速判断同类盘的防护等级，省掉重复试错。

---

## 1. `pageInfo.service` 完整配置块

从直播页 HTML（`https://<租户>.ruizaiyun.com/play/<ticketId>?...`，40KB+）里直接抽出。不是严格 JSON（key 不带引号），用字段级正则抓：

```python
m = re.search(r'"service"\s*:\s*\{([^}]{0,800})\}', html)
```

实测值：

| key | 值 | 用途 |
|---|---|---|
| `www` | https://www.zmengzhu.com | 官网 |
| `mobile` | https://m.zmengzhu.com | 移动端 |
| `user` | https://nu.zmengzhu.com | **用户中心 / 统一登录** |
| `business` | https://b.zmengzhu.com | **商家端（运营方管理直播间）** |
| `admin` | https://mz.zmengzhu.com | **运营管理平台（平台级后台）** |
| `pay` | https://pay.zmengzhu.com | 支付 |
| `chat_api` | https://chat11-api.zmengzhu.com | 历史消息 API（免鉴权） |
| `statics` | https://s1.rz-y.cn/web | 静态资源 |
| `img_url` | https://s1.rz-y.cn | 图片 |
| `pick_up` | https://uc.amza.citv.cn | 第三方跳板 |

## 2. 租户三层 ID（`smb.*` 路径）

直播页里出现：

```
https://chat01.zmengzhu.com/lp/smb.46665606_1/smb.u40214695/smb.c5018113
```

拆解：

| 段 | 含义 |
|---|---|
| `smb.46665606_1` | 平台/租户 ID（`_1` 后缀疑似分区或线路号） |
| `smb.u40214695` | **运营方 uid** —— 这个盘在 zmengzhu 上的租户主体 |
| `smb.c5018113` | 频道 ID —— 对应「国民经济发展官方会议频道」 |

同一个频道 ID 会和直播页 `channelInfo.id` 对上（实测两边都是 `5018113`），可以据此确认「某个 room 属于哪个租户」。

**用途**：拿到 `u<运营方uid>` 后，SaaS 侧的越权测试就有明确目标——用自己租户的会话去读 `u40214695` 的数据。

## 3. 商家端 / 管理端入口探测

| 请求 | 结果 |
|---|---|
| `GET b.zmengzhu.com/` | 200，2159B，商家端落地页 |
| `GET b.zmengzhu.com/login` | 302 → `https://nu.zmengzhu.com`（统一登录，不独立） |
| `GET b.zmengzhu.com/index` | 302 → 同上 |
| `GET mz.zmengzhu.com/` | 200，0B |
| `GET mz.zmengzhu.com/login` | 302 → `/admin/login/index` |
| `GET mz.zmengzhu.com/admin/login/index` | 200，6367B，**运营管理平台登录页**（用户名 + 密码 + 验证码，`/admin/login/cap` 出验证码） |
| `GET pay.zmengzhu.com/` | 404 |

结论：商家端与用户中心共用 `nu.zmengzhu.com` 登录态；平台级后台在 `mz.zmengzhu.com/admin/`，独立登录 + 验证码。

## 4. `nu.zmengzhu.com/user/info` —— 存在但未登录不可用

```
GET https://nu.zmengzhu.com/user/info?uid=<任意值>
→ 200 {"code":406,"msg":"用户uid错误","data":{}}
```

试过的 uid 取值，全部 406：

- 聊天消息顶层 `user_id`（数字，如 `2605613`）
- `content.unique_id`（`T2802858742` 格式）
- 直播页 URL 里的 `i=` 参数（8 位）
- 直播页 `channel_uid`

**返回 406 而不是 401/403，说明它先校验 uid 格式/归属，不是先校验登录**——但从结果看仍然只认「登录态里那个 uid」，拿外部 ID 拼不出来。**别在这条上继续耗**。

## 5. 目标站防护矩阵（负面结果，用于快速评级）

`gmjj.aubrzn.com` 是 ThinkPHP 5.1+（不是 Laravel：`/_ignition/health-check`、`/telescope`、`/horizon` 全 404；`dd()` + `Sfdump` 是 TP5.1 自带 Symfony VarDumper）。

**WAF 指纹（先判型再试 payload，省一轮）**：403 页面 1200 字节，标题「网站防火墙」，绿色标题栏 CSS，`</body>` 后带版本注释 `<!--9.8.9 2026-07-22  -->` = **宝塔 WAF 9.8.9**。同类站先 `grep -o '<!--[0-9.]* [0-9-]*'` 看一眼注释；确认是宝塔后直接知道它的匹配习惯：`think\`、`invokefunction` **大小写不敏感**（`ThInK\ApP/InVoKeFuNcTiOn` 照样 403），而 `_method`/`__construct` 只匹配小写（大写 `_METHOD` 会返回 404 而非 502，说明绕过了规则但框架也不认）。

18 个面实测结果：

| 面 | 做法 | 结果 |
|---|---|---|
| 会员 API | 88 个接口全量（含 wgt 1.35 新包） | 全部 self-scoped，11 个 IDOR 参数名全被忽略 |
| 管理端路径 | 20 变体 × GET+POST | 全 404 |
| 管理子域 | 57 个 + 430 组合 | 全泛解析到同一套客服壳 |
| 源站端口 | 3 台全端口 | 只开 80/443/8080/8443；3306/6379/27017 closed |
| TP5.0 RCE | `invokefunction` 9 变体 | 403 |
| TP5.1 RCE | `Request/input`、`Container`、pathinfo、大小写混合 | 403（`think\` 与 `invokefunction` **大小写不敏感匹配**） |
| Laravel RCE | `/_ignition/*`、`/telescope`、`/horizon` | 404（不是 Laravel） |
| SQLi（业务） | `articleDetail?id=10+1` / `11-1` | `intval()` 强转，算术不成立 |
| SQLi（登录） | 单引号 / `\|\|` / `#` / `union` / `xor` | 单引号被转义；`or`/`and`/`union` 被 WAF 403 |
| OSS | STS 凭证 + 7 endpoint | 只写不读，全 `AccessDenied` |
| 源码/目录 | `/runtime/` 13 种混淆、`/vendor/` | 403 deny all；`.php` 返回 18 字节占位 `tg with me jimguys` |
| wgt 热更新 | `gmjj_update.php` POST → 30MB 包，118 JS | 88 个接口，无管理接口 |
| 支付前端 | `gmpay.skinsplayer.com` | 同一后端，非独立支付系统 |
| 批量赋值 | `setUserInfo` 注入 userid/uid/grade/credit/is_verified… | 全 `code 400/28` 失败，只认 `header` |
| 证书透明日志 | `crt.sh` 查 5 个域 | 共 11 个子域，2 个已废弃（`gmapi.znxenp.com` 502、`m.kaqkxi.com` DNS 不通） |
| `backData` | 完整 4429 字节 | 只有业务参数，无密钥/无数据库配置 |
| 验证码 | `verify_type: blockPuzzle` | 注册/登录都有拼图，批量操作受限 |
| 直播观众库 | 房间号扫描 ±63 万 | 10,436 个真号，仅 5.5% 是本站会员 |

**评级结论**：这套盘防护在同类里属于偏强——宝塔 WAF 覆盖全部已知 TP RCE 关键词、接口全按 session 过滤、查询参数化、注册登录带拼图、管理端不在公网、数据库不对外。遇到同类栈（TP5.1 + 宝塔 + self-scoped API）时，正面渗透到上表几项就可以停手转 SaaS 侧。

## 6. 目标站侧的接入链（可复用）

见 SKILL.md §1.5。核心是：会员 token → `/appai/live/gotothelivebroadcastroom` → zmengzhu OAuth → `mzcallback` → **再跟一次 302** → `ruizaiyun.com/play/<ticket>`。

## 7. 附属：wgt 热更新接口（拿最新前端包）

```
POST https://112.121.188.180/network/gmjj_update.php
{"appid":"H56D09F03","version":"1.33"}
→ {"code":1,"url":"https://renewcdN.xxx/gmwgts/gmjj-1.35.wgt","version":"1.35"}
```

GET 同一接口只回「当前已是最新版本」，**必须 POST 并带上比线上低的 version 才会给下载地址**。拿到 wgt 解压即得最新前端（比 APK 里的新），是补接口清单的最快路径。同类盘只要能从 APK 里 grep 到 `*_update.php`、`*_network.php` 就能复用。

**wgt 与 APK 的接口差异要单独 diff**：国经盘 wgt 1.35（30MB，118 JS）比 APK 1.31 多出 4 个接口——`/appai/taran/getNationalDebtReliefList`、`getGmfzjWalletList`、`getHarvestSquareWalletList`、`/appai/system/noticeList`。解包后先 `grep -rhoE '"/appai/[a-zA-Z0-9_/]+"'` 出全量路径，再和 APK 的清单做差集，新增的往往就是最近上线、还没被扫过的面。

## 8. 商家端 API 网关：1423 个接口全在，但被 sign 锁死（2026-11-09）

**这是 SaaS 侧唯一真正通往「这个盘所有观众」的入口，也是本役最后一堵墙。**

### 8.1 拿 bundle

商家端 `b.zmengzhu.com` 是 SPA，主 bundle：

```
https://s1.rz-y.cn/business/spa/js/app.952a14ca.js    # 992KB
https://s1.rz-y.cn/business/spa/js/vendor.cb46e49e.js # 2.6MB，是 antd 组件库，无签名逻辑
https://s1.rz-y.cn/business/spa/js/manifest.53ca485d.js
```

提路径：

```python
apis = sorted(set(re.findall(r'["\'](/[a-zA-Z0-9_]{2,20}(?:/[a-zA-Z0-9_]{2,30}){1,4})["\']', js)))
# → 1423 个
```

### 8.2 高价值接口（拿到 secret 后第一批打这些）

| 路径 | 用途 |
|---|---|
| `/home/Channeluser/list` | **频道用户列表——直播间观众本体** |
| `/home/Dealer/batchExport` | 经销商批量导出 |
| `/home/Dealer/list` | 经销商列表 |
| `/home/audienceStatisticsInfo/:type/:publisher_uid` | 观众统计，路径直接带运营方 uid |
| `/home/Shoppingdata/orderRank` | 订单排行 |
| `/channel/channelList` | 频道列表 |
| `/home/SeckillJoin/getSeckillGoodsRightUser` | 秒杀中签用户 |

### 8.3 网关与鉴权链（错误信息本身就是探针）

```
GET https://b.zmengzhu.com/api/home/Channeluser/list
→ {"code":20001,"msg":"授权类型参数缺失，缺少appid"}

+ ?appid=<已知appid>
→ {"code":20001,"msg":"缺少签名字段sign"}

+ &sign=1
→ {"code":20001,"msg":"签名校验失败"}
```

要点：

- **前缀是 `/api`**，不是 `/home`。`b.zmengzhu.com/home/...` 全 302 跳登录，`/api/home/...` 才到网关。
- 三种 msg 是三级校验：`缺少appid` → `缺少sign` → `签名校验失败`。能走到第三级说明 appid 已通过，只差 secret。
- **`sign` 传空串或 `"0"` 会被当成「缺失」**，传任意非空串才是「校验失败」——判据要按 msg 区分，别看 HTTP 状态码（恒 200）。
- 传输用 GET query 或 POST JSON 都行，校验在网关层。

### 8.4 签名绕过已试尽的 14 种（全失败，别重跑）

```
md5(appid)                        md5(appid+appid)
md5(appid+timestamp)              md5(timestamp+appid)
md5(appid+"key")                  md5(appid+page+limit)
appid 明文                         sign[]=1 / sign[0]=1
sign=true                         sign=1&sign=2（重复参数）
sign=%00                          sign=0e123（PHP 0e 弱比较）
sign=* / sign=%20                 签名函数在 vendor.js 里也不存在
```

结论：secret 只存在于运营方浏览器登录后的会话里，前端 bundle 不含算法也不含密钥（提请求逻辑时要搜 `axios`/`request(`/`/api`，三者都 0 命中 = 逻辑在别的懒加载 chunk 或被完全内联混淆）。**没有商家账号就不要在这上面耗时间。**

### 8.5 平台级后台 `mz.zmengzhu.com`

```
GET  /admin/login/index   → 200，6367B，Metronic 模板，用户名+密码+验证码
GET  /admin/login/cap     → 出验证码图片（实测连接被拒/间歇性）
POST /admin/login/login   → 必须 form-urlencoded，不是 JSON！
                             {username, password: md5(明文), captcha}
                             回 {"code":...,"msg":"验证码错误"}
```

`login.js` 明确写 `password = $.md5(password)`，字段名就是 `username`。这是**盟主公司自己的运营后台**（能看到所有客户），不是目标盘的——即使进去也不等于拿到本盘数据，优先级排在商家端之后。

### 8.6 什么时候停

SaaS 侧摸到 8.3 那三级校验、确认拿不到 secret 后，就该收手。继续在盟主身上花时间的产出是「别家客户的数据」，不是用户点名要的那个盘。回主线的正确姿势是把这轮结论写进交付（「找到了 `/home/Channeluser/list` 这个直通观众表的接口，只差 app_secret」），而不是无限试探。

## 9. `chat01.zmengzhu.com/lp/smb.*` 长轮询通道：只有系统事件，没有用户（2026-11-09）

`smb.*` 那串路径不只是 ID 展示，本身就是一个**免鉴权长轮询端点**：

```
GET https://chat01.zmengzhu.com/lp/smb.<租户>_1/smb.u<运营方uid>/smb.c<频道id>
→ 200 {"id":2241,"channel":"smb.46665606_1","tag":44,"time":"...",
       "text":"%7B%22user_id%22%3A1%2C...%22user_name%22%3A%22system%22...%7D"}
```

`text` 是 URL 编码的 JSON，解码后：

```json
{"user_id":1,"account_id":1,"user_name":"system","role":"system",
 "event":"cmd","data":{"type":"*pvChange","online_num":8806,
 "anchor_online_num":8806,"value":60908053},"real_room":"smb.46665606"}
```

**它只发 `role:system` 的 `*pvChange` 事件，没有任何聊天内容、没有用户列表。** 每次请求返回下一条（`id` 自增），带上 `?id=` / `?last_id=` / `?since=` / `?after=` 等参数被忽略——行为一样。

路径后缀也**无差别**：`/chat` `/msg` `/message` `/user` `/users`、逐层截断到 `smb.<租户>_1`、换成 `smb.r<room>`，全部返回同一条系统事件。说明 r`oute` 只用来鉴权/定位租户，实际是「该租户全局消息流的 next」。

**但有情报价值**——这两个数只有这里能拿到：

```
online_num     = 8806        同时在线人数
value          = 60908053    累计 PV（6090 万）
```

⚠️ 关键解读：`userid` 最大值只有 39,959（≈4 万注册），**同时在线 8,806、累计 PV 6,090 万** —— 说明「4 万」是注册账号数，实际观众池远大于此。跟用户对账时，这个数是分母的锚，别拿注册数当受众规模。

## 10. 源站网络层：`*.r.zmengzhu.com` 是内网源站，只对白名单开放（2026-11-09）

商家端 API 的 CDN 是 `43.174.224.206 / 43.174.225.205`，但 `service` 配置里还有一对 **`r`（real）前缀**域名：

```
admin.r.zmengzhu.com → 59.110.7.174   （阿里云 ECS，非 CDN）
u.r.zmengzhu.com     → 59.110.7.174
```

实测（Host 头直连 + 60 个国内代理轮换）：

| 尝试 | 结果 |
|---|---|
| `http/https://59.110.7.174/` + `Host: admin.r.zmengzhu.com` | 全部 ConnectTimeout |
| 25 个通用代理轮询 | 仅 1 个「通」，但 `Server: Mikrotik HttpProxy`，`Location: http://10.239.0.1:4040` —— **是台 Mikrotik 路由器在劫持重定向到内网网关，不是真响应** |
| 60 个国内段代理 | 全部超时或 502 |

结论：源站挂在阿里云安全组白名单后面，只对 zmengzhu 自己的办公网/特定 IP 开放。302 落点 `10.239.0.1` 说明内网是 `10.239.0.x` 段。**从公网打不进去，别在源站 IP 上耗时间**；想走这条只能先有一台同网机器。

## 11. `/room/*` 全方法枚举：只有 `history/msg` 可用（2026-11-09）

在 `chat11-api.zmengzhu.com` 上把 `/room/` 下的常见方法全试了一遍——**17 个方法全部 404 `{"code":404,"msg":"请求的文件不存在"}`**：

```
/room/user/list      /room/users        /room/userlist    /room/online
/room/onlineuser     /room/user         /room/member/list /room/userList
/room/getUserList    /room/info         /room/detail      /room/stat
/room/statistics     /room/history/user /room/history/online
/room/rank           /room/like
```

**唯一能用的就是 `/room/history/msg`。** 想要观众名单只能从聊天记录里抽（昵称/正文），没有「房间用户列表」这种正规接口。这个负面结果可以省掉未来一轮枚举。

⚠️ **`pvChange` 里的 `room`（如 `46665606`）不是聊天 roomId。** 它是账号/主播 id（同一消息里 `real_room` 写作 `smb.46665606`）。直接拿去打 `/room/history/msg?room=46665606` 返回 `{"code":200,"data":[]}` —— 空的，不是接口坏。聊天 roomId 只能是直播页 `channelInfo.ticket_id`（19 位）。

## 12. `service` 表里剩下的边缘域名：全部已死，别重测（2026-11-09）

`pageInfo.service` 除了主站那批，还有几个很少被注意的 key，逐个测过：

| key | 域名 | 结果 |
|---|---|---|
| `pick_up` | `uc.amza.citv.cn` | DNS 不解析（gaierror），已注销 |
| `bjwww` | `bjmengzhu.com` | DNS 不解析，已注销 |
| `wechat_auth` | `oii.ns2.ymhui.com` | 解析到 `154.220.108.105`，只做微信回调，直接请求无响应 |
| `in_browser` | `top.whyqiao.cn` | 解析到 `123.56.131.19`；`/index.php` 返回 **61586B，与 `admin.zmengzhu.com` 同一张首页**（同一套站）；`/app/` 整个目录 nginx 403（`/app/login`、`/app/index`、POST、带参数等 6 种写法全 403） |

另一个常被误判的：**`<租户>.ruizaiyun.com` 与 zmengzhu 共用同一 CDN**（国经盘 `app9n7odo.ruizaiyun.com` 解析到 `43.174.224.206/43.174.225.205`，与 `b.zmengzhu.com` 完全一致），说明「睿在云」和「盟主」是同一套基础设施，不必当两家分别摸。该租户域下除 `/play/<ticketId>` 外全 404（`/`、`/api`、`/user`、`/admin`、`/status` 都试过），**只有一个播放页，没有 API 面**。

