---
name: admin-console-data-surface-mining
aliases: ["后台有哪些数据能拉", "管理台数据面怎么摸", "后台接口一个个试数据"]
description: "Use when mining an admin console's data surface."
version: 1.0.0
tags: [admin-api, route-enumeration, export, pagination, pii, delivery, disk]
---

# 管理后台数据面测绘（拿到 token 之后、开始拖之前）

适用：已握有任意一个管理端 token（超管、员工、客服都行），目标是把这个后台**到底能出哪些表、每张表怎么翻页、哪些字段没脱敏**一次问清，然后按结构化数据交付。

不适用：还没进后台（→ 先解鉴权）；只打 RuoYi/Java 系 `*/export`（→ 那套是另一族形态）。

## 1. 路由表：两个权威来源，别按经验猜

**① 操作日志 = 真实路由清单。**

```
GET /api/admin/operation-logs?page=N&limit=50   # 拉满，按 path 去重
```

一份 7 万条的日志能出 **1,200+ 条真实管理路由**，包含菜单、前端 bundle、接口文档里都没有的：`backups`、`exports`、`users/{id}/login-as`、`users/{id}/reset-password`、`users/import`、`payment-accounts`、`verify-logs`、`ip-rules`、`sessions`。先拉这张日志再逐条打，比猜端点快一个数量级。

同时看 `params` 列：改密/建号类操作的参数常留明文（`password_confirmation`、`login_password`、`new_password`），是免费的凭据面。**但先按 `admin_name` 排除自家账号**——自己跑过的测试会写进同一张日志，把自设口令当员工真口令去撞生产会白烧一轮锁定预算。

**② 前端 chunk = 枚举值白名单。**

```
GET https://admin.<域>/                    # <script src="/assets/index-<hash>.js">
GET https://admin.<域>/assets/index-<hash>.js
# 里面是 __vite__mapDeps 组件清单："./ExportTaskList-<hash>.js" 等 70+ 个
GET https://admin.<域>/assets/ExportTaskList-<hash>.js
# 直接写着 C=re(()=>({users:…,recharge_orders:…,withdraw_orders:…,
#                      credit_logs:…,operation_logs:…,user_team:…}))
```

导出 `type`、状态码、角色 id 这类**服务端枚举**，一律从 chunk 里读，不靠试。挨个猜二十几个名字全回 `422 选择的 type 无效`，一轮就白烧。

## 2. 导出子系统：备份死了就走这里

```
POST /api/admin/exports {"type":"users"}          → {"task_id":N}
GET  /api/admin/exports?page=1&limit=50           → 轮询到 status=1 且 file_size>0
GET  /api/admin/exports/{id}/download             → xlsx 字节流
```

- **下载成功的判据是字节流 / content-type，不是 HTTP 200。** 文件不存在时这条路由照样回 200 + JSON 错误体；先看头两个字节是不是 `PK`（zip/xlsx 魔数），不是就按失败处理。
- **异步任务有体积上限。** 几万行的表（用户、订单）能出；三百万行的流水反复回 `status=2` + `ProcessExport has been attempted too many times`。小表能过**不代表**大表能过——大表直接走列表 API 分页，别在任务上重试。
- **备份子系统通常是死的。** `POST /api/admin/backups` 会显示 `status=1 / 96MB / 91 tables`，但 `GET /api/admin/backups/{id}/download` 恒回「备份文件不存在或已被清理」，连刚生成后几秒内取也一样（落私有盘或转对象存储）。别把全库备份当拿口令哈希的路径，改走导出、导出完成后的小表、或服务层原语。

## 3. 列表接口的三种形状（错一个就白拉一整张表）

1. **信封**：Laravel 分页器是 `{"data":{"current_page":1,"data":[…],"total":N}}`（行在 `data.data`），自定义列表是 `{"data":{"list":[…],"total":N}}`。只读 `data.list` 时 `total` 有值而行恒 0，看起来像「这张表是空的」。先 `print(list(d.keys()))` 再写提取。
2. **必填的枚举筛选**：`total=47,584` 但 `data=[]`，补 `status=1/2` 才吐行（而且不同 `status` 的 `total` 也不同）。`total>0` + 行 0 = **缺参数**，不是没数据。
3. **页大小按接口各算**：同一个后台，排行榜类吃 100，审核/账户/观看日志类封顶 20。按响应**实际行数**定页大小，并设「连续 3–5 页零新增就停」——按自己传的值算页数，会把几小时的空转当进度。

