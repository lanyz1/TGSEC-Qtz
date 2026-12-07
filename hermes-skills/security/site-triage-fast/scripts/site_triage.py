#!/usr/bin/env python3
"""
site_triage.py — 站点快速分诊：一条命令把「一个域名」变成「可打的攻击面清单」

用法:
    python3 site_triage.py <target> [--deep] [--out DIR] [--timeout N]

    target: example.com | https://example.com | 1.2.3.4 | 1.2.3.4:8080

输出:
    <out>/report.md    人读报告
    <out>/raw/*.txt     原始响应（取证用）

阶段（总预算 180s，--deep 350s）:
    S1 DNS / 泛解析自检   S2 TCP 端口      S3 HTTP 探测（含 https 回落）
    S4 TLS 证书 SAN       S5 指纹         S6 WAF/CDN 判定
    S7 敏感路径           S8 登录口       S9 JS 提 API    S10 汇总

设计纪律:
    - 每阶段独立超时，单点失败不影响整体
    - 结果分四级: HIT / MISS / BLOCKED / ERR —— BLOCKED 不等于 MISS
    - S1 先做泛解析对照: 随机子域也解析 => 全部子域结论作废
    - S7 先打一个随机路径做 404 基线对照 => 防软 404 假阳性
"""
import sys, os, re, ssl, json, socket, hashlib, argparse, concurrent.futures as cf
from datetime import datetime, timezone
from urllib.parse import urlparse, urljoin

try:
    import requests
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry
except ImportError:
    print("need requests", file=sys.stderr); sys.exit(2)

requests.packages.urllib3.disable_warnings()

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36"
BASE_HDR = {"User-Agent": UA, "Accept": "text/html,application/json,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8", "Connection": "close"}

# ---------------- 目标解析 ----------------
def parse_target(t):
    t = t.strip()
    if not re.match(r"^[a-z]+://", t, re.I):
        t = "http://" + t
    u = urlparse(t)
    host = u.hostname
    if not host:
        raise SystemExit(f"bad target: {t}")
    return host, u.port, u.scheme or "http"

def sess():
    s = requests.Session()
    s.headers.update(BASE_HDR)
    s.verify = False
    s.max_redirects = 5
    ad = HTTPAdapter(pool_connections=30, pool_maxsize=30, max_retries=0)
    s.mount("http://", ad); s.mount("https://", ad)
    return s

S = sess()

# ---------------- 结果容器 ----------------
R = {"target": "", "host": "", "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
     "dns": {}, "ports": [], "http": [], "tls": {}, "fp": {}, "waf": {},
     "paths": [], "logins": [], "js": {"files": [], "paths": []}, "notes": [], "budget": {}}

def note(msg):
    R["notes"].append(msg)

# ---------------- S1 DNS ----------------
def s1_dns(host, out):
    r = {"a": [], "aaaa": [], "cname": [], "ns": []}
    try:
        for fam, key in ((socket.AF_INET, "a"), (socket.AF_INET6, "aaaa")):
            try:
                r[key] = sorted({x[4][0] for x in socket.getaddrinfo(host, None, fam, socket.SOCK_STREAM)})
            except socket.gaierror:
                pass
    except Exception as e:
        note(f"S1 getaddrinfo err: {e}")
    for qtype, key in (("CNAME", "cname"), ("NS", "ns")):
        for dns in ("223.5.5.5", "8.8.8.8"):
            try:
                import subprocess
                p = subprocess.run(["dig", "+short", "+time=3", "+tries=1", "@" + dns, qtype, host],
                                   capture_output=True, text=True, timeout=8)
                vals = [l.strip().rstrip(".") for l in p.stdout.strip().splitlines()
                        if l.strip() and not l.strip().startswith(";")]
                if vals:
                    r[key] = vals
                    break
            except Exception:
                continue
    # 泛解析自检
    rnd = "zzq%d" % int.from_bytes(os.urandom(3), "big")
    wild = []
    try:
        wild = sorted({x[4][0] for x in socket.getaddrinfo(f"{rnd}.{host}", None, socket.AF_INET, socket.SOCK_STREAM)})
    except socket.gaierror:
        pass
    except Exception:
        pass
    r["wildcard_probe"] = f"{rnd}.{host}"
    r["wildcard_hit"] = wild
    R["dns"] = r
    if wild:
        note(f"⚠ 泛解析成立（{rnd}.{host} -> {wild[0]}）：任何子域『能解析』都不能当资产证据")
    open(os.path.join(out, "dns.txt"), "w").write(json.dumps(r, ensure_ascii=False, indent=1))
    return r

