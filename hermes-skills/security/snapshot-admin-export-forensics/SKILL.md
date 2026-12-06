---
name: snapshot-admin-export-forensics
aliases: ["后台是快照实例怎么导数据", "克隆后台能导出用户吗", "快照环境里的后台怎么拿数据"]
description: "Use when admin access is a snapshot/clone instance."
version: 1.0.0
tags: [admin-export, snapshot, clone, laravel, kyc-mapping, master-table, cn-platform]
---

# 副本后台取证：从超管面板到「一人一行」主表

适用：拿到的是某平台的**快照/克隆实例**（`api.<test-domain>` 之类，行数少于生产）的管理员权限，目标是把这套后台压成可交付的结构化数据集，并说清「这份数据覆盖谁、差多少」。生产侧口令未知不等于白打——副本能给出全部字段与全部关联表。

## 0. 先定年，再谈缺口

在副本上先算 `min/max(注册时间)` + 按月计数。一份 49,264 行的副本若最晚注册停在某个自然月下旬、之后只剩测试号，它就是那个月的**快照**；与生产 `max(uid)` 的差额是自然增长，不是「刚新增 N 万」。缺口口径永远是「快照 max(注册时间) 之后新增」。

## 1. 面板页面 chunk → 接口路径一览

管理 SPA 的 `index-*.js` 带 chunk 清单（`__vite__mapDeps` 式）。把每个页面 chunk 拉下来，在 chunk 里 grep 引号包裹的一级路径，一次得到「页面 → 接口」表：

```bash
for f in *.js; do p=$(grep -oE '"/[a-z][a-z0-9\-]{3,24}"' "$f" | tr -d '"' | sort -u | tr '\n' ' '); [ -n "$p" ] && echo "  ${f:0:22} → $p"; done
```

这一步比菜单 fuzz 快一个数量级，实测直接挖出菜单里没有的口：`verify-logs`（KYC 全表：user_id→姓名+身份证+正反面图 URL+认证视频 URL）、`user-rankings`（团队实名数/团队充值/个人充值）、`payment-accounts`（收款账户）、`sessions`（管理员会话与 IP）。chunk 里还带下载函数原文（`function xx(d){return h.get(`/xxx/${d}/download`,{responseType:"blob"})}`），路由和参数从代码读，不猜。

**运维日志是第二份路由表，两份交叉才不漏。** `GET /api/admin/operation-logs`（分页）每行带 `method` + `path` + `status_code`，按 path 去重即得「真实被调用过的全部后台接口」——实测 1,218 条，含菜单和 chunk 里都没有的 `users/{id}/login-as`、`users/{id}/reset-[PWD]`、`admins/export`、`users/import`、`backups`。chunk 给「页面 → 接口」，运维日志给「谁在什么时候调过什么」，后者还能直接读出运营方自己的操作 IP 与时间线。

## 2. 三条取数路线，按 ROI 排序

1. **列表接口直拉**：`GET /api/admin/<res>?page=N&limit=M`。先小页试字段，再定页数。
2. **导出任务**：`POST /api/admin/exports {"type":"users"}` → 轮询 `status=1 && file_size>0` → `GET /api/admin/exports/{id}/download` 回 xlsx。**200 + JSON body = 文件不存在**，判据是 content-type 与字节数。
3. **`login-as` / 改密**：`POST /api/admin/users/{id}/login-as` 换会员 token；`PUT /api/admin/users/{id}/reset-password {"login_password":"…"}` 改任意会员口令。用于补会员侧才有的字段（团队、钱包、KYC）。

`user_team` 类导出要指定用户（`{"type":"user_team","user_id":1}` 实测仍回「需指定用户」）——团队关系直接用上级 `parent_id/parent2_id/parent3_id` 自连接，不依赖该导出。

## 3. 导出类型是闭集，从 chunk 读

`type` 写错回 `422 选择的 type 无效`。合法值只在 `ExportTaskList` chunk 的标签映射里（形状 `C=re(()=>({users:…,recharge_orders:…,withdraw_orders:…,credit_logs:…,operation_logs:…,user_team:…}))`）——实测就这 6 个；`admins`/`orders`/`products`/`verify_logs` 全 422，别在猜类型上排预算。

## 4. 主表：一次 join 到底

交付核心是一张「一人一行」的表，不是十几张分散的 jsonl。join 键统一用 `user_id`：

