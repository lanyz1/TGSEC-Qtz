#!/usr/bin/env bash
# TGSEC tools/ops 病例流水线冒烟：ledger → evidence×3 → verdict → verify → gate → report
# 用途：验证 case_ledger / evidence_gate / case_report / _adapter 兼容层在新 layout 下是否通
# 用法：bash scripts/ops-flowtest.sh [repo_root]
set -euo pipefail
REPO=${1:-$(cd "$(dirname "$0")/.." && pwd)}
CASE=_flowtest
WS=${TGSEC_CASES:-/root/cases}

rm -rf "$WS/$CASE" "$REPO/$CASE"
mkdir -p "$WS/$CASE/artifacts"
printf 'ops-flowtest fixture\n' > "$WS/$CASE/artifacts/artifact.txt"

cd "$WS"
L="python3 $REPO/tools/ops/case_ledger.py"

$L hypothesis "$CASE" --id H1 \
  --claim "demo: ledger pipeline is append-only and gate-checkable" \
  --scope "127.0.0.1" \
  --disprove-if "verify returns FAIL or report missing"

SHA=$(sha256sum "$CASE/artifacts/artifact.txt" | awk '{print $1}')

$L evidence "$CASE" --id E1 --hypothesis H1 --artifact artifacts/artifact.txt \
  --summary "artifact present, sha256 recorded" --role observation --effect supports --sha256 "$SHA"
$L evidence "$CASE" --id E2 --hypothesis H1 --artifact artifacts/artifact.txt \
  --summary "re-run reproduces identical output" --role reproduction --effect supports --sha256 "$SHA"
$L evidence "$CASE" --id E3 --hypothesis H1 --artifact artifacts/artifact.txt \
  --summary "impact: fixture proves the ledger-to-report chain" --role impact --effect supports --sha256 "$SHA"

$L verdict "$CASE" --id V1 --hypothesis H1 --reason "pipeline smoke" --status confirmed --evidence E1 E2 E3
$L verify --report "$CASE"

echo "=== gate ==="
python3 "$REPO/tools/ops/evidence_gate.py" --case "$CASE"
echo "=== report ==="
python3 "$REPO/tools/ops/case_report.py" --case "$CASE"

find "$WS/$CASE" -maxdepth 2 -type f
rm -rf "$WS/$CASE"
echo "OK: ops pipeline smoke passed"