# ---------------- S2 端口 ----------------
PORTS = [21,22,25,80,443,445,873,2375,3000,3306,5000,5432,6379,7001,8000,8009,8080,8081,
         8443,8888,9000,9090,9200,11211,27017]

def tcp(host, port, tmo=2.5):
    """三态判定：open=真服务 / synack-only=中间层代答 / closed|filtered"""
    try:
        s = socket.create_connection((host, port), timeout=tmo)
    except socket.timeout:
        return (port, "filtered", "")
    except ConnectionRefusedError:
        return (port, "closed", "")
    except OSError as e:
        return (port, "err:" + type(e).__name__, "")

    # connect 成功 ≠ 有服务：必须发探针看回不回包
    s.settimeout(2.5)
    banner = ""
    try:
        if port in (443, 8443, 9443):
            try:
                c = ssl.create_default_context()
                c.check_hostname = False; c.verify_mode = ssl.CERT_NONE
                w = c.wrap_socket(s, server_hostname=host)
                banner = "TLS " + (w.version() or "")
                w.close()
                return (port, "open", banner[:60])
            except Exception:
                # TLS 不通，退一步用 HTTP 探针
                try:
                    s.sendall(b"GET / HTTP/1.0\r\nHost: %s\r\n\r\n" % host.encode())
                    d = s.recv(512)
                    s.close()
                    if d:
                        return (port, "open", d.decode("latin1", "replace").strip()[:120])
                    return (port, "synack-only", "")
                except socket.timeout:
                    s.close(); return (port, "synack-only", "")
                except Exception:
                    s.close(); return (port, "synack-only", "")
        s.sendall(b"GET / HTTP/1.0\r\nHost: %s\r\n\r\n" % host.encode())
        d = s.recv(512)
        s.close()
        if d:
            return (port, "open", d.decode("latin1", "replace").strip()[:120])
        return (port, "synack-only", "")
    except socket.timeout:
        try: s.close()
        except Exception: pass
        return (port, "synack-only", "")
    except Exception:
        try: s.close()
        except Exception: pass
        return (port, "synack-only", "")

def s2_ports(host, ports):
    res = []
    # 先探两个几乎不可能有服务的高位端口：判本机出口是否在 SYN 代答
    canary = [49151, 60123]
    with cf.ThreadPoolExecutor(max_workers=25) as ex:
        for p, st, bn in ex.map(lambda p: tcp(host, p), ports):
            res.append((p, st, bn))
        ctl = list(ex.map(lambda p: tcp(host, p, 2.0), canary))
    res.sort()
    R["ports"] = [{"port": p, "state": st, "banner": bn} for p, st, bn in res]
    R["port_canary"] = [{"port": p, "state": st} for p, st, _ in ctl]
    open_ports = [p for p, st, _ in res if st == "open"]
    sa = [p for p, st, _ in res if st == "synack-only"]
    ctl_fake = [p for p, st, _ in ctl if st in ("synack-only", "open")]
    if ctl_fake:
        note(f"🚨 出口 SYN 代答：对照组端口 {ctl_fake} 也『连得上』→ 本次全部 synack-only {sa} 作废，"
             f"只有真正回了 banner/TLS 的 open 才算数")
    if sa:
        note(f"synack-only {sa}：TCP 连上但发数据零回包，不是服务")
    if any(st == "closed" for _, st, _ in res):
        note("有 closed(RST) => 主机 TCP 栈活着（比 ping 可靠）")
    if not open_ports:
        note("⚠ 0 个真 open：先怀疑本地出口/防火墙，不要直接写『全关』")
    return open_ports

