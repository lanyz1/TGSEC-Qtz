#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""私有库 vs 脱敏镜像仓 的保真对账。

sha256 直比会把每个被脱敏的文件都判成「内容不同」。这里改成逐行 subsequence：
仓库行里的脱敏标记视为通配符，其余字面量必须按原顺序出现在本地行中。

用法: python3 repo-mirror-drift-check.py <local_dir> <repo_dir> [--limit N]
输出: same / redacted / newer / missing 四类计数 + 前 N 个非 same 条目。
"""
import os, re, sys

MARK = re.compile(r"\[REDACTED\]|\[REDACTED_[A-Z]+\]|\[OWN_[A-Z]+\]|<[A-Z][A-Z0-9_-]{2,}>")
SKIP = {".usage.json", ".curator_ledger.jsonl", ".disabled.json", ".DS_Store"}


def explained(local_line: str, repo_line: str) -> bool:
    """仓库行去掉标记后的字面量片段，按序出现在本地行里即为「脱敏等价」。"""
    if local_line == repo_line:
        return True
    if not MARK.search(repo_line):
        return False
    pos = 0
    for seg in MARK.split(repo_line):
        if not seg:
            continue
        k = local_line.find(seg, pos)
        if k < 0:
            return False
        pos = k + len(seg)
    return True


def classify(local_p: str, repo_p: str) -> str:
    a = open(local_p, encoding="utf-8", errors="ignore").read()
    b = open(repo_p, encoding="utf-8", errors="ignore").read()
    if a == b:
        return "same"
    la, lb = a.splitlines(), b.splitlines()
    if len(la) != len(lb):
        return "newer"          # 行数变了：私钥块压缩 / 真实更新，需人看一眼
    return "redacted" if all(explained(x, y) for x, y in zip(la, lb)) else "newer"


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    local, repo = sys.argv[1].rstrip("/"), sys.argv[2].rstrip("/")
    limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else 30

    counts = {"same": 0, "redacted": 0, "newer": 0, "missing": 0}
    flagged = []
    for root, _dirs, files in os.walk(local):
        for fn in files:
            if fn in SKIP:
                continue
            lp = os.path.join(root, fn)
            rp = os.path.join(repo, os.path.relpath(lp, local))
            if not os.path.exists(rp):
                counts["missing"] += 1
                flagged.append(("missing", os.path.relpath(lp, local)))
                continue
            c = classify(lp, rp)
            counts[c] += 1
            if c != "same":
                flagged.append((c, os.path.relpath(lp, local)))

    total = sum(counts.values())
    print(f"比对 {total} 个文件: " + "  ".join(f"{k}={v}" for k, v in counts.items()))
    print("\n未归为 same 的条目（newer 必须人工 diff 定性）:")
    for c, p in flagged[:limit]:
        print(f"  [{c}] {p}")
    return 0 if counts["missing"] == 0 and counts["newer"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
