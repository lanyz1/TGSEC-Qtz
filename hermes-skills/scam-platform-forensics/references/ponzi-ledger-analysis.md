# 台账分析：公式、脚本、输出模板

## 数据源对照

| 数据 | 字段 | 用途 |
|---|---|---|
| 充值订单导出 | 用户ID / 金额 / 状态 / 备注 / 创建时间 | 真实流入 |
| 提现订单导出 | 用户ID / 金额 / 实际到账 / 状态 / 收款姓名 / 收款账号 / 创建时间 | 真实流出 + 受害者银行卡 |
| credit_logs | user_id / wallet_code / num / action_type / remark / created_at | 账面变动（补贴、收益、调账） |
| operation-logs | admin_name / method / path / params / created_at | 操作侧证据 |

**优先用订单导出算钱，credit_logs 只用来解释账面。** credit_logs 里的 `num` 带符号，且包含补贴、签到奖励、抽奖、红包等大量非资金动作，直接求和会严重失真。

## 月度聚合

```python
import openpyxl, collections

def read_xlsx(p):
    wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    hdr = [str(h) if h is not None else '' for h in rows[0]]
    return [dict(zip(hdr, r)) for r in rows[1:] if r]

def num(v):
    try: return float(v or 0)
    except Exception: return 0.0

def mon(s):
    s = str(s or '')
    return s[:7] if len(s) >= 7 else '?'

IN  = collections.defaultdict(lambda: [0.0, 0])   # 月 -> [金额, 笔数]
OUT = collections.defaultdict(lambda: [0.0, 0])
REJ = collections.Counter()

for r in recharge_rows:
    note = str(r.get('备注') or '')
    if '失败' in note or 'refused' in note:      # 支付接口失败的单要剔掉
        continue
    m = mon(r.get('创建时间'))
    IN[m][0] += num(r.get('金额')); IN[m][1] += 1

for r in withdraw_rows:
    m = mon(r.get('创建时间')); st = str(r.get('状态'))
    if '已完成' in st:
        OUT[m][0] += num(r.get('实际到账') or r.get('金额')); OUT[m][1] += 1
    elif '拒绝' in st:
        REJ[m] += 1

for m in sorted(set(IN) | set(OUT)):
    i, ic = IN.get(m, [0, 0]); o, oc = OUT.get(m, [0, 0])
    ratio = ('%.0f%%' % (100 * o / i)) if i > 0 else ('∞' if o > 0 else '-')
    print('%-8s in=%12.2f(%4d) out=%12.2f(%4d) rej=%4d ratio=%s'
          % (m, i, ic, o, oc, REJ.get(m, 0), ratio))
```

## 损失排名

```python
import csv

r_by, w_by = collections.defaultdict(float), collections.defaultdict(float)
r_cnt, w_cnt = collections.Counter(), collections.Counter()

for r in recharge_rows:
    note = str(r.get('备注') or '')
    if '失败' in note or 'refused' in note: continue
    uid = r.get('用户ID')
    r_by[uid] += num(r.get('金额')); r_cnt[uid] += 1

for r in withdraw_rows:
    if '已完成' not in str(r.get('状态')): continue
    uid = r.get('用户ID')
    w_by[uid] += num(r.get('实际到账') or r.get('金额')); w_cnt[uid] += 1

rows = sorted(((r_by[u] - w_by.get(u, 0.0), u,
                r_by[u], r_cnt[u], w_by.get(u, 0.0), w_cnt[u])
               for u in set(r_by) | set(w_by)), reverse=True)

# 切测试号
real = [x for x in rows if str(x[1]).isdigit() and int(x[1]) >= 100]

with open('VICTIM_LOSS_RANK.csv', 'w', newline='', encoding='utf-8-sig') as f:
    wr = csv.writer(f)
    wr.writerow(['净损失','user_id','充值','充值笔数','提现到账','提现笔数','姓名','手机号','身份证号'])
    for net, u, r, rc, w, wc in real:
        L = ledger.get(str(u)) or {}
        wr.writerow(['%.2f' % net, u, '%.2f' % r, rc, '%.2f' % w, wc,
                     L.get('姓名',''), L.get('手机号',''), L.get('身份证号','')])
```

## 输出表模板

```markdown
| 月份 | 充值 | 笔数 | 提现到账 | 笔数 | 提现被拒 | 净流入 | 提现/充值 |
|---|---|---|---|---|---|---|---|
| 2026-06 | ... | 1174 | ... | 72 | 32 | ... | **32%** |
| 2026-07 | ... | 1849 | ... | 2995 | 1082 | ... | **425%** |
| 2026-08 | ... | 39 | 500.00 | 1 | 0 | ... | **0%** |
```

阶段结论按「建立信任 → 放水 → 收割 → 冻结」四段写，每段一句话 + 一个比值。

## 交叉验证清单

定稿前逐项过一遍，缺项就在报告里标「未验证」：

- [ ] 月度比值曲线和「集中充值窗口」是否吻合
- [ ] 操作日志的拒绝/开关时间点是否落在曲线塌陷处
- [ ] 公告里的承诺兑现日是否能由「周期起点 + 周期长度」推出来
- [ ] 「只充不提」人数 × 平均充值 ≈ 净流入量级
- [ ] 台账手机号抽 10 个走注册/登录 oracle 验真（返回「已注册/密码错误」= 真实存在）
- [ ] 账面补贴与真金差额单独列出，不并入涉案金额
