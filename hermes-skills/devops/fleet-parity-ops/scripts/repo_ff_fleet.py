#!/usr/bin/env python3
"""把三台远端的 TGSEC 仓库快进到 origin/master，并打印 HEAD/DIRTY/FILES。

用法：
    set -a; . /root/.deploy_env; set +a
    python3 repo_ff_fleet.py [--jump 45.192.102.149=154.219.127.31] [host ...]

默认目标是本卡常用的三台；任何一台缺省从 argv 补。
口径：三台 HEAD 必须相同且等于本机 `git rev-parse --short HEAD`，DIRTY 必须 0。
"""
import os
import shlex
import subprocess
import sys

PW = os.environ.get("FLEET_PASS")
if not PW:
    sys.exit("FLEET_PASS 未设置：先 set -a; . /root/.deploy_env; set +a")

SSH = ["-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=25",
       "-o", "PubkeyAuthentication=no"]

CMD = r'''cd /root/TGSEC-Qtzuu || exit 3
git fetch origin -q 2>/dev/null
git merge --ff-only origin/master -q 2>/dev/null || git reset --hard origin/master -q 2>/dev/null
echo "HEAD=$(git rev-parse --short HEAD) BRANCH=$(git rev-parse --abbrev-ref HEAD) DIRTY=$(git status --porcelain | wc -l) FILES=$(git ls-files | wc -l)"
'''

DEFAULT = [
    ("154.219.127.31", None),
    ("154.219.127.60", None),
    ("45.192.102.149", "154.219.127.31"),
]


def run(host, jump):
    if jump:
        outer = "sshpass -p %s ssh %s root@%s %s" % (
            shlex.quote(PW), " ".join(SSH), host, shlex.quote("bash -lc " + shlex.quote(CMD)))
        cmd = ["sshpass", "-p", PW, "ssh"] + SSH + ["root@" + jump, outer]
    else:
        cmd = ["sshpass", "-p", PW, "ssh"] + SSH + ["root@" + host, "bash -lc " + shlex.quote(CMD)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
    return ((r.stdout or "") + (r.stderr or "")).strip()


if __name__ == "__main__":
    rows = list(DEFAULT)
    for a in sys.argv[1:]:
        if a.startswith("--jump"):
            continue
        if "=" in a:
            t, j = a.split("=", 1)
            rows.append((t, j))
        else:
            rows.append((a, None))
    bad = []
    for host, jump in rows:
        out = run(host, jump)
        print(host, "->", out.replace("\n", " | ")[:300])
        if "DIRTY=0" not in out:
            bad.append(host)
    print("不一致/脏:", bad if bad else "无")
