#!/usr/bin/env python3
"""
admin_surface.py — 管理面快速确认：一个站点 -> 管理面矩阵（在哪 / 什么状态 / 能不能进）

用法:
    python3 admin_surface.py example.com
    python3 admin_surface.py a.com b.com c.com --workers 20
    python3 admin_surface.py --from-file targets.txt --out /tmp/admin_out

判定六态（关键：200 不等于管理面）:
    OPEN      200/204 且 body 有后台特征、无密码框   -> 未授权可达，直接进
    LOGIN     有 <input type=password> / 登录表单     -> 认证面，走口令/绕过
    REDIRECT  3xx 到登录/SSO                          -> 记录落地
    401/403   BLOCKED                                 -> 鉴权拦截，走 edge bypass
    SOFT404   200 但 body 与随机路径基线一致           -> 假，SPA fallback
    MISS      404

输出: <out>/admin_matrix.md + admin_matrix.json
"""
import sys, os, re, json, socket, hashlib, argparse, concurrent.futures as cf
from urllib.parse import urlparse, urljoin
from datetime import datetime, timezone

try:
    import requests
except ImportError:
    print("need requests", file=sys.stderr); sys.exit(2)
requests.packages.urllib3.disable_warnings()

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36"
HDR = {"User-Agent": UA, "Accept": "text/html,application/json,*/*;q=0.8",
       "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8", "Connection": "close"}

def S():
    s = requests.Session(); s.headers.update(HDR); s.verify = False; s.max_redirects = 3
    return s

# ---------------- 管理面路径库 ----------------
# (path, label, 期望指纹)
PATHS = [
    ("/", "站点根"), ("/index.html", "入口页"),
    # 通用后台
    ("/admin", "通用后台"), ("/admin/", "通用后台"), ("/admin/login", "后台登录"),
    ("/admin/index", "后台首页"), ("/administrator", "Joomla/Drupal 后台"),
    ("/manage", "管理端"), ("/manager", "Tomcat Manager"), ("/management", "管理端"),
    ("/console", "控制台"), ("/system", "系统管理"), ("/backend", "后端"),
    ("/dashboard", "面板"), ("/panel", "面板"), ("/cpanel", "面板"),
    ("/master", "主控"), ("/webadmin", "Web 管理"), ("/adminpanel", "面板"),
    ("/user/login", "用户登录"), ("/login", "登录"), ("/signin", "登录"),
    ("/auth/login", "登录"), ("/api/admin", "API 管理"), ("/api/login", "API 登录"),
    # 国产框架
    ("/prod-api/", "若依前端"), ("/api/demo/", "FastAdmin demo"),
    ("/index.php/admin", "ThinkPHP 后台"), ("/index.php?s=/admin", "ThinkPHP"),
    ("/public/index.php/admin", "ThinkPHP"), ("/fastadmin", "FastAdmin"),
    # 中间件/运维面
    ("/druid/index.html", "Druid 监控"), ("/druid/websession.html", "Druid 会话"),
    ("/actuator", "Spring Actuator"), ("/actuator/env", "Spring env"),
    ("/actuator/heapdump", "Spring heapdump"), ("/actuator/mappings", "Spring mappings"),
    ("/swagger-ui.html", "Swagger"), ("/swagger-ui/index.html", "Swagger"),
    ("/doc.html", "Knife4j"), ("/v2/api-docs", "API 文档"), ("/v3/api-docs", "API 文档"),
    ("/openapi.json", "OpenAPI"), ("/graphql", "GraphQL"),
    ("/nacos/", "Nacos"), ("/nacos/v1/console/health/readiness", "Nacos 健康"),
    ("/eureka/", "Eureka"), ("/hystrix/", "Hystrix"), ("/consul/", "Consul"),
    ("/jenkins/", "Jenkins"), ("/hudson/", "Hudson"),
    ("/grafana/", "Grafana"), ("/kibana/", "Kibana"), ("/sonar/", "SonarQube"),
    ("/rabbitmq/", "RabbitMQ"), ("/portainer/", "Portainer"),
    # 面板
    ("/1panel/", "1Panel"), ("/pma/", "phpMyAdmin"), ("/phpmyadmin/", "phpMyAdmin"),
    ("/adminer.php", "Adminer"), ("/adminer/", "Adminer"),
    ("/bt/", "宝塔"), ("/8888/", "宝塔端口"), ("/safe/", "宝塔安全"),
    ("/server-status", "Apache 状态"), ("/nginx_status", "Nginx 状态"),
    # CMS
    ("/wp-admin/", "WordPress"), ("/wp-login.php", "WordPress"),
    ("/administrator/index.php", "Joomla"), ("/user/login?destination=", "Drupal"),
    ("/dede/", "DedeCMS"), ("/admincp.php", "Discuz"), ("/uc_server/", "UCenter"),
    ("/phpcms/", "PHPCMS"), ("/cms/", "CMS"),
    # .NET / Java 其他
    ("/elmah.axd", "ELMAH"), ("/trace.axd", "ASP.NET Trace"),
    ("/web.config", "IIS 配置"), ("/admin/login.aspx", "ASP.NET 后台"),
    # 文件/调试
    ("/phpinfo.php", "phpinfo"), ("/info.php", "phpinfo"), ("/test.php", "测试页"),
    ("/debug/", "调试"), ("/telescope", "Laravel Telescope"),
    ("/_ignition/health-check", "Ignition"),
]

