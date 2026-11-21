#!/usr/bin/env python3
"""发布后三查：匿名 clone 远端仓库，扫「完整自有 IP / IP 缩写指代 / 主机名」。

为什么要有这个：`git ls-remote` 只证明 ref 动了，不证明内容干净；
`grep '<完整IP>'` 会把 `.60` / `@45` / `.155` 这类缩写指代全部漏掉（实战踩过，
清完完整 IP 后仍有 8 文件 41 处缩写躺在公开仓里）。

用法
----
  python3 scrub_verify.py --repo-url https://github.com/owner/repo.git \
                          --deny-file ~/.config/tgsec/deny_nets.txt

  python3 scrub_verify.py --repo-url ... --deny-file ... --workdir /tmp/verify_x --keep

deny 文件格式（一行一条，# 注释）::

  154.219.127.0/24
  45.192.102.0/24
  S38nfWiU856cn          # 主机名直接写裸串

退出码
------
  0  干净
  1  命中（完整 IP / 主机名 / 缩写）
  2  环境问题（git clone 失败、deny 文件读不到）
"""

import argparse
import ipaddress
import os
import re
import shutil
import subprocess
import sys
import tempfile

TEXT_EXT = {".md", ".sh", ".py", ".json", ".yaml", ".yml", ".txt", ".conf", ".ini", ".toml", ".js", ".ts", ".html", ".sql"}

# 缩写指代：@45 / root@.60 / 裸 .155 等。只在这些路径之外报（词表是误报源）
ABBREV_RX = re.compile(r"(?:@(?:\.)?(?:31|45|60|155|166)\b)|(?<![\d.])\.(?:31|45|60|155|166)(?![\d])")
ABBREV_SKIP = ("wordlists", "/legacy/wordlists/", "rockyou")

IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")


def load_deny(path):
    nets, hosts = [], []
    with open(path, encoding="utf-8") as fh:
        for raw in fh:
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            if "/" in line:
                try:
                    nets.append(ipaddress.ip_network(line, strict=False))
                    continue
                except ValueError:
                    pass
            if re.fullmatch(r"(?:\d{1,3}\.){3}\d{1,3}", line):
                nets.append(ipaddress.ip_network(line + "/32", strict=False))
            else:
                hosts.append(line)
    return nets, hosts


def clone(repo_url, workdir):
    if os.path.isdir(workdir):
        shutil.rmtree(workdir)
    r = subprocess.run(
        ["git", "clone", "--depth", "1", repo_url, workdir],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        print(f"CLONE_FAIL rc={r.returncode}\n{r.stderr.strip()[:600]}", file=sys.stderr)
        return False
    return True


def walk(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        for name in filenames:
            p = os.path.join(dirpath, name)
            ext = os.path.splitext(name)[1].lower()
            if ext not in TEXT_EXT:
                continue
            try:
                if os.path.getsize(p) > 4 * 1024 * 1024:
                    continue
                with open(p, encoding="utf-8", errors="ignore") as fh:
                    yield p, fh.read()
            except OSError:
                continue


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo-url", required=True)
    ap.add_argument("--deny-file", required=True)
    ap.add_argument("--workdir", default=None)
    ap.add_argument("--keep", action="store_true", help="扫完不删 clone 目录")
    args = ap.parse_args()

    try:
        nets, hosts = load_deny(os.path.expanduser(args.deny_file))
    except OSError as exc:
        print(f"DENY_FILE_ERR {exc}", file=sys.stderr)
        return 2
    if not nets and not hosts:
        print("DENY_FILE_EMPTY", file=sys.stderr)
        return 2

    workdir = args.workdir or tempfile.mkdtemp(prefix="scrub_verify_")
    if not clone(args.repo_url, workdir):
        return 2

    head = subprocess.run(["git", "-C", workdir, "rev-parse", "--short", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    print(f"clone HEAD: {head}")

    ip_hits, host_hits, abbrev_hits = {}, {}, {}
    for path, text in walk(workdir):
        rel = os.path.relpath(path, workdir)
        for m in IPV4.finditer(text):
            try:
                addr = ipaddress.ip_address(m.group())
            except ValueError:
                continue
            if any(addr in n for n in nets):
                ip_hits.setdefault(rel, []).append(m.group())
        for h in hosts:
            if h and h in text:
                host_hits.setdefault(rel, []).append(h)
        if not any(s in rel for s in ABBREV_SKIP):
            for m in ABBREV_RX.finditer(text):
                abbrev_hits.setdefault(rel, []).append(m.group())

    def dump(title, table):
        print(f"\n== {title}: {len(table)} 文件 / {sum(len(v) for v in table.values())} 处 ==")
        for rel, vals in sorted(table.items()):
            uniq = sorted(set(vals))
            print(f"  {rel}  x{len(vals)}  {uniq[:6]}")

    dump("完整自有 IP", ip_hits)
    dump("主机名", host_hits)
    dump("缩写指代（词表已排除，其余需人工判）", abbrev_hits)

    if not args.keep and not args.workdir:
        shutil.rmtree(workdir, ignore_errors=True)

    bad = bool(ip_hits or host_hits or abbrev_hits)
    print("\nVERDICT:", "BLOCK — 仍带自有资产指向" if bad else "CLEAN")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