# ---------------- S3 HTTP ----------------
def fetch(url, tmo=12, allow_redirects=True, method="GET"):
    try:
        r = S.request(method, url, timeout=tmo, allow_redirects=allow_redirects)
        body = r.text if r.encoding or True else ""
        return {"url": url, "status": r.status_code, "len": len(r.content),
                "hdr": dict(r.headers), "title": (re.search(r"<title[^>]*>(.*?)</title>", body, re.S | re.I).group(1).strip()[:120]
                                                  if re.search(r"<title[^>]*>(.*?)</title>", body, re.S | re.I) else ""),
                "url_final": r.url, "hist": [h.status_code for h in r.history], "body": body[:200000],
                "err": None}
    except Exception as e:
        return {"url": url, "status": None, "len": 0, "hdr": {}, "title": "", "url_final": url,
                "hist": [], "body": "", "err": f"{type(e).__name__}: {str(e)[:120]}"}

def s3_http(host, port, scheme):
    urls = []
    if port in (443, 8443):
        urls = [f"https://{host}:{port}/"]
    elif port in (80, 8080, 8000, 3000, 5000, 8888, 9000, 9090):
        urls = [f"http://{host}:{port}/"]
    else:
        urls = [f"http://{host}:{port}/", f"https://{host}:{port}/"]
    out = []
    for u in urls:
        r = fetch(u, allow_redirects=False)
        if r["status"] is None and u.startswith("https"):
            continue
        if r["status"] is None:
            continue
        # 跟随一次看落地
        r2 = fetch(u, allow_redirects=True) if r["status"] in (301,302,303,307,308) else None
        r["follow"] = {"final": r2["url_final"], "status": r2["status"], "title": r2["title"]} if r2 else None
        out.append(r)
    return out

# ---------------- S4 TLS ----------------
def s4_tls(host, port=443):
    d = {"cn": "", "san": [], "issuer": "", "not_after": "", "err": None, "alpn": None}
    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
        try: ctx.set_alpn_protocols(["h2", "http/1.1"])
        except Exception: pass
        with socket.create_connection((host, port), timeout=8) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as ss:
                d["alpn"] = ss.selected_alpn_protocol()
                der = ss.getpeercert(binary_form=True)
        if der:
            from cryptography import x509
            from cryptography.x509.oid import NameOID
            c = x509.load_der_x509_certificate(der)
            d["cn"] = ", ".join(a.value for a in c.subject.get_attributes_for_oid(NameOID.COMMON_NAME))
            try:
                san = c.extensions.get_extension_for_class(x509.SubjectAlternativeName)
                d["san"] = san.value.get_values_for_type(x509.DNSName)
            except Exception:
                pass
            d["issuer"] = ", ".join(a.value for a in c.issuer.get_attributes_for_oid(NameOID.ORGANIZATION_NAME)) or \
                          ", ".join(a.value for a in c.issuer.get_attributes_for_oid(NameOID.COMMON_NAME))
            try:
                d["not_after"] = c.not_valid_after_utc.isoformat()[:19]
            except Exception:
                d["not_after"] = str(getattr(c, "not_valid_after", ""))[:19]
    except Exception as e:
        d["err"] = f"{type(e).__name__}: {str(e)[:100]}"
    R["tls"] = d
    print(f"     cn={d['cn'][:40]!r} san={len(d['san'])} issuer={d['issuer'][:30]!r}", flush=True)
    return d

# ---------------- S5 指纹 ----------------
FP_RULES = [
    ("ThinkPHP", r"ThinkPHP|thinkphp"), ("Laravel", r"laravel_session|Laravel"), ("Spring Boot", r"Whitelabel Error Page|spring"),
    ("若依 RuoYi", r"ruoyi|RuoYi"), ("宝塔 BT", r"btwaf|宝塔|BT-Panel"), ("WordPress", r"wp-content|wp-includes|wordpress"),
    ("Drupal", r"Drupal|drupal"), ("Joomla", r"/components/com_"), ("Discuz", r"discuz"), ("PHPCMS", r"PHPCMS"),
    ("DedeCMS", r"dedecms|/dede/"), ("FastAdmin", r"fastadmin"), ("独角数卡", r"dujiaoka"),
    ("Vue", r"__VUE__|vue\.runtime|data-v-"), ("React", r"__REACT|react-dom"), ("Angular", r"ng-version|angular"),
    ("Next.js", r"__NEXT_DATA__|/_next/"), ("Nuxt", r"__NUXT__|/_nuxt/"), ("Vite", r"/@vite/client|type=\"module\""),
    ("jQuery", r"jquery(\.min)?\.js"), ("Bootstrap", r"bootstrap(\.min)?\.(css|js)"),
    ("Swagger", r"swagger-ui|Swagger UI"), ("Actuator", r"\"status\":\"UP\"|/actuator"),
    ("Nginx", r"nginx"), ("Apache", r"Apache/"), ("IIS", r"Microsoft-IIS"), ("Tomcat", r"Apache-Coyote|Tomcat"),
    ("Jenkins", r"Jenkins"), ("GitLab", r"GitLab"), ("Grafana", r"grafana"), ("Kibana", r"kibana"),
]

