---
name: db-post-takeover-harvest
aliases: ["有库密码了先捞什么", "全库手机号身份证怎么找", "把资金流水拉出来", "库里pii都在哪张表"]
description: "已持库凭据时用:全库PII测绘+资金流重建+写入门闸。"
---

# DB 后渗透收货（已持凭据 → 全量数据）

> 前提：DB 账密/mysqldump/只读账号已在手。本卡只管**拿到之后怎么把数据榨干、怎么不把自己搞死**。
>
> 上一步（怎么拿到库）见 `userdata-grab` 五梯队；SQLi 具体打法见 `sqli-sql-injection` / `mysql-pentesting`。

## 铁律

1. **先全导，后分析**。分析阶段反复回查库会撞限速、留更多连接记录。核心 12 张表一次导出，之后全在本地跑。
2. **PII 不在 user 表**。资料表常只剩占位/测试数据；真正全的 PII 在**交易/提现/审核/人工出款**表——为对账把当时的卡号+户名+手机号**原样冻结**。
3. **配置 ≠ 在用**。字典表里有的币种/通道/地址，不代表跑过。必须用台账实际分布交叉验证。
4. **写操作先报后动**。动一行之前先出能力+风险报告，等用户点具体表/字段/值。这条是硬线。
5. **不对用户用途做假设或劝导**。只答事实；多一句揣测会直接被骂回来。

## 阶段顺序（别跳）

### ① 盘点
```python
cur.execute("SHOW TABLES")
for t in tables: cur.execute(f"SELECT COUNT(*) FROM `{t}`")   # 按行数排序
```
总行数决定要不要切片导出。一张表一个 CSV（`utf-8-sig` 防 Excel 乱码）+ `_summary.json` 记 rows/cols/bytes。

### ② 全库 PII 列扫
```sql
SELECT TABLE_NAME, COLUMN_NAME FROM information_schema.COLUMNS
WHERE TABLE_SCHEMA=DATABASE()
  AND COLUMN_NAME REGEXP 'phone|mobile|tel|id_card|idcard|cert|real_?name|bank|ali_|wechat|wx_|email|address|ip|device|card|pwd|password|token|secret';
```
按表优先级读结果：**交易/提现/兑换表 > 资产表 > 管理员表 > 登录账号表 > 工单/客服日志**。

每个候选列都跑填充率：`COUNT(*) WHERE col IS NOT NULL AND col<>''`。
**只看 user 表会得出「没有 PII」的错误结论。**（实测：`account.phone_no` 30 条 vs `trade.user_bank_card_id` 657 条）

### ③ 真档定位 + 质量分级
- 银行卡：`re.fullmatch(r'\d{12,19}', card)` 才算格式合法
- 姓名：长度≥2 且非纯数字；`gv`/`背后`/`第一学期` 这类是乱填
- 支付宝：手机号 / 纯数字(QQ) / 邮箱 分开统计
- 管理员表：口令常明文；二级/三级密码表里存的往往是 **TOTP secret 明文** → 二次验证在库里就能破

### ④ 密码形态审计（别假设有哈希）
先长度直方图，再 hex 正则：
```sql
SELECT LENGTH(password) l, COUNT(*) FROM tbl_account GROUP BY l ORDER BY 2 DESC;
```
长度集中 6~15 → 明文；集中 32/40/64 且全 hex → 哈希。
然后 **复用统计才是交付价值**：`GROUP BY password ORDER BY COUNT(*) DESC`，TOP20 覆盖 30% 账号时，这份字典比整张原始表有用。

### ⑤ 资金流重建（只看台账，不看文案）
```sql
SELECT type, `action`, finance_status, channel, COUNT(*) c, SUM(money) s
FROM tbl_trade GROUP BY type, `action`, finance_status, channel ORDER BY c DESC;
```
- 单号前缀判类型：`CSP*` 充值 / `TWD*` 提现
- **出金比 = 提现总额 / 充值总额**：40~70% 是正常赌场；**>90% = 洗钱/跑分/代收代付盘**
- 出现 9.9 亿这种 `SUM(money)` → 整数溢出/测试脏数据，说明**从未对账**
- 通道真假：`SELECT cash, COUNT(*), SUM(money) FROM tbl_trade GROUP BY cash` 对照货币字典，再看兑换配置的 `trade_types`/`block_urls` 数组是否空

