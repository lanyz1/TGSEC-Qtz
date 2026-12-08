#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""重建 TGSEC 仓库的生成型索引 INDEX.md（七段）。

来源：2026-12-08 实战版（/root/gen_index2.py），实测 35,819 行 / 3.21MB / 2 秒。

用法：
    python3 rebuild_index.py [REPO_ROOT] [--write]
    默认 REPO_ROOT=/root/TGSEC-Qtzuu；不跟 --write 时只写 /tmp/INDEX.new.md 并打印自洽校验。

七段：
    ① 域地图              ← domains/*/ 目录统计
    ② 技能卡（按分类）    ← hermes-skills/ 目录树 + arsenal.db 的 status（可选）
    ③ 红队作业            ← 从旧 INDEX 切片保留（数据源 ~/.dsh/redteam/skills 已不存在）
    ④ 域内目录（1-3 层）  ← domains/ 实扫
    ⑤ 口语触发词 73 条    ← 从旧 INDEX 切片保留（手工资产）
    ⑥ domains 文件级清单  ← domains/**/*.md 全量
    ⑦ 作战卡章节目录      ← hermes-skills/security/post-exp-ops-suite/references/cards/*.md

硬约束：
  - ③⑤ 是手工资产，只能按标题边界 slice_between 字节级拿，不按行号（行号会漂）
  - §7 抓 ^# 必须剔掉 ``` 围栏内的行（卡里的 # 是 shell 注释）
  - 数字全部 {:,} 千分位，否则头部 3033 和 README 的 3,071 看着像两个口径打架
  - 写 /tmp/INDEX.new.md，不直接盖原文件
"""
import os
import re
import sqlite3
import sys

ROOT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith('--') else '/root/TGSEC-Qtzuu'
WRITE = '--write' in sys.argv
DM = os.path.join(ROOT, 'domains')
SK = os.path.join(ROOT, 'hermes-skills')
OLD = os.path.join(ROOT, 'INDEX.md')
OUT = '/tmp/INDEX.new.md'

SKIP_TOP = {'.git', '.claude', '.agents', 'node_modules', '__pycache__'}
MANUAL_SECTIONS = [
    ('## 红队作业技能', '## 域内目录'),
    ('## 口语触发词', '## domains 文件级清单'),
]


def read(p):
    with open(p, encoding='utf-8', errors='replace') as f:
        return f.read()


def slice_between(text, start_pat, end_pat):
    """按标题边界取段，含起始行、不含结束行。找不到返回空串（要报错，别静默）。"""
    i = text.find(start_pat)
    if i < 0:
        raise SystemExit('slice 起点没找到: %s' % start_pat)
    j = text.find(end_pat, i + len(start_pat))
    if j < 0:
        raise SystemExit('slice 终点没找到: %s' % end_pat)
    return text[i:j].rstrip('\n') + '\n'


def walk_stats(base, maxdepth=None):
    nfiles = nmd = 0
    for dp, dns, fns in os.walk(base):
        if maxdepth is not None:
            rel = os.path.relpath(dp, base)
            depth = 0 if rel == '.' else rel.count(os.sep) + 1
            if depth >= maxdepth:
                dns[:] = []
        dns[:] = [d for d in dns if d not in SKIP_TOP]
        nfiles += len(fns)
        nmd += sum(1 for f in fns if f.endswith('.md'))
    return nfiles, nmd


def git_count(path):
    """git tracked 口径（README 用这个），失败回落 walk。"""
    import subprocess
    try:
        r = subprocess.run(['git', '-C', ROOT, 'ls-files', path],
                           capture_output=True, text=True, timeout=120)
        if r.returncode == 0:
            return len([x for x in r.stdout.splitlines() if x.strip()])
    except Exception:
        pass
    return None


def load_status():
    """arsenal.db 的 status（enabled/disabled/legacy），取不到就全当 enabled。"""
    db = os.path.join(os.path.expanduser('~'), '.hermes/arsenal/arsenal.db')
    out = {}
    if os.path.exists(db):
        try:
            c = sqlite3.connect('file:%s?mode=ro' % db, uri=True)
            for name, st in c.execute('select name, status from skills'):
                out[name] = st
            c.close()
        except Exception as e:
            print('  [!] arsenal.db 读取失败: %s' % e)
    return out


def main():
    if not os.path.isdir(DM) or not os.path.isdir(SK):
        raise SystemExit('目录不对: %s / %s' % (DM, SK))

    root_md = [f for f in sorted(os.listdir(DM))
               if f.endswith('.md') and os.path.isfile(os.path.join(DM, f))]
    doms = sorted(d for d in os.listdir(DM)
                  if os.path.isdir(os.path.join(DM, d)) and d not in SKIP_TOP)

    print('=== ① 域地图 ===')
    dom_rows, tot_f, tot_md = [], 0, 0
    for d in doms:
        nf, nm = walk_stats(os.path.join(DM, d))
        tot_f += nf
        tot_md += nm
        entry = '`domains/%s/`' % d
        dom_rows.append('| %s | %s | %s | %s |' % (d, format(nf, ','), format(nm, ','), entry))
    tot_md += len(root_md)

    print('=== ② 技能卡 ===')
    cats, singles = [], []
    for e in sorted(os.listdir(SK)):
        p = os.path.join(SK, e)
        if not os.path.isdir(p) or e in SKIP_TOP:
            continue
        if os.path.isfile(os.path.join(p, 'SKILL.md')):
            singles.append(e)
            continue
        subs = sorted(s for s in os.listdir(p)
                      if os.path.isdir(os.path.join(p, s))
                      and os.path.isfile(os.path.join(p, s, 'SKILL.md')))
        if subs:
            cats.append((e, subs))
    n_cards = len(singles) + sum(len(s) for _, s in cats)
    status = load_status()
    n_arch = sum(1 for n in status if status.get(n) == 'disabled')

    print('=== ③⑤ 手工段切片 ===')
    old = read(OLD) if os.path.exists(OLD) else ''
    kept = []
    for a, b in MANUAL_SECTIONS:
        try:
            kept.append(slice_between(old, a, b))
            print('  kept %s (%d 行)' % (a, kept[-1].count('\n')))
        except SystemExit as e:
            print('  [!] %s' % e)

    print('=== ④ 域内目录 ===')
    dir_lines = []
    for d in doms:
        base = os.path.join(DM, d)
        dir_lines.append('- `domains/%s/`' % d)
        for dp, dns, _ in os.walk(base):
            rel = os.path.relpath(dp, base)
            depth = 0 if rel == '.' else rel.count(os.sep) + 1
            if depth >= 2:
                dns[:] = []
            dns[:] = sorted(x for x in dns if x not in SKIP_TOP)
            for x in dns:
                relp = os.path.join(rel, x) if rel != '.' else x
                dir_lines.append('- `domains/%s/%s/`' % (d, relp.replace(os.sep, '/')))

    print('=== ⑥ 文件级清单 ===')
    file_lines = ['- `domains/%s`' % f for f in root_md]
    for d in doms:
        for dp, dns, fns in os.walk(os.path.join(DM, d)):
            dns[:] = sorted(x for x in dns if x not in SKIP_TOP)
            for f in sorted(fns):
                if f.endswith('.md'):
                    p = os.path.relpath(os.path.join(dp, f), ROOT).replace(os.sep, '/')
                    file_lines.append('- `%s`' % p)

    print('=== ⑦ 作战卡章节 ===')
    cards_dir = os.path.join(SK, 'security', 'post-exp-ops-suite', 'references', 'cards')
    s7 = []
    if os.path.isdir(cards_dir):
        for f in sorted(os.listdir(cards_dir)):
            if not f.endswith('.md'):
                continue
            heads, fence = [], False
            for ln in read(os.path.join(cards_dir, f)).splitlines():
                s = ln.strip()
                if s.startswith('```'):
                    fence = not fence          # ← 必须过滤围栏内的 #（shell 注释）
                    continue
                if fence:
                    continue
                if re.match(r'^#{1,3}\s+\S', s):
                    heads.append('  ' + s)
            s7.append('### %s' % f)
            s7.extend(heads)

    tf = git_count('domains') or tot_f
    lines = []
    lines.append('# TGSEC 知识库索引')
    lines.append('')
    lines.append('生成时间：%s（全量重建）' % __import__('datetime').date.today().isoformat())
    lines.append('')
    lines.append('**口径：** 技能卡 **%s** 张（%d 个单卡目录 + %d 个分类目录 %s 张）｜域 **%d** 个｜域文件 **%s**（git 入库）｜`.md` 正文 **%s**｜`arsenal.db` 检索索引 **%s**（启用 %s / 归档 %s）'
                 % (format(n_cards, ','), len(singles), len(cats),
                    format(sum(len(s) for _, s in cats), ','), len(doms),
                    format(tf, ','), format(tot_md, ','),
                    format(len(status), ','),
                    format(len(status) - n_arch, ','), format(n_arch, ',')))
    lines.append('')
    lines.append('用法：`grep -i \'关键词\' INDEX.md` 定位卡或文件，再读 `hermes-skills/` 或 `domains/` 内的真实路径。')
    lines.append('')
    lines.append('## 域地图（domains/）')
    lines.append('')
    lines.append('| 域 | 文件数 | .md | 入口 |')
    lines.append('| --- | --- | --- | --- |')
    lines.extend(dom_rows)
    lines.append('')
    lines.append('## 技能卡（按分类）')
    lines.append('')
    for n in singles:
        lines.append('- `%s`' % n)
    for cat, subs in cats:
        lines.append('')
        lines.append('### %s（%d）' % (cat, len(subs)))
        for s in subs:
            mark = ' `[归档]`' if status.get(s) == 'disabled' else ''
            lines.append('- `%s`%s' % (s, mark))
    lines.append('')
    for k in kept:
        lines.append(k)
    lines.append('## 域内目录（domains/ 1-3 层，grep 用）')
    lines.append('')
    lines.extend(dir_lines)
    lines.append('')
    lines.append('## domains 文件级清单（.md，深层文件直连）')
    lines.append('')
    lines.extend(file_lines)
    lines.append('')
    lines.append('## 作战卡章节目录（内容级，grep 小标题用）')
    lines.append('')
    lines.extend(s7)

    body = '\n'.join(lines) + '\n'
    with open(OUT, 'w', encoding='utf-8') as f:
        f.write(body)

    # —— 自洽校验（替代人工翻 3 万行）——
    n_dom_items = body.count('- `domains/')
    print('\n写入: %s' % OUT)
    print('行数 %s  字节 %s' % (format(body.count(chr(10)), ','), format(len(body.encode('utf-8')), ',')))
    print('卡 %s（单卡 %d + 分类 %d 类 %s）  域 %d / tracked %s / md %s'
          % (format(n_cards, ','), len(singles), len(cats),
             format(sum(len(s) for _, s in cats), ','), len(doms),
             format(tf, ','), format(tot_md, ',')))
    print('§4 目录 %s   §6 文件 %s   §7 卡 %d   合并条目 %s（应 = §4+§6）'
          % (format(len(dir_lines), ','), format(len(file_lines), ','),
             len(s7), format(n_dom_items, ',')))
    expect = len(dir_lines) + len(file_lines)
    print('SELFCHECK: %s (%s vs %s)' % ('OK' if expect == n_dom_items else 'MISMATCH', expect, n_dom_items))

    if WRITE:
        import shutil
        bak = '/root/INDEX_backup_%s.md' % __import__('datetime').date.today().strftime('%Y%m%d')
        shutil.copy2(OLD, bak)
        shutil.copy2(OUT, OLD)
        print('已备份 %s → 已覆盖 %s' % (bak, OLD))


if __name__ == '__main__':
    main()
