---
name: data-join-assembly
aliases: ["几个接口拼一张表", "id能不能join起来", "能不能拼出完整人员档案", "joinkey怎么选", "几份JSONL差字段怎么合"]
description: >-
  多接口拼装工序卡。触发：A 接口给 id + 打码手机号、B 接口给 id + 真名、C 接口给 id + 银行卡，
  单个接口都是「半张表」；或手里三四个 JSONL / xlsx 各差一半字段；或要回答「能不能拼出一份完整
  人员档案」。产出：字段来源表 + join key 选型依据 + 主表（行数不丢不涨）+ 完整度自证
  （每列非空率、覆盖率分母、冲突表、净新增口径）。
group: biz
chain_stage: ⑪ 拿权后·数据拼装
absorbed:
  - 数据拼装散卡（字段表 / join key / 拼装顺序 / 完整度证明 四段归一）
  - masked-pii-join-recovery §0 遮罩规则 / §2 两侧唯一性 / §3 碰撞血案
  - dataset-completeness-delivery §一 口径 / §二 缺口归因 / §三 canary 双向
version: 1.0.0
---

# 多接口拼装（字段表、join key、拼装顺序、完整度自证）

## 一、触发信号

- 单个接口都是「半张表」：用户列表 `id + 打码手机号`、实名审核 `user_id + 真名 + 证件号`、资金流水 `user_id + 卡号 + 金额`、地址表 `user_id + 收货人 + 地址`。
- 同一实体在不同源里主键命名不同：`id / uid / user_id / member_id / userId`，且类型不一致（`1` vs `"1"`）。
- 有遮罩字段待还原（`138****1234`、`110101********1234`、`王*阳`），同时站内另有一份明文语料（后台导出、佣金流水、短信日志、工单台账）。

## 二、判据（行数不丢不涨 + 每列有分母）

| 级别 | 门槛 | 记什么 |
|---|---|---|
| `join-confirmed` | 四向成立：① **左表行数守恒**：拼装后行数 == 主表行数（丢行=写成 inner join，涨行=右表 key 重复产生笛卡尔）② join 命中率有分母（`命中/左表总数`）③ 关键列能从**第二个独立源交叉验证**（手机号/证件号在另一张表里同值，一致率 ≥ 抽样阈值）④ 遮罩还原走「两侧唯一 + 第二锚点」，冲突单独落表 | 字段来源表 + 行数守恒对比 + 命中率 + 交叉一致率 + `conflict.csv` 行数 |
| `join-unverified` | 拼出来了但命中率 < 30%、或未做冲突核验、或只在一张表内自连 | 命中率与未做的事，只进台账 |
| `join-hint` | 字段表与 key 已定、候选 key 命中率采样跑过，但主表未拼装 | 字段表 + 各候选 key 的命中率 |
| `false-positive` | ① 用错 key 导致行数暴涨被当成「数据变多了」② 遮罩还原只做「号码侧唯一」（见 §五·1，实测 31% 脏数据）③ 主表是快照库却写成实时全量 ④ 拼装后仍全是打码值 | 写明排除依据与正确口径 |

硬门槛：**报「净新增」不报总数**。`拼装后总关联 52,159` 里可能一半原本就有映射；报告写 `净新增 22,098 条关联 / 21,892 个新号`。

## 三、命令

### 3.1 字段来源表（先盘点，别急着拼）
```bash
mkdir -p <RUN>/10-join; for f in <RUN>/07-dump/*.jsonl; do echo "== $(basename "$f")"
  head -200 "$f" | jq -r 'paths(scalars) | join(".")' | sort | uniq -c | sort -rn | head -25; done
```
填成表（这张表是交付物的一部分）：`id`（member/list，100%，主键）、`mobile`（member/list，99.2%，遮罩）、`real_name`/`id_card`（verify-logs，61.4%，仅实名用户）、`bank_card`（withdrawRecord，22.1%，仅提现过的人）、`parent_id`（member/list，88%）、`amount`（fundDetail，100%）。

### 3.2 join key 选型 + 唯一性（类型归一与重复检查）
```bash
# 类型归一：int vs str 是拼装失败的第一大原因；右表 key 必须单侧唯一，否则笛卡尔膨胀
A=<RUN>/07-dump/member.jsonl; Bv=<RUN>/07-dump/verify.jsonl
for k in id uid user_id member_id phone mobile email; do
  a=$(jq -r "select(.$k!=null)|(.$k|tostring)" "$A" | sort -u); b=$(jq -r "select(.$k!=null)|(.$k|tostring)" "$Bv" | sort -u)
  na=$(printf '%s\n' "$a" | wc -l); i=$(comm -12 <(printf '%s\n' "$a") <(printf '%s\n' "$b") | wc -l)
  printf 'key=%-10s keys=%-7s hit=%-7s rate=%s\n' "$k" "$na" "$i" "$(awk -v i="$i" -v a="$na" 'BEGIN{printf "%.1f%%", a?i*100/a:0}')"
done
jq -r 'select(.user_id!=null)|(.user_id|tostring)' "$Bv" | sort | uniq -d | head
```

