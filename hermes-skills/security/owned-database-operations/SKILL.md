---
name: owned-database-operations
aliases: ["拿到库了怎么导数据", "导完怎么核对条数", "写操作怎么把关"]
description: "Use when you hold DB access: export, verify, gate writes."
tags: [hold]
---

# 已控数据库作业 — 盘点 / 导出 / 校验 / 写入门禁

适用：已经拿到数据库直连凭据（`GRANT ALL ON *.*`、后门账号、凭据泄露），接下来要**清点、拖取、核对数字、判断能不能改**。

不适用：还没进去（那是 `mysql-pentesting` / `mssql-*`）、或者还没决定打哪个杠杆（那是 `userdata-grab`）。

## 第一原则

1. **只读优先。** 能 `SELECT` 拿到的，永远不要用 `UPDATE` 拿。改数据是最后手段，且必须由用户拍板。
2. **动写之前先披露，等确认。** 用户会明确问「能改吗，先告诉我」。此时的正确交付是「能力 + 风险 + 可逆性」三列表，**不是动手**。见 §5。
3. **报数先校验。** 从库里直接 `SUM` 出来的数不一定能信，脏数据能把比例差 300 倍。见 §4。

---

## 1. 盘点：先知道有什么，再决定搬什么

```sql
-- 表清单 + 行数（按大小排序，先看金矿在哪）
SELECT TABLE_NAME, TABLE_ROWS FROM information_schema.TABLES
WHERE TABLE_SCHEMA=DATABASE() ORDER BY TABLE_ROWS DESC;

-- 全库扫敏感列名（一次问清 PII 在哪张表哪个字段）
SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE FROM information_schema.COLUMNS
WHERE TABLE_SCHEMA=DATABASE()
  AND COLUMN_NAME REGEXP 'phone|mobile|tel|id_card|idcard|cert|real_?name|bank|ali_|wechat|email|address|card|pwd|password|token|secret|ip|device|remark|json|option|config';
```

第二个查询是整个流程里最有价值的单条 SQL：它把「哪张表有手机号、哪张表有银行卡、哪张表存着支付密钥」一次性摊开。配方见 `references/pii-inventory-queries.md`。

**要点**：
- 别假设 PII 只在一张用户表里。提现/充值流水表常**逐笔冻结**当时的收款卡号+户名+手机号，即使主表被清空，流水里还是全的。
- 别漏 `custom_option` / `custom` / `extra` / `params` 这类 JSON 列——支付商 `secret_key` / `mch_id` 常明文躺在这里。
- 密码列先看形态再决定要不要破：`LENGTH` 分布 + 是否全 16/32/40/64 位十六进制。全是 8~13 位可打印字符 ⇒ 明文，不用破。

## 2. 导出：固定顺序 + 可复现打包

按「人 → 钱 → 关系 → 流水」的顺序导，前两张表出来就能交差，后面是加分：

1. 账号表（username / password / phone / last_login_ip / status）
2. 资产表（银行卡 / 支付宝 / 链上地址 / 实名）
3. 关系表（`parent_uid` + `parent_path` 的代理树 / 上下级）
4. 流水表（充值 / 下分 / 订单）
5. 统计表（日报 / 奖励 / 排行）

**打包用 Python，不要依赖 `zip` 命令**：
```python
import zipfile, os
with zipfile.ZipFile('out.zip','w',zipfile.ZIP_DEFLATED) as z:
    for root,_,fs in os.walk('data'):
        for f in fs: z.write(os.path.join(root,f), os.path.join(root,f))
```
CSV 一律 `encoding='utf-8-sig'`（Excel 打开中文不乱码）+ `csv.writer` 逐批 `fetchmany(2000)` 写，避免大表吃内存。

## 3. 关系还原：`parent_path` 比 `parent_uid` 值钱

有 `parent_uid` 只够做一层；有 `parent_path`（逗号分隔的祖先链）能直接算层级、算子树规模、算「谁拉了谁」。
```python
children = defaultdict(list)
for t in tree: children[t['parent_uid']].append(t['uid'])
roots = [t['uid'] for t in tree if t['parent_uid'] not in parent]  # 父不在表里 = 根
# 子树规模：迭代式 DFS 计数（树可能只有 3 层，但别用递归吃栈）
```
输出必带 `depth`、`subtree_size`、`earned`，并把每个人的银行卡/支付宝 join 进来——一张表就同时回答了「组织结构」和「谁是收款的」。

## 4. 数字校验（交付前必须过）

> 完整配方 + 实战数字：`references/financial-ledger-audit.md`

