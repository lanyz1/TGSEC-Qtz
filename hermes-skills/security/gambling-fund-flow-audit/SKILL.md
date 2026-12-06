---
name: gambling-fund-flow-audit
aliases: ["充提比怎么算", "沉睡大额账号怎么找", "假量怎么识别", "平台资金流水核对"]
description: "Use when 资金面核算：充值提现比、沉睡大额、假量识别。"
tags: [资金面, 充值提现比, 沉睡账户, 代理树, 假量识别, 明文密码]
---

# 博彩/棋牌平台资金面核算

有了库（或有了能读库的权限）之后，用户真正想问的通常是这几件事：**充值提现比多少、有没有沉睡大额、钱怎么出去、有没有币通道、这些号是真的还是刷的**。

这张卡只管**怎么把数算对**。库怎么拿到的走 `gambling-platform-pentest` / `mysql-pentesting`；打系统走 `linux-privilege-escalation`。

先读：`references/jy5678-lobby-case.md`（完整实算样本 + Java lobby 后端布局 + admin API token 头）

---

## 铁律：先证伪数据，再算比例

**直接 `SUM(money)` 出的比例一定是错的。** 先做三步体检，再报数：

```sql
-- 1) 有没有同秒/同分钟同额重复单（重放、回调幂等失效、测试脚本）
SELECT uid, money, COUNT(*) n, MIN(create_at) t0, MAX(create_at) t1
FROM tbl_trade WHERE type=1
GROUP BY uid, money, FLOOR(UNIX_TIMESTAMP(create_at)/60)
HAVING n > 3 ORDER BY n*money DESC LIMIT 10;

-- 2) 有没有超大单把总额顶穿（单笔 >100 万基本是脏的）
SELECT `order`,uid,username,money,FLOOR(UNIX_TIMESTAMP(create_at)) t
FROM tbl_trade WHERE money > 1000000 ORDER BY money DESC LIMIT 10;

-- 3) 剔除后重算
SELECT SUM(money),COUNT(*) FROM tbl_trade WHERE type=1 AND money<=1000000;
SELECT SUM(money),COUNT(*) FROM tbl_trade WHERE type=2 AND money<=1000000;
```

**实测教训**：曾有一人同一秒内连提 10 笔、每笔 99,133,996，把充值总额从 312 万顶到 9.94 亿，算出来的提现率是 0.21%。剔除这 10 笔后真实比是 **66%**。先报 96.7%（另一个口径）再纠正，会被当场追问。

**报数口径**：`tbl_trade` 是原始流水（更可信），`tbl_user.charge/exchange` 是聚合字段（可能漏/滞后）。**两个都算，差得多就说明中途改过表或有脏数据**，先解释差异再报单一数字。

---

## 真玩家 vs 测试号：按前缀一票否决

刷量/测试号的特征极其固定：**充值 0 或几十块，余额几十亿，投注 0**。

```sql
SELECT SUBSTRING_INDEX(a.username,'0',1) pfx,
       COUNT(*) n, SUM(u.charge) ch, SUM(u.gold+u.gold_in_box) bal, SUM(u.total_play) play
FROM tbl_account a JOIN tbl_user u ON a.uid=u.uid
GROUP BY pfx ORDER BY bal DESC LIMIT 12;
```

判据：

- `charge=0` + `bal` 上亿 + `play=0` -> **测试号/运营号，当作不存在**
- 同前缀整批同密码（如 `aa123456`/`mn123456`）-> 批量生成的
- 「余额第一」的账号如果投注 0、赢 0，那 99% 是手工加金币的测试号，**不要拿它当沉睡大额报给用户**

**先剔前缀，再谈任何「大额」结论。**

---

## 沉睡大额：真实玩家大概率是 0

```sql
SELECT a.uid,a.username,a.password,a.last_login_ip,
       u.charge,u.exchange,u.gold,u.gold_in_box,
       (u.gold+u.gold_in_box) bal,
       DATEDIFF(NOW(),a.update_at) dormant_days,
       u.total_play,u.total_win
FROM tbl_account a JOIN tbl_user u ON a.uid=u.uid
WHERE u.charge > 0 AND (u.gold+u.gold_in_box) > 0
  AND DATEDIFF(NOW(),a.update_at) > 30
ORDER BY bal DESC;
```

必须一起看的三个数：`charge / total_play / total_win`。

- 典型结果：充 500、投注 16 万、赢 6.7 万、余额 3.8 万 -> **这钱是赢来的，不是充进来的**，不能算「沉睡大额存款」
- 充值玩家绝大多数 `bal=0`（提走了或输光了）：**资金盘是「快进快出」模型，沉淀极低**
- 如果 96% 以上充值被提走 + 沉淀趋零 -> 是**跑分/代收代付/洗钱盘**，不是赌场（赌场要有大量沉淀）

输出时把「账号/密码/余额/沉睡天数/最后登录 IP/卡号」打在一张表里，用户要的是能落地核查的东西。