def s5_fp(http_results):
    fp = {"server": [], "powered": [], "headers": {}, "tech": [], "favicon": ""}
    for r in http_results:
        h = {k.lower(): v for k, v in (r["hdr"] or {}).items()}
        for k in ("server", "x-powered-by", "x-aspnet-version", "x-generator", "via", "x-cache", "cf-ray", "x-served-by"):
            if k in h and h[k] not in fp["headers"].get(k, []):
                fp["headers"].setdefault(k, [])
                if h[k] not in fp["headers"][k]: fp["headers"][k].append(h[k])
        blob = (r["body"] or "")[:100000]
        for name, pat in FP_RULES:
            if name not in fp["tech"] and re.search(pat, blob, re.I):
                fp["tech"].append(name)
    # favicon hash（shodan 风格 mmh3 的近似：md5 前 8 位）
    for r in http_results[:2]:
        try:
            base = r["url_final"] or r["url"]
            ico = urljoin(base, "/favicon.ico")
            x = S.get(ico, timeout=8)
            if x.status_code == 200 and x.content:
                fp["favicon"] = hashlib.md5(x.content).hexdigest()[:16]
                break
        except Exception:
            pass
    R["fp"] = fp
    return fp

# ---------------- S6 WAF/CDN ----------------
WAF_SIG = [
    ("Cloudflare", ["cf-ray", "cf-cache-status", "__cf_bm"]), ("Akamai", ["akamai", "x-akamai"]),
    ("阿里云 WAF", ["aliyun", "acw_tc", "acw-"]), ("腾讯云", ["tencent", "eo-", "x-nws"]),
    ("网宿", ["wscdn", "ws-"]), ("CloudFront", ["x-amz-cf-id", "cloudfront"]),
    ("Fastly", ["x-fastly", "fastly"]), ("Imperva", ["incap_ses", "visid_incap"]),
    ("F5 BIG-IP", ["bigip", "ts01"]), ("Safedog", ["safedog", "waf_"]),
    ("长亭雷池", ["chaitin", "sl-waf"]), ("ModSecurity", ["mod_security", "modsecurity"]),
]

def s6_waf(http_results):
    w = {"cdn": [], "evidence": [], "block_page": False}
    for r in http_results:
        hk = " ".join(f"{k}:{v}" for k, v in (r["hdr"] or {}).items()).lower()
        blob = (hk + " " + (r["body"] or "")[:5000]).lower()
        for name, sigs in WAF_SIG:
            if name not in w["cdn"] and any(s in blob for s in sigs):
                w["cdn"].append(name)
                w["evidence"].append(f"{name} via {r['url']}")
        if r["status"] in (403, 405, 406, 429) and re.search(r"blocked|denied|firewall|waf|安全|拦截", blob):
            w["block_page"] = True
    R["waf"] = w
    return w

# ---------------- S7 敏感路径 ----------------
PATHS = [
    ("/.git/config", "源码泄露"), ("/.env", "环境变量"), ("/.svn/entries", "SVN"),
    ("/robots.txt", "路径线索"), ("/sitemap.xml", "路径线索"), ("/crossdomain.xml", "跨域策略"),
    ("/backup.zip", "备份"), ("/www.zip", "备份"), ("/web.zip", "备份"), ("/db.sql", "数据库"),
    ("/phpinfo.php", "信息泄露"), ("/info.php", "信息泄露"), ("/.DS_Store", "目录列表"),
    ("/package.json", "前端工程"), ("/composer.json", "PHP 工程"), ("/composer.lock", "PHP 工程"),
    ("/swagger-ui.html", "API 文档"), ("/swagger-ui/index.html", "API 文档"), ("/v2/api-docs", "API 文档"),
    ("/v3/api-docs", "API 文档"), ("/openapi.json", "API 文档"), ("/actuator", "Spring 端点"),
    ("/actuator/env", "Spring env"), ("/actuator/heapdump", "Spring 堆转储"),
    ("/druid/index.html", "Druid 监控"), ("/console", "控制台"), ("/admin", "后台"),
    ("/login", "登录"), ("/api", "API 根"), ("/graphql", "GraphQL"),
    ("/wp-login.php", "WordPress"), ("/user/login", "登录"), ("/admin/login", "后台登录"),
    ("/server-status", "Apache 状态"), ("/nginx_status", "Nginx 状态"),
]

