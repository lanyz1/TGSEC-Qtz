# PII 字段地图与判定口径

通用化整理，不含具体目标标识。按表型检索，不要按表名猜。

---

## 一、字段地图（命中即查）

### 交易 / 提现流水表（最高价值）

```
uid, username
phone_no                        ← 申请提现时填的联系电话
user_bank_name                  ← 银行名
user_bank_addr                  ← 开户行
user_bank_card_id               ← 卡号（12~19 位）
user_bank_card_owner_name       ← 持卡人真实姓名
user_ali_username               ← 支付宝账号（手机号或邮箱）
user_ali_owner_name             ← 支付宝实名
money, cost, exchange_rate, back_cash
finance_status, channel, create_at
```

**为什么这些行比账号表更值钱**：每一行是「提现那一刻的收款信息快照」。玩家后来换卡、改实名，历史行不变。所以同一个 uid 可能有多套卡，按 `create_at DESC` 取最新，按 uid 去重后就是一份「人 → 真名 → 卡号」的干净对照。

### 玩家账号表

```
uid, username, password, phone_no, device, bind_device,
last_login_ip, last_login_device_info, login_times, ban, create_at
```

- `password` 先判形态（见 §三），不要假设是哈希
- `bind_device` / `last_login_device_info` 是设备指纹，做多账号同人归并很有用
- `ban` 字段常常是 0 但前端仍报「账号已被封禁」→ 拦截在 role / channel / IP 层，不在 ban

### 管理员表

```
username, password,
second_password_open, second_password_name,
third_password_open,  third_password_name,
role, channel, ban, check_ip, last_login_ip, update_at
```

- `role` 与 `channel` 的对应关系决定权限层级（role=1 通常是超管）
- `update_at` 是最便宜的「有没有人在线」指标：几十分钟前有更新 = 管理员正在操作
- 后台报封禁但 `ban=0` 时，去查 IP 白名单表（`*_ip_allow`），而不是继续猜密码

### 二级 / 三级密码表（TOTP secret 库）

```
name, password, description, ...
```

32 位以上全大写 base32 串（`A-Z2-7`）= **TOTP secret 明文**，可直接算 6 位动态码，不是哈希。`description` 字段常写着用途，例如「文件导出」——意味着后台导出功能需要这个动态码，拿到 secret 就等于拿到导出权限。

### 上下级 / 代理树

```
uid, parent_uid, parent_path, earned, query_open, create_at
```

建树方法：

```python
from collections import defaultdict
parent = {t['uid']: t['parent_uid'] for t in tree}
children = defaultdict(list)
for t in tree:
    children[t['parent_uid']].append(t['uid'])
roots = [t['uid'] for t in tree if t['parent_uid'] not in parent]

for r in roots:
    stack, cnt = [r], 0
    while stack:
        n = stack.pop(); cnt += 1
        stack.extend(children.get(n, []))
    print(r, cnt)   # 根的子树规模
```

- `parent_path` 若已存成 `a,b,c` 形式，直接 `count(',')` 得深度；父节点已被删时 `parent_uid not in parent` 就是根
- 子树规模最大的根 + `init.user.*` 这类测试账号名 = 批量注册的推广号，不是真人
- 树里同时 LEFT JOIN 资产表，得到「每个节点带银行卡/支付宝」的完整档案

---

## 二、占位数据识别（别把测试数据当成果交付）

| 特征 | 判断 |
|---|---|
| 卡号 `345345345345` / `666666666666` / 连号重复 | 占位 |
| 持卡人姓名 = `gv`、`fggh`、`345345`、`某些`、`第一学期` | 测试输入 |
| 用户名 `init.user.*` | 系统初始化号 |
| 用户名即密码（`qq147258` / `qsp55555`） | 早期批量建的号 |
| 手机号 `13800138000`、`18888888888` | 示例号 |

统计口径要给两个数：**格式合法的条数** / **总条数**。只报总量会被当成注水。

---

## 三、密码形态判定

```sql
SELECT LENGTH(password) l, COUNT(*) c FROM t GROUP BY l ORDER BY c DESC;
```

| 长度分布 | 结论 |
|---|---|
| 6~13 位扎堆 | 明文（几乎确定） |
| 16 / 32 / 40 / 64 位单一峰 | 哈希，进 hashcat 或查表 |
| 混合（多数 8 位 + 少量 32 位） | 混合存储，32 位那批才是哈希 |

再用正则确认：`^[a-f0-9]{32}$` 命中数 = 0 且长度分布集中在 8~13 → **100% 明文**。

复用统计（撞库字典）：

```sql
SELECT password, COUNT(*) c FROM t WHERE password<>''
GROUP BY password ORDER BY c DESC LIMIT 20;
```

同一个强密码出现在 300+ 账号上，通常不是「用户习惯」而是**运营方批量开的推广号**——这同时是刷量证据。

---

## 四、改库前置审计的解读

| 观测 | 含义 |
|---|---|
| `log_bin=0` | 无 binlog。改完无法按时间点回滚，也查不出谁在什么时候改了什么 |
| `general_log=0` | 无查询日志。SQL 语句不留痕 |
| 触发器 0 | 改 A 表不会连带触发 B 表写入，副作用可控 |
| 外键 0 | 可以随意 INSERT 孤立记录，不会被约束拦 |
| `read_only=0` | 不是只读从库，写操作真的会落地 |
| PROCESSLIST 中 N 个 Sleep 的 `root@localhost` | 应用连接池。**这是唯一真正的风险源**：改完立刻被读走 |
| `mysql.user` 有 `root@'%'` | 存在「正规登录」路径，不必改库 |

---

## 五、典型误区

1. **只看账号表就以为没 PII** —— 手机号可能全在交易表里，账号表是空的
2. **把 `/user/...` 接口打穿就以为拿到库** —— 接口层脱敏和数据库脱敏是两件事，见 SKILL.md §三
3. **拿到管理员明文密码就以为能进后台** —— 还有 `check_ip` / IP 白名单 / 二级三级密码三道门
4. **把 TOTP secret 当哈希去爆破** —— 它是 base32 明文 secret，直接算码，爆破毫无意义
5. **改了库以为神不知鬼不觉** —— 应用连接池立刻读到新值，玩家下次操作就发现