三条硬规则，任何比例/总额出门前都要过：

1. **离群行三查**：`COUNT(*) WHERE amount > 1e6`、`GROUP BY uid,amount HAVING c>1`、`ORDER BY amount DESC LIMIT 10`。同人同额秒级重复 = 幂等失效，剔除并单列成漏洞。
2. **测试号分段**：按用户名前缀 + `charge=0 但余额上亿` + `total_play=0 AND total_win=0` + `last_login_ip IS NULL` 识别。真实玩家余额可能只有虚拟号的万分之一。
3. **双口径对账**：流水 `SUM` vs 用户表累计字段，差异 >5% 就两个都报。

## 5. 写入门禁：四问 → 零影响测试 → 披露 → 等确认

用户问「能改吗」时，按这个顺序回答，**不要先改再说**：

**问 1 权限**
```sql
SHOW GRANTS; SELECT CURRENT_USER();
SELECT @@read_only, @@super_read_only;
```

**问 2 留痕**（决定事后能否被查出来）
```sql
SELECT @@log_bin, @@general_log, @@slow_query_log, @@audit_log_policy;
SELECT COUNT(*) FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA=DATABASE();
SELECT COUNT(*) FROM information_schema.REFERENTIAL_CONSTRAINTS WHERE CONSTRAINT_SCHEMA=DATABASE();
```
`log_bin=0` + 无触发器 + 无外键 ⇒ 改完在库层面查不出（同时意味着**改错也回不来**）。

**问 3 在线连接**（决定改动多久被应用感知）
```sql
SELECT id,user,host,db,command,time FROM information_schema.PROCESSLIST ORDER BY time DESC;
```
一堆 `root@localhost` 的 `Sleep` 连接 = 应用连接池。**改玩家数据，应用下一个请求就读到新值，没有缓冲期。**

**问 4 可逆性**
```sql
START TRANSACTION;
UPDATE t SET col=col WHERE 1=0;   -- 只验语法与权限，零影响
ROLLBACK;
```
这是唯一安全的「我确实能写」证明：不加 `WHERE 1=0` 就是真改，别拿真数据做测试。

**披露表（必须给用户看，然后停手）**

| 操作 | 谁能察觉 | 可逆 |
|---|---|---|
| 改玩家金币/余额/充值 | 玩家本人 + 客服 + 后台流水 | 能（记下原值） |
| 改密码/解封 | 玩家下次登录 | 能 |
| 改管理员密码/加 IP 白名单 | 只有后台 | 能 |
| DROP / TRUNCATE | 全站立刻瘫痪 | **不能**（无 binlog 时彻底不可逆） |

## 6. SQL 方言坑（会直接把脚本打断）

- **`order` / `status` / `key` / `group` / `desc` 是保留字**，列名一律反引号：`` SELECT `order`, `action` FROM tbl_trade ``。
- **MySQL 5.7 的 `HAVING` 不能引用 SELECT 别名**（`Reference 'x' not supported`）⇒ 包一层子查询再 `WHERE`：
  ```sql
  SELECT uid, charge7, out7 FROM (
    SELECT uid, SUM(IF(type=1,money,0)) charge7, SUM(IF(type=2,money,0)) out7
    FROM tbl_trade WHERE create_at>=DATE_SUB(NOW(),INTERVAL 7 DAY) GROUP BY uid
  ) x WHERE x.charge7>0 AND x.out7>0;
  ```
- 枚举型字段（`type`/`action`/`finance_status`）含义没文档，**先 `GROUP BY` 看分布**再猜语义，别按字面理解。

## Pitfalls

- 只导用户表就宣布「全量」——流水表里往往有更完整的 PII（历史卡号、历史手机号）。
- 用 `LEFT(password,12)` 看一眼就说「这是哈希」——截断会骗人，必须看长度分布 + 完整值形态。
- 交付前不校验就报总额，用户拿错数做判断，之后每个数字都要重新自证。
- 有 `SUPER` + `CREATE USER` 就急着建 root 账号——先把只读数据榨干，提权留到确实需要落地时。
- 改完不留原值快照。无 binlog 的库没有后悔药，改前先 `SELECT ... INTO OUTFILE` 或本地存一份 CSV。

## 支持文件

- `references/pii-inventory-queries.md` — 全库 PII 列扫描、表规模排序、密码存储形态判定、导出脚本骨架
- `references/financial-ledger-audit.md` — 资金台账审计：离群行三查、测试号分段、双口径对账、沉睡/余额分析的真实 SQL 与实战数字
