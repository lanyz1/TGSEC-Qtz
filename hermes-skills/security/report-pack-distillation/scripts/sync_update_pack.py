#!/usr/bin/env python3
"""按 md5 增量把自家 KB 更新包里的卡文件同步到技能切片与仓库副本。

默认 dry-run；--apply 才复制。只写 new/changed，same 一律不动。

用法:
  python3 sync_update_pack.py --pack <域目录> \
      --cards /root/.hermes/skills/security/<skill>/references/cards \
      --repo /root/TGSEC-Qtzuu/domains/<域> [--slug-map map.json] [--apply]

slug 规则: 卡文件所在目录名 = slug。多文件目录（persistence/ 三件）用 --slug-map:
  {"persistence": {"PERSISTENCE-LINUX.md": "persistence-linux",
                   "PERSISTENCE-WIN-KERNEL.md": "persistence-win-kernel",
                   "PERSISTENCE-WIN-LINUX.md": "persistence-win-user"}}
"""
import argparse, hashlib, json, os, shutil, sys

SKIP_DIRS = {'scripts', '.git', '__pycache__'}


def md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pack', required=True)
    ap.add_argument('--cards', required=True)
    ap.add_argument('--repo', required=True)
    ap.add_argument('--slug-map')
    ap.add_argument('--apply', action='store_true')
    a = ap.parse_args()
    smap = json.load(open(a.slug_map, encoding='utf-8')) if a.slug_map else {}

    new, changed, same, per_card = [], [], [], {}
    for d in sorted(os.listdir(a.pack)):
        dp = os.path.join(a.pack, d)
        if not os.path.isdir(dp) or d in SKIP_DIRS:
            continue
        for f in sorted(os.listdir(dp)):
            if not f.endswith('.md'):
                continue
            src = os.path.join(dp, f)
            rel = os.path.join(d, f)
            slug = smap.get(d, {}).get(f, d)
            t = open(src, encoding='utf-8', errors='replace').read()
            per_card[slug] = [t.count('\n') + 1, t.count('```') // 2]
            dst = os.path.join(a.cards, slug + '.md')
            if not os.path.exists(dst):
                state = 'new'
            elif md5(src) != md5(dst):
                state = 'changed'
            else:
                state = 'same'
            {'new': new, 'changed': changed, 'same': same}[state].append(slug)
            if a.apply and state != 'same':
                shutil.copy2(src, dst)
            rdst = os.path.join(a.repo, rel)
            if a.apply and (not os.path.exists(rdst) or md5(src) != md5(rdst)):
                os.makedirs(os.path.dirname(rdst), exist_ok=True)
                shutil.copy2(src, rdst)

    print(json.dumps({
        'apply': a.apply,
        'cards': len(per_card),
        'new': new, 'changed': changed, 'same_count': len(same),
        'total_lines': sum(v[0] for v in per_card.values()),
        'total_blocks': sum(v[1] for v in per_card.values()),
        'per_card': per_card,
    }, ensure_ascii=False, indent=1))
    if not a.apply:
        print('dry-run: 加 --apply 落盘', file=sys.stderr)


if __name__ == '__main__':
    main()
