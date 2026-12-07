#!/usr/bin/env python3
"""目标机侧日志清洗：标记驱动、就地重写（保持 inode）、大文件只做尾部手术。

设计原则:
  * 用 cat > file 就地写回，不换 inode —— rsyslog/auditd 的 FD 不会断
  * 巨型追加日志只重写含标记的尾部，用 r+b + truncate
  * 结束时打印每个文件的"清洗前/后命中数"，无数字不算清完

用法:
  python3 scrub_logs.py --mark 203.0.113.7 --mark helper_name \\
      --file /var/log/secure --file /var/log/cron --file /var/log/audit/audit.log \\
      --big /home/server/output/admin

注意:
  * journald 不在这里处理（二进制，只能停服务删文件）
  * 在目标机上跑，需要 root
"""
import argparse, os, re, sys


def count_hits(path, marks):
    n = 0
    try:
        with open(path, "rb") as f:
            for line in f:
                if any(m in line for m in marks):
                    n += 1
    except Exception:
        return -1
    return n


def scrub_inplace(path, marks):
    """就地清洗：写临时文件后 cat 回去（保持 inode）"""
    if not os.path.isfile(path):
        return None
    tmp = path + ".scrubtmp"
    kept = 0
    with open(path, "rb") as src, open(tmp, "wb") as dst:
        for line in src:
            if any(m in line for m in marks):
                continue
            dst.write(line)
            kept += 1
    with open(tmp, "rb") as src, open(path, "wb") as dst:  # 同一 inode 截断重写
        while True:
            chunk = src.read(1 << 20)
            if not chunk:
                break
            dst.write(chunk)
    os.unlink(tmp)
    return kept


def scrub_tail(path, marks):
    """大日志尾部手术：只从首个命中行的行首开始重写"""
    if not os.path.isfile(path):
        return None
    size = os.path.getsize(path)
    first = None
    with open(path, "rb") as f:
        pos = 0
        while True:
            chunk = f.read(4 << 20)
            if not chunk:
                break
            for m in marks:
                i = chunk.find(m)
                if i >= 0:
                    first = pos + i
                    break
            if first is not None:
                break
            pos += len(chunk)
    if first is None:
        return 0
    back = min(first, 1 << 16)
    with open(path, "rb") as f:
        f.seek(first - back)
        window = f.read(back)
    nl = window.rfind(b"\n")
    off = first - back + nl + 1 if nl >= 0 else first
    with open(path, "rb") as f:
        f.seek(off)
        tail = f.read()
    lines = tail.split(b"\n")
    kept = [ln for ln in lines if not any(m in ln for m in marks)]
    new = b"\n".join(kept)
    with open(path, "r+b") as f:
        f.seek(off)
        f.write(new)
        f.truncate(off + len(new))
    return len(lines) - len(kept)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mark", action="append", required=True, help="标记串，可多次")
    ap.add_argument("--file", action="append", default=[], help="小文本日志（就地清洗）")
    ap.add_argument("--big", action="append", default=[], help="大追加日志（尾部手术）")
    a = ap.parse_args()
    marks = [m.encode() for m in a.mark]
    print(f"[*] 标记 {len(marks)} 个，小文件 {len(a.file)}，大日志 {len(a.big)}")
    for p in a.file:
        before = count_hits(p, marks)
        kept = scrub_inplace(p, marks)
        after = count_hits(p, marks)
        print(f"    {p:44} 命中 {before} -> {after}  (保留行 {kept})")
    for p in a.big:
        before = count_hits(p, marks)
        removed = scrub_tail(p, marks)
        after = count_hits(p, marks)
        print(f"    {p:44} 命中 {before} -> {after}  (尾部删行 {removed})")
    print("[*] 注意：journald / lastlog / mtime 需另外处理，且验证要等本次会话断开后再做")