### 3.3 拼装（左表为主，left join，行数守恒断言）
```python
# assemble.py —— 右表按 key 建唯一索引（dup 计数报出来），left join，断言行数守恒
import json, csv, sys
from collections import defaultdict
L = lambda p: [json.loads(l) for l in open(p, encoding='utf-8-sig') if l.strip()]   # utf-8-sig：能吃带 BOM 的导出件
def index(rows, kf, name):
    idx, dup = {}, 0
    for r in rows:
        k = kf(r)
        if k in (None, '', 'None'): continue
        if str(k) in idx: dup += 1; continue
        idx[str(k)] = r
    if dup: print(f'[warn] {name} duplicate keys skipped={dup}', file=sys.stderr)
    return idx
base = L('<RUN>/07-dump/member.jsonl')                       # 左表：全量用户
tv = index(L('<RUN>/07-dump/verify.jsonl'), lambda r: r.get('user_id'), 'verify')
tf = index(L('<RUN>/07-dump/fund.jsonl'),   lambda r: r.get('user_id'), 'fund')
ta = index(L('<RUN>/07-dump/address.jsonl'),lambda r: r.get('user_id'), 'address')
w = csv.writer(open('<RUN>/10-join/person.csv', 'w', newline='', encoding='utf-8'))
w.writerow(['uid','mask_mobile','phone','real_name','id_card','bank_card','addr','amount_sum','parent_id','src'])
hits = defaultdict(int); n = 0
for r in base:
    k = str(r.get('id') or '')
    if not k: continue
    n += 1
    v, f, a = tv.get(k), tf.get(k), ta.get(k)
    hits['verify'] += bool(v); hits['fund'] += bool(f); hits['address'] += bool(a)
    src = '+'.join(x for x, y in (('member',1),('verify',v),('fund',f),('address',a)) if y)
    w.writerow([r.get('id'), r.get('mobile'), r.get('phone') or '', (v or {}).get('real_name',''),
                (v or {}).get('id_card',''), (f or {}).get('bank_card',''), (a or {}).get('addr',''),
                (f or {}).get('total',''), r.get('parent_id'), src])
print(f'left_rows={n} base={len(base)} verify={hits["verify"]} fund={hits["fund"]} addr={hits["address"]} | ASSERT_conserved={n == len(base)}')
```
`wc -l person.csv` 必须是 `base_rows + 1`。多了看 `[warn]` 是哪张表 key 重复；少了说明 left join 写成了 inner join。

### 3.4 遮罩还原（两侧唯一 + 第二锚点，冲突落表）
```python
# demask_join.py —— 恒序遮罩 × 明文语料；只采信两侧唯一或昵称锚点，其余进 conflict
import json, csv
from collections import defaultdict, Counter
mask = lambda p: p[:3] + '*' * (len(p) - 7) + p[-4:] if len(p) >= 7 else p
corpus = set()
for l in open('<RUN>/07-dump/fund.jsonl', encoding='utf-8-sig'):
    r = json.loads(l)
    for k in ('phone','mobile','from_phone','to_phone'):
        v = str(r.get(k) or '').strip()
        if v.isdigit() and len(v) == 11: corpus.add(v)
PMASK = defaultdict(list)
for p in corpus: PMASK[mask(p)].append(p)
ents = [json.loads(l) for l in open('<RUN>/07-dump/member.jsonl', encoding='utf-8-sig')]
MMASK = Counter(str(e.get('mobile') or '') for e in ents if e.get('mobile'))   # 必须全表 Counter，不能抽样
rows, conflict, st = [], [], Counter()
for e in ents:
    m = str(e.get('mobile') or '')
    if not m: st['no_field'] += 1; continue
    c, ne = PMASK.get(m, []), MMASK.get(m, 0)
    if not c: st['no_phone'] += 1; rows.append([e.get('id'), m, '', 'no_phone']); continue
    if len(c) == 1 and ne == 1: st['solo_solo'] += 1; rows.append([e.get('id'), m, c[0], 'solo_solo']); continue
    tail = ''.join(ch for ch in str(e.get('nickname') or e.get('remark') or '') if ch.isdigit())[-4:]
    pick = [x for x in c if tail and x[-4:] == tail]
    if len(pick) == 1: st['nick4'] += 1; rows.append([e.get('id'), m, pick[0], 'nick4'])
    else: st['amb'] += 1; conflict.append([e.get('id'), m, '|'.join(c[:8]), ne, 'amb'])
cw = csv.writer(open('<RUN>/10-join/demask.csv','w',newline='',encoding='utf-8'))
cw.writerow(['uid','mask','phone','tag']); cw.writerows(rows)
cw = csv.writer(open('<RUN>/10-join/conflict.csv','w',newline='',encoding='utf-8'))
cw.writerow(['uid','mask','candidates','entities','reason']); cw.writerows(conflict)
print(dict(st))
```
只有 `solo_solo + nick4` 算采信，`amb` 一律进 `conflict.csv`，**不静默丢弃**。

