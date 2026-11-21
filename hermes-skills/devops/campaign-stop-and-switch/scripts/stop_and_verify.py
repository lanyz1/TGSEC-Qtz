#!/usr/bin/env python3
"""Stop a campaign and verify a zero state.

Usage:
  python3 stop_and_verify.py --list   PATTERN [PATTERN...]
  python3 stop_and_verify.py --kill   PATTERN [PATTERN...]
  python3 stop_and_verify.py --verify

--kill reads /proc/*/cmdline, skips itself and its parent shell, and SIGKILLs
matching interpreter/tool processes by PID. Never use `pkill -f <pattern>`:
its own command line contains the pattern, so it SIGKILLs the invoking shell
(exit -9, cleanup stops half-way).
"""
import glob
import json
import os
import signal
import subprocess
import sys

INTERP = {"python", "python3", "bash", "sh", "node", "curl", "wget",
          "nuclei", "sqlmap", "ffuf", "hydra", "nmap", "go", "java",
          "php", "ruby", "perl"}


def procs():
    out = []
    for d in glob.glob("/proc/[0-9]*"):
        pid = int(d.rsplit("/", 1)[-1])
        try:
            raw = open(d + "/cmdline", "rb").read()
        except OSError:
            continue
        cmd = raw.replace(b"\x00", b" ").decode("utf-8", "ignore").strip()
        if cmd:
            out.append((pid, cmd))
    return out


def matches(cmd, pats):
    low = cmd.lower()
    return any(p.lower() in low for p in pats)


def cmd_list(pats):
    hits = [(pid, c) for pid, c in procs() if matches(c, pats)]
    for pid, c in hits:
        print(f"{pid}\t{c[:160]}")
    print(f"# {len(hits)} matching process(es)")
    return 1 if hits else 0


def cmd_kill(pats):
    self_pids = {os.getpid(), os.getppid()}
    killed, failed = [], []
    for pid, c in procs():
        if pid in self_pids or "stop_and_verify" in c:
            continue
        exe = os.path.basename(c.split(" ", 1)[0])
        if exe not in INTERP or not matches(c, pats):
            continue
        try:
            os.kill(pid, signal.SIGKILL)
            killed.append((pid, c[:120]))
        except OSError as e:
            failed.append((pid, str(e)))
    for pid, c in killed:
        print(f"killed {pid}\t{c}")
    for pid, e in failed:
        print(f"fail {pid}\t{e}")
    left = [(pid, c) for pid, c in procs()
            if pid not in self_pids and matches(c, pats)
            and os.path.basename(c.split(" ", 1)[0]) in INTERP]
    print(f"# killed {len(killed)}, left {len(left)}")
    return 0


def sh(cmd):
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=10)
        return r.stdout.strip()
    except Exception:
        return ""


def cmd_verify():
    print("== 1. processes ==")
    print("   run --list <pattern> with this campaign's script/wrapper/badge names")
    print("== 2. listeners ==")
    print(sh("ss -ltnp 2>/dev/null | tail -n +2 | awk '{print $4}' | sort -u") or "   none")
    print("== 3. cron / schedulers ==")
    crontab = [l for l in sh("crontab -l 2>/dev/null").splitlines()
               if l.strip() and not l.startswith("#")]
    print("   crontab lines:", len(crontab))
    print("   /etc/cron.d:", sh("ls /etc/cron.d 2>/dev/null | tr '\n' ' '"))
    timers = [l for l in sh("systemctl list-timers --all --no-pager 2>/dev/null").splitlines()[1:]
              if ".timer" in l]
    print("   systemd timers:", len(timers))
    jobs = os.path.expanduser("~/.hermes/cron/jobs.json")
    try:
        print("   hermes jobs:", len(json.load(open(jobs)).get("jobs", [])))
    except Exception:
        print("   hermes jobs: n/a")
    pp = os.path.expanduser("~/.hermes/processes.json")
    try:
        print("   hermes processes:", open(pp).read().strip()[:80])
    except Exception:
        print("   hermes processes: n/a")
    print("== 4. network contamination ==")
    print("   proxy env:", sh("env | grep -iE '^(http|https|all|no)_proxy=' | tr '\n' ' '") or "none")
    print("   hosts:", sh("grep -vE '^#|^$' /etc/hosts | tr '\n' ' '"))
    print("   nat rules:", sh("iptables -t nat -L -n 2>/dev/null | grep -cE '^(DNAT|SNAT|REDIRECT|MASQUERADE)'"))
    print("   tun/ppp:", sh("ip -o link show 2>/dev/null | grep -cE 'tun|tap|ppp'"))
    return 0


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return 2
    mode, pats = a[0], a[1:]
    if mode == "--list":
        return cmd_list(pats)
    if mode == "--kill":
        return cmd_kill(pats)
    if mode == "--verify":
        return cmd_verify()
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
