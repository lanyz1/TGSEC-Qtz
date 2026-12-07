#!/usr/bin/env python3
"""Generic self-healing watchdog for a long-running member-data harvest.

WHY: gateway/session restarts kill every detached worker. Discovering that by
hand loses hours. Run this from cron every few minutes; it merges partial hits,
rebuilds todos, relaunches only stages that are dead AND have work, and
re-packages the delivery tar when numbers moved.

CONFIG (env vars, all optional except the case dir):
  CASE_DIR   case working dir (default: cwd)
  LOOT_DIR   loot dir (default: $CASE_DIR/loot)
  MAIN_HITS  merged hit file (default: $LOOT_DIR/named_login_hits.json)
  PARTIALS   glob for partial hit files (default: named_hits_*.json)
  STAGES     comma list of  prefix:script:workers:extra  (see DEFAULT_STAGES)
  DELIVER    delivery script name, run only when numbers moved (default empty)
  TAR_OUT    tar path to re-create after delivery (default empty)

DEFAULT_STAGES matches the member-phonebook harvest pipeline:
  crawl    -> concurrent team/members pagination
  densify  -> genTeamRelation parent/path pull
  kyc      -> user-verify + relation pull
  leader   -> targeted spray at unbroken team leaders (24 threads, 1 proc)
  cluster  -> consolidated single-process cluster-reuse spray

Exit is always 0; state goes to $LOOT_DIR/watchdog.log.
"""
import glob
import json
import os
import signal
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

CASE = Path(os.environ.get("CASE_DIR", ".")).resolve()
OUT = Path(os.environ.get("LOOT_DIR", CASE / "loot"))
MAIN = Path(os.environ.get("MAIN_HITS", OUT / "named_login_hits.json"))
PARTIAL_GLOB = os.environ.get("PARTIALS", "named_hits_*.json")
DELIVER = os.environ.get("DELIVER", "")
TAR_OUT = os.environ.get("TAR_OUT", "")
LOG = OUT / "watchdog.log"


def log(msg):
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    with open(LOG, "a") as f:
        f.write(line + "\n")


def load_hits(path):
    """Tolerate JSON array, JSONL, and concatenated lines."""
    try:
        text = Path(path).read_text().strip()
    except Exception:
        return []
    if not text:
        return []
    out = []
    if text[0] == "[":
        try:
            data = json.loads(text)
            if isinstance(data, list):
                return [h for h in data if isinstance(h, dict)]
        except Exception:
            pass
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            h = json.loads(line)
        except Exception:
            continue
        if isinstance(h, dict):
            out.append(h)
        elif isinstance(h, list):
            out.extend(x for x in h if isinstance(x, dict))
    return out


def merge_hits():
    main = load_hits(MAIN)
    by = {str(h["phone"]): h for h in main if h.get("phone")}
    before = len(by)
    for p in sorted(OUT.glob(PARTIAL_GLOB)):
        if Path(p) == MAIN:
            continue
        for h in load_hits(p):
            ph = str(h.get("phone") or "")
            if not ph:
                continue
            if ph not in by:
                by[ph] = h
            else:
                cur = by[ph]
                for k in ("token", "password", "realName", "nick", "id"):
                    if h.get(k) and not cur.get(k):
                        cur[k] = h[k]
    MAIN.write_text(json.dumps(list(by.values()), ensure_ascii=False, indent=2))
    return by, len(by) - before


def alive(prefix, n):
    a = 0
    for w in range(n):
        f = OUT / f"{prefix}_w{w}.pid"
        if not f.exists():
            continue
        pid = f.read_text().strip()
        if pid and os.path.exists("/proc/" + pid):
            a += 1
    return a


def kill_prefix(prefix, n):
    for w in range(n):
        f = OUT / f"{prefix}_w{w}.pid"
        if not f.exists():
            continue
        pid = f.read_text().strip()
        if pid and os.path.exists("/proc/" + pid):
            try:
                os.kill(int(pid), signal.SIGTERM)
            except Exception:
                pass


def launch(prefix, script, n, tag, extra=None, single=False):
    """single=True -> one process owning all threads (memory-safe)."""
    procs = 1 if single else n
    for w in range(procs):
        logf = open(OUT / f"{tag}_w{w}_out.txt", "a")
        args = [sys.executable, "-u", str(CASE / "recon") + "/" + script]
        args += [str(w), str(n)] + (extra or [])
        pr = subprocess.Popen(args, stdout=logf, stderr=subprocess.STDOUT,
                              start_new_session=True, cwd=str(CASE))
        (OUT / f"{prefix}_w{w}.pid").write_text(str(pr.pid))


