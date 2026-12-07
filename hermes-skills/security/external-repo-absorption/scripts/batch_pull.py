#!/usr/bin/env python3
"""大语料号（一个 GitHub user 几百个仓）批量吸收：列仓 / 抓 README / 抽表。

  python3 batch_pull.py list [--since YYYY-MM-DD]      # 仓名 + 推送日期 + 描述
  python3 batch_pull.py pull <outdir> <prefix|ALL>     # 抓 README（main，回退 master）
  python3 batch_pull.py table <dir>                    # 抽 Class/CVSS/Auth/机理，一行一仓

仅标准库。匿名 GitHub: 60 次/小时 —— 300 仓 = 4 页 API + 300 次 raw，分两批跑。
换目标把 API/RAW 里的 <user> 改成对应用户名。
"""
import json, os, re, sys, glob, urllib.request

USER = os.environ.get("GH_USER", "abraxas")
API = f"https://api.github.com/users/{USER}/repos?per_page=100&page={{}}&sort=pushed"
RAW = f"https://raw.githubusercontent.com/{USER}/{{}}/{{}}/README.md"


def repos():
    out = []
    for p in range(1, 6):
        try:
            out += json.load(urllib.request.urlopen(API.format(p), timeout=30))
        except Exception:
            break
    return out


def cmd_list(argv):
    since = argv[argv.index("--since") + 1] if "--since" in argv else ""
    rs = repos()
    print(f"# total={len(rs)}")
    for r in rs:
        d = r["pushed_at"][:10]
        if since and d < since:
            continue
        print(d, r["name"], "|", (r.get("description") or "")[:110])


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")


def cmd_pull(outdir, prefix):
    os.makedirs(outdir, exist_ok=True)
    targets = [r["name"] for r in repos() if prefix == "ALL" or r["name"].startswith(prefix)]
    ok = fail = 0
    for name in targets:
        body = None
        for br in ("main", "master"):
            try:
                body = fetch(RAW.format(name, br))
                break
            except Exception:
                continue
        if body:
            open(os.path.join(outdir, name + ".md"), "w").write(body)
            ok += 1
        else:
            fail += 1
    print(f"targets={len(targets)} ok={ok} fail={fail} -> {outdir}")


def field(t, *pats):
    for p in pats:
        m = re.search(p, t, re.M)
        if m:
            return m.group(1).strip().strip("*` ")
    return ""


def clean(s):
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)   # md 链接 -> 文字
    s = s.replace("`", "").replace("|", "/")
    return re.sub(r"\s+", " ", s).strip()[:200]


def cmd_table(d):
    for p in sorted(glob.glob(os.path.join(d, "*.md"))):
        t = open(p, encoding="utf-8", errors="replace").read()
        name = os.path.basename(p)[:-3]
        cls = field(t, r"\*\*Class:\*\*\s*(.+)", r"\|\s*Class\s*\|\s*(.+?)\s*\|")
        cvss = field(t, r"\|\s*CVSS\s*\|\s*(.+?)\s*\|", r"\*\*CVSS:\*\*\s*(.+)")
        auth = field(t, r"\*\*Auth:\*\*\s*(.+)", r"\|\s*Auth\s*\|\s*(.+?)\s*\|", r"\*\*Reach:\*\*\s*(.+)")
        body = re.sub(r"^---.*?---", "", t, flags=re.S)
        paras = [x for x in body.split("\n\n")
                 if x.strip() and not x.strip().startswith(("#", "<", "|", "<!--"))]
        mech = clean(paras[0]) if paras else ""
        print(f"{name} | {clean(cls)} | {clean(cvss)} | {clean(auth)} | {mech}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        print(__doc__)
    elif a[0] == "list":
        cmd_list(a[1:])
    elif a[0] == "pull":
        cmd_pull(a[1], a[2] if len(a) > 2 else "ALL")
    elif a[0] == "table":
        cmd_table(a[1])
