#!/usr/bin/env python3
"""Teardown inventory: what of <prefix> is still on this box. Deletes nothing.

Usage: teardown_sweep.py <prefix> [extra_token ...]
  prefix is a literal filename prefix, underscore included: pt_, zn_, smoqus_
  extra tokens are matched as substrings (target domain, host, job name)

Prints, in order: self-excluding process matches, listeners, every file under a
directory or with a filename that matches, grouped by directory with MB totals,
~/.hermes/cron jobs plus their history-row counts, and free disk.

Delete explicit paths from this output. Never run `pkill -f <keyword>` or a
keyword rm against the same thing you are scanning: the pattern matches your own
command line and the teardown kills itself half-done.
"""
import json
import os
import sqlite3
import subprocess
import sys

PRUNE = {".git", "node_modules", "site-packages", "__pycache__", ".cache", "venv", ".venv"}


def sh(cmd):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=60).stdout
    except Exception:
        return ""


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    prefix = sys.argv[1].lower()
    tokens = [t.lower() for t in sys.argv[2:]]
    needles = [prefix] + tokens
    me, par = os.getpid(), os.getppid()

    def matches(text):
        low = text.lower()
        return any(n and n in low for n in needles)

    print("== processes (self excluded) ==")
    n = 0
    for line in sh("ps -eo pid,cmd --no-headers").splitlines():
        parts = line.split(None, 1)
        if len(parts) < 2:
            continue
        pid = int(parts[0])
        if pid in (me, par):
            continue
        # substring on the whole command: a script runs as `python3 /root/pt_12.py`,
        # so a startswith test on the command line would report a false zero.
        if matches(parts[1]):
            n += 1
            print("  ", line[:160])
    print("   residual:", n)

    print("== listeners ==")
    print(sh("ss -lptn") or "   (ss unavailable)")

    print("== files ==")
    groups = {}
    for root in ("/root", "/tmp", "/var/tmp", "/opt"):
        for dp, dn, fn in os.walk(root):
            dn[:] = [d for d in dn if d not in PRUNE]
            if dp.count("/") > 8:
                dn[:] = []
                continue
            dir_hit = matches(os.path.basename(dp))
            for f in fn:
                if not (dir_hit or matches(f)):
                    continue
                p = os.path.join(dp, f)
                try:
                    size = os.path.getsize(p)
                except OSError:
                    size = 0
                groups.setdefault(dp, []).append((f, size))
    total_mb = 0.0
    total_files = 0
    for d in sorted(groups):
        fs = groups[d]
        mb = sum(s for _, s in fs) / 1048576
        total_mb += mb
        total_files += len(fs)
        print(f"  {len(fs):4d} files {mb:9.1f} MB  {d}")
    print(f"   TOTAL {total_mb:.1f} MB in {total_files} files")
    if total_files == 0:
        print("   (nothing matched -- widen the prefix or add the target host as a token)")

    print("== cron ==")
    jobs_path = os.path.expanduser("~/.hermes/cron/jobs.json")
    job_ids = []
    if os.path.exists(jobs_path):
        try:
            jobs = json.load(open(jobs_path)).get("jobs", [])
            print("   jobs:", len(jobs))
            for j in jobs:
                job_ids.append(j.get("id"))
                state = "enabled" if j.get("enabled") else "off"
                print("    ", j.get("id"), j.get("name"), j.get("schedule_display"), state)
        except Exception as exc:
            print("   jobs.json ERR", exc)
    exec_db = os.path.expanduser("~/.hermes/cron/executions.db")
    if os.path.exists(exec_db):
        try:
            c = sqlite3.connect(exec_db)
            for jid in job_ids:
                rows = c.execute("select count(*) from executions where job_id=?", (jid,)).fetchone()[0]
                if rows:
                    print(f"   executions rows for {jid}: {rows}")
            c.close()
        except Exception as exc:
            print("   executions.db ERR", exc)
    del_db = os.path.expanduser("~/.hermes/cron/deliveries.db")
    if os.path.exists(del_db):
        try:
            c = sqlite3.connect(del_db)
            rows = c.execute("select count(*) from deliveries").fetchone()[0]
            print("   deliveries total rows:", rows)
            c.close()
        except Exception as exc:
            print("   deliveries.db ERR", exc)

    print("== disk ==")
    tail = sh("df -h /").strip().splitlines()
    print("  ", tail[-1] if tail else "df unavailable")
    return 0


if __name__ == "__main__":
    sys.exit(main())
