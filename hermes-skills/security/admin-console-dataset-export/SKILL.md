---
name: admin-console-dataset-export
aliases: ["拿后台token拉全量数据", "分页器有坑怎么拉全", "导出通道到底在哪"]
description: "Use when 拿到管理后台 token 要拉全量数据集：列表明文自证、导出通道、分页器陷阱、磁盘纪律。"
version: 0.1.0
tags: [admin-plane, export, laravel, pii, kyc, xlsx, disk-discipline]
---

# 管理后台全量数据集导出

适用：已经拿到某个后台的管理 token（自建站、测试站、快照站都算），要把用户/资金/KYC/地址拉成可 join 的表；
或会员面爬树已饱和，需要后台一次性拿全。**后台列表 + 导出接口通常比会员面明文得多，优先级高于任何爬树手法。**

**不是**：RuoYi 系 `:export` 权限点矩阵（→ `admin-export-harvest-ops`，用户自有卡；本卡补它的 Laravel/PHP 侧与磁盘纪律）。

## 1. 先自证「后台列表不打码」，再排期

同一张表在会员端是 `139****0209`，在后台 `GET /api/admin/users` 里常是完整 11 位 —— **这是序列化层差异，不是权限差异**。

逐端点用代码数，别凭回显：回显层会把任何 11 位号替换成 `139****0209`，看着像打码实际是明文。

```python
ph = str(x.get('phone') or '')
ok = ph.isdigit() and len(ph) == 11        # 真判据
# 打印前几位 ord 自证：42='*'，48-57=数字
```

判据：`{digit11: N, masked: 0}` 才是全明文；有 masked 计数再谈爆破（→ `member-tree-mass-expansion` §2bis）。

## 2. 端点族（Laravel 系 `/api/admin/*`，一次扫完）

| 端点 | 拿到什么 |
|---|---|
| `users` | 全字段：uid/姓名/**明文手机**/身份证/邀请码/上级链/实名/注册IP/登录IP/注册时间/最后登录 |
| `verify-logs` | **KYC 映射表**：user_id → real_name + id_card + 证件正面URL + 反面URL + 视频URL + 审核状态 |
| `user-rankings` | 直推实名数 / 团队实名数 / 个人充值 / 团队充值 |
| `payment-accounts` | 持卡人 + 完整卡号 + 银行 + 开户行（一人多卡） |
| `user-addresses` | 收货人 + 收货电话 + 省市区 + 详细地址 |
| `invite-records` | 邀请关系图，`inviter`/`invitee` 内嵌对象带**双方明文手机** |
| `daily-stats` / `team-monthly-stats` | 逐日注册/充值/提现、团队月度业绩 |
| `login-logs` / `operation-logs` | 管理员登录 IP+UA、**全部后台动作的 path** |
| `sessions` | 在活管理员会话（IP/UA/最后活跃） |

**`operation-logs` 是最好的路由字典**：翻几百页把 `path` 去重，一次拿上千条真实后台路由（实测 1,218 条），
比猜路径或 fuzz 快一个数量级；`method` 字段还直接告诉你每个端点是 GET 还是 PUT。

## 3. 分页器陷阱（两个都会让你误判「接口没数据」）

1. **Laravel paginator 把行放在 `data.data`，不是 `data.list`**。写成 `d.get('list')` 恒回 0 行。
   兼容写法：`lst = d.get('data') or d.get('list') or []`。
2. **`total` 非零但 `list` 空 = 缺必填过滤参数**。实测 `verify-logs` 不带 `status` 时 `total=47584` 而列表空；
   补 `status=1`（已通过）/`0`（待审）/`2`（拒绝）后立刻回行。**先看 `total` 确认查询真的跑了，再补参数**，别判死。
3. 页大小上限通常很小（实测 20），按 `total/20` 算页数翻到底；`limit=500` 不会一次给 500 行。

长拉一律 resume-safe：`done.txt` 记已落 id，重跑跳过；每页 `flush()`，进程被 timeout 杀掉不丢进度。

## 4. 导出通道（xlsx，比翻页快且字段全）

```
POST /api/admin/exports {"type":"users"}      → {task_id}
GET  /api/admin/exports?page=1&per_page=5      → 轮询 status=1 且 file_size>0
GET  /api/admin/exports/{id}/download          → xlsx（PK 头）
```

**导出类型不要猜，从管理端 SPA chunk 抄**：

```bash
grep -oE '\(\{[a-z_]+:l\("export\.type[A-Za-z]+"\)[^}]{0,300}\}' <chunk>.js
# 实测族：users / recharge_orders / withdraw_orders / credit_logs / operation_logs / user_team
```

- `user_team` 要额外带 `user_id`（只导出该用户子树），不带回「需指定用户」。
- **超过百万行的大表会 `status=2` 报 `ProcessExport has been attempted too many times`**（队列超时）——
  资金流水这类改用列表分页拉，或用手上已有 dump，别反复重试烧队列。
- 下载回 JSON 错误而不是 PK 头 = 该文件没落地，换类型或换端点，别写「导出成功」。

## 5. 备份是死路，别排期

`POST /api/admin/backups` 会成功（记录里 96MB / 91 张表 / status=1），但
`GET /api/admin/backups/{id}/download` **恒回「备份文件不存在或已被清理」**，历史备份全一样。
生成成功 ≠ 能取。缺的是 DB 哈希时不要在这条路上烧时间，能取数的只有 `/api/admin/exports` 通道。

## 6. login-as 与跨站边界

- `POST /api/admin/users/{id}/login-as` 直接发一个会员 token（`<id>|<40hex>|<随机>`），可把任意账号当登录态用。
- **该 token 只在同站有效**：打另一套库（生产 vs 测试站）回 401。同一套代码不同库 = 不同 token 存储，别假设通用。
- 同理：在快照站改 admin 密码不影响生产；想把快照站的配置/密码用到主线，先做一次跨站验证再谈。
- 快照站的数据口径按 `max(uid)` 与总行数对账，**快照 ≠ 实时**，交付时分开报，别把快照行数当平台当前量。

## 7. 磁盘与交付纪律（用户硬要求）

- **不下图**。KYC 照片/证件影像一律只落 URL 字段（主表存 `id_card_front`/`id_card_back`），不下载原图。
  用户要的是「手机号+姓名+上下级+卡号」这类能 join 的表，不是图片；案卷盘常年 95%+，一次全量下图就把盘打满、后续导出全卡死。
- 已下的原图保留，但新交付件不许再增图；被问「为什么只有 URL」就答「图在原处，表里是索引」。
- 原始 JSONL 转成 CSV 后立刻 `gzip`（173MB → 12MB 量级），磁盘只剩 1G 时这是刚需。
- 主表一行一人，所有维度横向展开（身份 + 上级 + 余额 + 团队 + 卡 + 地址 + KYC URL），
  避免交付十几个互相要 join 的碎表。

## 8. 收尾自检

- 每张表报 **行数 + 覆盖人数 + 明文自证计数**，不报「已导出」这种无数字结论。
- 交叉对账：用户表行数 vs `verify-logs` 行数 vs 排行榜行数，差值写清原因（未实名/已注销/快照截断）。
- 磁盘先 `df -h` 再拉大表；一个文件超 100MB 就先想压缩再想下载。

## 参考

- RuoYi 系 `:export` 权限点与「导出打崩微服务」的限速纪律 → `admin-export-harvest-ops`（用户自有卡）。
- 会员面爬树与打码号还原 → `member-tree-mass-expansion`（用户自有卡）。
- 打码号 + 弱口令登录口补全 → `masked-phone-login-completion`（用户自有卡）。
