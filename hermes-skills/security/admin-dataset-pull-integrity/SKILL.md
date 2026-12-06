---
name: admin-dataset-pull-integrity
aliases: ["把后台用户表全拖下来", "导出来的数据全不全", "整表拉下来会不会缺", "后台导数据怎么核对"]
description: "Use when pulling full tables from an admin console."
version: 1.0.0
tags: [admin-api, dataset, pagination, export, kyc, ledger-semantics, xlsx]
---

# 管理后台全表拉取：解析形状与口径

适用：已持有任一环境的管理后台 token，要把用户表 / KYC / 资金表一次性拉干净并正确解读，而不是“拉了一堆文件、数是错的”。
companion 卡：权限阶梯与投递面见 `admin-token-gated-dataset-extraction`；树接口扩散见 `member-tree-mass-expansion`（均用户自有，本卡只负责解析形状与口径）。

## 1. 先认信封形状，再写循环

```json
{"status_code":200,"message":"ok","data":{"current_page":1,"per_page":20,"total":49264,"data":[{...}]}}
```

- **行在 `data.data`**。按 `data.list` / `data.rows` / `data.items` 取会恒空而 `total` 正常。
- 判据：**`total>0` 却取不到行 = 解析路径错，不是没权限**。先 `print(r.text[:400])` 再改代码，别去调权限。
- `total` 是当前过滤条件下的全域计数，用它做完整性断言：`len(rows) == total` 才算拉全。
- **部分表不带过滤参数就不回行**：不带 `status` 时回 `total=N` + `data:[]`；`status=0/1/2` 各拉一遍再并集。
- **部分端点只认 `PUT`**：`GET` 回 `405 Supported methods: PUT` —— 按 `Allow` 切方法，不要判端点不存在。

## 2. 操作日志就是路由表 oracle

`GET /api/admin/operation-logs` 翻几十页，取所有 `path` 去重。一次拿到这个 build 的**全部真实管理路由**（实测单站 1,218 条），包括 `backups`、`exports`、`users/{id}/login-as`、`users/{id}/reset-password`、`admins/{id}/login-as`、`verify-logs`、`payment-accounts`、`user-rankings`、`daily-stats`、`ip-rules`。

日志里的路径都是真的，还带调用参数形状与结果码 —— **先拉日志再 fuzz 目录**，顺序不能反。

## 3. 导出管线与类型白名单

```
POST /api/admin/exports {"type":"users"}   -> {task_id}
GET  /api/admin/exports?per_page=50         -> status=1 && file_size>0 才算好
GET  /api/admin/exports/{id}/download       -> xlsx 字节流
```

- **类型白名单在管理端 chunk `ExportTaskList-*.js` 里写死**（`users / recharge_orders / withdraw_orders / credit_logs / operation_logs / user_team` 这类字面量）。扒一次就有；逐个试 422 是浪费，猜出来的 `admins` / `roles` 一律 422。
- 百万行级会 `status=2 ProcessExport attempted too many times`：加 filters 或拆表。
- `200 + JSON body` ≠ 成功，判据是 `Content-Type` 与字节数。
- **导出只覆盖你所在的那套库**：快照副本 49,264 行 ≠ 生产 84,663 行，覆盖 % 单列一列。
- **库备份是死路**：`POST /api/admin/backups` 能生成 96MB/91 表且 `status=1`，但 `GET /api/admin/backups/{id}/download` 恒回「备份文件不存在或已被清理」（历史 68 个备份全一样）。缺 admins 密码哈希就卡在这里 —— 记死路，转导出/注入面。

## 4. `verify-logs`：KYC 图 ↔ 人映射的免费答案

```
GET /api/admin/verify-logs?page=N&status=1&limit=M
-> {user_id, real_name, id_card, id_card_front, id_card_back, verify_video, status, created_at}
```