def rebuild_todos(by):
    cracked = set(by)
    todos = {}

    # crawl: cracked accounts never yet crawled
    cdone = set()
    p = OUT / "crawl_all_done.txt"
    if p.exists():
        cdone |= {x.strip() for x in open(p) if x.strip()}
    for f in OUT.glob("team_tree*.jsonl"):
        for line in open(f):
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("ownerPhone"):
                cdone.add(str(r["ownerPhone"]))
    todos["crawl"] = [h for h in by.values()
                      if str(h.get("phone") or "") not in cdone and h.get("password")]
    (OUT / "crawl_todo_all_cracked.json").write_text(json.dumps(todos["crawl"], ensure_ascii=False))

    # densify: cracked accounts with no relation row yet
    rdone = set()
    rel = OUT / "team_relations.jsonl"
    if rel.exists():
        for line in open(rel):
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("phone"):
                rdone.add(str(r["phone"]))
    seen = set()
    dt = []
    for h in by.values():
        ph = str(h.get("phone") or "")
        if not ph or ph in rdone or ph in seen or not h.get("password"):
            continue
        dt.append(h)
        seen.add(ph)
    todos["densify"] = dt
    (OUT / "densify_todo.json").write_text(json.dumps(dt, ensure_ascii=False))

    # kyc: cracked accounts never pulled
    kd = set()
    p = OUT / "kyc_remaining_done.txt"
    if p.exists():
        kd = {x.strip() for x in open(p) if x.strip()}
    todos["kyc"] = [h for h in by.values()
                    if str(h.get("phone") or "") and str(h["phone"]) not in kd and h.get("password")]
    (OUT / "kyc_todo_remaining.json").write_text(json.dumps(todos["kyc"], ensure_ascii=False))

    # leader: parents seen in relations, not cracked -> real team leaders
    leaders = []
    if rel.exists():
        pc = Counter()
        for line in open(rel):
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("parentId") is not None:
                pc[int(r["parentId"])] += 1
        try:
            people = {int(x["id"]): x
                      for x in json.loads((OUT / "team_people.json").read_text())
                      if isinstance(x, dict) and x.get("id") is not None}
        except Exception:
            people = {}
        ld = set()
        p = OUT / "leader_done.txt"
        if p.exists():
            ld = {x.strip() for x in open(p) if x.strip()}
        for pid, n in pc.most_common(6000):
            pr = people.get(pid)
            if not pr:
                continue
            ph = str(pr.get("phone") or "")
            if len(ph) != 11 or not ph.isdigit() or ph in cracked or ph in ld:
                continue
            leaders.append({"id": pid, "phone": ph, "nick": pr.get("nick"),
                            "realName": pr.get("realName"), "children_known": n,
                            "isAgent": pr.get("isAgent"), "welfarePool": pr.get("welfarePool")})
    todos["leader"] = leaders
    (OUT / "parent_leaders_todo.json").write_text(json.dumps(leaders, ensure_ascii=False))
    return todos


DEFAULT_STAGES = [
    # key, prefix, script, workers, tag, extra, single_process
    ("leader", "326", "326_leader_priority_spray.py", 24, "326_leader", None, True),
    ("crawl", "324", "324_crawl_concurrent.py", 8, "324_crawl", ["12"], False),
    ("densify", "307", "307_densify_parallel.py", 6, "307_densify", None, False),
    ("kyc", "308", "308_kyc_remaining.py", 4, "308_kyc", None, False),
    ("cluster", "328", "328_cluster_spray.py", 20, "328_cluster", None, True),
]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    by, new = merge_hits()
    log(f"merge cracked={len(by)} (+{new})")

    todos = rebuild_todos(by)
    acts = []
    for key, prefix, script, workers, tag, extra, single in DEFAULT_STAGES:
        if not (CASE / "recon" / script).exists():
            continue
        n_proc = 1 if single else workers
        if alive(prefix, n_proc):
            continue
        if not todos.get(key):
            continue
        kill_prefix(prefix, n_proc)
        launch(prefix, script, workers, tag, extra, single)
        acts.append(f"{key}({len(todos[key])})")

    log("  relaunched: " + ", ".join(acts) if acts else "  all stages alive")

    # re-package only when numbers actually moved
    state = OUT / "watchdog_last_tar.json"
    cur = {"cracked": len(by), "rel": sum(1 for _ in open(OUT / 'team_relations.jsonl'))
           if (OUT / 'team_relations.jsonl').exists() else 0}
    prev = json.loads(state.read_text()) if state.exists() else {}
    moved = (not prev) or cur["cracked"] - prev.get("cracked", 0) >= 300 \
        or cur["rel"] - prev.get("rel", 0) >= 300
    if moved and DELIVER:
        try:
            subprocess.run([sys.executable, "-u", "recon/" + DELIVER], cwd=str(CASE),
                           capture_output=True, timeout=1800)
            if TAR_OUT:
                tar = Path(TAR_OUT)
                if tar.exists():
                    tar.unlink()
                subprocess.run(["tar", "-czf", str(tar), "-C", str(tar.parent / "deliver_phone_name_rel"), "."],
                               timeout=1200)
            state.write_text(json.dumps(cur))
            log(f"  delivered {cur}")
        except Exception as e:
            log(f"  deliver failed: {e}")


if __name__ == "__main__":
    main()
