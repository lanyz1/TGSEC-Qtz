#!/usr/bin/env python3
"""索引守护 + 重建后门禁。

卡片有改动才重建索引；重建完立刻跑 post_rebuild_gate（结构完整性 + 路由回归 + 新卡吸收有效性）。
静默 = 一切正常（绿的不吵）；有输出 = 需要人看（重建失败 / 门禁 FAIL，会推到 TG）。
全过程写 keeper.log 留痕。
"""
import os, glob, subprocess, sys, time

SK = os.environ.get("ARSENAL_SKILLS", "/root/.hermes/skills")
ARS = os.environ.get("ARSENAL_DIR", "/root/.hermes/arsenal")
DB = os.path.join(ARS, "arsenal.db")
BUILD = os.path.join(ARS, "arsenal_build.py")
USAGE = os.path.join(ARS, "refresh_use_count.py")
GATE = os.path.join(ARS, "post_rebuild_gate.py")
LOG = os.path.join(ARS, "keeper.log")


def log(s):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {s}\n")
    except OSError:
        pass


def newest_mtime():
    newest, which = 0, ""
    pats = [os.path.join(SK, "**", "SKILL.md"),
            os.path.join(SK, "**", "references", "index-part-*.md")]
    for pat in pats:
        for p in glob.iglob(pat, recursive=True):
            try:
                m = os.stat(p).st_mtime
            except OSError:
                continue
            if m > newest:
                newest, which = m, p
    return newest, which


nm, which = newest_mtime()
dbm = os.stat(DB).st_mtime if os.path.exists(DB) else 0
notes, alerts = [], []

if nm > dbm + 5:
    t0 = time.time()
    r = subprocess.run([sys.executable, BUILD], capture_output=True, text=True)
    notes.append(f"[rebuild] 触发={os.path.basename(os.path.dirname(which))} 用时={time.time()-t0:.1f}s rc={r.returncode}")
    if r.returncode != 0:
        alerts.append(f"[rebuild] 失败 rc={r.returncode}\n{(r.stderr or '')[-1200:]}")
        for n in notes:
            log(n)
        print("\n".join(alerts))
        sys.exit(1)
    try:
        import json
        d = json.loads(r.stdout.strip().splitlines()[-1])
        notes.append(f"[rebuild] total={d.get('total')} enabled={d.get('enabled')} legacy={d.get('legacy')}")
    except Exception:
        pass

    u = subprocess.run([sys.executable, USAGE], capture_output=True, text=True)
    if u.returncode == 0:
        try:
            import json
            ud = json.loads(u.stdout)
            notes.append(f"[use_count] updated={ud.get('updated')} cards_seen={ud.get('cards_seen')}")
        except Exception:
            pass

    g = subprocess.run([sys.executable, GATE], capture_output=True, text=True, timeout=900)
    notes.append(f"[gate] rc={g.returncode} {(g.stdout or '').strip().splitlines()[0][:160] if g.stdout else ''}")
    if g.returncode != 0:
        alerts.append("【索引重建后门禁 FAIL】\n" + (g.stdout or g.stderr).strip()[:2000])

for n in notes:
    log(n)
if alerts:
    print("\n".join(alerts))
    sys.exit(1)
