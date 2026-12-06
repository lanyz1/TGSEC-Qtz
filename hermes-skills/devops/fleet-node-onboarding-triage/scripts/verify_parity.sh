#!/usr/bin/env bash
# Run on each host; compare the printed blocks byte-for-byte.
set -u
H="${HERMES_HOME:-/root/.hermes}"
R="${TGSEC_REPO:-/root/TGSEC-Qtzuu}"
TAG="${1:-$(hostname)}"

cd "$H" || exit 1
EXCL=( -path '*/.curator_backups/*' -o -path '*/.hub/*' -o -path '*/__pycache__/*' -o -name '*.pyc' -o -name '.usage.json' -o -name '.curator_state' -o -name '.curator_suppressed' -o -name '.bundled_manifest' )
FILES=$(find skills -type f \( "${EXCL[@]}" \) -prune -o -type f -print | sort)
DIGEST=$(printf '%s\n' "$FILES" | xargs -r sha256sum 2>/dev/null | sha256sum | cut -d' ' -f1)
NFILES=$(printf '%s\n' "$FILES" | sed '/^$/d' | wc -l)
ACTIVE=$(find skills -name SKILL.md ! -path '*/.archive/*' ! -path '*/.curator_backups/*' ! -path '*/.hub/*' | sort)
NPATH=$(printf '%s\n' "$ACTIVE" | sed '/^$/d' | wc -l)
NNAME=$(printf '%s\n' "$ACTIVE" | awk -F/ 'NF>2{print $(NF-1)}' | sort -u | wc -l)

printf 'HOST=%s\n' "$TAG"
printf 'DIGEST=%s\n' "$DIGEST"
printf 'FILES=%s\nACTIVE_PATHS=%s\nACTIVE_NAMES=%s\n' "$NFILES" "$NPATH" "$NNAME"
printf 'CONFIG_MD5=%s\n' "$(md5sum config.yaml | cut -d' ' -f1)"
for f in plugins/auto-skill-recall/__init__.py plugins/arsenal-enforce/__init__.py arsenal/route.py arsenal/routing.json arsenal/test_route.py arsenal/triggers.json; do
  [ -f "$f" ] && printf 'SHA %s=%s\n' "$f" "$(sha256sum "$f" | cut -d' ' -f1)"
done

if [ -d "$R/.git" ]; then
  printf 'REPO_HEAD=%s\n' "$(git -C "$R" rev-parse --short HEAD 2>/dev/null)"
  git -C "$R" diff --quiet && printf 'REPO_CLEAN=yes\n' || printf 'REPO_CLEAN=no\n'
  printf 'REPO_UNTRACKED=%s\n' "$(git -C "$R" ls-files -o --exclude-standard | wc -l)"
fi

if [ -f arsenal/arsenal.db ]; then
  /usr/bin/python3 - <<'PY'
import sqlite3
c=sqlite3.connect('/root/.hermes/arsenal/arsenal.db')
try:
    total=c.execute('select count(*) from skills').fetchone()[0]
    en=c.execute("select count(*) from skills where status='enabled'").fetchone()[0]
    di=c.execute("select count(*) from skills where status='disabled'").fetchone()[0]
    print(f'DB_TOTAL={total}\nDB_ENABLED={en}\nDB_DISABLED={di}')
except Exception as e:
    print('DB_ERROR='+repr(e))
PY
fi

[ -x /root/ir/test_msg.sh ] && /root/ir/test_msg.sh 2>&1 | tail -5
[ -f arsenal/skill_find.py ] && /usr/bin/python3 arsenal/skill_find.py 'redis 未授权 6379' --phase auth 2>&1 | head -5
