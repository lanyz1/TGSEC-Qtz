#!/usr/bin/env python3
"""ledger_by_fingerprint.py — 整域吸收台账：按内容指纹对齐源文 ↔ 卡片。

为什么不用文件名：写盘/命令传输会把个别词改写（export / 控制端 这类），目录名也可能带
不可见差异，靠字面量对账必然错配。指纹 = (行数, 代码块数)。

用法:
  python3 ledger_by_fingerprint.py --src /root/absorb_x/src \
      --cards references/cards --out references/absorption-ledger.md

  --src    源包手册根目录（递归 *.md，跳过 CHEATSHEET/ROUTING/README/INDEX-BY-TASK）
  --cards  已落位的 references/cards 目录
  --out    台账 markdown 输出路径
  --title  台账一级标题

自证: 未匹配卡片打印 UNMATCHED 并 exit 2；靠 lines-only 命中的行标 [L]。
"""
import argparse
import os
import sys
from pathlib import Path

SKIP = {'cheatsheet.md', 'routing.md', 'readme.md', 'index-by-task.md', 'index.md'}
MIN_LINES = 40


def fp(p: Path):
    try:
        t = p.read_text(encoding='utf-8', errors='replace')
    except OSError:
        return None
    lines = t.splitlines()
    fences = sum(1 for ln in lines if ln.lstrip().startswith('```'))
    h1 = next((ln[2:].strip() for ln in lines if ln.startswith('# ')), '')
    return len(lines), fences // 2, h1


def walk(root: Path):
    out = {}
    for dp, _, fns in os.walk(root):
        for fn in fns:
            if not fn.lower().endswith('.md') or fn.lower() in SKIP:
                continue
            p = Path(dp) / fn
            f = fp(p)
            if f and f[0] >= MIN_LINES:
                out[str(p)] = f
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True)
    ap.add_argument('--cards', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--title', default='整域吸收台账')
    a = ap.parse_args()

    src = walk(Path(a.src))
    cards = walk(Path(a.cards))
    by_exact, by_lines = {}, {}
    for k, (ln, cb, _h) in src.items():
        by_exact.setdefault((ln, cb), []).append(k)
        by_lines.setdefault(ln, []).append(k)

    rows, unmatched = [], []
    for cpath, (ln, cb, _h) in cards.items():
        slug = Path(cpath).stem
        hit = by_exact.get((ln, cb))
        tag = ''
        if not hit:
            hit = by_lines.get(ln)
            tag = ' [L]'
        if not hit:
            unmatched.append(slug)
            continue
        srcp = hit[0]
        rows.append((slug, srcp, ln, cb, src[srcp][2], tag))

    rows.sort(key=lambda r: -r[2])
    tot_l = sum(r[2] for r in rows)
    tot_c = sum(r[3] for r in rows)
    out = [f'# {a.title}', '',
           f'**规模**：{len(rows)} 卡 / {tot_l:,} 行 / {tot_c:,} 代码块（指纹对齐，非文件名）。', '',
           '| slug | 源文件 | 行数 | 代码块 | H1 |', '|---|---|---|---|---|']
    for slug, srcp, ln, cb, h1, tag in rows:
        out.append(f'| `{slug}`{tag} | {srcp} | {ln} | {cb} | {h1[:60]} |')
    if unmatched:
        out += ['', '## UNMATCHED', ''] + [f'- `{u}`' for u in unmatched]
    Path(a.out).write_text('\n'.join(out) + '\n', encoding='utf-8')

    print(f'rows={len(rows)} lines={tot_l} blocks={tot_c} unmatched={len(unmatched)} -> {a.out}')
    for u in unmatched:
        print('UNMATCHED', u)
    return 2 if unmatched else 0


if __name__ == '__main__':
    sys.exit(main())