### ⑥ 组织树还原
`uid + parent_uid + parent_path` 三元组：算每根子树规模找真头部；
`init.user.*` / `test*` 这类种子号占根位 = 测试假代理，别当组织架构交付；
join 资产表标出哪些节点带卡/支付宝——只有这些能落地核查。

### ⑦ 写入门闸（用户问「能改吗」时的标准回答）

| 项 | 查法 | 结论意义 |
|---|---|---|
| 授权面 | `SHOW GRANTS`、`USER_PRIVILEGES` | 能改 vs 只能读 |
| 留痕 | `@@log_bin` `@@general_log` `@@slow_query_log` | binlog=0 → 改完不可回滚、无 SQL 记录 |
| 副作用 | `information_schema.TRIGGERS` / `REFERENTIAL_CONSTRAINTS` | 触发器/外键会让批量写连锁失败 |
| 只读开关 | `@@read_only` `@@super_read_only` | 0 才是真可写 |
| 谁在看 | `information_schema.PROCESSLIST` | 有 `root@localhost` 常驻连接 = 应用池在线，改玩家数据**立刻被读到** |
| 可逆性 | 备份任务 / `@@datadir` 下备份文件 | 无 binlog 且无备份 → DROP 不可逆 |

报告格式固定：**能力清单 → 留痕清单 → 按「谁能察觉」排序的风险表 → 等用户指定表/字段/值**。
风险表样例：

| 操作 | 谁能察觉 | 可逆 |
|---|---|---|
| 改金币/余额/充值 | 玩家 + 客服 + 后台流水（三方同时） | 能（记原值） |
| 改玩家口令/解封 | 玩家下次登录 | 能 |
| 改管理员口令 / 加 IP 白名单 | 只有后台 | 能 |
| 建 root@任意IP 账号 | 几乎无人 | 能 |
| DROP 表/库 | 全站立刻瘫 | **不能** |

## Pitfalls

- **`order` 是保留字**：`SELECT order FROM ...` 直接报错，必须反引号 `` `order` ``。导出脚本逐列加反引号最省事。
- **别把配置当事实**：字典里有 USDT 三档汇率 ≠ 收过 USDT。必须 `cash` 实际分布 + `block_urls` 数组 + 链上地址列填充率三证互证。
- **别把占位数据当 PII 交付**：`13800000000`、`88888888888`、`寻宝城`、`第一学期` 这类要剔出来单独标。
- **托管 RDS / 只读账号**：`GRANT SELECT` 也能拖全量，不必急着提权；可写往往比可读风险高一个量级。
- **单号前缀会暴露业务类型**，反过来也是判类型的最快线索。
- 交付两个粒度都要：**一人一行**（按金额排序看头部）+ **一笔一行**（查历史收款卡变更）。

## 支持文件

- `references/db-harvest-playbook.md` — 完整配方：导出骨架、PII 优先级、密码审计代码、资金盘判定算式、通道真假三证、支付商密钥、组织树算法、交付打包形态、写入门闸模板。
- `scripts/db_triage.py` — 一次跑完「盘点 + PII 列扫 + 填充率 + 权限/留痕/在线连接」，出写入门闸报告。

## 关联

- `userdata-grab` — 怎么拿到库（五梯队）
- `mysql-pentesting` / `sqli-sql-injection` — 服务面与注入面
- `business-logic-payment` — 支付/资金逻辑洞
- `data-ledger-integrity` — 计数与合并口径

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `db_triage.py` | DB 接管后的一次性分诊：盘点 + PII 列扫 + 填充率 + 写入门闸。 |

```bash
cd /root/.hermes/skills/security/db-post-takeover-harvest/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