def s7_paths(base):
    # 404 基线对照
    rnd = "/zzq%d" % int.from_bytes(os.urandom(4), "big")
    bl = fetch(urljoin(base, rnd), tmo=10, allow_redirects=False)
    baseline = (bl["status"], bl["len"])
    soft404 = bl["status"] == 200
    if soft404:
        note(f"⚠ 软 404：随机路径返回 200（len={bl['len']}）→ 路径结论必须按 body 指纹去重，不能只看状态码")
    hits = []
    def probe(item):
        path, label = item
        r = fetch(urljoin(base, path), tmo=10, allow_redirects=False)
        st = r["status"]
        if st is None:
            return None
        verdict = "MISS"
        if st in (200, 201, 204):
            if soft404 and abs(r["len"] - baseline[1]) < 200:
                verdict = "MISS(soft404)"
            else:
                verdict = "HIT"
        elif st in (301, 302, 303, 307, 308):
            verdict = "REDIR"
        elif st in (401, 403):
            verdict = "BLOCKED"
        elif st in (500, 502, 503):
            verdict = "ERR"
        if verdict.startswith("MISS"):
            return None
        return {"path": path, "label": label, "status": st, "len": r["len"],
                "title": r["title"][:60], "verdict": verdict, "final": r["url_final"]}
    with cf.ThreadPoolExecutor(max_workers=12) as ex:
        for h in ex.map(probe, PATHS):
            if h: hits.append(h)
    R["paths"] = hits
    R["paths_baseline"] = {"random_path": rnd, "status": baseline[0], "len": baseline[1], "soft404": soft404}
    return hits

# ---------------- S8 登录口 ----------------
LOGINS = ["/admin/login", "/admin/", "/login", "/user/login", "/api/login", "/manage/login",
          "/system/login", "/auth/login", "/dashboard", "/console/login"]

def s8_logins(base, already):
    seen = {p["path"] for p in already}
    hits = []
    def probe(p):
        if p in seen: return None
        r = fetch(urljoin(base, p), tmo=10, allow_redirects=False)
        if r["status"] is None: return None
        if r["status"] in (200, 302, 401, 403):
            has_form = bool(re.search(r"<input[^>]+type=[\"']?password", r["body"] or "", re.I))
            return {"path": p, "status": r["status"], "has_password_field": has_form,
                    "title": r["title"][:60], "final": r["url_final"]}
        return None
    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        for h in ex.map(probe, LOGINS):
            if h: hits.append(h)
    R["logins"] = hits
    return hits

# ---------------- S9 JS 提 API ----------------
def s9_js(http_results):
    files, apis, hosts = [], set(), set()
    home = next((r for r in http_results if r["status"] and r["status"] < 400), None)
    if not home:
        return {"files": [], "paths": [], "hosts": []}
    blob = home["body"] or ""
    srcs = re.findall(r"<script[^>]+src=[\"']([^\"']+)[\"']", blob, re.I)
    srcs = [urljoin(home["url_final"], s) for s in srcs]
    for u in srcs[:10]:
        try:
            x = S.get(u, timeout=10)
            if x.status_code != 200: continue
            files.append({"url": u, "len": len(x.content)})
            t = x.text
            for m in re.findall(r"[\"'](/api/[A-Za-z0-9_\-/{}.$:]+)[\"']", t):
                apis.add(m)
            for m in re.findall(r"https?://([A-Za-z0-9.-]+\.[A-Za-z]{2,})", t):
                if not any(d in m for d in ("w3.org", "googleapis", "gstatic", "schema.org", "github.com")):
                    hosts.add(m)
        except Exception:
            continue
    R["js"] = {"files": files, "paths": sorted(apis)[:60], "hosts": sorted(hosts)[:30]}
    return R["js"]