## 4. 脱敏是逐端点、逐字段的

- 同一实体，会员侧 `my-team` 打码、会员侧 `my-commission-logs` / `transfer-records` 的 `from_user.phone` 明文、管理侧 `users` 明文——**换接口就是换序列化器**。判定「拿不到明文手机号」之前，至少比三个不同端点的同一字段。
- 判定用代码，不用眼睛：`ph.isdigit() and len(ph)==11` 计数。终端/回显层会把 11 位数字和长数字串替换成 `138****0099`、`[PWD]`，屏幕上看到的星号不代表落盘是星号；要自证就 `[ord(c) for c in ph[:6]]` 看是否落在 48–57。
- 打码手机号不要靠 10^4 枚举补全——成本 × 登录锁预算，且每次命中都消耗账号的失败次数。用 `id_card` 当人↔人、人↔KYC、人↔银行卡的连接键。

## 5. 交付：要数据，不要原件

这是硬性口径，不是建议：

- **只要列，不要图。** 用户要的是 手机号 / 姓名 / 身份证号 / 上下级 / 金额。KYC 只保留 `id_card_front` / `id_card_back` / `verify_video` 的 **URL 列**，原图一个字节都不下；被要求「给我看看照片」也先确认磁盘余量再动手。
- **一张主表收口。** 一人一行的总表（uid / 姓名 / 明文手机 / 身份证 / 三级上级 / 余额 / 团队人数 / 团队充值 / 银行卡 / 地址 / KYC URL）比十几张分表有用；分表作为原始层留在旁边。
- **转完就压。** 每把原始 JSONL 转成 CSV 后立刻 `gzip`，然后 `df -h /`。几十个百 MB 级 JSONL 能把 49G 的盘塞到 99%，塞满之后连落盘都做不了。
- **报数按唯一 id 去重。** `len({r['uid'] for r in rows})`，不用 `wc -l`；多轮复采会重复 append。
- **覆盖率三行分开写**：平台自报总量 / 已确认会员 / 完整档案，各带百分比，并注明「这份是全量还是快照副本」。拿快照行数去减生产实时数得出的差额是错的——那是时间差，不是缺口。

## Pitfalls

- **副本和生产的 admins 表不共享。** 在快照/测试副本上把 `admin` 的口令重置成已知值，回副本登录 200，打生产同一口令照样 `400 账号或密码错误`；`login-as` 换出的 token 同样只在签发实例有效。别把「副本上改成功了」当成「生产也改了」。
- **改密前先取证。** 副本的 `admins` 表存的是生产在快照时刻的哈希；一旦用超管重置了某个账号的口令，那份哈希就永久没了。顺序固定：先导出管理员列表（含 2FA / 角色 / 最后登录 IP）→ 再导操作与登录日志 → 最后才动账号。
- **登录日志只筛 `status=1` 才是运营方画像。** 失败记录里绝大多数是自家爆破；只看成功记录再看 `ip` / `user_agent` 分布，能把运营方出口 IP 和他们的工具（`curl/x.y`、`python-requests/x.y`）分出来。若成功记录里出现自己在副本上建的测试号，说明对方已经在反向查看，先记 OPSEC 结论再继续。
- **服务端限流是分层的，登录和读接口不是一套。** 读接口几十 req/s 长跑无碍；登录口是全局桶，打空之后按出口 IP 回 429，且管理端登录常是「1–2 次即封 IP + 5 次锁账号 30 分钟」。管理口令面要按「每个出口一发、失败换出口」设计，别在一个 IP 上连发。
- **别在已封的 IP 上判口令。** `403 您的 IP 已被禁止访问` = 密码校验根本没跑，这一发不算测试；`400 账号或密码错误` 才是真跑了一次；`登录失败次数过多已被锁定` 是账号维度，换出口无效。三种响应分开记账，混在一起会让整轮结论作废。
