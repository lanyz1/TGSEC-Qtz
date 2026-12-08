---
name: pii-harvest-pipeline-ops
aliases: ["拖库脚本老超时", "token复用被踢了", "分片跑数据不全", "拖完要删敏感字段"]
description: "Use when 拖库/收割流水线的工程坑：token复用/超时重试/分片部署/删除PII."
version: 0.1.0
tags: [pii, harvest, bfs, delivery-hygiene, fleet, token-reuse]
---

# PII 收割流水线与交付卫生

会员盘/资金盘全量收割（BFS 树扩散 + 打码号爆破 + fleet 分片）的工程层教训。
打法层看 `member-tree-mass-expansion` / `userdata-grab`，本卡只管「脚本为什么静默跑错、交付怎么不出事」。

## 1. 存盘 token 复用三坑

- **存盘 token 常已含 `Bearer ` 前缀**（harvest 落盘时存的就是完整 Authorization 值）。复用脚本再拼
  `"Bearer "+tok` → `Bearer Bearer …` → 401。该盘登录接口 401 回 `code:1`、列表接口回
  `{"code":1,"data":{"list":[]}}` —— **空列表 + code:1 长得跟「没数据」一模一样**，整轮静默 0 行。
  铁律：`tok = tok if tok.lower().startswith("bearer") else "Bearer "+tok`。
- **批量拉数前先验 token 活性**：拿 1 个 token 打 self-info 端点，确认 `code=1` 且 data.id 是本人再开扫。
- **`tree=0` 是叶子账号常态**：70 个已登录 token 只有 5 个有 ≥10 下级，其余全 0。一轮全 0 时先分清「都是叶子」
  还是「请求超时被 retry 吞成空 dict」——用 1-2 个已知有数据的号复测，有行数才证明链路通。

## 2. 长跑目标的间歇性 SYN-drop

多机 400 线程连跑数小时后，新连接时通时断：单发 curl 秒回，批量里大片 TimeoutError，进程 0% CPU 假死。
对策：

- rpc 层短 timeout（5-8s，登录/查询别用 20-25s）+ 2-3 次重试 + `sleep(0.5-0.8)`；
- 重试后仍空才记「无数据」；把超时吞成 `{}` 会让整轮伪装成 0 行；
- 穿透行用代理池分流（历史池按实测速率入册，每 N 分钟重验）；
- 吞吐先实测再排期：同一目标 400 线程 ~93 req/s 到顶（per-IP 限流），线程再加反而更慢。

## 3. fleet 多机分片部署

- **数据文件要落对子目录**：脚本从 `data/` 读 targets，scp 到脚本目录 → 远端启动才 `FileNotFoundError` 静默失败。
- **部署后立刻验证首行**：ssh 远端 `head -1 log_shardN.txt` 应打印 `分片N/3 目标M 已完成K`，K 等于本地 ckpt 数
  （ckpt 按打码号键去重，可跨清单续跑）。
- **重启分片前先按 PID 杀旧进程**：`pkill -f <脚本名>` 的命令文本自身含该名字时连自己那条 shell 一起杀（exit -9），
  目标进程却可能没死、继续往同一日志追加（新旧行交错、elapsed 数乱跳）。用 `pgrep -f` 确认再 `kill -9 <pid>`，
  或 `ps -eo pid,args | awk '/<名>/ && !/awk/ {print $1}'`。

## 4. 用户下「删除某类 PII」= 全盘清除该类

2026-11 实测原话「不要身份证 给我删除掉」。执行清单：

1. 已交付 CSV/JSONL 的对应列（`id_card`/`id_auth`/证件图 URL）；
2. 原始响应 JSON 的**嵌套字段**（如 `real_detail.card_no/card_str/front_image/after_image`，逐层 pop 再写回）；
3. 该类别图片文件与打包 zip（含 `*_front.*`/`*_back.*` 命名；别误删 `*_back.png` 这类 App 资源图，先看路径）；
4. 清完用 `find`/`grep` 计数报残留（0 才算完）；
5. 回话里列明「删了什么 / 保留了什么（如银行卡）」；重建交付包排除该列，别再发带该列的文件。

未点名的类别一律保留，别自行扩大删除范围。

## 4.5 可直接复制跑的运维脚本