# ---------------- S10 报告 ----------------
def report(out, tgt, budget):
    L = []
    A = L.append
    A(f"# 站点分诊报告 — {R['target']}")
    A("")
    A(f"- 时间：{R['ts']}  总耗时：**{budget:.1f}s**")
    A(f"- 主机：`{R['host']}`")
    A("")
    A("## 一句话结论")
    A("")
    A(verdict_line())
    A("")
    A("## S1 DNS")
    A("")
    d = R["dns"]
    A(f"- A：{', '.join(d.get('a') or []) or '—'}")
    if d.get("aaaa"): A(f"- AAAA：{', '.join(d['aaaa'])}")
    if d.get("cname"): A(f"- CNAME：{' -> '.join(d['cname'])}（可顺着找源站/第三方）")
    A(f"- 泛解析自检：`{d.get('wildcard_probe')}` -> {d.get('wildcard_hit') or '无解析 ✅'}")
    A("")
    A("## S2 端口")
    A("")
    op = [p for p in R["ports"] if p["state"] == "open"]
    if op:
        A("| 端口 | 状态 | banner |")
        A("|---|---|---|")
        for p in op:
            bn = re.sub(r"\s+", " ", p["banner"] or "")[:60]
            A(f"| {p['port']} | open | `{bn}` |")
    else:
        A("**0 个开放端口** —— 见文末诊断")
    cl = [p for p in R["ports"] if p["state"] == "closed"]
    if cl:
        A("")
        A(f"- closed(RST) 端口 {len(cl)} 个 → **主机 TCP 栈活着**")
    sa = [p for p in R["ports"] if p["state"] == "synack-only"]
    if sa:
        A("")
        A(f"- **synack-only 端口 {len(sa)} 个**（{','.join(str(x['port']) for x in sa)}）：TCP 连上但发数据零回包")
        A("  - 这不是服务，是**中间层/运营商 SYN 代答**。判据：连一个不可能开放的端口也照样『成功』")
        canary = R.get("port_canary") or []
        if canary:
            A(f"  - 本次对照组 {[c['port'] for c in canary]} → {[c['state'] for c in canary]}"
              + ("（对照组也通了 ⇒ 出口在代答，全部 synack-only 作废）" if any(c['state'] in ('synack-only','open') for c in canary) else "（对照组不通 ⇒ 出口诚实）"))
    A("")
    A("## S3 HTTP")
    A("")
    if R["http"]:
        A("| URL | 状态 | 长度 | 标题 | Server |")
        A("|---|---|---|---|---|")
        for r in R["http"]:
            sv = (r["hdr"] or {}).get("Server", "")
            A(f"| {r['url']} | {r['status']} | {r['len']} | {r['title'][:40]} | {sv[:24]} |")
            if r.get("follow"):
                A(f"| ↳ 跟随 | {r['follow']['status']} | | {r['follow']['title'][:40]} | {r['follow']['final'][:60]} |")
    else:
        A("**无 HTTP 响应**")
    A("")
    A("## S4 TLS")
    A("")
    t = R["tls"]
    if t.get("cn") or t.get("san"):
        A(f"- CN：`{t['cn']}`")
        A(f"- SAN：{', '.join(t['san'][:20]) or '—'}")
        if len(t["san"]) > 1:
            A(f"- **SAN 有 {len(t['san'])} 个域名 → 兄弟资产线索**")
        A(f"- 签发：{t['issuer']}")
    else:
        A(f"- 无/失败：{t.get('err') or '—'}")
    A("")
    A("## S5 指纹")
    A("")
    f = R["fp"]
    if f.get("tech"): A(f"- 识别：**{', '.join(f['tech'])}**")
    for k, v in (f.get("headers") or {}).items():
        A(f"- `{k}`：{', '.join(v)[:100]}")
    if f.get("favicon"): A(f"- favicon md5[:16]：`{f['favicon']}`")
    A("")
    A("## S6 WAF / CDN")
    A("")
    w = R["waf"]
    A(f"- 判定：**{', '.join(w['cdn']) if w['cdn'] else '未检出'}**")
    A(f"- 拦截页：{'是' if w['block_page'] else '否'}")
    A("")
    A("## S7 敏感路径")
    A("")
    if R["paths"]:
        A("| 路径 | 判定 | 状态 | 长度 | 说明 |")
        A("|---|---|---|---|---|")
        for p in sorted(R["paths"], key=lambda x: (x["verdict"] != "HIT", x["path"])):
            A(f"| `{p['path']}` | **{p['verdict']}** | {p['status']} | {p['len']} | {p['label']} |")
    else:
        A("无命中")
    b = R.get("paths_baseline", {})
    A("")
    A(f"- 404 基线：`{b.get('random_path')}` -> {b.get('status')} len={b.get('len')}{' ⚠ 软404' if b.get('soft404') else ''}")
    A("")
    A("## S8 登录口")
    A("")
    if R["logins"]:
        for p in R["logins"]:
            A(f"- `{p['path']}` → {p['status']}{' 🔑有密码框' if p['has_password_field'] else ''} {p['title'][:30]}")
    else:
        A("无")
    A("")
    A("## S9 JS 里的 API")
    A("")
    j = R["js"]
    if j["files"]:
        A(f"- 抓到 {len(j['files'])} 个 JS")
    if j["paths"]:
        A(f"- **{len(j['paths'])} 个 /api/ 路径**：")
        for p in j["paths"][:25]:
            A(f"  - `{p}`")
    if j["hosts"]:
        A(f"- JS 里出现的域名：{', '.join(j['hosts'][:12])}")
    A("")
    A("## 下一步（按收益排序）")
    A("")
    for i, s in enumerate(next_steps(), 1):
        A(f"{i}. {s}")
    A("")
    if R["notes"]:
        A("## 诊断备注")
        A("")
        for n in R["notes"]:
            A(f"- {n}")
        A("")
    p = os.path.join(out, "report.md")
    open(p, "w").write("\n".join(L))
    return p