# 管理面子域前缀
SUBS = ["admin", "manage", "manager", "console", "backend", "system", "ops", "monitor",
        "dashboard", "portal", "staff", "internal", "master", "control", "hm", "guanli",
        "admin1", "adm", "api", "open", "dev", "test", "uat", "staging", "beta"]

# 管理面专用端口
ADMIN_PORTS = [80, 443, 8080, 8443, 8888, 888, 9090, 9200, 5601, 3000, 8848, 8500, 15672,
               9000, 9001, 2375, 7001, 8000, 8009, 9999, 10000, 5000]

# 后台 body 特征（无密码框但确实是后台）—— 必须强特征，弱特征会满屏误报
ADMIN_STRONG = re.compile(
    r"(管理后台|后台管理|系统管理|运营后台|管理端|管理中心|控制台首页|"
    r"退出登录|安全退出|注销登录|登录成功|"
    r"admin\s*panel|administration\s*panel|dashboard\s*overview)", re.I)
# 后台 UI 框架（配合表单才判）
ADMIN_FRAME = re.compile(
    r"(layui|element-ui|el-menu|ant-design|ant-table|vue-element-admin|"
    r"adminlte|bootstrap-admin|iview|easyui|extjs|jeecg|bladex)", re.I)
# 负面：托管平台/通用页 —— 命中即判 HOSTED，不当管理面
NEG_BODY = re.compile(
    r"(GitHub|GitLab\.com|Bitbucket|Gitee|"
    r"page not found|404\s*not\s*found|not\s*found|"
    r"仓库|repository|该用户不存在|用户主页|个人主页|profile)", re.I)
LOGIN_BODY = re.compile(r"<input[^>]+type\s*=\s*[\"']?password|name\s*=\s*[\"']?passw", re.I)

def base_url(target):
    if not re.match(r"^[a-z]+://", target, re.I):
        target = "http://" + target
    u = urlparse(target)
    return u, (u.hostname or "")

def body_sig(txt):
    """body 结构指纹：去掉数字/空白后的哈希，用于软 404 比对"""
    t = re.sub(r"[0-9]+", "", txt or "")
    t = re.sub(r"\s+", "", t)
    return hashlib.md5(t[:8000].encode("utf-8", "ignore")).hexdigest()[:16]

