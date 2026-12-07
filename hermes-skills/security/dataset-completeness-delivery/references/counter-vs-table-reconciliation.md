# 平台计数器 vs 订单底表 — 对账骨架

资金面报告被打回，九成是这一条：报告里同时出现两个「总流水」，谁也说不清哪个是真的。
下面是从 <目标>（第四方支付，ThinkPHP + wanlshop）实测出来的对账配方。

## 一、先把三个数算出来并排

```python
import json, collections

paid = 0; n = 0; by_admin = collections.Counter(); by_ch = collections.Counter()
for line in open('dump/alipay_order.jsonl', encoding='utf-8'):
    r = json.loads(line)
    if int(r.get('paymenttime') or 0) <= 0:
        continue                      # 未支付的不进流水
    a = float(r.get('amount') or 0)
    n += 1; paid += a
    ad = r.get('admin')
    by_admin[ad.get('nickname') if isinstance(ad, dict) else str(ad)] += a
    by_ch[r.get('channel_name') or '(空/已删通道)'] += a
print(n, round(paid, 2))              # 底表口径，唯一可交付
print(by_admin.most_common())         # 会发现用户表里没有的昵称
print(by_ch['(空/已删通道)'])          # 已删通道吃掉的金额
```

再抓平台侧：

```python
# 应用/商户计数器：alipay_app_stats.jsonl 的 total_revenue / today_revenue / yesterday_revenue
# 通道计数器：通道列表接口的 total_success_price / previous_day_balance
```

三行并排写进报告，差额逐项归因。差额对不上的部分写「未解释差额」，不要硬凑。

## 二、<目标> 实录（可直接当模板）

| 口径 | 金额 | 笔数 |
|---|---|---|
| 订单底表（2026-09-02 → 10-28，57 天） | **¥13,619,251.83** | 235,001 |
| 应用计数器 `total_revenue`（216 个应用，主 129 / 子 87） | ¥6,879,422.43 | — |
| 通道计数器 `total_success_price`（290 个通道） | ¥5,738,975.41 | 157,680 |

差额归因：
- 已删通道：56,480 笔已支付单 `channel_name` 为空，¥1,320,194.18
- 已删商户「开工大吉」：725 笔 / ¥3,232,010.44（用户表已删，订单 `admin.nickname` 还在）
- 其余为「小程序预授权」类（占比 40.6%）的结算口径差

## 三、识别「已删账号」的三条证据

1. 订单按 `admin.nickname` 聚合，出现用户表/管理员表里没有的昵称。
2. 该昵称的均笔金额与主盘差一个物种（¥4,458 vs ¥13–63）——不是散户，是自营大额单。
3. 其金额恰好补上「主账号计数器 − 主账号底表」的缺口（表妹 923.2 万 + 开工大吉 323.2 万 + 12.1 万 ≈ 计数器 1,258.6 万）。三条对齐才敢写「子账号」。

## 四、底表是不是全量：用 id 跨度反查

```python
ids = [int(r['id']) for r in map(json.loads, open('dump/alipay_order.jsonl'))]
print(min(ids), max(ids), max(ids)-min(ids)+1-len(set(ids)))
```

<目标>：id 237,024 → 578,423，行数 341,369，区间内只缺 35 行 —— 但头部缺号 237,023，
说明**更早的订单已被物理删除**，底表只覆盖最近 57 天。这个结论必须写进报告，
否则「累计流水」会被理解成开业至今。

## 五、报告措辞

- 底表口径：「已支付 ¥X（N 笔，起止时间）」
- 计数器口径：「平台计数器显示 ¥Y，仅统计现存应用/通道，与底表差 ¥Z（已删通道/账号）」
- 永远不要在一个小节里只写「累计收款 ¥Y」而不说口径。
