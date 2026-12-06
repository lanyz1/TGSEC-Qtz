# 流水线形状与实测吞吐

## 单轮循环（推荐形状）

```bash
while true; do
  python3 dl_batch.py 0 2000      # 拉 2000 项，内部有磁盘闸门
  OMP_NUM_THREADS=1 python3 work_batch.py   # 单进程 N 线程，模块级建模型
  python3 clean_batch.py          # 只删台账里已有的原件
  python3 build_table.py | head -1
  df -h / | tail -1
done
```

三层各自可独立重启，都从台账恢复，不共享内存状态。

## 下载器（带闸门 + 台账排除）

```python
import csv, os, shutil, subprocess, concurrent.futures as cf

MIRRORS = ['https://cdn1.example', 'https://cdn2.example']
done = set()
for rr in list(csv.reader(open('ledger.csv', encoding='utf-8-sig')))[1:]:
    if rr: done.add(rr[0])

queue = []
for r in rows:
    for p in [x for x in r[IMG_COL].split('|') if x.strip()]:
        fn = os.path.basename(p.strip())
        if fn in done: continue                       # 做过的永不再拉
        if not os.path.exists('work/' + fn): queue.append(p.strip())

print('todo', len(queue), flush=True)

def dl(url):
    if shutil.disk_usage('/').free < 0.85e9: return 'stop'
    fn = os.path.basename(url)
    for m in MIRRORS:
        try:
            r = subprocess.run(['curl','-sSk','-o','work/'+fn,'-w','%{http_code}',
                                '--max-time','20', m+url], capture_output=True, timeout=25)
            if r.stdout.decode().strip() == '200' and os.path.getsize('work/'+fn) > 1000:
                return 'ok'
        except Exception:
            pass
    if os.path.exists('work/'+fn): os.remove('work/'+fn)
    return 'fail'

ok = fail = 0
with cf.ThreadPoolExecutor(30) as ex:
    for st in ex.map(dl, queue):
        if st == 'ok': ok += 1
        elif st == 'fail': fail += 1
        elif st == 'stop': print('STOP DISK', flush=True); break
print('DL ok', ok, 'fail', fail, flush=True)
```

要点：`fail 0` 是常态（镜像多域冗余）；`stop` 必须真的 break，不能继续空转。

## 处理端（模块级模型 + 单台账）

```python
import os
os.environ['OMP_NUM_THREADS'] = '1'          # 必须在 import onnx/opencv 之前
from rapidocr_onnxruntime import RapidOCR
import threading
from PIL import Image

_tl = threading.local()
def eng():
    if not hasattr(_tl, 'e'):
        _tl.e = RapidOCR()                    # 每线程建一次，不是每项建一次
    return _tl.e
```

写台账：`csv.writer(f).writerow(...)` + `f.flush()`，每行一次；进程被杀损失 ≤1 行。

## 实测吞吐（8 核 CPU，RapidOCR，480px 灰度）

| 配置 | 吞吐 | 备注 |
|---|---|---|
| 单进程 4 线程 + `OMP_NUM_THREADS=1` | **0.5–1.0 项/秒** | 与下载并行时降到 0.35 |
| 单进程 8 线程 | 0.6 项/秒 | 无提升，CPU 已满 |
| 12 线程 | 被内核 `kill -9`（exit 137） | OOM |
| 8 进程池，worker 内建模型 | **0.017 项/秒** | 慢 30 倍 |
| 8 进程池，全局模型 + chunksize 40 | 未跑通 | 内存不足（8×200MB 模型） |

结论：这类机器上**单进程 4 线程就是最优解**。提速靠范围裁剪，不靠并发。

## 磁盘紧张时的取舍

- 原图 3 万张 ≈ 15G，剩 1.3G ⇒ 只能「下 2–3 千 → 处理 → 删」；`tar czf` 打包会超时（JPEG 压缩率低）。
- 清理后 `df` 立刻回读，确认腾出的空间够下一批（每批体积 ≈ 批次大小 × 单项均值）。
- 台账 + 结果表留原地（几 MB 级），只有原图会被删。

## 数字伪影过滤（识别类流水线的下游）

OCR 会把截图里的日期行、表格行号、UI 刻度读成一串「看起来合法」的 16–19 位数字。实测假样本：

```
222324252627282930     2324252627282930     2425262728293031
```

四条判据任一命中即丢：① 逐位差值恒为 +1/−1；② 按两位切分后各组递增 1；③ `len(set(s)) <= 2`；④ `s.count(s[:3]) >= 4`。

```python
def bad_num(x):
    if not x.isdigit(): return True
    if len(set(x)) <= 2: return True
    d = [int(c) for c in x]
    if all(d[i+1]-d[i] in (1, -1) for i in range(len(d)-1)): return True
    if len(x) % 2 == 0:
        pr = [int(x[i:i+2]) for i in range(0, len(x), 2)]
        if len(pr) >= 3 and all(pr[i+1]-pr[i] == 1 for i in range(len(pr)-1)): return True
    if x.count(x[:3]) >= 4: return True
    return False
```

只做 Luhn 校验不够：长串错位后 Luhn 全 False（实测 5/5 全否），会把人引向「需要人工复核上百条」；先跑等差过滤，量级立刻掉一档（实测卡号条目 332 → 306）。