def probe(sess, url, baseline_sig, tmo=8):
    try:
        r = sess.get(url, timeout=tmo, allow_redirects=False)
    except Exception as e:
        return {"url": url, "state": "ERR", "why": type(e).__name__, "code": None}
    code = r.status_code
    body = r.text if r.text else ""
    d = {"url": url, "code": code, "len": len(r.content),
         "title": (re.search(r"<title[^>]*>(.*?)</title>", body, re.S | re.I) or [None, ""])[1].strip()[:80]
         if re.search(r"<title[^>]*>(.*?)</title>", body, re.S | re.I) else "",
         "server": r.headers.get("Server", ""), "loc": r.headers.get("Location", "")}
    if code in (301, 302, 303, 307, 308):
        d["state"] = "REDIRECT"
        d["why"] = d["loc"][:80]
        return d
    if code in (401, 403):
        d["state"] = "BLOCKED"; d["why"] = f"HTTP {code}"
        return d
    if code in (404, 410):
        d["state"] = "MISS"; return d
    if code == 200 or code in (201, 204):
        sig = body_sig(body)
        if baseline_sig and sig == baseline_sig:
            d["state"] = "SOFT404"; d["why"] = "与随机基线同指纹"; return d
        head = body[:60000]
        neg = NEG_BODY.search(body[:4000])
        has_pw = bool(LOGIN_BODY.search(head))
        if has_pw:
            d["state"] = "LOGIN"; d["why"] = "含密码框"; return d
        if neg:
            d["state"] = "PAGE"; d["why"] = "通用页/平台页，非管理面"; return d
        if ADMIN_STRONG.search(head):
            d["state"] = "OPEN"; d["why"] = "后台强特征且无密码框"; return d
        if ADMIN_FRAME.search(head) and re.search(r"<form|<table|菜单|sidebar|nav", head, re.I):
            d["state"] = "OPEN"; d["why"] = "后台 UI 框架 + 导航结构"; return d
        if code == 204 or (d["len"] < 200 and "json" in r.headers.get("Content-Type", "")):
            d["state"] = "OPEN"; d["why"] = "空 200/JSON"; return d
        d["state"] = "200?"; d["why"] = "200 但无后台特征"
        return d
    d["state"] = f"HTTP{code}"; return d

def dns_resolve(host):
    try:
        return sorted({x[4][0] for x in socket.getaddrinfo(host, None, socket.AF_INET, socket.SOCK_STREAM)})
    except Exception:
        return []

def tcp_open(host, port, tmo=2.5):
    """connect 成功还不够：必须发探针看回不回包，否则会采信中间层 SYN 代答"""
    try:
        s = socket.create_connection((host, port), timeout=tmo)
    except Exception:
        return False
    s.settimeout(2.5)
    try:
        if port in (443, 8443, 9443):
            import ssl as _ssl
            c = _ssl.create_default_context(); c.check_hostname = False; c.verify_mode = _ssl.CERT_NONE
            try:
                w = c.wrap_socket(s, server_hostname=host); v = w.version(); w.close()
                return bool(v)
            except Exception:
                pass
        s.sendall(b"GET / HTTP/1.0\r\nHost: %s\r\n\r\n" % host.encode())
        d = s.recv(256)
        s.close()
        return bool(d)
    except Exception:
        try: s.close()
        except Exception: pass
        return False