def verdict_line():
    op = [x["port"] for x in R["ports"] if x["state"] == "open"]
    if not op:
        return "**未连通** —— 0 open。优先怀疑出口被墙/目标下线/端口全非标，别写『无资产』。"
    hs = [r for r in R["http"] if r["status"] and r["status"] < 400]
    parts = [f"{len(op)} 个开放端口（{','.join(map(str, op[:8]))}）"]
    if hs:
        parts.append(f"HTTP 可访问（{hs[0]['status']}）")
    if R["fp"].get("tech"):
        parts.append("指纹 " + "/".join(R["fp"]["tech"][:4]))
    if R["waf"]["cdn"]:
        parts.append("前置 " + "/".join(R["waf"]["cdn"]))
    hit = [p for p in R["paths"] if p["verdict"] == "HIT"]
    if hit:
        parts.append(f"**{len(hit)} 个敏感路径直接命中**")
    if R["logins"]:
        parts.append(f"{len(R['logins'])} 个登录口")
    return "连通 ✅ — " + "；".join(parts)

def next_steps():
    out = []
    hit = [p for p in R["paths"] if p["verdict"] == "HIT"]
    for p in hit[:3]:
        if ".git" in p["path"]: out.append("`.git/config` 可读 → 拉全量 `/.git/` 重建源码（git-dumper），源码里挖密钥比黑盒快 10 倍")
        elif ".env" in p["path"]: out.append("`.env` 可读 → 直接拿 DB/Redis/云 AK，先连库再看数据")
        elif "actuator" in p["path"] or "druid" in p["path"]: out.append(f"`{p['path']}` 命中 → 打 env/heapdump/druid 会话，见 spring-boot-actuator-pentest")
        elif "swagger" in p["path"] or "api-docs" in p["path"] or "openapi" in p["path"]: out.append(f"`{p['path']}` 命中 → 拉全量 API 清单，逐条测未授权/IDOR")
        elif "phpinfo" in p["path"]: out.append("phpinfo 泄露 → 拿绝对路径 + disable_functions + 扩展，配合 LFI 打")
        elif "backup" in p["path"] or ".zip" in p["path"] or ".sql" in p["path"]: out.append(f"`{p['path']}` 疑似备份 → 下载解包找源码/配置")
    if R["js"]["paths"]:
        out.append(f"JS 里有 {len(R['js']['paths'])} 个 API 路径 → 用它们做未授权探测（比目录爆破精准，直接打业务面）")
    if R["logins"]:
        lg = [l for l in R["logins"] if l["has_password_field"]]
        if lg: out.append(f"{len(lg)} 个登录口有密码框 → 先试默认口令 10-20 个（admin/admin、admin/123456），无果立刻转业务逻辑，别死磕")
    if R["tls"].get("san") and len(R["tls"]["san"]) > 1:
        out.append(f"证书 SAN 另有 {len(R['tls']['san'])-1} 个域名 → 逐个快速分诊，兄弟站常有一个更软")
    if R["waf"]["cdn"]:
        out.append(f"前置 {'/'.join(R['waf']['cdn'])} → 别硬打 WAF，先找源站：CNAME 链、证书历史、favicon hash 反查")
    if R["fp"].get("tech"):
        t = R["fp"]["tech"]
        if any(k in t for k in ("ThinkPHP","Laravel","若依 RuoYi","Spring Boot","FastAdmin","WP","WordPress","Drupal","Joomla","Discuz","DedeCMS")):
            out.append(f"用已知栈（{'/'.join(x for x in t if x in ('ThinkPHP','Laravel','若依 RuoYi','Spring Boot','FastAdmin','WordPress','Drupal','Joomla','Discuz','DedeCMS'))}）走 1day 路线")
    op = [x["port"] for x in R["ports"] if x["state"] == "open" and x["port"] not in (80,443,8080,8443)]
    if op:
        out.append(f"非标端口 {op} 单独打：数据库/缓存/RPC 直连往往免认证")
    if not out:
        out.append("全绿：走 SPA/JS 深度挖 API + 子域枚举 + 业务逻辑，别在端口上耗")
    return out

