#!/usr/bin/env python3
"""技能库索引健康检查（只读；--fix 触发重建）。

查四件事：
  1. 磁盘 SKILL.md 集合 vs arsenal.db 索引集合（双向差集）
  2. skills.disabled 条数（连名字都不进系统提示的那批）
  3. 最新卡是否已入库 / 索引是否 stale
  4. --fix 时直接跑 arsenal_build.py 重建

用法:
  python3 library_index_health.py
  python3 library_index_health.py --fix
"""
from __future__ import annotations

import glob
import json
import os
import sqlite3
import subprocess
import sys
import time

SKILLS = os.environ.get("SKILLS_DIR", "/root/.hermes/skills")
DB = os.environ.get("ARSENAL_DB", "/root/.hermes/arsenal/arsenal.db")
BUILD = os.environ.get("ARSENAL_BUILD", "/root/.hermes/arsenal/arsenal_build.py")
CFG = os.environ.get("HERMES_CONFIG", "/root/.hermes/config.yaml")


def disk_names() -> dict:
    out = {}
    for p in glob.glob(os.path.join(SKILLS, "**", "SKILL.md"), recursive=True):
        out[os.path.basename(os.path.dirname(p))] = p
    return out


def index_names() -> set:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        return {r[0] for r in con.execute("select name from skills").fetchall()}
    finally:
        con.close()


def disabled_count() -> int:
    try:
        import yaml  # noqa: PLC0415
        cfg = yaml.safe_load(open(CFG)) or {}
        return len((cfg.get("skills") or {}).get("disabled") or [])
    except Exception:
        n, inside = 0, False
        for line in open(CFG, errors="ignore"):
            if line.startswith("skills:"):
                inside = True
                continue
            if inside and line.startswith("  - "):
                n += 1
            elif inside and line and not line[0].isspace():
                inside = False
        return n


def main() -> int:
    disk, idx = disk_names(), index_names()
    missing = sorted(set(disk) - idx)
    orphan = sorted(idx - set(disk))
    newest = max(((os.stat(p).st_mtime, n) for n, p in disk.items()), default=(0.0, ""))
    db_mtime = os.stat(DB).st_mtime if os.path.exists(DB) else 0
    dis = disabled_count()
    stale = newest[0] > db_mtime + 5

    print(json.dumps({
        "disk_cards": len(disk),
        "indexed": len(idx),
        "disabled": dis,
        "enabled_on_disk": len(disk) - dis,
        "not_indexed": len(missing),
        "not_indexed_sample": missing[:15],
        "in_index_not_on_disk": len(orphan),
        "orphan_sample": orphan[:10],
        "newest_card": newest[1],
        "index_stale": stale,
    }, ensure_ascii=False, indent=2))

    if "--fix" in sys.argv and (missing or orphan or stale):
        t0 = time.time()
        r = subprocess.run([sys.executable, BUILD], capture_output=True, text=True)
        tail = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
        print(f"[rebuild] rc={r.returncode} {time.time() - t0:.0f}s {tail}")
        if r.returncode != 0:
            print((r.stderr or "")[-500:])
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
