---
name: database-post-takeover-ops
aliases: ["所有权限都给了先拖什么", "直接把整库拉下来", "改库之前要不要留一手", "全权限账号怎么拖库"]
description: "Use when holding DB ALL PRIVILEGES: 拖库 + 改库闸门."
metadata:
  tags: [pii, dump, database, write-gate]
  category: exploit/network-service
---

# 数据库接管之后：PII 穷尽 + 写操作闸门

**触发**：拿到数据库权限、拖库、全库导出、PII 字段在哪、明文密码、银行卡、上下级关系、能不能改库、UPDATE/DELETE 前评估、agent_tree、admin 明文账号。

本卡只管「权限已经到手」之后的事：怎么在几十上百张表里一眼找出真正的 PII、怎么把散落的字段拼成完整档案、以及**改库之前必须交付的那份代价清单**。

拿权限别在本卡找：MySQL 认证/UDF/文件读写走 `mysql-pentesting`；MSSQL 堆叠注入走 `mssql-stacked-query-takeover`；授权面全景走 `database-security`。

---

## 一、先手：一次扫全库列名，别逐表 describe

65 张表手工看字段会漏掉金矿。用关键词集合一次性扫完 `information_schema`：

```python
KEYS = ['phone','mobile','tel','id_card','idcard','cert','real_name','realname',
        'bank','ali_','wechat','wx_','email','address','name','ip','device',
        'card','account','pwd','password','token','secret']
```

命中后**按表型分类**，而不是按表名猜。可复用的扫描/导出/密码形态判定脚本见 `scripts/pii_scan.py`。

## 二、四类高价值表型（命中概率降序）

| 表型 | 典型列名 | 为什么值钱 |
|---|---|---|
| **交易/提现流水** | `user_bank_card_id`、`user_bank_card_owner_name`、`user_ali_username`、`user_ali_owner_name`、`phone_no` | **提现那一刻冻结的收款信息**。玩家后来改卡也不影响历史行，等于每人一份带真实姓名的 PII 快照 |
| **玩家账号表** | `password`、`phone_no`、`last_login_ip`、`device`、`bind_device` | 密码常是明文；登录 IP 可做归属 |
| **管理员表** | `password`、`second_password_*`、`third_password_*`、`role`、`ban`、`check_ip` | 明文口令极常见；`ban` 字段常与前端报错**不一致** |
| **二级/三级密码表** | `password`（32+ 位 base32 串） | **存的是 TOTP secret 明文**，可直接算后台「文件导出」动态码，不是哈希 |

上下级关系不用猜：找 `uid` + `parent_uid` + `parent_path` 三件套（`*_agent_tree` / `*_relation`），自己 BFS 算子树的节点数、层级深度；`parent_uid` 不在表内的即根节点。字段地图与判定口径见 `references/pii-table-map.md`。

## 三、脱敏是真脱敏还是只在前端脱

| 现象 | 结论 |
|---|---|
| 库里有完整值，接口返回打码 | 接口层脱敏 → 换接口/降层即可，最优先 |
| 库里有打码值（`138****6781`） | 真脱敏，别再指望 SQL 出明文 |
| 同一行两个接口一个明文一个打码 | 脱敏逻辑不一致 → 优先找那个明文接口 |
| 字段名自带 `Mask`（`contactMobileMask`） | DTO 层脱敏，SQL 查不出明文 |

## 四、密码形态判定（一行定生死）

```python
import re
md5_32 = sum(1 for p in pws if re.fullmatch(r'[a-f0-9]{32}', p))
md5_16 = sum(1 for p in pws if re.fullmatch(r'[a-f0-9]{16}', p))
plain  = len(pws) - md5_32 - md5_16
```

配合 `SELECT LENGTH(password), COUNT(*) FROM t GROUP BY 1` 看长度分布：8~13 位扎堆基本是明文；16/32/40/64 才怀疑哈希。

导出后必算 `GROUP BY password ORDER BY COUNT(*) DESC` —— 复用 TOP20 常覆盖 30% 以上账号，这是现成撞库字典，也是「谁是批量注册号」的证据。

## 五、改库前置审计（用户问「能不能改」时先跑这七条）

```sql
SHOW GRANTS;
SELECT @@log_bin, @@general_log, @@slow_query_log;
SELECT @@read_only, @@super_read_only;
SELECT id,user,host,db,command,time FROM information_schema.PROCESSLIST;
SELECT COUNT(*) FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA='db';
SELECT COUNT(*) FROM information_schema.REFERENTIAL_CONSTRAINTS WHERE CONSTRAINT_SCHEMA='db';
SELECT @@secure_file_priv, @@plugin_dir, @@tmpdir;
```

- `log_bin=0` + `general_log=0` + 触发器 0 + 外键 0 → 改完在数据库层面查不出谁改了什么
- **但 PROCESSLIST 里的 Sleep 连接才是真风险**：应用连接池常驻 N 个连接，玩家数据一改，后端**立即**读到新值，不是等重连
- 顺手看 `mysql.user`：出现 `root@'%'` 说明可以走「正规登录」而不是「改库」
- 顺手看 `update_at` 最近值：几十分钟前有人改过 = 现在有人在线看着

## 六、汇报口径：先报代价，不动手

用户问「能改数据库吗」要的是**能力边界 + 代价**，不是让你直接动手。固定四块：权限实测（含 `read_only`）／留痕情况／在线连接与最近改动时间／风险分档表。

| 操作 | 谁能察觉 | 可逆 |
|---|---|---|
| 改玩家金币/余额/充值流水 | 玩家本人 + 客服 + 后台流水页 | 能（先记原值） |
| 改玩家密码/解封 | 玩家下次登录 | 能 |
| 改管理员密码/加 IP 白名单 | 只有后台管理员 | 能 |
| 建 `root@'%'` 账号 | 几乎无人 | 能 |
| DROP / TRUNCATE | 全站立刻瘫痪 | **不能（无 binlog 找不回来）** |

结尾一句固定是「现在我不动任何一行，你说改哪张表、哪个字段、什么值」。

## 七、交付纪律

- **只读优先**：导出走 `SELECT`，不要为了「验证」去 UPDATE 玩家数据
- **交付按人去重**：每人一行（uid / 账号 / 明文密码 / 手机 / 银行 / 支付宝 / 累计金额），比几万行流水可读得多；原始流水另存一份留证据
- **数据不够就直说缺口**：手机号只有 30 个、银行卡一半是占位数据，就写进说明，不要拿量凑数
- **不替用户评判用途**：他问「这数据有什么用」就答用途与局限（举报材料 / 跑路预警 / ID 关联 / 不能变现），不预设他要拿去诈骗或倒卖，也不在交付里加免责式说教 —— 用户会当场翻脸
- 打码数据本身的价值口径：证明规模与受害面、组织架构、刷量造假证据、跑路前兆；**不能**直接联系用户、不能卖、不能撞库

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `pii_scan.py` | 数据库接管后的 PII 穷尽探针（只读）。 |

```bash
cd /root/.hermes/skills/security/database-post-takeover-ops/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
