#!/usr/bin/env python3
"""推送前明文闸：拦住真实目标 IP / PII / 凭据 / 私钥，豁免卡名数字与公开 URL。

用法：
    python3 prepush_plaintext_scan.py [repo_root] [file ...]
默认 repo_root=/root/TGSEC-Qtzuu，默认扫 git staged 文件；无 staged 则扫内置清单。

判读：
    命中不等于泄露。逐条过目再决定，常见假阳性见 references/mechanism-sync-audit.md。
    退出码：0 无命中 / 1 有命中（可直接接在 git commit 前）。
"""
import re, subprocess, sys, pathlib

ROOT = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path("/root/TGSEC-Qtzuu")

PATTERNS = {
    # 真实目标 IP（排除内网段）
    "ipv4_public": re.compile(r"\b(?!10\.|127\.|0\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.)(?:\d{1,3}\.){3}\d{1,3}\b"),
    # 手机号 / 身份证
    "cn_mobile": re.compile(r"\b1[3-9]\d{9}\b"),
    "cn_id": re.compile(r"\b[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx]\b"),
    # 凭据
    "creds": re.compile(r"(?:password|passwd|pwd)\s*[:=]\s*\S{4,}|sk-[A-Za-z0-9]{16,}|tga_[A-Za-z0-9_-]{20,}|tgb_[A-Za-z0-9_-]{20,}|\d{8,10}:[A-Za-z0-9_-]{30,}", re.I),
    "privkey": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    # 长数字串：卡名/CVE/日期/端口多为此类，只作提醒
    "digits_6plus": re.compile(r"\d{6,}"),
    # 域名：公开 repo URL 会命中，只作提醒
    "domain": re.compile(r"\b(?:[a-z0-9][a-z0-9-]{1,40}\.)+(?:com|cn|net|org|io|xyz|top|vip|cc|me|co|sh|dev)\b", re.I),
}


def staged_files():
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "diff", "--cached", "--name-only"],
                             capture_output=True, text=True, timeout=20)
        names = [n for n in out.stdout.splitlines() if n.strip()]
    except Exception:
        names = []
    return [ROOT / n for n in names]


def main():
    targets = [pathlib.Path(p) for p in sys.argv[2:]] or staged_files()
    if not targets:
        targets = [ROOT / "arsenal/route.py", ROOT / "arsenal/routing.json", ROOT / "arsenal/README.md"]

    flagged = 0
    for p in targets:
        if not p.exists() or p.is_dir():
            continue
        try:
            txt = p.read_text(errors="ignore")
        except Exception as e:
            print(f"SKIP  {p}  ({e})")
            continue
        lines = txt.splitlines()
        bucket = {}
        for name, rx in PATTERNS.items():
            for m in rx.finditer(txt):
                bucket.setdefault(name, []).append(txt[: m.start()].count("\n") + 1)
        if not bucket:
            print(f"CLEAN {p.relative_to(ROOT) if str(p).startswith(str(ROOT)) else p}  ({len(lines)} 行)")
            continue
        flagged += 1
        print(f"FLAG  {p.relative_to(ROOT) if str(p).startswith(str(ROOT)) else p}  ({len(lines)} 行)")
        for k, lns in bucket.items():
            uniq = sorted(set(lns))
            print(f"      {k:<14} x{len(uniq):<3} 行: {uniq[:8]}")

    print(f"\n==== 需人工过目: {flagged} / {len(targets)} 个文件 ====")
    return 1 if flagged else 0


if __name__ == "__main__":
    sys.exit(main())
