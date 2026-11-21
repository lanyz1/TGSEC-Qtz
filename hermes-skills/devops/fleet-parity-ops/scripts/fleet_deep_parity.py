#!/usr/bin/env python3
"""逐文件深比对：本机 vs 远端（支持两跳），输出 miss/extra/diff + 过滤后的内容树哈希。

用法：
    set -a; . /root/.deploy_env; set +a
    /usr/bin/python3 fleet_deep_parity.py            # 用下面 HOSTS
    /usr/bin/python3 fleet_deep_parity.py --json /tmp/parity.json

改 HOSTS 即可：label, host, jump(经哪台跳板，None=直连)。
过滤口径：机器本地状态按 basename 任意深度剔除，否则子目录里的
security/.usage.json / .hub/lock.json 会变成永远消不掉的假差异。
"""
import argparse
import hashlib
import json
import os
import shlex
import subprocess
import sys

ROOT = "/root/.hermes/skills"
HOSTS = [
    ("LOCAL", None, None),
    # ("host-a", "192.0.2.4", None),
    # ("host-b", "203.0.113.8", "192.0.2.4"),      # 经 host-a 两跳
]
IGNORE_NAMES = {
    ".usage.json", ".usage.json.lock", ".curator_ledger.jsonl",
    ".bundled_manifest", "lock.json", "_stub-manifest.json",
}
IGNORE_DIR_PARTS = ("/.curator_backups/", "/.locks/", "__pycache__/")
IGNORE_SUFFIX = (".pyc",)

SSH = ["-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=25",
       "-o", "PubkeyAuthentication=no"]

REMOTE_PROBE = r'''
import hashlib, os
root = "/root/.hermes/skills"
for r, d, f in os.walk(root):
    for n in f:
        p = os.path.join(r, n)
        print(hashlib.sha256(open(p, "rb").read()).hexdigest() + "\t" + os.path.relpath(p, root))
'''


def ignored(relpath: str) -> bool:
    if os.path.basename(relpath) in IGNORE_NAMES:
        return True
    if any(part in relpath for part in IGNORE_DIR_PARTS):
        return True
    return relpath.endswith(IGNORE_SUFFIX)


def local_manifest():
    out = {}
    for r, _d, fs in os.walk(ROOT):
        for n in fs:
            p = os.path.join(r, n)
            rel = os.path.relpath(p, ROOT)
            if ignored(rel):
                continue
            out[rel] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    return out


def remote_manifest(host, jump, pw):
    inner_cmd = "python3 -c %s" % shlex.quote(REMOTE_PROBE)
    if jump:
        outer = "sshpass -p %s ssh %s root@%s %s" % (
            shlex.quote(pw), " ".join(SSH), host, shlex.quote(inner_cmd))
        cmd = ["sshpass", "-p", pw, "ssh"] + SSH + ["root@" + jump, outer]
    else:
        cmd = ["sshpass", "-p", pw, "ssh"] + SSH + ["root@" + host, inner_cmd]
    r = subprocess.run(cmd, capture_output=True, text=True)
    out = {}
    for line in r.stdout.splitlines():
        if "\t" in line:
            h, rel = line.split("\t", 1)
            if not ignored(rel):
                out[rel] = h
    if not out:
        raise RuntimeError("remote %s empty: %s" % (host, (r.stderr or "")[:300]))
    return out


def tree_hash(manifest):
    h = hashlib.sha256()
    for rel in sorted(manifest):
        h.update(rel.encode() + b"\0" + bytes.fromhex(manifest[rel]))
    return h.hexdigest()[:16]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    args = ap.parse_args()
    pw = os.environ.get("FLEET_PASS")

    local = None
    report = {}
    for label, host, jump in HOSTS:
        m = local_manifest() if host is None else remote_manifest(host, jump, pw)
        if host is None:
            local = m
        report[label] = {
            "files": len(m),
            "tree": tree_hash(m),
            "cards": sum(1 for x in m if x.endswith("SKILL.md")),
            "manifest": m,
        }
        print("%-16s files=%-6d tree=%s cards=%d" % (label, len(m), tree_hash(m), report[label]["cards"]))

    if local is None:
        sys.exit("first HOSTS entry must be LOCAL (host=None)")

    print("\n=== 对 LOCAL 差集 ===")
    for label, v in report.items():
        if label == "LOCAL":
            continue
        m = v["manifest"]
        miss = sorted(set(local) - set(m))
        extra = sorted(set(m) - set(local))
        diff = sorted(k for k in set(local) & set(m) if local[k] != m[k])
        print("%s miss=%d extra=%d diff=%d" % (label, len(miss), len(extra), len(diff)))
        for k in miss[:10]:
            print("   MISS", k)
        for k in extra[:10]:
            print("   EXTRA", k)
        for k in diff[:10]:
            print("   DIFF", k)
        v.update(miss=miss, extra=extra, diff=diff)
        if not (miss or extra or diff) and v["tree"] == report["LOCAL"]["tree"]:
            print("   => IDENTICAL")

    if args.json:
        slim = {k: {kk: vv for kk, vv in v.items() if kk != "manifest"} for k, v in report.items()}
        json.dump(slim, open(args.json, "w"), ensure_ascii=False, indent=1)
        print("saved", args.json)


if __name__ == "__main__":
    main()