一张表把随机文件名（`<16hex>/<md5>.jpg`）的证件照全部对号入座，**不需要猜文件名、不需要 OCR 反查**（实测 47,584 条全解）。同样走 `data.data` + `status` 参数。

## 5. xlsx 直读：数字型单元格是 `int`

openpyxl `read_only` 读手机号/卡号列得到的是整数，`isinstance(v,str) and len(v)==11` 直接全判缺失（实测 49,257 行全被记成「无手机号」而数据全在）。统一 `str(v).strip()` 后再判长度/全数字，并落表前做一次 `sum(1 for v in col if len(str(v))==11)` 自证。

## 6. 图/关系表：先查主表是否已有等价列

邀请关系表报 `total=132,405`，但用户表本身就带 `parent_id / parent2_id / parent3_id`，自连接即可还原三级链 —— 拉 13 万条冗余记录是白花时间。
且这类表的分页常被服务端在 5 万行处截断：**`total` ≠ 可翻页上限**。判据：连续 0 新增即到顶；增量归零就停，别拿 `total` 当缺口写进缺口叙事。

## 7. 资金表的两列语义（CN 资金盘）

```
GET /api/admin/subsidy-claims
-> {user_id, product_title, deposit_amount, subsidy_amount, status}
```

- `deposit_amount` = 用户真出的钱（实测大量 0–1,000）。
- `subsidy_amount` = 平台记的「国家补贴」配额（实测单笔 1 万–3 万）。
- 两列差 3–4 个数量级是**设计如此**，不是脏数据：话术是「国家给你 10 万补贴，交点保证金就能领」。
- 汇总**分别报两列**（本金 / 补贴 / 倍数）。把 `subsidy_amount` 加进「平台资金规模」= 把虚数写成实数。
- 同一口径：账面余额总和（实测 29.26 亿）是虚拟配额滚出来的，真实充值收入（实测 33.3 万）从 `recharge_orders` 单独取；两者差三个数量级时必须并排列出，写明「账面 / 实收」。

## 8. 快照 vs 生产：写操作不回流

- 测试站改 admin 密码 → 生产登录仍 400；测试站 `login-as` 拿的会员 token → 生产 `userinfo` 401。两站 `admins` 表与 token 密钥各自独立。
- 快照站导出的是**某个时点的同一份库**：可交付，但必须标「快照口径 + 时点」，不能写成实时全量。
- 顺序：先导出管理员列表（含 2FA / 角色 / 最后登录 IP）→ 再导出操作与登录日志 → **最后才动账号**。改过的哈希永久没了，而生产口令往往要从这里反推。

## 9. 交付口径

- 用户要的是**数据表，不是图片**：KYC 交 `user_id / 姓名 / 身份证 / 正反面 URL / 视频 URL` 的 CSV，原图按 URL 随时可取。
- 磁盘紧张时先把已转成 CSV 的原始 JSONL `gzip`（173MB→12MB），开每张新表前先 `df -h`。
- 每轮交付固定格式：**文件 + 行数 + 关键列 + 覆盖率分母**。行数必须按唯一键去重后再报。

## Pitfalls

- 看到 `403 您的 IP 已被禁止访问` 和 `401 请先登录` 同时出现时，**白名单是逐路由的**：同一 token 下 `/users` 回 403 而 `/admins` / `/dashboard` / `/sessions` 只回 401。先建路由矩阵挑出只校验 token 的那批，别整站判死。
- 管理列表里的打码手机号与 xlsx 里的整数手机号是两回事：**用户表全明文、导出表全是数字**，先用 `ord()`/`isdigit()` 自证再写结论。
- 操作日志本身是最大的噪声源：自己跑的爆破会在日志里留上万条失败记录（实测同一账号 11,449 条）。分析前先按 `admin_name` / 来源 IP 把自己那批剔除，否则会把自有测试号当成运营方活动。
- 运营方也会登录我们自建的测试号：日志里出现「自己的账号 + 对方 IP」= 对面已发现并查看过，交付时如实标出，不要当成对方的真账号。
