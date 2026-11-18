#!/usr/bin/env python3
"""Place the archive path note directly after frontmatter, even when an archive comment precedes it."""
import glob, os, re, sys
ROOT = "/root/.hermes/skills"
NOTE = "> 归档卡：原目录 `{orig}`。卡内 `references/…`、`scripts/…`、`templates/…` 均相对原目录；读取用 `read_file('{orig}/…')`，不要相对 `references/legacy/` 解析。"

def main(apply=False):
    changed = 0
    for p in glob.glob(os.path.join(ROOT, "*", "*", "references", "legacy", "*.md")):
        t = open(p, encoding="utf-8", errors="replace").read()
        m = re.search(r"<!-- archived from (.+?/SKILL\.md)", t)
        if not m:
            continue
        orig = os.path.dirname(m.group(1))
        note = NOTE.format(orig=orig)
        # Drop any prior note line (including the bad end-of-file placement).
        t = re.sub(r"(?m)^> 归档卡：原目录 .*\n?", "", t).rstrip() + "\n"
        # Find YAML frontmatter opening after the archive comment.
        fm = re.search(r"(?m)^---\s*$", t)
        pos = None
        if fm:
            close = re.search(r"(?m)^---\s*$", t[fm.end():])
            if close:
                pos = fm.end() + close.end()
        if pos is None:
            c = t.find("-->")
            pos = c + 3 if c >= 0 else 0
        t2 = t[:pos].rstrip() + "\n\n" + note + "\n\n" + t[pos:].lstrip("\n")
        if apply:
            open(p, "w", encoding="utf-8").write(t2)
        changed += 1
    print(f"{'applied' if apply else 'dry-run'} changed={changed}")

if __name__ == "__main__":
    main("--apply" in sys.argv)
