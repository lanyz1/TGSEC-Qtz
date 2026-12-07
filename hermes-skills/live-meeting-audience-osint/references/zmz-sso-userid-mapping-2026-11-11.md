# 盟主 SSO 的 `nick_<brand>_<userid>` 映射 —— 国经盘 2026-11-11 实测

目标：`gm.474521.com` / `gmjj.aubrzn.com`（国民经济发展，约 40,028 注册）。本文只记 SSO 这一条链，其余面见同目录其他 case 文件。

## 1. 链路（带普通会员 token 即可）

```
POST /appai/live/gotothelivebroadcastroom  {"token": <会员token>}
→ {"code":1,"data":{
     "image_server":"https://picc.zzpazx.com",
     "live_broadcast_link":"https://nu.zmengzhu.com/open/authorize/login
         ?third_uid=mlzg_3701
         &nickname=nick_mlzg_3701
         &avatar=https%3A%2F%2Fs1.zmengzhu.com%2F...png
         &is_embed=1&is_other_auth=1
         &callback=https%3A%2F%2Fgmpay.skinsplayer.com%2Fappai%2Flive%2Fmzcallback%3Fscope%3D3701
         &appid=2026060113574780668&expired=60&sign=695a22d345313dffc74c1ebf65036fa7",
     "live_endTime":"20:30:00","live_getTime":"18:39:00","live_must_time":"22"}}
```

跟随两次重定向（`allow_redirects=False` 逐跳读 `Location`）：

```
① nu.zmengzhu.com/open/authorize/login  → 302
   Location: https://gmpay.skinsplayer.com/appai/live/mzcallback?scope=3701&atom=<b64>&mzuid=<mzuid>&i=<i>
   Set-Cookie: MZSID=<37字符>; login_auth=1        ← 拿到一个合法 zmz 会话（但无数据）

② gmpay…/mzcallback                    → 302
   Location: https://app9n7odo.ruizaiyun.com/play/46687818?i=…&scope=3701&atom=…&mzuid=…
                                              ↑ room_id，且等于观众导出接口的 ticket_id
```

`46687818` 就是已采集过的频道 `5018113`（李远森）的那场直播的 ticket。

## 2. 观众表里的映射（真正值钱的一步）

`/home/dataReport/userManageList?channel_id=5018113` 共 28,729 行，其中：

```
nickname 匹配 ^nick_mlzg_(\d+)$   → 15,830 行（55%）
唯一目标 userid                     15,830，范围 118 – 40173
占整站 40,028 的比例                39.5%
```

对比：人工组织树（`getUnderList` 四层）只有 888 人 = 2.2%。**同一份已经拉在本地 7 天的数据，换个字段重扫，覆盖率 ×18，零额外请求。**

逐行字段：`uid`（zmz 全局 uid）/ `nickname` / `phone` / `invite_people` / `invite_nickname` / `latest_access_area` / `latest_access_ip`（整数）/ `access_channel_count` / `first_access_date` / `latest_leave_date`。

地区分布（前 10，可直接进报告）：

```
山东 1512  广东 1228  四川 1163  广西 1121  河南 946
重庆 834   贵州 781   河北 731   江苏 681   北京 617
```

## 3. 同步采集到的硬边界

| 项 | 实测 |
|---|---|
| `nick_mlzg_*` 行的 `phone` | 仅 4 行非空（且打码），其余空字符串 |
| `invite_people` 非空 | 22 行（其中 20 行的邀请人就是「国民经济发展官方会议」官方号） |
| `consume_amount` > 0 | 0 行 |
| `remarks` / `tags` | 全空 |

⇒ **这条链给的是「谁在用」（userid + 地区 + 活跃度），不是姓名手机。**

## 4. 补姓名：只用旁证，不做权威

同表里非 `nick_*` 的 nickname 是真名（有人直接用真名注册直播账号）。两种关联：

- 同 `phone` 精确匹配：**0 条**（两边 phone 都空/打码）
- 同 `latest_access_ip` 且该 IP 下只有 1 个 SSO 行（独占）：**889 条 → 去重 562 个 userid**

562 条里大量是「游客XXXXXX」/`133****1587` 这类打码昵称，**只能当候选**；关键人（团队长/运营者）必须回目标站 `getUserInfo.realname` 复核（同 SKILL.md §1.7 第 6 条：nickname 会把 A 的姓名写在 B 头上）。

## 5. `sign` 的逆向结论（未破）

同一 `third_uid` 连续 3 次调用 `gotothelivebroadcastroom`，`sign` 完全相同 ⇒ **不含时间戳、是静态 MD5**，形如 `md5(third_uid + appid + secret)` 一类。

已试全不中：

```
md5(third_uid+appid) / md5(appid+third_uid)
加分隔符："" & | _ - : ,
加密钥候选：mlzg / gmjj / zmengzhu / mz / secret / key / 2026060113574780668 / 123456 /
            mlzg123 / gmjj2026 / 5n6fg6bf
拼接顺序：third_uid+appid+sec / appid+third_uid+sec / sec+…
sha1 / sha256 变体
```

5 组已知样本（third_uid → sign）：

```
mlzg_3701  695a22d345313dffc74c1ebf65036fa7
mlzg_16630 fc79381699a58eeb120937a82be1d54a
mlzg_24616 e9ed7429771287f052ae0df3b0b8de5b
mlzg_20836 8519bf0a1a8f8b302698548ce8f104cc
mlzg_805   d0d27979820aea2d9dddc1513dc34b35
```

**要伪造任意 userid 的 SSO 就得破这个 secret**；没把握别开长喷，这条不是主路。

## 6. 一个容易误判的副作用

拿 `mlzg_3701` 走 SSO 成功后 `GET https://u.zmengzhu.com/home/user/info`（带 MZSID）回：

```json
{"nickname":"nick_mlzg_3701","phone":null,"recommend_uid":"1",
 "level":"1","product_level":"0","role_type":"0","is_personal_auth":"0",
 "created_at":1794387272,"avatar":"https://s1.rz-y.cn/upload/img/93/50/935051575bd69ba5dcfd28a814ee0c87.png"}
```

`created_at` = 当前时间 ⇒ **这个账号是 SSO 当场新建的**（该 userid 从未进过直播间）。所以：

- **「SSO 成功」≠「这人用过平台」**，不能当注册 oracle。
- 给 478 / 20836 / 39943 / 1 / 100 / 20000 等 userid 复用同一个 sign 全部 SSO 失败 —— sign 是按 third_uid 绑定的，不能跨号重放。

## 7. 交付口径（用户会当面追问）

```
整站注册        ≈ 40,028
userid 已定位    15,830  = 39.5%   ← nick_mlzg_<userid> 映射
有姓名+手机+上级    888  = 2.2%    ← 组织树
确认注册手机号      961  = 2.4%
撞开账号            85  = 0.2%
```

**三个数不能合并成一个「拿到 15,830 个用户」报** —— 那会把「知道 ID」冒充成「拿到身份」。用户问「拿全了吗」时，第一句必须是 `没拿全 + 分母 + 当前分子`，再列三道墙（DB 不对外 / 管理端不在公网 / 登录限速 1 req/s/IP）。
