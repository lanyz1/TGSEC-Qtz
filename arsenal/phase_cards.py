#!/usr/bin/env python3
"""按渗透阶段列出全量相关卡（不是 top-N），用于开案/换阶段时把这一阶段的卡全部摊开。

用法:
  python3 phase_cards.py recon            # 列该阶段全部启用卡
  python3 phase_cards.py recon --top 40   # 限量
  python3 phase_cards.py --detect "现在开始信息收集"   # 从现场说法判阶段
"""
import argparse, json, os, re, sqlite3, sys

DB = os.environ.get("ARSENAL_DB", "/root/.hermes/arsenal/arsenal.db")

PHASES = {
    "recon": ["recon", "information gathering", "信息收集", "测绘", "资产", "子域", "指纹", "端口", "目录", "枚举", "osint", "空间测绘"],
    "auth": ["auth", "login", "认证", "登录", "口令", "密码", "凭据", "验证码", "captcha", "session", "jwt", "token", "2fa", "账号"],
    "injection": ["injection", "sqli", "sql", "xss", "ssti", "ssrf", "cmdi", "命令执行", "注入", "反序列化", "xxe", "模板"],
    "file": ["upload", "上传", "lfi", "rfi", "文件包含", "任意读", "路径穿越", "traversal", "webshell"],
    "ad": ["active directory", "域", "kerberos", "ntlm", "bloodhound", "ad cs", "证书服务", "横向", "内网"],
    "cloud": ["cloud", "cloudflare", "aws", "azure", "gcp", "阿里云", "腾讯云", "k8s", "kubernetes", "容器", "s3", "oss", "bucket", "元数据"],
    "mobile": ["apk", "ipa", "android", "ios", "app", "逆向", "flutter", "uni-app", "h5", "小程序", "客户端"],
    "cms": ["wordpress", "thinkphp", "laravel", "ruoyi", "若依", "dedecms", "discuz", "fastadmin", "宝塔", "cms", "框架"],
    "api": ["api", "接口", "graphql", "swagger", "openapi", "bola", "idor", "越权", "鉴权", "oauth"],
    "business": ["业务逻辑", "支付", "订单", "金额", "优惠券", "并发", "竞争", "提现", "充值", "风控"],
    "waf": ["waf", "绕过", "bypass", "403", "429", "封禁", "拦截", "cdn", "高防", "challenge"],
    "cve": ["cve", "nday", "1day", "0day", "poc", "exploit", "漏洞复现"],
    "reverse": ["逆向", "脱壳", "反混淆", "注册机", "破解", "so", "elf", "mach-o", "wasm", "dex"],
    "report": ["报告", "交付", "收网", "复盘", "证据", "清理", "打包", "归档"],
}

def db():
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=5)
    c.row_factory = sqlite3.Row
    return c

def detect(msg: str):
    m = (msg or "").lower()
    best, score = None, 0
    for ph, kws in PHASES.items():
        s = sum(1 for k in kws if k in m)
        if s > score:
            best, score = ph, s
    return best if score else None

def cards(phase: str, top: int = 0, enabled_only: bool = False):
    c = db()
    kws = PHASES[phase]
    out = []
    for r in c.execute("SELECT name,status,description,tags,category FROM skills"):
        blob = " ".join(str(r[k] or "") for k in ("name", "description", "tags", "category")).lower()
        s = sum(2 if kw in (r["name"] or "").lower() else 1 for kw in kws if kw in blob)
        if s:
            out.append((s, r["name"], r["status"], (r["description"] or "")[:80]))
    c.close()
    out.sort(key=lambda x: (-x[0], 0 if x[2] == "enabled" else 1, x[1]))
    if enabled_only:
        out = [x for x in out if x[2] == "enabled"]
    return out[:top] if top else out

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", nargs="?")
    ap.add_argument("--detect")
    ap.add_argument("--top", type=int, default=0)
    ap.add_argument("--enabled-only", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    ph = detect(a.detect) if a.detect else a.phase
    if not ph:
        print("phases:", ", ".join(PHASES), file=sys.stderr)
        sys.exit(2)
    rows = cards(ph, a.top, a.enabled_only)
    if a.json:
        print(json.dumps([{"name": n, "status": s, "score": sc, "desc": d} for sc, n, s, d in rows],
                         ensure_ascii=False))
    else:
        print(f"# phase={ph}  {len(rows)} cards")
        for sc, n, s, d in rows:
            print(f"{sc:2d} [{s[0].upper()}] {n:42s} {d}")
