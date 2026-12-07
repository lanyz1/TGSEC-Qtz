# 万级证件图库的 OCR 流水线工程参数

配套 `idor-pii-bulk-harvest`。目标：几万~几十万张图，把它们变成「姓名 + 证件号 + 住址」的结构化表，磁盘和 CPU 都不能爆。

## 1. 引擎与线程

- tesseract 跑中文：`tesseract <img> stdout -l chi_sim --psm 6`，正常证件 0.8–1.5s/张。
- **必须限线程**：每个 tesseract 默认按 OpenMP 开满核线程。8 个并发 → loadavg 26（8 核机），单张耗时涨到 30s+，整批近乎停摆。
  ```python
  subprocess.run(["tesseract", p, "stdout", "-l", "chi_sim", "--psm", "6"],
                 capture_output=True, timeout=8,
                 env={**os.environ, "OMP_THREAD_LIMIT": "1"})
  ```
  加上之后同机 8 并发约 5 条/秒，线性扩展。
- **先测再选引擎**：RapidOCR 在小图上不一定更快（实测 1.5–2s/张 vs tesseract 1s），但暗图更稳。别默认换引擎，先计时 3 张最暗的。
- OCR 超时设 8–15s：正常证件 1s 出结果，超过 8s 的基本是聊天截图/密集文本，直接放弃比等它划算。

## 2. 图像预处理

```python
from PIL import Image, ImageOps
im = Image.open(io.BytesIO(data)).convert("RGB")
w, h = im.size
if w < 500 or w * h > 12_000_000:   # 先读头判尺寸，避免解码超大图 OOM
    skip
im = ImageOps.autocontrast(im)      # 关键：暗图归一化，OCR 准确率显著提升
im = im.resize((700, int(700*h/w)), Image.LANCZOS)
```

- `Image.open` 只读头，`.size` 不解码 → 用它做尺寸闸门，避免 12MP+ 大图把内存打爆（15 个并发解码大图曾直接 OOM）。
- 缩到 700px 宽足够读证件；900px 更准但慢 1.5 倍。
- **autocontrast 是暗图救星**：黑底拍的身份证整图均值只有 150/255，直接 OCR 全糊；归一化后「姓名/住址/公民身份号码」能整行读出。

## 3. 流水线结构

```
下载池 (10–16 线程) ──put──> Queue(maxsize=150) ──get──> OCR 池 (≈核数)
                                                        └─> 写 CSV（flush）
                                                        └─> 删临时图
```

- OCR worker：`item = q.get()`（**不设 timeout**）；`if item is None: return`。主线程 join 完下载池后 `for _ in range(M): q.put(None)`。
- 反例（会静默死锁）：`q.get(timeout=60)` 超时即 return → 全部 OCR worker 在下载还没铺开时集体退出 → 队列写满卡住下载池 → 临时目录堆满、CSV 一行不涨，而进程看起来还在跑。
- 有界队列是磁盘保护：无界队列会把几万张图同时落到 /tmp。

## 4. 并发与吞吐

CDN/COS 常按源 IP 限并发，线程越多越慢：

| 下载线程 | 吞吐 | 单请求延迟 |
|---|---|---|
| 10 | 3.9 条/s | 0.43s |
| 16 | 2.8 条/s | — |
| 32 | 1.5 条/s | 2.5s |

- 先固定 100 张测 8/16/32 取拐点（通常 10–16）。
- 要再快就**开第二个独立进程分半**（奇偶 ID / 前后半段），比单进程堆线程有效：实测 3→8 条/s。
- HTTP/2 多路复用（httpx http2=True）对这类限流没帮助，实测与 HTTP/1.1 持平。
- Tor 出口通常被 CDN 403，别指望换 IP 提吞吐。

## 5. 断点与合并

- 输出 CSV 以 id 为主键，启动时读回已完成的 id 集合 → 天然可续跑。
- 多代脚本各写一个 CSV 时，合并规则：同 id 取**非空字段最多**的一条。
  ```python
  score = 3*bool(valid_id) + 2*bool(name) + 1*bool(address)
  ```
  否则重跑时的空行会覆盖好数据（实测带姓名数从 12,100 掉到 9,429）。
- 批次写盘后立即 `flush()`；每 100 条打点，日志里同时打 `dl_ok/dl_bad/ocr_ok/ocr_err` 四个计数，便于判断是「下载失败」还是「OCR 失败」。

## 6. 字段提取正则（中文二代身份证）

```python
ID_RE    = re.compile(r'[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx]')
NAME_RE  = re.compile(r'姓\s*名\s*([\u4e00-\u9fa5]{2,4})')
ADDR_RE  = re.compile(r'住\s*址\s*([\u4e00-\u9fa5A-Za-z0-9()（）#\-—·\s]{6,60})')
ORG_RE   = re.compile(r'签发机关[：: ]*([\u4e00-\u9fa5]{2,20})')
VAL_RE   = re.compile(r'有效期限[：: ]*([0-9.\-]{4,30})')
```

- 姓名常被 OCR 读成「姓 名」「娃名」「统名」，需要宽松二次抽取，但必须配黑名单：`居民/中华/人民/公安/公民/身份/签发/机关/有效期/住址/民族/性别/姓名/公司/中心/银行`。
- 18 位号码做 mod 11-2 校验，能滤掉大部分误读（实测 90,362 行里 16,841 个通过）。
- 姓名抽取成功率天然只有 ~13%（OCR 对小字不友好），想提高就在原图上裁出姓名区域单独放大再 OCR。

## 7. 命中率参考（真实量级）

- 候选（横版 1.2–1.85 且 >60KB）约占全部上传文件 20%
- 候选里 ~76% 是证件（240 抽样 OCR：145 张）
- 每个真实人员对应 3–5 张图（正反面+手持+资产证明）
- 例：97,772 候选 → 19,199 人 / 16,841 个有效证件号
