#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""附件库批量取 PII：xlsx/xls/csv/doc/docx/txt/pdf -> 11 位手机号 / 身份证 / 银行卡。

配套 media-archive-pii-harvest SKILL.md §1.2。

用法:
    python3 extract_attachments.py urls.txt                 # 每行一个 URL，直连，8 线程
    python3 extract_attachments.py urls.txt -j 16
    python3 extract_attachments.py urls.txt --socks 127.0.0.1:9050
    python3 extract_attachments.py urls.txt --timeout 10 --out out/

要点（都是踩过的坑）:
  * 进度 print 在 **worker 内部**，结果**增量写 jsonl** —— 用 ex.map 且把 print 放主线程时，
    只要有一个 URL 卡住就整批零输出，看起来像「文件太大」。
  * 单文件 timeout 短（默认 12s）、最多重试 1 次。
  * 代理逐主机诊断：新主机先直连试 3 个，超时了再加 --socks。
"""
import argparse, io, json, os, re, sys, time, zipfile

import requests
import urllib3

urllib3.disable_warnings()

RE_PHONE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
RE_ID = re.compile(r"(?<![0-9X])[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?![0-9X])")
RE_BANK = re.compile(r"(?<!\d)\d{16,19}(?!\d)")
TEXT_EXT = (".txt", ".csv", ".log", ".json", ".xml", ".html")
ZIP_EXT = (".xlsx", ".docx", ".xlsm", ".pptx")
OLE_EXT = (".doc", ".xls")


def text_of(name, data):
    low = name.lower()
    try:
        if low.endswith(TEXT_EXT):
            for enc in ("utf-8", "gbk", "utf-16", "latin-1"):
                try:
                    return data.decode(enc)
                except Exception:
                    continue
            return ""
        if low.endswith(ZIP_EXT):
            z = zipfile.ZipFile(io.BytesIO(data))
            raw = " ".join(z.read(n).decode("utf-8", "ignore")
                           for n in z.namelist() if n.endswith(".xml"))
            return re.sub(r"<[^>]+>", " ", raw)
        if low.endswith(OLE_EXT):
            # Word 97-2003 正文是 UTF-16LE；latin-1 兜底捞 ASCII 数字
            return data.decode("utf-16-le", "ignore") + " " + data.decode("latin-1", "ignore")
        if low.endswith(".pdf"):
            try:
                import pdfminer.high_level as hl
                return hl.extract_text(io.BytesIO(data)) or ""
            except Exception:
                return data.decode("latin-1", "ignore")
    except Exception:
        return ""
    return ""


def build_session(socks):
    s = requests.Session()
    s.headers.update({"User-Agent": "Mozilla/5.0"})
    s.verify = False
    if socks:
        px = f"socks5h://{socks}"
        s.proxies = {"http": px, "https": px}
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("listfile")
    ap.add_argument("-j", "--jobs", type=int, default=8)
    ap.add_argument("--socks", default=None, help="host:port，例如 127.0.0.1:9050")
    ap.add_argument("--timeout", type=float, default=12)
    ap.add_argument("--out", default="out")
    a = ap.parse_args()

    urls = [l.strip() for l in open(a.listfile, encoding="utf-8", errors="ignore") if l.strip()]
    os.makedirs(a.out, exist_ok=True)
    jl = open(os.path.join(a.out, "attachments.jsonl"), "w", encoding="utf-8")
    s = build_session(a.socks)

    # 直连探活：3 个 URL 都超时就提示换代理
    print(f"urls={len(urls)} jobs={a.jobs} socks={a.socks or '-'}", flush=True)
    t0 = time.time()
    ok = 0
    files_with_pii = 0

    from concurrent.futures import ThreadPoolExecutor, as_completed

    def work(u):
        nm = u.split("/")[-1]
        for _ in range(2):
            try:
                r = s.get(u, timeout=a.timeout)
                if r.status_code != 200:
                    return {"url": u, "name": nm, "status": r.status_code, "error": "http"}
                txt = text_of(nm, r.content)
                return {
                    "url": u, "name": nm, "status": 200, "size": len(r.content),
                    "textlen": len(txt),
                    "phones": sorted(set(RE_PHONE.findall(txt))),
                    "ids": sorted(set(x.upper() for x in RE_ID.findall(txt))),
                    "banks": sorted(set(RE_BANK.findall(txt))),
                }
            except Exception as e:
                err = type(e).__name__
        return {"url": u, "name": nm, "status": 0, "error": err}

    with ThreadPoolExecutor(max_workers=a.jobs) as ex:
        futs = {ex.submit(work, u): u for u in urls}
        for i, f in enumerate(as_completed(futs), 1):
            rec = f.result()
            jl.write(json.dumps(rec, ensure_ascii=False) + "\n")
            jl.flush()
            if rec.get("phones") or rec.get("ids"):
                files_with_pii += 1
                print(f"  HIT {rec['name']} ph={len(rec['phones'])} id={len(rec['ids'])} served={i}/{len(urls)}", flush=True)
            if i % 20 == 0:
                print(f"  .. {i}/{len(urls)} pii_files={files_with_pii} {round(time.time()-t0,1)}s", flush=True)
    jl.close()

    recs = [json.loads(l) for l in open(os.path.join(a.out, "attachments.jsonl"), encoding="utf-8")]
    phones = sorted({p for r in recs for p in r.get("phones", [])})
    ids = sorted({x for r in recs for x in r.get("ids", [])})
    json.dump({"phones": phones, "ids": ids}, open(os.path.join(a.out, "pii.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"DONE files={len(recs)} pii_files={files_with_pii} uniq_phones={len(phones)} uniq_ids={len(ids)} {round(time.time()-t0,1)}s")


if __name__ == "__main__":
    main()
