#!/usr/bin/env python3
"""Compat entry: tools/ops/case_ledger.py -> real case_ledger.py."""
import os
import sys
from pathlib import Path

target = None
for d in ('.claude/skills/security/pentest-redteam/scripts',
          '.agents/skills/security/pentest-redteam/scripts',
          '.claude/skills/pentest-redteam/scripts'):
    p = Path(__file__).resolve().parents[2] / d / 'case_ledger.py'
    if p.exists():
        target = p
        break
if target is None:
    sys.stderr.write("[compat] missing case_ledger.py\n")
    raise SystemExit(127)
os.execv(sys.executable, [sys.executable, str(target), *sys.argv[1:]])
