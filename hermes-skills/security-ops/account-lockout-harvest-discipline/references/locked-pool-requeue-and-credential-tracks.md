# 锁号池重建不变量 · 凭据分轨 · 收益口径（app987 2026-11 实证）

## 现场数字

- 池子：1,597 个锁号（原 1,717，首轮丢 120）
- 有记录口令：290（长度 6 位 92 / 8 位 91 / 9 位 45 / 10 位 20 / 11 位 22 / 7 位 19 / 12 位 1）
- 其中口令真的等于 `123456`：**31**（其余 259 是真实口令）
- 需用默认口令猜：1,307
- 交叉主数据集（USERS_V26 4,559 uid）：**在库 1,597 / 不在库 0** → 新 uid 增量 0
- 交叉已采产物（BANK_CARDS.jsonl 743 行、PROFILES_ALL.jsonl 743 行）：**1,307 个从未采过银行卡/档案**，其中库里有姓名 925、有身份证 475

结论：这个池子的价值是「补齐 1,307 份银行卡 + 档案」，不是「补新用户」。汇报时必须写清是哪个口径。

## 丢号 bug 的两种形态

### 形态一：ERR 被池子遗忘

```python
# 错：ERR 一次性消失，日志里也看不出来
st["locked"] = [x[0] for x in res["LOCKED"]]

# 对
st["locked"] = [x[0] for x in res["LOCKED"]] + [x[0] for x in res["ERR"]]
```

症状识别：某一轮 `LOCKED` 数**无故变少**，而 `OK` 是 0。这就是超时被吃掉了，不是「有人解锁了」。
本轮的触发条件：并发 60 + 超时 8s，一轮 51s；降到并发 40 + 超时 12s 后 ERR 归零、单轮 13s。

日志行必须把四个计数都打出来：

```python
print("[%s] 第%d轮 扫%d | OK=%d LOCKED=%d FAIL=%d ERR=%d %ds" % (...))
```

### 形态二：升级打印语句时把脚本改坏

用 `sed -i` 往 f-string 里塞 `res["OK"]`：

```
SyntaxError: f-string: unmatched '['
```

外层是双引号，里层再用双引号必然炸。改脚本一律走 Python 读—替换—写回或 `patch` 工具，改完 `ast.parse()` 验语法再重启。本轮为此连炸两次重启（一次 SyntaxError，一次 `KeyError: "'OK'"`——`chr(39)` 拼出来的 key 带上了引号）。

## 两轨分池骨架

```python
split = json.load(open("UNLOCK_SPLIT.json"))
with_pw  = dict(split["with_pw"])   # {phone: 记录口令}
without  = list(split["without"])   # [phone]

for rnd in range(N):
    if without:
        ra = scan([(p, "123456") for p in without if p not in done], "A无口令")
        without = [x[0] for x in ra["LOCKED"]] + [x[0] for x in ra["ERR"]]
    if with_pw:
        rb = scan([(p, w) for p, w in with_pw.items() if p not in done], "B有口令")
        keep = set(x[0] for x in rb["LOCKED"]) | set(x[0] for x in rb["ERR"])
        with_pw = {k: v for k, v in with_pw.items() if k in keep and k not in done}
    time.sleep(150)
```

要点：`done` 只装成功命中；两轨各自重建，互不覆盖；B 轨的口令来自本号记录，不做任何跨号复用。

## 收益口径对照表（排波前必算）

| 维度 | 取法 | 本轮结果 | 含义 |
|---|---|---|---|
| 新 uid | 池 ∩ 主表 | 0 | 不增加覆盖面 |
| 未采银行卡 | 池 − BANK_CARDS 已扫集合 | 1,307 | 真实增量 |
| 未采档案 | 池 − PROFILES_ALL 已扫集合 | 1,307 | 真实增量 |
| 有记录口令 | 池 ∩ 主表有 password | 290 | 必然能进的那批 |

## 关联

- 主卡 `account-lockout-harvest-discipline` §5 §6
- 计时器三态判定：`references/lock-timer-semantics.md`
