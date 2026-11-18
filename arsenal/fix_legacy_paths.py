#!/usr/bin/env python3
"""Add an archive path note to every legacy copy so relative refs resolve to the original card dir."""
import glob, os, re, sys

ROOT = "/root/.hermes/skills"
NOTE = "> 归档卡：原目录 `{orig}`。卡内 `references/…`、`scripts/…`、`templates/…` 均相对原目录；读取用 `read_file('{orig}/…')`，不要相对 `references/legacy/` 解析。"

def main(apply=False):
    changed = skipped = 0
    for p in glob.glob(os.path.join(ROOT, "*", "*", "references", "legacy", "*.md")):
        t = open(p, encoding="utf-8", errors="replace").read()
        m = re.search(r"<!-- archived from (.+?/SKILL\.md)", t)
        if not m:
            skipped += 1
            continue
        orig = os.path.dirname(m.group(1))
        if "归档卡：原目录" in t:
            continue
        note = NOTE.format(orig=orig)
        # Insert after YAML frontmatter when present; otherwise after the archive comment.
        if t.startswith("---"):
            end = t.find("\n---", 3)
            if end >= 0:
                pos = end + 4
                t2 = t[:pos] + "\n\n" + note + "\n" + t[pos:]
            else:
                t2 = t + "\n\n" + note + "\n"
        else:
            t2 = t + "\n\n" + note + "\n"
        if apply:
            open(p, "w", encoding="utf-8").write(t2)
        changed += 1
    print(f"{'applied' if apply else 'dry-run'} changed={changed} skipped={skipped}")

if __name__ == "__main__":
    main("--apply" in sys.argv)