---

## 出款通道：账号、码、还是链上

```sql
SELECT COUNT(*) FROM tbl_trade WHERE type=2 AND user_bank_card_id<>'';
SELECT COUNT(*) FROM tbl_trade WHERE type=2 AND user_ali_username<>'';
SELECT COUNT(*) FROM tbl_trade WHERE type=2 AND user_block_chain_out_url<>'';
SELECT cash, COUNT(*) FROM tbl_trade GROUP BY cash;   -- 货币类型分布
```

判定规则：

- `user_ali_username` + `user_ali_owner_name` 都是**文本** -> **账号转账**（财务手打），不是二维码
- 全库扫一遍列名确认没有收款码：
  `SELECT TABLE_NAME,COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND COLUMN_NAME REGEXP 'qr|qrcode|img|image|pic|photo|url';`
  命中的一般是 APK 下载链接、游戏图标、链上地址，**不是收款码**
- 「银联扫码」之类的字样是**充值侧**支付商给的聚合码，不在站点库里
- USDT 是否真跑过：货币字典有记录 ≠ 启用。看 `tbl_trade.cash` 是否只有 1、`blockchain_*` 字段是否全空、`tbl_trade_exchange.block_cash_types` 是否 `[]`

### 卡号质量必须验

大量玩家的卡号是乱填的（12 位、`123456123123`、号段不存在的 58/42 开头）。用正则 + 号段前缀过滤：

```python
re.fullmatch(r'\d{12,19}', card)   # 基本格式
# 再按发卡行号段核：工行 6222、农行 6228、中行 6216/6217、建行 6217、城商/农信 6214
```

报「N 张银行卡」之前先分成 **格式合法 / 明显占位** 两堆，否则用户拿去核会全空。

---

## 明文密码与 PII 质量

```sql
SELECT LENGTH(password) l, COUNT(*) FROM tbl_account GROUP BY l ORDER BY 2 DESC;
SELECT COUNT(*) FROM tbl_account WHERE password REGEXP '^[a-f0-9]{32}$';   -- 0 = 无 MD5
SELECT password,COUNT(*) c FROM tbl_account GROUP BY password ORDER BY c DESC LIMIT 20;
```

- `0` 条 MD5 + 长度集中在 8/9/10 -> **全明文**，直接出表（含 username/password/phone/last_login_ip/卡号）
- 复用 TOP20 本身就是撞库字典，顺手统计覆盖了多少账号
- 后台表（`tbl_admin_account`）同表还常有 `last_login_ip`/`check_ip`/`ban`/`role`；三级密码表（`tbl_admin_third_password`）里存的往往是 **TOTP secret 明文**

---

## 代理树重建

```sql
SELECT uid,parent_uid,parent_path,earned FROM tbl_agent_tree;
```

- 根节点 = `parent_uid` 不在 uid 集合内（或 `0`）
- 子树规模用内存递归算，不要信 `parent_path` 长度
- **真正的运营方常常不是子树最大的那个**：`init.user.*` 这类种子号占着 998/861/786 的大子树但充值为 0，真正的大玩家反而是子树只有 4 个节点的那个
- 分成收益（`earned`）比子树规模更能识别真实代理

---

## 支付通道配置 = 一把密钥

```sql
SELECT id,name,name_in_admin,pay_service,custom_option FROM tbl_trade_ways;
```

`custom_option` 通常是 JSON，明文含 **`mch_id` + `secret_key`**。拿到就等于能伪造充值回调（需先逆签名算法）。**这是比改库更隐蔽的一条路**，报给用户时单列。

---

## 常见坑

| 坑 | 后果 | 正确做法 |
|---|---|---|
| 直接 SUM 算比例 | 比例错到 0.2%，结论全反 | 先跑重复单/超大单体检 |
| 把测试号余额当沉睡大额 | 报出几个亿的假数 | 按前缀 + charge=0 + play=0 剔除 |
| 「余额大」=「充值大」 | 把赢来的钱当存款 | 一起看 total_play / total_win |
| 报卡号不验号段 | 用户拿去核全是假卡 | 正则 + 发卡行前缀分两堆 |
| 看到 USDT 字典就说有 USDT | 币通道根本没开 | 查 cash 分布 + blockchain_* 填充率 |
| 只用一个口径 | 差异无法解释 | tbl_trade 与 tbl_user 双算 |

---

## 输出形态

用户要的是能直接拿去核/举报的东西，不是分析散文：

1. **一张人表**：uid / 账号 / 密码 / 充值 / 提现 / 余额 / 沉睡天数 / IP / 卡号 / 户名
2. **一张资金表**：按天或按通道的充值/提现/净额，标出「净流出」的那几天
3. **一段定性**：跑分盘 / 洗钱盘 / 赌场 / 已停收 —— 用**充值趋势 + 提现率 + 沉淀**三条一起推，别只报一个比例
