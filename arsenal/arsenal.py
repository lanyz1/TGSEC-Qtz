#!/usr/bin/env python3
"""
arsenal — 渗透现场统一调用入口（2,383 张卡）

  arsenal find "若依 druid 未授权" --phase auth     # 检索（0.4s）
  arsenal card admin-panel-postauth                # 直接出卡正文
  arsenal stage auth                               # 当前阶段该用哪些卡
  arsenal grep "heapdump JWT"                      # 全库正文 grep
  arsenal top                                      # 最常用卡（use_count）
  arsenal stats                                    # 库规模

设计原则：渗透时脑子里只记一条命令，不用记 2,383 个卡名。
"""
import os, re, sys, json, sqlite3, subprocess, argparse
from pathlib import Path

DB = os.environ.get("ARSENAL_DB", "/root/.hermes/arsenal/arsenal.db")
FIND = os.path.join(os.path.dirname(os.path.abspath(__file__)), "skill_find.py")

STAGES = {
    "recon": "信息收集：子域/端口/指纹/源站/证书/测绘/目录",
    "auth": "认证：登录/JWT/OAuth/验证码/弱口令/越权/MFA",
    "injection": "注入：SQLi/XSS/SSRF/SSTI/XXE/命令/反序列化",
    "file": "文件：上传/LFI/穿越/包含/写文件",
    "ad": "域：Kerberos/NTLM/ADCS/委派/域控",
    "cloud": "云：S3/OSS/K8s/Docker/元数据/IAM",
    "mobile": "移动：APK/IPA/Flutter/小程序/逆向",
    "cms": "CMS：WP/TP/Laravel/若依/FastAdmin/商城",
    "api": "API：GraphQL/Swagger/BOLA/IDOR/参数",
    "gambling": "博彩：白标/盘口/棋牌/彩票",
    "ai": "AI：LLM/Agent/MCP/RAG/提示词",
    "reverse": "逆向：Frida/jadx/Ghidra/WASM/JSVMP",
    "cve": "漏洞：CVE/1day/nuclei/PoC",
    "tools": "工具：nuclei/sqlmap/ffuf/nmap/CI-CD",
    "report": "交付：报告/证据/复现/定级",
}

def con():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

def cmd_find(a):
    args = [sys.executable, FIND] + a.query
    if a.phase: args += ["--phase", a.phase]
    if a.top: args += ["--top", str(a.top)]
    if a.json: args += ["--json"]
    if a.fast: args += ["--fast"]
    os.execv(sys.executable, args)

def cmd_card(a):
    c = con()
    q = a.name
    r = c.execute("select * from skills where name=?", (q,)).fetchone()
    if not r:
        rows = c.execute(
            "select name,description,path from skills where name like ? or description like ? "
            "order by use_count desc limit 10", (f"%{q}%", f"%{q}%")).fetchall()
        if not rows:
            print(f"未找到: {q}", file=sys.stderr); return 1
        if len(rows) == 1:
            r = c.execute("select * from skills where name=?", (rows[0]["name"],)).fetchone()
        else:
            print(f"'{q}' 命中 {len(rows)} 张，选一张：\n")
            for i, x in enumerate(rows, 1):
                print(f"  {i}. {x['name']:<44} {x['description'][:60]}")
            print(f"\n用: arsenal card <完整名>")
            return 0
    p = r["path"]
    print(f"# {r['name']}  [{r['status']}]  {r['category']}")
    print(f"# {r['description'][:200]}")
    print(f"# {p}\n")
    try:
        print(Path(p).read_text(encoding="utf-8", errors="replace"))
    except Exception as e:
        print(f"读不到正文: {e}", file=sys.stderr); return 1
    c.execute("update skills set use_count=use_count+1 where name=?", (r["name"],)); c.commit()
    return 0

PHASE_KWS = {
 "recon":["recon","enum","discovery","osint","subdomain","cdn","origin","fingerprint","port","dir","fuzz","asset","space","fofa","shodan","censys","\u8bc1\u4e66","\u6d4b\u7ed8","\u4fa6\u5bdf","\u6307\u7eb9","\u5b50\u57df","\u6e90\u7ad9","\u76ee\u5f55","\u5206\u8bca","triage"],
 "auth":["auth","login","jwt","oauth","saml","captcha","session","password","brute","spray","mfa","otp","sso","admin","panel","\u767b\u5f55","\u8ba4\u8bc1","\u9274\u6743","\u9a8c\u8bc1\u7801","\u5f31\u53e3\u4ee4","\u7206\u7834","\u8d8a\u6743","\u540e\u53f0","\u7ba1\u7406\u9762"],
 "injection":["sqli","sql","xss","ssrf","ssti","xxe","cmdi","command","nosql","ldap","xpath","crlf","hpp","deserial","\u6ce8\u5165","\u53cd\u5e8f\u5217\u5316","\u547d\u4ee4\u6267\u884c","\u6a21\u677f"],
 "file":["upload","lfi","rfi","traversal","path","file","zip","phar","include","\u4e0a\u4f20","\u5305\u542b","\u7a7f\u8d8a","\u6587\u4ef6"],
 "ad":["active directory","kerberos","ntlm","ldap","adcs","esc","gpo","acl","dcsync","bloodhound","\u57df","\u57df\u63a7","\u7968\u636e","\u59d4\u6d3e"],
 "cloud":["cloud","aws","azure","gcp","aliyun","alibaba","s3","oss","minio","k8s","kubernetes","docker","metadata","iam","\u4e91","\u6876","\u5bb9\u5668","\u5143\u6570\u636e"],
 "api":["api","graphql","swagger","openapi","rest","grpc","bola","idor","mass assignment","\u63a5\u53e3","\u53c2\u6570","\u672a\u6388\u6743"],
 "cms":["wordpress","wp","thinkphp","laravel","ruoyi","spring","fastadmin","shopxo","magento","drupal","joomla","discuz","dedecms","cms","\u6846\u67b6","\u5546\u57ce"],
 "mobile":["apk","ipa","android","ios","flutter","dart","uniapp","uni-app","\u5c0f\u7a0b\u5e8f","\u9006\u5411"],
 "gambling":["gambling","casino","bet","lottery","white label","whitelabel","igaming","\u535a\u5f69","\u8d4c","\u76d8\u53e3","\u767d\u6807","\u5f69\u7968","\u68cb\u724c"],
 "ai":["llm","prompt","mcp","rag","agent","openai","chatgpt","ollama","vllm","\u5927\u6a21\u578b","\u63d0\u793a\u8bcd","\u667a\u80fd\u4f53"],
 "reverse":["reverse","frida","jadx","ghidra","wasm","jsvmp","deobfusc","unpack","\u9006\u5411","\u53cd\u6df7\u6dc6","\u8131\u58f3","\u7b7e\u540d"],
 "cve":["cve-","1day","nday","nuclei","exploit","poc","\u6f0f\u6d1e","\u5229\u7528"],
 "tools":["nuclei","sqlmap","ffuf","burp","nmap","masscan","hydra","jenkins","ci/cd","cicd","gitlab","confluence","docker","\u5de5\u5177","\u626b\u63cf"],
 "report":["report","evidence","finding","writeup","\u62a5\u544a","\u8bc1\u636e","\u590d\u73b0","\u5b9a\u7ea7"],
}