### 3.5 完整度证明 + 净新增口径（每列有分母 + canary 双向 + 交叉验证）
```bash
python3 - <<'PY'
import csv
rows = list(csv.DictReader(open('<RUN>/10-join/person.csv', encoding='utf-8')))
n = len(rows); print('base_rows =', n)
for c in rows[0].keys():
    k = sum(1 for r in rows if str(r[c]).strip()); print(f'  {c:12s} {k:7d}  {k*100/n:5.1f}%')
PY
jq -r '.id' <RUN>/07-dump/member.jsonl | sort -u | wc -l      # 实体数 = 去重后行数，只此一个定义
grep -c "$NEWID" <RUN>/10-join/person.csv                     # canary 正例：刚注册的号必须出现在表里
PH=$(awk -F, 'NR==2{print $3}' <RUN>/10-join/person.csv)       # 抽一条，回源接口核对字段是否真同源
curl -s "https://<TARGET>/api/member/info?phone=$PH" -H "Authorization: Bearer <TOKEN>" | jq -c '.data|{id,phone,real_name}'
```
```bash
python3 - <<'PY'
import csv
old = {str(r['id']): str(r.get('phone') or '') for r in csv.DictReader(open('<RUN>/08-export/users.csv', encoding='utf-8'))}
same = diff = new = 0
for r in csv.DictReader(open('<RUN>/10-join/demask.csv', encoding='utf-8')):
    o = old.get(str(r['uid']))
    if not o: new += 1
    elif o == r['phone']: same += 1
    else: diff += 1
print(f'consistent={same} conflict={diff} net_new={new}')
PY
```
`consistent` 占比是可信度背书（实测 29,214/52,159 = 56%）；`conflict` 落表交人工（旧映射列错位、同号多账号家庭共用）；`net_new` 才是要上报的成果。

## 四、升级路径

| 拿到什么 | 下一步 | 交给谁 |
|---|---|---|
| 人员主表（一行一人） | 条数/去重/字段四项校验后交付 | `data-quality-verify` |
| 遮罩还原 + 交叉验证通过 | 报净新增关联数 | 本卡 §3.5，出报告 |
| 拼装面来自多个租户 | 跨租户能拼在一起 = 隔离失效 | `tenant-isolation` |
| 行数暴涨 | 右表 key 重复（笛卡尔），先修 key | 本卡 §3.2 |

## 五、常见假阴性（最容易拼出一张假表）

1. **遮罩还原只做「号码侧唯一」→ 31% 脏数据**（本卡最重要的一条）。实测 179,762 会员 × 90,252 明文号：仅号码侧唯一采信 51,675 条，其中 **16,157 条（31%）把同一个号分给了多个实体**；加上实体侧唯一 + 昵称锚点后降到 **474 条（0.9%）**。根因是首3+后4 共 7 位固定，10^4 尾号空间在 18 万实体规模下碰撞率远高于直觉——**唯一性是两维约束，任何一维放松，脏数据立刻指数上升**。
2. **id 类型不一致**：`1` 与 `"1"` 在 Python/`comm` 里是两个不同 key，全不命中。所有 key 先 `tostring()` 再比。
3. **右表 key 重复 → 笛卡尔膨胀 / left join 写成 inner join**：1 行左表 × N 行右表会让行数暴涨，看着「数据更多了」其实全是重复；反之 inner join 只保留有实名的用户，覆盖率虚高 100% 而丢了 38.6% 的人。`sort | uniq -d` 先查重复，断言 `拼装行数 == 左表行数`。
4. **跨库 id 不同源 / 折叠遮罩混用 / 一生多号被丢**：快照库的 `member_id` 与生产不是一套；`110101********1234`（长度守恒）与 `ab***yz`（长度不守恒）不能用同一套 key 构造；家庭共用号是业务事实，丢了会在报告里变成没法复核的覆盖率。规则猜错整张索引作废。

## 六、清理与留痕

- 拼装链路必须可重放：`10-join/fields.md`（3.1 那张表）+ `assemble.py` + `demask_join.py` + `assemble.log`（含 `left_rows` 与 `dup` 警告）+ `person.csv` + `conflict.csv` + `demask.csv`；`fields.md` + `assemble.log` 就是「这份表怎么来的」的完整答案。- 中间文件迅速膨胀（18 万 × 10 列 CSV ≈ 数十 MB）：每轮前 `df -h /`，交付件 gzip。`person.csv` 含全量 PII：只在本机 `<RUN>`，不提交仓库、不贴聊天，导出前裁剪（`id_card` 改尾号）；`conflict.csv` 条数是还原可信度的分母，删了没法解释 `0.9%`。

## 七、与相邻卡的分工

本卡只管「多个半张表怎么拼成一张，且行数与命中率可信」。单表拉全交 `api-bulk-dump`；后台导出与 xlsx 解析交 `admin-console-export`；落盘后四项质量校验交 `data-quality-verify`；响应是密文导致字段缺失交 `response-decrypt-recover`；拼装后跨租户可见交 `tenant-isolation`。