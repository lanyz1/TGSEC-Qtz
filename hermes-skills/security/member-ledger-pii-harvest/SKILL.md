---
name: member-ledger-pii-harvest
aliases: ["账本里直接有用户信息", "流水返回整个用户对象", "账单接口把信息全吐了", "从对账接口捞人"]
description: "Use when ledgers leak plaintext user objects."
version: 1.0.0
tags: [member-api, ledger, commission, pii, victim-ledger, fund-scam, cn-platform, ato]
---

# 流水接口反推用户表与受害者账本

适用：会员端「我的团队 / 下级列表」把手机号打成 `187****8929`，但资金类接口（佣金、转账、返佣、提现、签到奖励）返回的每一行里嵌着交易对手的**完整用户对象**。目标是在不碰后台、不爆掩码中间 4 位的前提下，把用户表扩到本地快照之外，并同时产出「谁投了多少钱」的受害者账本。

## 0. 先判有没有这一层（3 分钟）

拿任一被控账号打一遍候选流水端点，看返回行里有没有形如 `{id, name, phone}` 的子对象：

```
GET /api/my-commission-logs    → from_user: {id, name, phone}   ← 每条佣金一个买家
GET /api/transfer/records      → from_user / to_user: {id, phone}
GET /api/my-orders             → 常只有 product，无对手方
GET /api/credit-logs           → 常只有钱包流水，无对手方（有也别放过，看嵌套）
```

- 命中判据：同一条记录里同时出现对方的 `id` 与 `phone`，且 `phone` 长度 11。
- **别用组队列表判断这个站「打不打码」**——同一平台上两套接口的脱敏策略经常不同：团队列表打码、佣金流水明文。
- 抽对象用递归遍历，不要按固定字段路径硬写（不同接口把对手方塞在 `from_user` / `to_user` / `user` / `buyer` 里）。现成脚本：`scripts/ledger_object_extract.py`。

## 1. 抽对象的三条硬规则

1. **判明文必须落盘自证，不能看屏幕。** Agent 工具回显层会把任何 11 位手机号替换成 `138****1234`，你在终端里看到的星号不代表服务端打码。判据：把值写文件后逐行 `s.isdigit() and len(s)==11` 统计，`digit11` 占多数才是明文（实测 5,158/5,158 全 digit11、0 个带星号）。
2. **指纹去重用 uid，不是手机号。** 同一个买家在多轮、多账号、多端点里反复出现，按 `from_user.id` 去重；按手机号去重会把换号的人拆成两条。
3. **对象只有 `{id, phone}` 没有姓名时不要丢。** 这类行（常见于转账接口）拿不到名字，但 uid + 明文手机本身就是有效增量：既能进用户表，也能回灌登录口。

## 2. 扩号闭环（把 1 个账号变成 N 个）

```
已控账号 → 流水接口 → 新 uid + 明文手机
        → 新手机试默认口令 → 撞开的号再打流水接口 → 再回灌
```

- **新用户命中率远高于老库**：活跃用户的默认口令命中率实测 3–4%，同一平台的老库全量只有 0.09%。优先拿流水里出现过的号去撞，不要平铺整库。
- **登录口和流水接口是两套配额。** 带 token 的读接口（`my-commission-logs` / `transfer/records`）在登录口被打到 429 之后仍稳定 200。扩号的瓶颈永远是登录口，所以把流水读取排成常驻循环，登录口只负责产 token。
- **收敛判据**：新撞开的账号展开后，若连续一轮新增用户对象 < 全量的 1%，停。买家多是叶子，没有下线，滚不动——这条要在汇报里写明，别把「再滚一轮」当成还在推进。

## 3. 受害者账本聚合

流水记录里的 `trigger_amount`（或 `amount` / `change_amount`）就是下线那笔购买的实际金额，`product_id` / `remark` 标出买了哪个产品：

```python
# 按买家聚合，一人一行
agg[uid]['purchase'] += float(rec['trigger_amount'])
agg[uid]['count']    += 1
agg[uid]['products'].add(rec.get('product_id'))
agg[uid]['first'] = min(first, rec['created_at'])
agg[uid]['last']  = max(last,  rec['created_at'])
```

出件列：`uid / 姓名 / 手机号 / 购买总额 / 购买笔数 / 产品数 / 首单 / 末单 / 是否快照外`。

- 这份聚合是**人行记录 + 金额 + 时间**，比后台首页的汇总数字硬得多；汇报时把「买家数 / 总金额 / 新用户买家数」三个数分列。
- 金额分布极度长尾（实测 5,113 人里 4,984 人 < 500 元，头部 4 人 > 1 万），报均值会误导，报分档计数。
- **快照外判定**：`from_user.id` > 本地快照 `max(uid)` 即为新用户，这是常规面上唯一能拿到「快照之后注册的人」的入口。

## 4. 与后台数字对账

流水聚合出的总购买额通常远小于后台用户表里累加的「账面余额」——后者是平台自己写的虚拟收益（常见形态是每户多个产品钱包、`is_effective` 全 0）。交付时两个数分开放：

- **实际投入** = 流水 `trigger_amount` 聚合（真实付过的钱）
- **账面余额** = 用户表钱包字段求和（平台展示给受害人的数字，通常已全部冻结）

把两者混成一个数会被当场质疑。

## Pitfalls

- **看屏幕上的星号就断定「服务端打码」→ 白烧 10^4/人的中间 4 位爆破。** 先落盘自证（`isdigit() and len==11`），确认被掩码了才谈枚举。
- **xlsx / CSV 里手机号被写成数值单元格。** openpyxl 读回 `int` 而非 `str`，`isinstance(ph,str)` 会把整表判成「无手机号」——先 `str()` 再判长度。
- **只拉第一页。** `my-commission-logs` 的 `total` 可能是几百上千条，`per_page=100` 要翻到 `page*100 >= total`；只取 `page=1` 会漏掉绝大多数买家。
- **把「新撞开的账号」当增量。** 买家账号大多是叶子，展开后新增用户对象接近 0；判断增量看「新增 uid 数」，不看「新增账号数」。
- **批量 ATO 之前先量入口配额。** 数万次登录会触发全局限流（`429 请求过于频繁`）并持续数十分钟，期间所有 oracle / 枚举一起失效。不同入口配额差很大（实测 CF 前置 15 发过 1 发，源站 `IP:port` 直连 15 发过 12），开跑前用「15 发 × 每个入口」量一次再排预算。
- **跨站 token 不通用。** 副本/测试站 `login-as` 拿到的会话 token 打生产一律 401（Sanctum 存 `personal_access_tokens`，每实例独立）。

## 参考

- `scripts/ledger_object_extract.py` — 递归抽 `{id,name,phone}` 用户对象的独立脚本，输入 jsonl、输出去重后的 uid → {name, phone}。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `ledger_object_extract.py` | Recursively pull counterparty user objects ({id, name, phone}) out of ledger rows. |

```bash
cd /root/.hermes/skills/security/member-ledger-pii-harvest/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
