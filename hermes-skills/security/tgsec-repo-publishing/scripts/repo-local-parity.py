#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""仓库 hermes-skills/ 与 本机 ~/.hermes/skills 的双向逐字节对账。

用法: python3 repo-local-parity.py <repo_root> [local_skills_dir]
默认 local_skills_dir = ~/.hermes/skills

排除只点名、不 blanket 排 '.' 开头的目录 —— `.claude-plugin/` 这类是卡的真实元数据，
排掉会把真实内容差异误报成一致（2026-12-08 实测漏报 2 个文件）。
`--exclude='.*'` 也排不掉下划线开头的 `_stub-manifest.json`，只能点名。

输出五数: 共同路径 / 内容相同 / 内容不同 / 本机独有 / 仓库独有
外加「同卡双路径」清单（同一卡名出现在两个父路径，删之前先数四侧文件数）。
末尾 VERDICT: IDENTICAL / DIFF，exit 0 / 1。
"""
import hashlib
import os
import subprocess
import sys

SKIP_DIRS = {'.git', '.archive', '.curator_backups', '.hub', '__pycache__'}
SKIP_FILES = {
    '_stub-manifest.json', '.disabled.json', '.usage.json', '.usage.json.lock',
    '.curator_state', '.curator_suppressed', '.bundled_manifest', '.curator_ledger.jsonl',
    '.DS_Store',
}
SUB = {'references', 'samples', 'assets', 'templates', 'scripts'}


def md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def is_junk(name):
    return ('.bak' in name or name.endswith('~')
            or name.endswith('.orig') or name.endswith('.rej'))


def repo_files(repo_root):
    out = subprocess.run(
        ['git', '-c', 'core.quotepath=false', 'ls-files', 'hermes-skills'],
        cwd=repo_root, capture_output=True, text=True).stdout
    res = {}
    for line in out.splitlines():
        if not line.startswith('hermes-skills/'):
            continue
        rel = line.split('hermes-skills/', 1)[1]
        parts = rel.split('/')
        if any(p in SKIP_DIRS for p in parts):
            continue
        if parts[-1] in SKIP_FILES or is_junk(parts[-1]):
            continue
        p = os.path.join(repo_root, 'hermes-skills', rel)
        if os.path.isfile(p):
            res[rel] = p
    return res


def local_files(local_root):
    res = {}
    for root, dirs, files in os.walk(local_root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for fn in files:
            if fn in SKIP_FILES or is_junk(fn):
                continue
            p = os.path.join(root, fn)
            res[os.path.relpath(p, local_root)] = p
    return res


def card_paths(paths):
    """卡名 -> 出现过的父路径集合（用于发现同卡双路径）。"""
    idx = {}
    for rel in paths:
        if os.path.basename(rel) != 'SKILL.md':
            continue
        parts = rel.split('/')
        if any(p in SUB for p in parts[2:-2]):
            continue
        idx.setdefault(parts[-2], set()).add('/'.join(parts[:-1]))
    return idx


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    repo_root = os.path.abspath(sys.argv[1])
    local_root = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 \
        else os.path.expanduser('~/.hermes/skills')

    r = repo_files(repo_root)
    l = local_files(local_root)

    common = set(r) & set(l)
    same = 0
    difflist = []
    for rel in sorted(common):
        try:
            if md5(r[rel]) == md5(l[rel]):
                same += 1
            else:
                difflist.append(rel)
        except OSError as e:
            difflist.append('%s (%s)' % (rel, e))

    only_local = sorted(set(l) - set(r))
    only_repo = sorted(set(r) - set(l))

    print('本机: %d | 仓库: %d | 共同路径: %d' % (len(l), len(r), len(common)))
    print('内容相同: %d | 内容不同: %d' % (same, len(difflist)))
    print('本机独有: %d | 仓库独有: %d' % (len(only_local), len(only_repo)))

    if difflist:
        print('\n=== 内容不同（前 30）===')
        for rel in difflist[:30]:
            print(' ', rel)
    if only_local:
        print('\n=== 本机独有（前 20）===')
        for rel in only_local[:20]:
            print(' ', rel)
    if only_repo:
        print('\n=== 仓库独有（前 20）===')
        for rel in only_repo[:20]:
            print(' ', rel)

    rp = card_paths(r)
    lp = card_paths(l)
    dup = {n: v for n, v in rp.items() if len(v) > 1}
    if dup:
        print('\n=== 仓库同卡双路径（%d 组）：删前先数四侧文件数 ===' % len(dup))
        for n in sorted(dup):
            print('  %-42s %s' % (n, ' | '.join(sorted(dup[n]))))
    both = sorted(set(dup) & set(lp))
    if both:
        print('\n=== 本机也存在双路径（%d 组）===' % len(both))
        for n in both:
            print('  %-42s 本机 %s' % (n, ' | '.join(sorted(lp[n]))))

    ok = (not difflist and not only_repo
          and all(rel.startswith('.curator') for rel in only_local))
    print('\nVERDICT: %s' % ('IDENTICAL' if ok else 'DIFF'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
