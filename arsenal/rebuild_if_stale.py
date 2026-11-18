#!/usr/bin/env python3
"""长任务守护：卡片改了就重建索引，重建后回填 use_count。

投递纪律（2026-11-07 改）：**成功静默，只报失败**。
- 无输出 = 最新 或 重建成功（cron 不投递，避免每半小时刷屏）
- 有输出 = 重建失败 / 回填失败（带 rc、stderr 尾部、日志路径）
所有成功记录写入 LOG，需要时自己看。
"""
import os, glob, subprocess, sys, time, json

SK = os.environ.get("ARSENAL_SKILLS", "/root/.hermes/skills")
DB = os.environ.get("ARSENAL_DB", "/root/.hermes/arsenal/arsenal.db")
BUILD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "arsenal_build.py")
LOG = os.environ.get("ARSENAL_LOG", "/root/.hermes/arsenal/rebuild.log")


def newest_mtime():
    newest, which = 0, ""
    for p in glob.iglob(os.path.join(SK, "**", "SKILL.md"), recursive=True):
        try:
            m = os.stat(p).st_mtime
        except OSError:
            continue
        if m > newest:
            newest, which = m, p
    return newest, which


def logline(s):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%dT%H:%M:%S ") + s + "\n")
    except OSError:
        pass


def pick_stats(stdout):
    """arsenal_build.py 会打好几行 JSON，取带 total 的那行。"""
    for line in reversed([l for l in stdout.splitlines() if l.strip()]):
        try:
            d = json.loads(line)
        except Exception:
            continue
        if isinstance(d, dict) and "total" in d:
            return d
    return {}


nm, which = newest_mtime()
dbm = os.stat(DB).st_mtime if os.path.exists(DB) else 0
problems = []

if nm > dbm + 5:
    t0 = time.time()
    r = subprocess.run([sys.executable, BUILD], capture_output=True, text=True)
    dt = time.time() - t0
    stats = pick_stats(r.stdout or "")
    logline(f"[rebuild] trigger={os.path.basename(os.path.dirname(which))} rc={r.returncode} "
            f"sec={dt:.1f} total={stats.get('total')} enabled={stats.get('enabled')} "
            f"legacy={stats.get('legacy')} disabled={stats.get('disabled')}")
    if r.returncode != 0:
        problems.append(f"[rebuild FAILED] rc={r.returncode} 用时={dt:.1f}s 触发={os.path.basename(os.path.dirname(which))}")
        tail = (r.stderr or "").strip()[-500:]
        if tail:
            problems.append(tail)

if problems:
    problems.append(f"日志: {LOG}")
    print("\n".join(problems))
