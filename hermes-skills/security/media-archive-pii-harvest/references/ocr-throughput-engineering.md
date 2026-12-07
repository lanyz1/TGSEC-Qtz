# OCR 吞吐工程实测（RapidOCR / onnxruntime）

硬件：8 核 / 7.9GB，系统盘 49G。语料：35,272 张手机截图（34,124 张有字节索引）。

## 一、三轮提速的测点时间线

| 轮次 | 动作 | 单张 | 吞吐 | 备注 |
|---|---|---|---|---|
| 基线 | 3 进程，原图 | 8.4–35s | 0.15–0.23 张/秒 | 高度上限 2400px 后 |
| 轮 1 | 8 进程，未限线程 | 22–28s | 崩 | 240 线程抢 8 核，load 75 |
| 轮 2 | 8 进程 × 1 线程 + `limit_side_len: 640` | 23–27s | 0.19 张/秒 | 仍慢，查错方向 |
| 轮 3 | `_ocr_400.yaml`（`limit_side_len: 400`） | 6.68s（干净 UI 图） | — | Det 像素 88 万 → 40 万 |
| 轮 4 | 随机图复测 | **27.55s** | — | 暴露样本偏倚 |
| 轮 5 | **按字节升序重分片** | **4.0s**（小图段） | **1.10–1.12 张/秒** | 命中率 40% |

累计：**0.19 → 1.12 张/秒，6×**；剩余 29,428 张 ETA 从 ~43 小时压到 7.3 小时。

## 二、`limit_side_len` 陷阱（最值得记的一条）

`rapidocr_onnxruntime` 的 Det 预处理由 `limit_type` 决定语义：

- `limit_type: max` → 长边不超过 `limit_side_len`（常规理解）
- `limit_type: min` → **短边不得小于** `limit_side_len`，即小图会被**放大**

竖版手机截图 400×866 配 `limit_side_len: 640` + `min`：短边 400 → 放大到 640，整图变 640×1385 = 88 万像素。Det 输入面积比原图大 7 倍，单张 18–35s。

改 `limit_side_len: 400` 后短边已是 400，不再放大，Det 约 40 万像素 → 6.68s。

**验证方法**：拿 8–10 张历史命中图，改配置前后各跑一遍，要求 `8/8 命中、0 漏检` 才算通过；只测速度不测召回会静默丢号。

## 三、线程爆炸

```
RapidOCR()  # 默认：每进程 ~30 线程（onnxruntime 按物理核自开）
```

8 进程 = 240 线程 / 8 核。症状：`/proc/<pid>/status` 里 `Threads: 30`，`uptime` load 42→75，单张从 6.7s 退化到 22s。

两件事都要做：

```bash
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
```
```python
ocr = RapidOCR(config_path=os.path.join(CASE, "_ocr_400.yaml"))
```

只设环境变量 → 线程仍是 30；只传 `config_path` 不设环境变量 → Det/Rec 的 intra_op 仍是默认。两者齐上后 `Threads: 9`，load 回落到个位数。

`_ocr_400.yaml` 关键字段：

```yaml
Global:
  text_score: 0.5
  use_det: true
  use_cls: true
  use_rec: true
  intra_op_num_threads: 1
  inter_op_num_threads: 1
Det:
  limit_side_len: 400
  limit_type: min
  thresh: 0.3
  box_thresh: 0.5
  unclip_ratio: 1.6
```

## 四、按字节排序的数据依据

`_dl_status.jsonl` 每行带 `{path, size, ok}`，直接排序即可，**不需要重新请求**。

```
p50 = 162 KB
p75 = 234 KB
p90 ≈ 350 KB
≤400 KB 占 93.9%
max = 9,380 KB
```

命中分布：小图段（<400KB）命中率 **40%**；全库平均 ~5%。原因是小图 = 「我的」页面整页截图，一张图里自带姓名 + 11 位手机号 + 邀请码；大图 = 群聊滚动长截图，文字密、OCR 慢、几乎全是对话。

分片脚本要点：

```python
items = [r for r in rows if r.get("ok")]
items.sort(key=lambda r: r["size"])      # 升序，小图先跑
for shard in range(NSHARD):
    sub = items[shard::NSHARD]            # 交错切，保证每片大小分布一致
```

**不要按 `hash(path) % N` 或 uid 分片**：那样每片都摊到大图，8 片一起被最慢的几张拖住，排序收益归零。

## 五、样本偏倚的复现

同一配置（`_ocr_400.yaml`）测两种样本：

| 样本 | 单张 | 结论 |
|---|---|---|
| 历史命中图（干净 UI） | 6.68s | 高估 |
| 随机抽样图（含群聊长图） | 27.55s | 真实成本 |
| 排序后实际跑的队首 | 4.0s | 生产实际 |

差 4–6 倍。任何「提速 N 倍」的结论都要注明样本来源，否则交付出去的 ETA 会错一个数量级。

## 六、裁剪实验（否定结论）

| 裁剪比例 | 10 张样本命中 | 丢失 |
|---|---|---|
| 全幅 | 10/10 | 0 |
| crop=0.55（保上部 55%） | 8/10 | 2 |
| crop=0.45 | 7/10 | 3 |

「我的」页面里姓名在中上、手机号在其下方，邀请码与余额在更下面。裁掉下半屏直接丢号。**全幅是硬要求。**

## 七、最终 worker 形态

```python
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

ocr = RapidOCR(config_path=os.path.join(CASE, "_ocr_400.yaml"))

img = Image.open(BytesIO(data)).convert("RGB")
w, h = img.size
if h > 2400:                                  # 长截图高度上限
    img = img.resize((int(w * 2400 / h), 2400), Image.LANCZOS)
nw = 400                                      # pass1：只判有无
img1 = img.resize((nw, int(img.size[1] * nw / img.size[0])), Image.LANCZOS)
res, _ = ocr(np.array(img1))
txt = "\n".join(r[1] for r in res) if res else ""
phones = re.findall(r"(?<!\d)1[3-9]\d{9}(?!\d)", txt)
ids = re.findall(r"(?<!\d)\d{17}[\dXx](?!\d)", txt)
banks = re.findall(r"(?<!\d)\d{16,19}(?!\d)", txt)

if not (phones or ids or banks):
    continue                                  # 不写 hits，JSONL 才干净

# pass2：命中图回高分取姓名
nw2 = 600
img2 = img.resize((nw2, int(img.size[1] * nw2 / img.size[0])), Image.LANCZOS)
res2, _ = ocr(np.array(img2))
txt2 = "\n".join(r[1] for r in res2) if res2 else ""
# 姓名优先从 txt2 取，号以 pass1 的为准（pass1 已证召回）
```

进程数按内存定：每进程约 1.2GB 常驻，8 核 / 7.9G 取 8 进程刚好（约 2–3G 实测占用）。