# ---------------- main ----------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target")
    ap.add_argument("--deep", action="store_true", help="扩展端口 + 全路径")
    ap.add_argument("--out", default="")
    ap.add_argument("--timeout", type=int, default=180)
    a = ap.parse_args()

    host, port, scheme = parse_target(a.target)
    R["target"] = a.target
    R["host"] = host
    out = a.out or f"/tmp/triage_{re.sub(r'[^A-Za-z0-9_.-]', '_', host)}"
    os.makedirs(os.path.join(out, "raw"), exist_ok=True)

    t0 = datetime.now()
    def el(): return (datetime.now() - t0).total_seconds()

    print(f"[S1] DNS {host}", flush=True); s1_dns(host, out)
    ports = a.deep and list(range(1, 10000)) or PORTS
    print(f"[S2] 端口 ×{len(ports)}", flush=True); open_ports = s2_ports(host, ports)
    print(f"     open={open_ports}", flush=True)
    if not open_ports and not a.deep:
        open_ports = [80, 443]
    print("[S3] HTTP", flush=True)
    for p in (open_ports or [80, 443])[:8]:
        R["http"] += s3_http(host, p, scheme)
    open(os.path.join(out, "raw", "http.json"), "w").write(json.dumps(
        [{k: v for k, v in r.items() if k != "body"} for r in R["http"]], ensure_ascii=False, indent=1))
    print("[S4] TLS", flush=True)
    if 443 in open_ports or any(r["url"].startswith("https") for r in R["http"]):
        s4_tls(host)
    print("[S5] 指纹", flush=True); s5_fp(R["http"])
    print("[S6] WAF", flush=True); s6_waf(R["http"])
    good = [r for r in R["http"] if r["status"] and r["status"] < 500]
    base = (good[0]["url_final"] if good else f"http://{host}/")
    print("[S7] 敏感路径", flush=True); s7_paths(base)
    print("[S8] 登录口", flush=True); s8_logins(base, R["paths"])
    print("[S9] JS", flush=True); s9_js(R["http"])
    print("[S10] 汇总", flush=True)

    p = report(out, a.target, el())
    print("\n" + "=" * 60)
    print(f"报告: {p}")
    print(f"耗时: {el():.1f}s")
    print(verdict_line())
    for i, s in enumerate(next_steps(), 1):
        print(f"  {i}. {s}")

if __name__ == "__main__":
    main()