def scan_target(target, workers=16):
    u, host = base_url(target)
    if not host:
        return {"target": target, "error": "bad target"}
    res = {"target": target, "host": host, "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "dns": dns_resolve(host), "probes": [], "subs": [], "ports": [], "notes": []}
    sess = S()
    scheme = u.scheme or "http"
    base = f"{scheme}://{host}" + (f":{u.port}" if u.port else "")

    # 0) scheme 校正：全站强制 HTTPS 时必须切过去，否则所有路径都是 301 假 REDIRECT
    try:
        r0 = sess.get(base, timeout=10, allow_redirects=False)
        if r0.status_code in (301, 302, 307, 308):
            loc = r0.headers.get("Location", "")
            if loc.startswith("https://") and host in loc:
                base = loc.rstrip("/")
                if u.port and f":{u.port}" not in base:
                    base = f"https://{host}:{u.port}"
                res["notes"].append(f"全站强制 HTTPS → base 校正为 {base}")
                print(f"  [scheme] http → https", flush=True)
    except Exception:
        pass

    # 基线（软 404 判定）
    rnd = f"/zzq{int.from_bytes(os.urandom(4),'big')}"
    try:
        br = sess.get(base + rnd, timeout=10, allow_redirects=False)
        baseline_sig = body_sig(br.text) if br.status_code == 200 else None
        if baseline_sig:
            res["notes"].append(f"软 404 基线成立（随机路径 200，sig={baseline_sig}）→ 200 判定必须过指纹比对")
    except Exception:
        baseline_sig = None

    # 1) 路径
    def one(item):
        path, label = item
        d = probe(sess, urljoin(base, path), baseline_sig)
        d["path"] = path; d["label"] = label
        return d

    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        res["probes"] = list(ex.map(one, PATHS))

    # 2) 子域
    def sub(prefix):
        h = f"{prefix}.{host}"
        ips = dns_resolve(h)
        if not ips:
            return None
        out = {"host": h, "ips": ips, "probes": []}
        for sch in ("http", "https"):
            d = probe(sess, f"{sch}://{h}/", None)
            if d["state"] not in ("ERR", "MISS"):
                out["probes"].append(d)
        return out if out["probes"] else None

    with cf.ThreadPoolExecutor(max_workers=12) as ex:
        res["subs"] = [x for x in ex.map(sub, SUBS) if x]

    # 3) 端口
    with cf.ThreadPoolExecutor(max_workers=20) as ex:
        pairs = list(ex.map(lambda p: (p, tcp_open(host, p)), ADMIN_PORTS))
    res["ports"] = [{"port": p, "open": o} for p, o in pairs if o]
    # 开放的再探管理面（80/443 已由 base 路径扫描覆盖，跳过避免重复）
    for item in res["ports"]:
        p = item["port"]
        if p in (80, 443):
            continue
        for sch in ("http", "https"):
            for path in ("/", "/admin", "/manager/html", "/druid/index.html", "/actuator"):
                d = probe(sess, f"{sch}://{host}:{p}{path}", None, tmo=5)
                if d["state"] in ("OPEN", "LOGIN", "200?", "BLOCKED") and d.get("code") in (200, 401, 403):
                    item.setdefault("hits", []).append(d)
                    break
            if item.get("hits"):
                break
    return res

def render(results, out):
    L = []; A = L.append
    A(f"# 管理面矩阵 — {len(results)} 个目标")
    A("")
    A(f"生成：{datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    A("")
    # 汇总
    A("## 汇总")
    A("")
    A("| 目标 | OPEN | LOGIN | BLOCKED | 子域命中 | 管理端口 |")
    A("|---|---|---|---|---|---|")
    for r in results:
        if r.get("error"):
            A(f"| {r['target']} | - | - | - | - | {r['error']} |"); continue
        cnt = {}
        for p in r["probes"]:
            cnt[p["state"]] = cnt.get(p["state"], 0) + 1
        A(f"| {r['target']} | **{cnt.get('OPEN',0)}** | {cnt.get('LOGIN',0)} | {cnt.get('BLOCKED',0)} | "
          f"{len(r['subs'])} | {len(r['ports'])} |")
    A("")
    # 详表
    for r in results:
        if r.get("error"):
            A(f"## {r['target']} — ERROR {r['error']}"); A(""); continue
        A(f"## {r['target']}")
        A("")
        A(f"- DNS：{', '.join(r['dns']) or '无解析'}")
        if r["notes"]:
            for n in r["notes"]: A(f"- 备注：{n}")
        A("")
        opens = [p for p in r["probes"] if p["state"] == "OPEN"]
        logins = [p for p in r["probes"] if p["state"] == "LOGIN"]
        blocks = [p for p in r["probes"] if p["state"] == "BLOCKED"]
        redirs = [p for p in r["probes"] if p["state"] == "REDIRECT"]
        amb = [p for p in r["probes"] if p["state"] == "200?"]

        if opens:
            A("### 🔴 OPEN — 未授权可达（立刻进）")
            A("")
            A("| 路径 | 说明 | 码 | 长度 | 标题 |")
            A("|---|---|---|---|---|")
            for p in opens:
                A(f"| `{p['path']}` | {p['label']} | {p['code']} | {p['len']} | {p['title'][:40]} |")
            A("")
        if logins:
            A("### 🟡 LOGIN — 有登录框")
            A("")
            for p in logins:
                A(f"- `{p['path']}` ({p['label']}) → {p['code']} {p['title'][:40]}")
            A("")
        if blocks:
            A("### 🟠 BLOCKED — 鉴权/边缘拦截")
            A("")
            for p in blocks:
                A(f"- `{p['path']}` ({p['label']}) → {p['why']}")
            A("")
        if redirs:
            A("### 🔵 REDIRECT")
            A("")
            for p in redirs[:12]:
                A(f"- `{p['path']}` → {p['why']}")
            A("")
        if amb:
            A("### ⚪ 200 但无后台特征（需人工看）")
            A("")
            for p in amb[:10]:
                A(f"- `{p['path']}` ({p['label']}) len={p['len']} {p['title'][:40]}")
            A("")
        if r["subs"]:
            A("### 子域管理面")
            A("")
            for s in r["subs"]:
                st = ",".join(f"{d['state']}:{d['code']}" for d in s["probes"])
                A(f"- `{s['host']}` ({','.join(s['ips'][:2])}) → {st}")
            A("")
        if r["ports"]:
            A("### 管理端口")
            A("")
            for it in r["ports"]:
                hs = "; ".join(f"{h['state']} {h['url']}" for h in it.get("hits", []))
                A(f"- `{it['port']}` {'✅ ' + hs if hs else '开（未识别管理面）'}")
            A("")
        # 下一步
        A("### 下一步")
        A("")
        steps = []
        for p in opens[:5]:
            pp = p["path"].lower()
            if "druid" in pp: steps.append(f"`{p['path']}` → Druid 无鉴权，看 websession.html 拿会话，再读全站 SQL")
            elif "actuator" in pp: steps.append(f"`{p['path']}` → 拉 /actuator/env + heapdump 抽凭据（spring-actuator-cloud-takeover）")
            elif "swagger" in pp or "api-docs" in pp or "doc.html" in pp: steps.append(f"`{p['path']}` → 全量 API 摊开，逐条测未授权/IDOR")
            elif "nacos" in pp: steps.append(f"`{p['path']}` → Nacos 默认 nacos/nacos，进去改配置拿 RCE")
            elif "graphql" in pp: steps.append(f"`{p['path']}` → introspection 拉 schema，找 mutation 越权")
            else: steps.append(f"`{p['path']}` 直接进，先看菜单结构判断权限模型")
        if logins:
            steps.append(f"{len(logins)} 个登录口 → 先 10-20 个默认口令（admin/admin, admin/123456, admin/admin888），无果转逻辑漏洞")
        if blocks:
            steps.append(f"{len(blocks)} 处 401/403 → 走 admin-panel-edge-bypass / 401-403-bypass（X-Forwarded-For、路径变体、大小写）")
        if r["subs"]:
            steps.append("子域命中 → 逐个跑 site_triage.py，兄弟管理端常有更弱的鉴权")
        if not steps:
            steps.append("无管理面命中 → 去 JS bundle 挖隐藏路由（spa-api-discovery），或换子域/端口维度")
        for i, s in enumerate(steps, 1):
            A(f"{i}. {s}")
        A("")
    p = os.path.join(out, "admin_matrix.md")
    open(p, "w").write("\n".join(L))
    return p

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("targets", nargs="*")
    ap.add_argument("--from-file", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--workers", type=int, default=16)
    a = ap.parse_args()
    tg = list(a.targets)
    if a.from_file:
        tg += [l.strip() for l in open(a.from_file) if l.strip() and not l.startswith("#")]
    if not tg:
        ap.error("no target")
    out = a.out or f"/tmp/admin_matrix_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    os.makedirs(out, exist_ok=True)

    results = []
    for t in tg:
        print(f"=== {t}", flush=True)
        r = scan_target(t, a.workers)
        results.append(r)
        if r.get("error"):
            print("  ERR", r["error"], flush=True); continue
        for p in r["probes"]:
            if p["state"] in ("OPEN", "LOGIN"):
                print(f"  {p['state']:<6} {p['path']:<34} {p['code']} {p['title'][:40]}", flush=True)
        if r["subs"]:
            print(f"  子域 {[s['host'] for s in r['subs']][:6]}", flush=True)
        if r["ports"]:
            print(f"  端口 {[i['port'] for i in r['ports']]}", flush=True)

    p = render(results, out)
    json.dump(results, open(os.path.join(out, "admin_matrix.json"), "w"), ensure_ascii=False, indent=1)
    print(f"\n报告: {p}")

if __name__ == "__main__":
    main()
