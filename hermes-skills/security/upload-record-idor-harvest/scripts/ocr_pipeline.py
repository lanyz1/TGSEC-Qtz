#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""下载池 + OCR 池流水线：把 {id,url} 的 CSV 变成结构化文本 CSV。

用法:
    python3 ocr_pipeline.py in.csv out.csv url_col id_col [N_DL] [N_OCR]

要点（每一条都烧过时间）:
  - tesseract 子进程必须 OMP_THREAD_LIMIT=1，否则 N×核数 线程把 loadavg 打爆
  - OCR worker 用阻塞 get() + 结束哨兵，不能用 get(timeout=)——启动瞬间队列为空会让全部 worker 自杀
  - 超大图先读头判尺寸（Image.open(...).size），避免并行解码 OOM
  - **默认不做亮度预筛**：黑桌面/暗光拍的证件整图白像素可低到 0%，预筛会整批误杀。
    要靠预筛省时间时，先 ImageOps.autocontrast 再只测中心 60% 区域（阈值 ≈0.2），
    并且最后一轮必须关掉预筛补齐——见 SKILL.md「亮度预筛」条。
  - autocontrast 同时提升暗图 OCR 准确率，几乎无成本
  - 断点 = 输出 CSV 的 id 列，重启自动跳过
  - 下载并发先跑 40 个 URL 测 4/10/32 三档再定；要更快就开第二进程分切片
"""
import csv, io, os, re, subprocess, sys, threading, queue
import requests
from PIL import Image, ImageOps

requests.packages.urllib3.disable_warnings()

SRC, OUT = sys.argv[1], sys.argv[2]
URL_COL, ID_COL = sys.argv[3], sys.argv[4]
NDL = int(sys.argv[5]) if len(sys.argv) > 5 else 10   # CDN 按 IP 限流，10 常是甜点
NOCR = int(sys.argv[6]) if len(sys.argv) > 6 else 8
TMP = "/tmp/ocr_pipeline_work"
os.makedirs(TMP, exist_ok=True)

rows = list(csv.DictReader(open(SRC)))
done = set()
if os.path.exists(OUT):
    for r in csv.DictReader(open(OUT)):
        done.add(str(r.get(ID_COL)))
todo = [r for r in rows if str(r[ID_COL]) not in done]
print(f"rows={len(rows)} done={len(done)} todo={len(todo)}", flush=True)

dl_q, ocr_q = queue.Queue(), queue.Queue(maxsize=200)
for r in todo:
    dl_q.put(r)
lock = threading.Lock()
stats = {"dl_ok": 0, "dl_bad": 0, "ocr_ok": 0, "ocr_err": 0}
f = open(OUT, "a", newline="", encoding="utf-8")
w = csv.writer(f)
if os.path.getsize(OUT) == 0:
    w.writerow([ID_COL, URL_COL, "text"])

def downloader():
    s = requests.Session()
    s.mount("https://", requests.adapters.HTTPAdapter(pool_connections=2, pool_maxsize=4, max_retries=0))
    s.headers.update({"User-Agent": "Mozilla/5.0 (Linux; Android 10) Chrome/120 Mobile"})
    while True:
        d = dl_q.get()
        if d is None:
            return
        cid = str(d[ID_COL])
        p = os.path.join(TMP, re.sub(r'[^0-9A-Za-z_-]', '_', cid) + ".jpg")
        try:
            r = s.get(d[URL_COL], timeout=5)
            if r.status_code != 200 or len(r.content) < 30000:
                with lock: stats["dl_bad"] += 1
                continue
            im0 = Image.open(io.BytesIO(r.content))
            wd, ht = im0.size                       # 只读头，不解码
            if wd < 400 or wd * ht > 12_000_000:    # 超大图跳过，避免并行解码 OOM
                with lock: stats["dl_bad"] += 1
                continue
            im = ImageOps.autocontrast(im0.convert("RGB"))
            im = im.resize((800, int(800 * ht / wd)), Image.LANCZOS)
            im.save(p, quality=85)
            del im0, im, r
            with lock: stats["dl_ok"] += 1
            ocr_q.put((cid, d[URL_COL], p))
        except Exception:
            with lock: stats["dl_bad"] += 1

def ocr_worker():
    while True:
        item = ocr_q.get()                          # 阻塞，绝不用 timeout
        if item is None:
            return
        cid, url, p = item
        try:
            rr = subprocess.run(
                ["tesseract", p, "stdout", "-l", "chi_sim", "--psm", "6"],
                capture_output=True, timeout=8,     # 证件 1s 出字；给 25s 等于让截图占满池子
                env={**os.environ, "OMP_THREAD_LIMIT": "1"},   # 关键
            )
            t = re.sub(r'\s+', ' ', rr.stdout.decode("utf-8", "ignore"))[:300]
            with lock:
                w.writerow([cid, url, t]); f.flush()
                stats["ocr_ok"] += 1
                if stats["ocr_ok"] % 100 == 0:
                    print(stats, flush=True)
        except Exception:
            with lock: stats["ocr_err"] += 1
        finally:
            try: os.remove(p)
            except Exception: pass

dls = [threading.Thread(target=downloader, daemon=True) for _ in range(NDL)]
ocrs = [threading.Thread(target=ocr_worker, daemon=True) for _ in range(NOCR)]
for t in dls + ocrs: t.start()
for t in dls: t.join()
for _ in range(NOCR):
    ocr_q.put(None)                             # 结束哨兵
for t in ocrs: t.join()
f.close()
print("FINAL", stats)
