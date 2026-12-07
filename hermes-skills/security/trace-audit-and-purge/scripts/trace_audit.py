#!/usr/bin/env python3
"""全层痕迹审计 —— 一次跑完 trace-audit-and-purge 的分层清单并逐文件归因。

用法:
    python3 trace_audit.py <关键词1> [关键词2 ...]     # 只审计（默认，只读）
    python3 trace_audit.py --apply <关键词...>         # 清 Hermes 自身产生的层

设计原则:
  * 默认只读，不改任何东西。
  * --apply 只清 Hermes 自身产生的层：curator blobs / logs / cache / hashcat sessions / state.db。
    永远不碰 engagements/、skills/ 正文、第三方字典与黑名单库。
  * 关键词短于 5 字符时拒绝 --apply（防误删，见 SKILL.md 归因一节）。
  * 命中先归因再动手：KEEP 里的第三方数据源只报告、不删。

注意: 脚本自身的输出也会写回 state.db —— 真正的「归零」要在 /new 之后重跑一次。
"""
import os
import re
import sys
import glob
import sqlite3
import subprocess

HERMES = os.path.expanduser("~/.hermes")
HOME = os.path.expanduser("~")

# 第三方数据源：命中只报告，永不删
KEEP = [
    "maltrail", "ZxcvbnData", "_cacache", "/wordlists/", "TGSEC",
    ".MobSF", "site-packages", "/.android/", "/snap/",
]
# engagements 工作树：脚本判断不了是本案还是他案，一律列为「待人工归因」，永不自动删
PENDING = ["/engagements/", "/loot_archive/"]


def is_pending(path):
    low = path.lower()
    return any(p in low for p in PENDING)
PORT_PAT = re.compile(r":(9222|9333|9050|1080|8080|8888)\b")
PROC_PAT = re.compile(
    r"chrom|proxychains|mitmproxy|ffuf|nuclei|sqlmap|feroxbuster|torsocks|\btor\b",
    re.I,
)


def sh(cmd, timeout=600):
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
        return ((r.stdout or "") + (r.stderr or "")).strip()
    except subprocess.TimeoutExpired:
        return "<TIMEOUT>"


def is_kept(path, keep_extra):
    low = path.lower()
    return any(k.lower() in low for k in KEEP + keep_extra)


def read_text(path):
    try:
        return open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return ""


def hits_in(path, keys):
    low = read_text(path).lower()
    return [k for k in keys if k.lower() in low]


def audit(keys, keep_extra):
    pat = "|".join(re.escape(k) for k in keys)
    rows = []

    procs = [l for l in sh("ps -eo pid,args --no-headers").splitlines()
             if PROC_PAT.search(l) and "trace_audit" not in l]
    rows.append(("进程", f"{len(procs)} 个", procs[:10]))

    ports = [l for l in sh("ss -tlnp 2>/dev/null").splitlines() if PORT_PAT.search(l)]
    rows.append(("监听端口", f"{len(ports)} 个", ports[:10]))

    named = set()
    for k in keys:
        out = sh(f"find {HOME} /tmp /var/tmp -xdev -iname '*{k}*' 2>/dev/null", timeout=300)
        if out and out != "<TIMEOUT>":
            named.update(p for p in out.splitlines()
                         if p.strip() and not is_kept(p, keep_extra) and not is_pending(p))
    rows.append(("文件名命中", f"{len(named)} 个", sorted(named)[:15]))

    content = [p for p in sh(
        f"grep -rIl -E '{pat}' {HOME} --exclude-dir=node_modules --exclude-dir=.git 2>/dev/null",
        timeout=600,
    ).splitlines() if p.strip()]
    pend = [p for p in content if is_pending(p)]
    own = [p for p in content if not is_kept(p, keep_extra) and not is_pending(p)]
    third = [p for p in content if is_kept(p, keep_extra)]
    rows.append(("内容命中（待人工归因·engagements）", f"{len(pend)} 个", pend[:15]))
    rows.append(("内容命中（我方·可清）", f"{len(own)} 个", own[:20]))
    rows.append(("内容命中（第三方数据·不动）", f"{len(third)} 个", third[:10]))

    blob_dir = os.path.join(HERMES, ".curator_backups", "blobs")
    hit_blobs, freed = [], 0
    for b in glob.glob(os.path.join(blob_dir, "*")):
        if hits_in(b, keys):
            hit_blobs.append(b)
            freed += os.path.getsize(b)
    rows.append(("curator 备份 blob", f"{len(hit_blobs)} 个 / {freed / 1024 / 1024:.2f} MB", []))

    logfiles = [f for f in glob.glob(os.path.join(HERMES, "logs", "*")) if os.path.isfile(f)]
    log_lines = 0
    for f in logfiles:
        log_lines += sum(1 for l in read_text(f).splitlines()
                         if any(k.lower() in l.lower() for k in keys))
    rows.append(("Hermes 日志行", f"{log_lines} 行", []))

    chit = []
    for c in glob.glob(os.path.join(HERMES, "cache", "*", "*")):
        if os.path.isfile(c) and hits_in(c, keys):
            chit.append(c)
    rows.append(("Hermes 缓存文件", f"{len(chit)} 个", chit[:10]))

    hashcat_logs = glob.glob(os.path.join(HOME, ".local/share/hashcat/sessions/*.log"))
    hc_lines = 0
    for f in hashcat_logs:
        hc_lines += sum(1 for l in read_text(f).splitlines()
                        if any(k.lower() in l.lower() for k in keys))
    rows.append(("hashcat 会话日志行", f"{hc_lines} 行", []))

    dbpath = os.path.join(HERMES, "state.db")
    db_msgs = 0
    if os.path.exists(dbpath):
        try:
            con = sqlite3.connect(dbpath)
            for k in keys:
                db_msgs += con.execute(
                    "SELECT COUNT(*) FROM messages WHERE lower(coalesce(content,'')) LIKE ?"
                    " OR lower(coalesce(tool_calls,'')) LIKE ?",
                    (f"%{k.lower()}%",) * 2,
                ).fetchone()[0]
            con.close()
        except sqlite3.Error as e:
            db_msgs = -1
            print(f"  (state.db 查询失败: {e})", file=sys.stderr)
    rows.append(("state.db 消息", f"{db_msgs} 条", []))

    return rows, hit_blobs, chit, logfiles + hashcat_logs


