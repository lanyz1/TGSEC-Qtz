#!/usr/bin/env python3
"""推送前明文闸 v2：覆盖本轮全部待推文件。只报分类计数与行号，不回显敏感真值。"""
import re, sys, pathlib

FILES = [
    "arsenal/route.py", "arsenal/routing.json", "arsenal/test_route.py",
    "arsenal/plugins/auto-skill-recall/__init__.py",
    "arsenal/plugins/auto-skill-recall/plugin.yaml",
    "arsenal/plugins/arsenal-load/__init__.py",
    "arsenal/plugins/arsenal-load/plugin.yaml",
    "arsenal/README.md",
    "hermes-skills/software-development/skill-library-invocation-audit/SKILL.md",
    "hermes-skills/software-development/skill-library-invocation-audit/templates/pre_llm_call_skill_recall.py",
]
ROOT = pathlib.Path("/root/TGSEC-Qtzuu")

PATTERNS = {
    "ipv4_public": re.compile(r"\b(?!10\.|127\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.)(?:\d{1,3}\.){3}\d{1,3}\b"),
    "digits_6plus": re.compile(r"\d{6,}"),
    "domain": re.compile(r"\b(?:[a-z0-9][a-z0-9-]{1,40}\.)+(?:com|cn|net|org|io|xyz|top|vip|cc|me|co|sh|dev)\b", re.I),
    "creds": re.compile(r"(?:password|passwd|pwd)\s*[:=]\s*\S{4,}|sk-[A-Za-z0-9]{16,}|tga_[A-Za-z0-9_-]{20,}|tgb_[A-Za-z0-9_-]{20,}|\d{8,10}:[A-Za-z0-9_-]{30,}", re.I),
    "privkey": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "cn_id": re.compile(r"\b[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx]\b"),
    "cn_mobile": re.compile(r"\b1[3-9]\d{9}\b"),
}

total_flag = 0
for rel in FILES:
    p = ROOT / rel
    if not p.exists():
        print(f"MISS  {rel}")
        continue
    txt = p.read_text(errors="ignore")
    lines = txt.splitlines()
    bucket = {}
    for name, rx in PATTERNS.items():
        for m in rx.finditer(txt):
            ln = txt[: m.start()].count("\n") + 1
            bucket.setdefault(name, []).append(ln)
    if not bucket:
        print(f"CLEAN {rel}  ({len(lines)} 行)")
        continue
    total_flag += 1
    print(f"FLAG  {rel}  ({len(lines)} 行)")
    for k, lns in bucket.items():
        uniq = sorted(set(lns))
        print(f"      {k:<14} x{len(uniq):<3} 行: {uniq[:8]}")

print(f"\n==== 需人工过目: {total_flag} 个文件 ====")