def cmd_stage(a):
    kws = PHASE_KWS.get(a.phase, [])
    if not kws:
        print(f"未知阶段: {a.phase}\n可选: {', '.join(STAGES)}", file=sys.stderr); return 2
    c = con()
    # tags 命中优先，其次 description
    rows = c.execute(
        "select name,description,tags,status,legacy,use_count from skills").fetchall()
    scored = []
    for r in rows:
        t = (r["tags"] or "").lower(); d = (r["description"] or "").lower(); n = r["name"].lower()
        s = 0
        for k in kws:
            k = k.lower().strip()
            if not k: continue
            if k in t: s += 3
            if k in n: s += 2
            if k in d: s += 1
        if r["status"] == "enabled": s += 1
        if s: scored.append((s, r))
    scored.sort(key=lambda x: (-x[0], -x[1]["use_count"]))
    print(f"# 阶段 {a.phase} — {STAGES[a.phase]}")
    print(f"# 命中 {len(scored)} 张，列前 {min(a.top, len(scored))}\n")
    for s, r in scored[:a.top]:
        print(f"{s:>3}  {r['name']:<46} {r['description'][:70]}")
    return 0

def cmd_grep(a):
    pat = re.compile(a.pattern, re.I)
    c = con()
    rows = c.execute("select name,path,status from skills").fetchall()
    hits = 0
    for r in rows:
        try:
            txt = Path(r["path"]).read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        m = [i for i, l in enumerate(txt.splitlines(), 1) if pat.search(l)]
        if m:
            hits += 1
            print(f"\n## {r['name']}  [{r['status']}]  ({len(m)} 处)")
            for ln in m[:a.per]:
                line = txt.splitlines()[ln - 1].strip()[:160]
                print(f"  {ln:>5}| {line}")
    print(f"\n命中 {hits} 张卡")
    return 0

def cmd_top(a):
    c = con()
    rows = c.execute("select name,use_count,description from skills "
                     "where status='enabled' order by use_count desc limit ?", (a.top,)).fetchall()
    print(f"{'次数':>6}  卡名")
    for r in rows:
        if r["use_count"]:
            print(f"{r['use_count']:>6}  {r['name']}")
    return 0

def cmd_stats(a):
    c = con()
    tot = c.execute("select count(*) from skills").fetchone()[0]
    en = c.execute("select count(*) from skills where status='enabled'").fetchone()[0]
    lg = c.execute("select count(*) from skills where legacy != ''").fetchone()[0]
    cats = c.execute("select category,count(*) n from skills group by category order by n desc").fetchall()
    print(f"总计 {tot} 张  (enabled {en} / 归档 {lg})")
    print("\n分类：")
    for r in cats:
        print(f"  {r['n']:>5}  {r['category']}")
    return 0

def main():
    ap = argparse.ArgumentParser(prog="arsenal", description="渗透现场统一卡库入口")
    sp = ap.add_subparsers(dest="cmd", required=True)

    p = sp.add_parser("find", help="检索（语义+全文）"); p.add_argument("query", nargs="+")
    p.add_argument("--phase"); p.add_argument("--top", type=int, default=8)
    p.add_argument("--json", action="store_true"); p.add_argument("--fast", action="store_true")
    p.set_defaults(f=cmd_find)

    p = sp.add_parser("card", help="出卡正文"); p.add_argument("name"); p.set_defaults(f=cmd_card)

    p = sp.add_parser("stage", help="按阶段列卡"); p.add_argument("phase")
    p.add_argument("--top", type=int, default=25); p.set_defaults(f=cmd_stage)

    p = sp.add_parser("grep", help="全库正文 grep"); p.add_argument("pattern")
    p.add_argument("--per", type=int, default=3); p.set_defaults(f=cmd_grep)

    p = sp.add_parser("top", help="最常用卡"); p.add_argument("--top", type=int, default=25); p.set_defaults(f=cmd_top)

    p = sp.add_parser("stats", help="库规模"); p.set_defaults(f=cmd_stats)

    a = ap.parse_args()
    sys.exit(a.f(a) or 0)

if __name__ == "__main__":
    main()
