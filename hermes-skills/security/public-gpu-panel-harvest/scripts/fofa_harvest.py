#!/usr/bin/env python3
"""FOFA 批量测绘 → 去重主机表。

用法:
  export FOFA_EMAIL=xxx FOFA_KEY=yyy            # 或 --email/--key
  python3 fofa_harvest.py --dorks dorks_fofa.txt --out out/ --size 1000 --max-pages 5

产出:
  out/<dork-slug>.jsonl   每条 dork 原始结果
  out/hosts.csv           host,ip,port,title,domain,server,country,protocol,first_dork
  out/summary.json        每个 dork 的 size(总命中)/got(实际拉取)
断点: 已存在的 slug.jsonl 会跳过（--force 覆盖）。
"""
import argparse, base64, csv, json, os, sys, time, urllib.parse, urllib.request, hashlib

API = "https://fofa.info/api/v1/search/all"
FIELDS = "host,ip,port,title,domain,server,country,protocol"


def q64(q):
    return base64.b64encode(q.encode()).decode().replace("\n", "")


def call(email, key, query, page=1, size=1000):
    url = (f"{API}?email={urllib.parse.quote(email)}&key={urllib.parse.quote(key)}"
           f"&qbase64={urllib.parse.quote(q64(query))}&fields={FIELDS}&size={size}&page={page}")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=45) as r:
        return json.loads(r.read().decode("utf-8", "ignore"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dorks", default="dorks_fofa.txt")
    ap.add_argument("--out", default="out")
    ap.add_argument("--email", default=os.getenv("FOFA_EMAIL", ""))
    ap.add_argument("--key", default=os.getenv("FOFA_KEY", ""))
    ap.add_argument("--size", type=int, default=1000)
    ap.add_argument("--max-pages", type=int, default=5)
    ap.add_argument("--sleep", type=float, default=1.2)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()

    if not a.key:
        sys.exit("缺 FOFA_KEY：export FOFA_KEY=... 或 --key（email 可空，VIP 只认 key）")
    os.makedirs(a.out, exist_ok=True)

    dorks = [l.strip() for l in open(a.dorks, encoding="utf-8")
             if l.strip() and not l.strip().startswith("#")]

    merged, summary = {}, {}
    for q in dorks:
        slug = hashlib.md5(q.encode()).hexdigest()[:8]
        fp = os.path.join(a.out, slug + ".jsonl")
        if os.path.exists(fp) and not a.force:
            summary[q] = {"slug": slug, "skipped": True}
            for row in map(json.loads, open(fp, encoding="utf-8")):
                h = row.get("host") or f"{row.get('ip')}:{row.get('port')}"
                merged.setdefault(h, {**row, "first_dork": q})
            continue
        total, got = 0, 0
        with open(fp, "w", encoding="utf-8") as f:
            for page in range(1, a.max_pages + 1):
                try:
                    d = call(a.email, a.key, q, page, a.size)
                except Exception as e:
                    print(f"[!] {q} p{page} ERR {e}", file=sys.stderr)
                    break
                if d.get("error"):
                    # [-700] 账号无效 / F点余额不足 —— 换语法没用，停
                    print(f"[!] {q} p{page} API {d.get('errmsg')}", file=sys.stderr)
                    break
                total = d.get("size", total)
                res = d.get("results") or []
                if not res:
                    break
                for r in res:
                    row = dict(zip(FIELDS.split(","), r)) if isinstance(r, list) else r
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
                    h = row.get("host") or f"{row.get('ip')}:{row.get('port')}"
                    merged.setdefault(h, {**row, "first_dork": q})
                    got += 1
                print(f"[+] {q} p{page}: +{len(res)} (total {total})")
                if got >= total or len(res) < a.size:
                    break
                time.sleep(a.sleep)
        summary[q] = {"slug": slug, "size": total, "got": got}

    cols = FIELDS.split(",") + ["first_dork"]
    with open(os.path.join(a.out, "hosts.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for row in merged.values():
            w.writerow(row)
    json.dump(summary, open(os.path.join(a.out, "summary.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"\n[=] {len(merged)} 台唯一主机 → {a.out}/hosts.csv")


if __name__ == "__main__":
    main()
