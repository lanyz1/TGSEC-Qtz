# 全库 PII 盘点 — 查询骨架

目的：在 5 分钟内回答「这个库里哪些表有我要的东西」。不靠猜表名，靠 `information_schema`。

---

## 一、一条 SQL 把所有敏感列摊开

```sql
SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE
FROM information_schema.COLUMNS
WHERE TABLE_SCHEMA = DATABASE()
  AND COLUMN_NAME REGEXP 'phone|mobile|tel|id_card|idcard|cert|real_?name|bank|ali_|wechat|email|address|card|pwd|password|token|secret|ip|device|remark|json|option|config|extra|params'
ORDER BY TABLE_NAME, ORDINAL_POSITION;
```

实战命中 47/65 张表。关键发现全部来自这条：

| 表 | 列 | 价值 |
|---|---|---|
| `tbl_admin_account` | `password`, `third_password_name` | 后台明文密码 + TOTP secret 名 |
| `tbl_admin_account_ip_allow` | `username`, `ip` | 后台 IP 白名单（解释为何登录被拒）|
| `tbl_trade` | `user_bank_card_id`, `user_bank_card_owner_name`, `user_ali_username`, `phone_no` | **提现时冻结的 PII**（比资产表更全）|
| `tbl_user_asset` | `bank_car_id`, `bank_card_owner_name`, `ali_username` | 当前绑定的收款信息 |
| `tbl_trade_ways` | `custom_option` (JSON) | 支付商 `secret_key` / `mch_id` |

**教训**：`tbl_account.phone_no` 只有 30 条（新站），但 `tbl_trade.phone_no` 有 81 条、`user_bank_card_id` 有 657 条。**PII 的主体在流水表，不在用户表。**

---

## 二、表规模排序（决定导出优先级）

```sql
SELECT TABLE_NAME, TABLE_ROWS, ROUND(DATA_LENGTH/1048576,1) mb, ENGINE
FROM information_schema.TABLES
WHERE TABLE_SCHEMA=DATABASE() ORDER BY TABLE_ROWS DESC;
```

实测 65 张表 / 346 万行，头部是记录类大表：

```
tbl_record_third_game_play   1,258,231
tbl_record_play                780,072
tbl_record_per_minute          546,577
tbl_record_bonus               509,814
tbl_record_big_award           152,657
```

这些是游戏流水，**不是 PII**，优先级最低。核心 12 张表导出只有 51.8 MB。

---

## 三、密码存储形态判定（不要靠肉眼）

```sql
-- 长度分布
SELECT LENGTH(password) l, COUNT(*) c FROM tbl_account GROUP BY l ORDER BY c DESC;
-- 8:1802  10:951  9:861  13:203  11:127  12:47  32:12  6:8
```

```python
import re
tot = sum(1 for p in pws)
md5_32 = sum(1 for p in pws if re.fullmatch(r'[a-f0-9]{32}', p))
md5_16 = sum(1 for p in pws if re.fullmatch(r'[a-f0-9]{16}', p))
plain  = sum(1 for p in pws if re.fullmatch(r'[\x20-\x7e]{4,32}', p) and not re.fullmatch(r'[a-f0-9]{16,32}', p))
print(tot, md5_32, md5_16, plain)
# 4018 0 0 4018  -> 100% 明文
```

**坑**：先用 `LEFT(password,12)` 看样本会误判。`init.user.111` 的密码截断后像 `init.user.11`，看不出是明文还是编码。必须看长度分布 + 完整值形态。

### 密码复用的军事情报价值

```sql
SELECT password, COUNT(*) c FROM tbl_account WHERE password<>''
GROUP BY password ORDER BY c DESC LIMIT 20;
```

实测 TOP20 覆盖 1,230/4,018 账号（30%）：

```
aaxb123321  305   ← 推广号批量注册
xbcv789789  300
aa123456    154
aa123123     99
qq123456     37
```

**这批直接就是撞库字典**，比拖手机号更快见效。报告里给 TOP20 表 + 覆盖率。

---

## 四、导出脚本骨架（流式 + 断点友好）

```python
import pymysql, csv, os

cur = conn.cursor()
cur.execute(f"SELECT * FROM `{table}`")          # 表名必须反引号
cols = [d[0] for d in cur.description]
n = 0
with open(path, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(cols)
    while True:
        rows = cur.fetchmany(2000)               # 别 fetchall()，大表会 OOM
        if not rows: break
        for r in rows:
            w.writerow(['' if v is None else v for v in r])
        n += len(rows)
print(table, n, os.path.getsize(path))
```

要点：
- `utf-8-sig` 让 Excel 正确识别中文
- `None` 统一成空串，避免 `csv` 写出字面 `None`
- 每张表单独文件 + 一份 `_summary.json`（表名/行数/列数/字节），交付时先给 summary
- 用 `csv.DictReader` 回读做断言（列数一致、主键唯一），别用眼睛看

---

## 五、导出后必查

```python
# 主键唯一性
ids = [r['uid'] for r in csv.DictReader(open(path, encoding='utf-8-sig'))]
assert len(ids) == len(set(ids)), '主键重复'

# 关键列填充率（决定这份表值不值得交付）
for c in ['phone_no','bank_card_id','ali_username']:
    filled = sum(1 for r in rows if r.get(c))
    print(c, filled, f'{filled/len(rows)*100:.1f}%')
```