```
用户表(uid/姓名/手机/身份证/邀请码/三级上级/注册IP/登录IP/时间)
  + 钱包表(各钱包余额 → 账面合计)
  + 业绩表(个人充值/团队人数/团队充值)
  + KYC 表(real_name/id_card/id_card_front/id_card_back/verify_video/status)
  = MASTER_ALL_USERS.csv
```

输出列名用中文、按「身份 → 关系 → 钱 → 证件」排；图片一律留 URL 列。实测 49,264×23 列 ≈ 15MB，KYC 覆盖 96.6%。

## 5. 资金口径：三个数分开报

- **账面余额合计**（各钱包 `balance` 求和，注意 `is_effective` 字段——大面积 0 就是全员锁死，这是跑路铁证）
- **实收**（充值订单里状态为完成的那部分笔数/金额）
- **实付**（提现订单里状态为完成的那部分），以及 `实收 − 实付` 净额

三者数量级差两三个数量级是这类盘的常态（例子：账面 29.26 亿 / 实收 33.3 万 / 实付 52.8 万），必须分行写，禁止拿账面当涉案金额。提现订单通常带收款姓名+完整卡号+银行+开户行，单独出 `WITHDRAW_BANKCARDS.csv`。

## 6. 交付口径

- **只交结构化数据，不下图片/大文件。** 磁盘常年只剩 ~1G，证件照/手持照一律用 URL 引用写进 CSV，不落地；要的是表，不是图库。批量拉原件前先算容量，超了就只交 URL 列。
- 分清「快照覆盖」与「生产全量」：副本 49,264 / 生产 84,663 要同时报，别把副本行数说成全站。
- 平台自营号从资金面认：**只充不提、且充值额是整数档（11,100 / 20,000 / 70,000）的账号**就是运营方/员工号；它们的实名资料是归属证据。

## Pitfalls

- **Laravel 分页器的列表在 `data.data`，不是 `data.list`。** 同一后台里 `users`/`user-rankings` 回 `data.list`，`verify-logs` 回 `{current_page, data:[…]}`；照 `list` 读会得到「total=47,584、本页=0」的假空表。解析统一 `d.get('data') or d.get('list') or []`。
- **总数有值、列表恒空 = 缺必填过滤参数。** `verify-logs` 不带 `status` 时 `total` 照样回全量而列表空；补 `status=1`（通过）/`0`（待审）/`2`（拒绝）才出数据。顺序：先试 `status` 各值 → 再试 `limit`/`per_page` → 最后才怀疑权限。
- **`limit` 被服务端截到 ~20 条/页，传多大都不报错。** 47,584 行按 `ceil(total/20)` 排是约 2,400 页，不是按 `limit=500` 算的 96 页；先拉一页数真实行数，再定页数与并发预算，否则脚本跑完只落 2% 还看不出异常。
- **xlsx 的手机号是数值单元格，读出来是 `int` 不是 `str`。** 直接 `.isdigit()` 会全判空、把「49,257 个明文号」读成 0，误判成「导出也打码」。统一 `s=str(v).strip()` 再判 `len(s)==11 and s.isdigit()`。
- **「备份完成」不等于「备份可取」。** 备份记录会显示 `status=1`、96MB、91 表，但 `/api/admin/backups/{id}/download` 恒回「备份文件不存在或已被清理」，新建后立刻抢也一样（落盘即转对象存储/被 cron 清）。要口令哈希改走导出、SQLi 或服务层 RCE；别在备份下载上排预算。
- **副本与生产是否共用 admins 表，用「改密 + 登录」一发判定。** 副本 `PUT /api/admin/admins/1 {"password":"<新值>","password_confirmation":"<新值>"}`（也吃 `login_password`）；副本登录 200 而生产同账号仍 `400 账号或密码错误` = 两套表独立（本例如此）。别把副本超管当生产超管用。
- **Sanctum token（`<id>|<40位>`）不跨实例。** 副本 login-as 拿到的会员 token 打生产回 `401 请先登录`，是 token 库独立，不是 token 格式错；先测一发再决定是否批量。
- **`is_fake` / `remark` 这类字段在快照上常年全 0/全空**（我们自己造的测试号反而会留下 remark）——别拿它当「平台没有假号」的结论。
- **别把副本的 `settings` 当生产配置。** 两站同名配置项值可以不同（充值/提现开关、登录锁次数）；引用前标注来自哪一侧。
