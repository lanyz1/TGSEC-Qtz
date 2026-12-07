# 流水线调优与实测基准

数据来自一次 ~56 万条 URL、97,772 个候选、8 核 7GB 的实机跑批。数字是量级参考，用前按本机重测。

## 1. 并发天花板测法（先测再定线程）

```python
import time, requests
from concurrent.futures import ThreadPoolExecutor
rows = sample_30_urls()
for n in (4, 10, 20, 32):
    t0 = time.time()
    with ThreadPoolExecutor(n) as ex:
        list(ex.map(lambda r: requests.get(r['url'], timeout=8), rows))
    print(f"{n} workers -> {30/(time.time()-t0):.1f}/s")
```

实测（Tencent COS 前置 CDN）：4→3.8/s，10→5.8/s，20→2.6/s，32→2.8/s。**取 10–14**。
判据：单文件延迟 0.43s，但 20 并发时平均延迟 2.5s —— 延迟随并发膨胀 = **per-IP 并发限流**，不是带宽；堆线程只会排队。

## 2. ratio 排序收益

候选 97,772，按 `abs(ratio-1.5)` 升序处理：

| 策略 | 吞吐 | 备注 |
|---|---|---|
| cor_id 原序 | 3.7 条/s | 前后混杂大截图 |
| ratio 排序 | burst 21 条/s，稳定 7–10 条/s | 证件照 100–250KB，截图 500KB+ |

排序后前 1/3 产出的证件密度最高，等于把高价值数据提前几小时拿到手。

## 3. tesseract 的单进程基准

- 900px 宽 + `-l chi_sim --psm 6`：约 1.0s/张（user 1.7s）
- **不加 OMP_THREAD_LIMIT**：10 并发 → 8 核 loadavg 26 → 1.5 张/分钟
- **加 `OMP_THREAD_LIMIT=1`**：8 并发 → loadavg 5 → 5.3 张/s

```python
subprocess.run(["tesseract", p, "stdout", "-l", "chi_sim", "--psm", "6"],
               capture_output=True, timeout=8,
               env={**os.environ, "OMP_THREAD_LIMIT": "1"})
```

timeout 给 8s：真证件 1s 出结果，超过 8s 的基本是密集截图，直接放弃比等它划算。

## 4. 双池流水线参数

```python
NDL, NOCR = 12, 8
ocr_q = queue.Queue(maxsize=150)   # 限流，防磁盘爆
# downloader: 下载 → 尺寸/亮度筛 → im.save(tmp) → ocr_q.put(...)
# ocr_worker : item = ocr_q.get();  if item is None: return
for t in dls: t.start()
for t in ocrs: t.start()
for t in dls: t.join()
for _ in range(NOCR): ocr_q.put(None)   # 哨兵
for t in ocrs: t.join()
```

每 100 行 `flush()` + 打点；done 集合从输出 CSV 的 `cor_id` 读，天然续跑。

## 5. 亮度预筛：反例 vs 正解

反例（整图白占比，会丢真证件）：

```python
g = im.convert("L").resize((80, 50))
px = list(g.getdata())
bright = sum(1 for v in px if v > 195) / len(px)
if bright < 0.32: skip        # 黑桌面上拍的身份证 ≈ 0.00 → 全丢
```

正解（autocontrast + 中心 60% 区域）：

```python
im = ImageOps.autocontrast(im0.convert("RGB"))
im = im.resize((900, int(900 * h / w)), Image.LANCZOS)
W, H = im.size
c = im.crop((int(W*.18), int(H*.18), int(W*.82), int(H*.82))).convert("L").resize((80, 50))
px = list(c.getdata())
if sum(1 for v in px if v > 190) / len(px) < 0.25: skip
```

autocontrast 同时修好暗图 OCR：同一张暗底证件，归一化前 OCR 只有噪声，归一化后直出「姓名 X / 住址 Y / 公民身份号码 Z」。

## 6. 身份证字段正则与校验

```python
ID_RE   = re.compile(r'[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx]')
NAME_RE = re.compile(r'姓\s*[名各]?\s*[:：]?\s*([\u4e00-\u9fa5]{2,4})')
ADDR_RE = re.compile(r'住\s*址\s*[:：]?\s*([\u4e00-\u9fa5A-Za-z0-9()（）#\-—·\s]{6,60})')
ORG_RE  = re.compile(r'签发机关\s*[:：]?\s*([\u4e00-\u9fa5]{2,20})')
VAL_RE  = re.compile(r'有效期限\s*[:：]?\s*([0-9.\-]{4,30})')

def valid_id(s):
    s = (s or '').strip().upper()
    if len(s) != 18 or not re.fullmatch(r'[1-9]\d{16}[\dX]', s): return None
    w = [7,9,10,5,8,4,2,1,6,3,7,9,10,5,8,4,2]; m = '10X98765432'
    try:
        if m[sum(int(s[i]) * w[i] for i in range(17)) % 11] != s[17]: return None
    except Exception:
        return None
    return s
```

姓名黑名单（不过滤则 2/3 命中是机构名）：

```
居民 中华 人民 公安 公民 身份 签发 机关 有效期 住址 民族 性别 姓名 出生
委员会 公司 中心 银行 医院 学校 政府
```

## 7. 报数口径模板

```
全量 URL        : 563,306   (唯一, 去重后)
候选(几何筛)     : 97,772
已处理          : 87,841   (90%)
可读率          : 85–90%
去重人数        : 18,567
其中有效身份证号 : 16,492   (GB11643 校验通过)
有姓名          : 10,539
```

规则：
- 「候选 × 命中率」只能出现在「推算」一栏，且样本 <30 时不报百分比。
- 每轮全量跑完重算，覆盖旧估算，报告里只留一份数字。
- 覆盖率 = 已处理 / 全量，必须写出来；不写覆盖率的高命中率是误导。