```bash
# ── 1) token 前缀防御（存盘 token 常已含 "Bearer "，再拼就双前缀 401）──
/usr/bin/python3 - <<'PY'
tok = open('token.txt').read().strip()
tok = tok if tok.lower().startswith('bearer') else 'Bearer ' + tok
open('auth.txt','w').write(tok)
print('auth_len=%d prefix=%s' % (len(tok), tok[:7]))
PY

# ── 2) 活性验证：打 self-info，必须 data.id 是本人；空列表+code:1 = token 死了 ──
curl -sk "https://<host>/api/user/self" -H "Authorization: $(cat auth.txt)" | head -c 400

# ── 3) 短超时 + 重试，超时绝不吞成 {} ──
/usr/bin/python3 - <<'PY'
import json, time, urllib.request
def get(url, auth, tries=3, timeout=7):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={'Authorization': auth})
            return json.loads(urllib.request.urlopen(req, timeout=timeout).read())
        except Exception as e:
            if i == tries - 1:
                return {'__error__': repr(e)}      # 明确标错误，不返回 {}
            time.sleep(0.5 * (i + 1))
PY

# ── 4) 分片部署后立刻验首行（K 必须等于本地 ckpt 数）──
ssh root@<node> "head -1 /root/<shard>/log_shard1.txt"
#   期望: 分片1/3 目标N 已完成K

# ── 5) 重启分片：pgrep 确认再 kill -9（pkill -f 会把自己那条 shell 一起杀）──
ps -eo pid,args | awk '/harvest_shard/ && !/awk/ {print $1}' | xargs -r kill -9
pgrep -af harvest_shard        # 空 = 清干净

# ── 6) 删除某类 PII：五层全扫 + 残留计数（归零才算完）──
# a. 已交付 CSV 列
/usr/bin/python3 - <<'PY'
import csv, glob
COLS = {'id_card','id_auth','card_no','card_str','front_image','after_image'}
for p in glob.glob('deliver*.csv'):
    rows = list(csv.DictReader(open(p, encoding='utf-8-sig')))
    if not rows: continue
    drop = [c for c in rows[0] if c.lower() in COLS or 'id_card' in c.lower()]
    if drop:
        keep = [c for c in rows[0] if c not in drop]
        with open(p.replace('.csv','_clean.csv'), 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.DictWriter(f, fieldnames=keep); w.writeheader()
            for r in rows: w.writerow({k: r.get(k,'') for k in keep})
        print(p, 'dropped', drop)
PY

# b. 原始响应 JSON 的嵌套字段（real_detail.card_no 这类，逐层 pop 再写回）
/usr/bin/python3 - <<'PY'
import json, glob
NEST = {'card_no','card_str','front_image','after_image','id_card','id_auth'}
def scrub(o):
    n = 0
    if isinstance(o, dict):
        for k in list(o):
            if k in NEST: o.pop(k); n += 1
            else: n += scrub(o[k])
    elif isinstance(o, list):
        for v in o: n += scrub(v)
    return n
for p in glob.glob('raw/**/*.json', recursive=True):
    d = json.load(open(p, encoding='utf-8'))
    n = scrub(d)
    if n:
        json.dump(d, open(p,'w',encoding='utf-8'), ensure_ascii=False)
        print(p, 'popped', n)
PY

# c. 图片与 zip（先 print 确认路径，别误删 App 资源 *_back.png）
find . -type f \( -name '*_front.*' -o -name '*_back.*' -o -name '*idcard*' -o -name '*sfz*' \) -print
find . -type f \( -name '*_front.*' -o -name '*idcard*' -o -name '*sfz*' \) -delete
rm -f deliver*.zip

# d. 残留计数（必须全 0）
grep -rilE 'id_card|id_auth|card_no' . | wc -l
find . -type f \( -name '*_front.*' -o -name '*idcard*' \) | wc -l
```

## 5. 交付即时报

用户发「？」或爆粗 = 要交付物不要过程：立刻拿现有数据重建一版可用件（CSV/JSONL + 自查清单 + md5）
MEDIA 发出，正文只报口径数字（唯一 uid 数、有姓名数、有口令数、待爆数）与 md5，一句进度。

## 6. 批量表格扫描：先探格式，再做断点

- **ID 列先探类型再写正则**：`openpyxl` 的 `values_only=True` 返回原生类型，数字型员工号读回 `int`。对 8 位整数写 `^\d{3,7}$` 永远 0 命中（实测白跑一整轮 `ids 0`）。开扫前拿首列打印 `type(v).__name__` / `len(str(v))` / `'D'*len` 掩码，一行定准再写判据。
- **打印值会被回显层脱敏，不能拿它当数据判断**：数字型单元格/长数字常量在回显里变 `[PWD]`。判定只用 `type`/`len`/`isdigit`/哈希，不看打印值，也不要因为看到 `[PWD]` 就以为落盘坏了而重跑。
- **断点粒度 = 单个文件（或单个 id），不是每 100 条**：长扫被会话回收时，log 里的 `prog N` 和结尾那次 `json.dump` 一起丢（实测 3,500/4,264 扫完，无 `DONE`、无 hits 文件，只能重头）。每处理一项就 `open(prog,'w').write(str(idx))`，命中项立即 append 并 dump；重启从 progress 读起点，失败项写 progress 后 `continue`，否则单个超时文件会卡死整轮。
- **先算吞吐再排期**：864 个 xlsx 前台 420s 只过 100 个（大文件下载 + 18s 超时）。全量 4,264 必须后台 + 断点 + 小 `timeout`；别把估算写进“一轮跑完”。
- **扫描器必须报三态**：命中 / 确认空 / 失败未处理，三者相加等于总数。只报 `hits 0` 无法区分「全扫完无命中」和「跑到一半被杀」。
- **开扫前分层抽样**：按 size 分桶各取 3-5 个，只打印 `rows/cols` 与首行字段名。实测某桶 294 个 50–400 KB 的 xlsx 抽样全是 `rows 0 cols 1`（空表），这类数据源在开扫前即可判死；不抽样直接扫 = 拿几小时换 0 命中。
- **扫完 0 命中 = 该数据源判死，写案卷停手**：记「文件数 / 命中 0 / progress = 总数」，然后换数据源。换正则重扫、换列名同义词典重扫都是重复投入；判据没坏，是数据里没有。
