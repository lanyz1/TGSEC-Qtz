#!/usr/bin/env python3
"""构建全文 DF 索引表 term_df(term, df)，让 skill_find 的 idf 保持"全文统计"语义而不用每次扫 48MB。
token 口径：ASCII 词 + CJK 全二元组（覆盖 2 字词与 3+ 字词的子串近似）。
"""
import os, re, sqlite3, time, collections

DB = os.environ.get("ARSENAL_DB") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "arsenal.db")
ASCII = re.compile(r"[a-z0-9][a-z0-9_.\-/]{0,40}")
CJK = re.compile(r"[\u4e00-\u9fff]")

def tokens(text: str):
    s = text.lower()
    out = set(ASCII.findall(s))
    cjk = CJK.findall(s)
    # 连续中文段内取二元组
    for seg in re.findall(r"[\u4e00-\u9fff]{2,}", s):
        for i in range(len(seg) - 1):
            out.add(seg[i:i + 2])
    if len(cjk) == 1:
        out.add(cjk[0])
    return out

t0 = time.time()
db = sqlite3.connect(DB)
db.execute("DROP TABLE IF EXISTS term_df")
db.execute("CREATE TABLE term_df(term TEXT PRIMARY KEY, df INTEGER NOT NULL)")
df = collections.Counter()
n = 0
for name, desc, tags, heads, exc in db.execute(
        "SELECT name,description,tags,headings,excerpt FROM skills"):
    text = " ".join([name or "", desc or "", tags or "", heads or "", exc or ""])
    for t in tokens(text):
        df[t] += 1
    n += 1
db.executemany("INSERT OR REPLACE INTO term_df(term,df) VALUES(?,?)", df.items())
db.commit()
db.execute("CREATE INDEX IF NOT EXISTS idx_term_df ON term_df(term)")
db.commit()
print(f"cards {n}  terms {len(df)}  {time.time()-t0:.1f}s")
print(db.execute("select count(*) from term_df").fetchone())
