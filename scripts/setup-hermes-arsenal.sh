#!/usr/bin/env bash
# TGSEC · Hermes 技能库可调用化（arsenal 索引 + 插件 + disabled 列表）
#
# install-linux.sh 只把 SKILL.md 拷进 ~/.hermes/skills，留下三个洞：
#   1. 没有 arsenal.db       → skill_find / route.py 全废（只能靠模型自己想起卡名）
#   2. 没有 disabled 列表    → 2,480 张卡全进系统提示词，直接吃爆上下文
#   3. 没有 auto-skill-recall/arsenal-load 插件 → 没有自动召回
# 本脚本补这三样，跑完新机才和主力机同能力。
#
# 用法：
#   bash scripts/setup-hermes-arsenal.sh
#   TGSEC_DIR=/root/TGSEC-Qtzuu HERMES_HOME=/root/.hermes bash scripts/setup-hermes-arsenal.sh
set -euo pipefail

ROOT="${TGSEC_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
HERMES="${HERMES_HOME:-$HOME/.hermes}"
# 保护：Hermes 网关会把 HERMES_HOME 导进子进程环境。若在网关里改 HOME 做新机模拟，
# 这个残留值会把索引写到别人家里（2026-11-18 实测踩过：本机 412MB 库被写成 4KB）。
# 两者不一致时以 $HOME 为准，除非显式 TGSEC_ALLOW_FOREIGN_HOME=1。
if [ -n "${HERMES_HOME:-}" ] && [ "$HERMES_HOME" != "$HOME/.hermes" ] && [ -z "${TGSEC_ALLOW_FOREIGN_HOME:-}" ]; then
  echo "[!] HERMES_HOME=$HERMES_HOME 与 HOME=$HOME 不一致（网关环境残留），改按 HOME 装"
  HERMES="$HOME/.hermes"
fi

say() { printf '\033[36m[%s]\033[0m %s\n' "$1" "$2"; }
ok()  { printf '\033[32m[✓]\033[0m %s\n' "$1"; }
die() { printf '\033[31m[✗]\033[0m %s\n' "$1" >&2; exit 1; }

[ -d "$ROOT/arsenal" ] || die "找不到 $ROOT/arsenal —— TGSEC_DIR 指错了？"
[ -d "$HERMES" ] || die "找不到 $HERMES —— 先装 Hermes Agent，或设 HERMES_HOME"

say "1/5" "拷 arsenal 工具链 → $HERMES/arsenal"
mkdir -p "$HERMES/arsenal"
rsync -a \
  --exclude '__pycache__' \
  --exclude 'plugins' \
  --exclude 'arsenal.db' \
  --exclude 'arsenal.db-*' \
  --exclude 'findcache.pkl' \
  "$ROOT/arsenal/" "$HERMES/arsenal/"
ok "arsenal 工具已就位"

say "2/5" "装插件 → $HERMES/plugins"
mkdir -p "$HERMES/plugins"
for p in auto-skill-recall arsenal-load; do
  if [ -d "$ROOT/arsenal/plugins/$p" ]; then
    rsync -a --exclude '__pycache__' "$ROOT/arsenal/plugins/$p/" "$HERMES/plugins/$p/"
    ok "plugin $p"
  fi
done

say "3/5" "合并 disabled 列表 → $HERMES/config.yaml"
python3 - "$ROOT" "$HERMES" <<'PY'
import json, os, sys, shutil
root, hermes = sys.argv[1], sys.argv[2]
src = os.path.join(root, 'hermes-skills', '.disabled.json')
cfg = os.path.join(hermes, 'config.yaml')
if not os.path.exists(src):
    print('  [i] 仓库无 .disabled.json，跳过'); raise SystemExit(0)
repo_dis = json.load(open(src, encoding='utf-8'))

if os.path.exists(cfg):
    import yaml
    data = yaml.safe_load(open(cfg, encoding='utf-8')) or {}
else:
    data = {}
sk = data.setdefault('skills', {})
if not isinstance(sk, dict):
    sk = {}; data['skills'] = sk
cur = sk.get('disabled') or []
if not isinstance(cur, list):
    cur = []
merged = sorted(set(map(str, cur)) | set(map(str, repo_dis)))
if len(merged) != len(cur):
    if os.path.exists(cfg):
        shutil.copy2(cfg, cfg + '.bak-setup')
    sk['disabled'] = merged
    try:
        import yaml
        with open(cfg, 'w', encoding='utf-8') as f:
            yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False, default_flow_style=False)
        print(f'  disabled {len(cur)} -> {len(merged)}（备份 config.yaml.bak-setup）')
    except ImportError:
        print('  [✗] 缺 PyYAML，无法写 config.yaml；请 pip install pyyaml 后重跑')
        raise SystemExit(1)
else:
    print(f'  disabled 已是 {len(cur)} 条，无需合并')
PY

say "4/5" "重建 arsenal.db 索引"
# arsenal_build.py 默认写死 /root/.hermes，新机 HOME 不是 /root 时会写错地方
export ARSENAL_SKILLS="$HERMES/skills"
export ARSENAL_DB="$HERMES/arsenal/arsenal.db"
export ARSENAL_LOG="$HERMES/arsenal/query.log"
( cd "$HERMES/arsenal" && python3 arsenal_build.py ) || die "arsenal_build.py 失败"

say "5/5" "实弹验证"
printf '  skill_find  : '
( cd "$HERMES/arsenal" && python3 skill_find.py "Nacos 默认口令 未授权" --phase auth --top 3 2>/dev/null | head -3 | tr '\n' ' ' ) || true
printf '\n  route.py    : '
( cd "$HERMES/arsenal" && python3 route.py --hint "目标是 FastAdmin 后台弱口令" 2>/dev/null | head -1 ) || true
printf '\n'

ok "完成。重载 Hermes 服务单元后生效（hermes 服务重载，见 README）"
echo
echo "验证清单："
echo "  python3 $HERMES/arsenal/skill_find.py 'SQL注入 报错' --phase injection"
echo "  python3 $HERMES/arsenal/route.py --hint 'WordPress 插件漏洞'"
echo "  ls $HERMES/plugins/"
