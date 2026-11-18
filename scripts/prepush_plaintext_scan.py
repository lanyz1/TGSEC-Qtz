#!/usr/bin/env python3
"""推送前明文闸 v3 — 默认扫「本次要推的全部文件」，不再硬编码白名单。

用法:
  python3 scripts/prepush_plaintext_scan.py            # 扫 staged（pre-push 场景）
  python3 scripts/prepush_plaintext_scan.py --all      # 扫全仓 tracked 文件
  python3 scripts/prepush_plaintext_scan.py --path X   # 扫指定路径

只报分类计数与行号，不回显敏感真值。

v3 变更（2026-11-18）:
  v2 的 FILES 是 10 个硬编码路径，新增文件一律漏扫 —— 真实服务器 IP 与内网拓扑
  就是这样进了公开仓并被第三方情报公司抓走。改为动态取文件列表。
  DENY_NETS 命中的是自有/关联基础设施，直接 BLOCK(exit 1)，不再只是「人工过目」。

  deny 清单不入库：放 ~/.config/tgsec/deny_nets.txt（每行一个 CIDR，或 host=host）。
  源码里不留任何自有网段字面量 —— 否则闸门自己就是泄露源。
"""
import re, sys, subprocess, pathlib, ipaddress, os

ROOT = pathlib.Path("/root/TGSEC-Qtzuu")
DENY_FILE = pathlib.Path(os.path.expanduser("~/.config/tgsec/deny_nets.txt"))
DOC_NETS = ["203.0.113.0/24", "198.51.100.0/24", "192.0.2.0/24"]
SAFE_IPS = {"1.2.3.4", "8.8.8.8", "1.1.1.1", "9.9.9.9", "114.114.114.114",
            "223.5.5.5", "100.100.100.200", "169.254.169.254", "168.63.129.16"}


def load_deny():
    nets, hosts = [], []
    if not DENY_FILE.exists():
        print(f"!! deny 清单缺失: {DENY_FILE} —— 闸门退化为只查凭据", file=sys.stderr)
        return nets, hosts
    for line in DENY_FILE.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.endswith("=host"):
            hosts.append(line[:-5])
        else:
            try:
                nets.append(ipaddress.ip_network(line))
            except ValueError:
                pass
    return nets, hosts


DENY_NETS, DENY_HOSTS = load_deny()

PATTERNS = {
    "creds": re.compile(r"(?:passwd|pwd|secret|token|apikey|api_key)\s*[:=]\s*['\"]?[^\s'\"]{6,}|sk-[A-Za-z0-9]{16,}|tga_[A-Za-z0-9_-]{20,}|tgb_[A-Za-z0-9_-]{20,}|\d{8,10}:[A-Za-z0-9_-]{30,}", re.I),
    "privkey": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "cn_id": re.compile(r"\b[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx]\b"),
    "cn_mobile": re.compile(r"\b1[3-9]\d{9}\b"),
}
if DENY_HOSTS:
    PATTERNS["fleet_host"] = re.compile("|".join(map(re.escape, DENY_HOSTS)))

IPV4 = re.compile(r"\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b")


def ip_verdict(s):
    try:
        ip = ipaddress.ip_address(s)
    except ValueError:
        return None
    if s in SAFE_IPS:
        return None
    for n in DENY_NETS:
        if ip in n:
            return "deny"
    for d in DOC_NETS:
        if ip in ipaddress.ip_network(d):
            return None
    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
        return None
    return "public"


def get_files():
    if "--all" in sys.argv:
        out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout
    elif "--path" in sys.argv:
        out = sys.argv[sys.argv.index("--path") + 1]
    else:
        out = subprocess.run(["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
                             cwd=ROOT, capture_output=True, text=True).stdout
    return [l.strip() for l in out.splitlines() if l.strip()]


files = get_files()
if not files:
    print("无待扫文件（git add 后再跑，或加 --all）")
    sys.exit(0)

block, warn = [], []
for rel in files:
    p = ROOT / rel
    if not p.is_file():
        continue
    try:
        txt = p.read_text(errors="ignore")
    except Exception:
        continue
    hits = {}
    for name, rx in PATTERNS.items():
        for m in rx.finditer(txt):
            ln = txt[: m.start()].count("\n") + 1
            if name == "creds":
                # 描述扫描规则本身的行（grep secret|pwd= / <REDACTED>）不是真凭据
                line = txt.splitlines()[ln - 1] if ln - 1 < len(txt.splitlines()) else ""
                if "grep" in line or "<REDACTED>" in line or "|" in line[m.start() - txt.rfind("\n", 0, m.start()):][:40]:
                    continue
            hits.setdefault(name, []).append(ln)
    for m in IPV4.finditer(txt):
        v = ip_verdict(m.group())
        if v == "deny":
            hits.setdefault("FLEET_IP", []).append(txt[: m.start()].count("\n") + 1)
        elif v == "public":
            hits.setdefault("public_ip", []).append(txt[: m.start()].count("\n") + 1)
    if not hits:
        continue
    hard = {k: v for k, v in hits.items() if k in ("FLEET_IP", "fleet_host", "creds", "privkey", "cn_id")}
    if hard:
        block.append((rel, hard))
    elif "cn_mobile" in hits or "public_ip" in hits:
        warn.append((rel, hits))

if block:
    print("VERDICT: BLOCK — 自有基础设施 / 凭据命中，禁止推送\n")
    for rel, h in block:
        print(f"BLOCK {rel}")
        for k, lns in h.items():
            print(f"      {k:<12} x{len(set(lns)):<3} 行: {sorted(set(lns))[:8]}")
if warn:
    print("\nVERDICT: WARN — 公网 IP / 手机号样式，需人工确认是否为案例目标\n")
    for rel, h in warn:
        print(f"WARN  {rel}")
        for k, lns in h.items():
            print(f"      {k:<12} x{len(set(lns)):<3} 行: {sorted(set(lns))[:8]}")

if block:
    sys.exit(1)
print(f"\nVERDICT: {'warn' if warn else 'clear to push'}  ({len(files)} 文件已扫)")