def apply_cleanup(keys, hit_blobs, chit, logfiles):
    for b in hit_blobs:
        try:
            os.remove(b)
        except OSError:
            pass
    print(f"  删 curator blob {len(hit_blobs)} 个")

    for c in chit:
        try:
            os.remove(c)
        except OSError:
            pass
    print(f"  删缓存 {len(chit)} 个")

    n = 0
    for f in logfiles:
        if not os.path.isfile(f):
            continue
        lines = read_text(f).split("\n")
        kept = [l for l in lines if not any(k.lower() in l.lower() for k in keys)]
        if len(kept) != len(lines):
            open(f, "w", encoding="utf-8").write("\n".join(kept))
            n += len(lines) - len(kept)
    print(f"  清日志 {n} 行")

    dbpath = os.path.join(HERMES, "state.db")
    if os.path.exists(dbpath):
        con = sqlite3.connect(dbpath)
        ids = set()
        for k in keys:
            for (i,) in con.execute(
                "SELECT id FROM messages WHERE lower(coalesce(content,'')) LIKE ?"
                " OR lower(coalesce(tool_calls,'')) LIKE ?",
                (f"%{k.lower()}%",) * 2,
            ):
                ids.add(i)
        if ids:
            con.execute(f"DELETE FROM messages WHERE id IN ({','.join('?' * len(ids))})", tuple(ids))
            con.commit()
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        con.execute("VACUUM")
        con.commit()
        con.close()
        print(f"  state.db 删 {len(ids)} 条 + VACUUM")
    print("  提醒: 脚本自身的输出也会写回 state.db —— 求真正归零要在 /new 之后重跑一次。")


def main():
    args = sys.argv[1:]
    do_apply = "--apply" in args
    keep_extra = [a.split("=", 1)[1] for a in args if a.startswith("--keep-path=")]
    keys = [a for a in args if not a.startswith("--")]
    if not keys:
        print(__doc__)
        return 1
    if do_apply and any(len(k) < 5 for k in keys):
        print("拒绝 --apply: 存在短于 5 字符的关键词，误删风险太高。")
        return 2

    rows, hit_blobs, chit, logfiles = audit(keys, keep_extra)
    print("=" * 68)
    print("痕迹全层审计  关键词: " + ", ".join(keys))
    print("=" * 68)
    for name, count, detail in rows:
        print(f"\n[{name}] {count}")
        for d in detail:
            print(f"    {d}")

    print("\n" + "=" * 68)
    print("读法: 『待人工归因·engagements』需你自己看路径属于本案还是他案；他案一律不动。")
    print("      『第三方数据·不动』是字典/黑名单/工具链；『我方·可清』才是真残留。")
    if do_apply:
        print("\n-- 执行清理（仅 Hermes 自身层）--")
        apply_cleanup(keys, hit_blobs, chit, logfiles)
    else:
        print("\n（只读模式；加 --apply 清理 Hermes 自身层）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
