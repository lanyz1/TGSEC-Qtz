#!/usr/bin/env python3
"""Regression matrix for auto-skill-recall + phase_cards.

Run inside a Hermes checkout/host:
    python3 scripts/phase_route_matrix.py
    python3 scripts/phase_route_matrix.py --hermes-home /root/.hermes

Prints one JSON object per case. Exit 0 only when every route and phase
matches; this is a real assertion, not a smoke test.
"""
import argparse
import importlib.util
import json
import os
import re
import sys


CASES = [
    ("redis", "目标 10.0.0.5 Redis 6379 未授权，想拿 root", "R33", "auth"),
    ("nginx", "打 nginx 1.31.0 RCE CVE-2026-42945", "R25", "cve"),
    ("adcs", "域内 ADCS ESC1 证书提权", "R16", "ad"),
    ("idor", "这个 API 有 /api/user/info 越权 IDOR", "R21", "api"),
    ("report", "整理报告", "R28", "report"),
    ("meta", "为什么不会自己调用本地技能库", "R27", None),
]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hermes-home", default=os.environ.get("HERMES_HOME", "/root/.hermes"))
    args = ap.parse_args()
    home = os.path.abspath(args.hermes_home)

    asr_path = os.path.join(home, "plugins", "auto-skill-recall", "__init__.py")
    phase_dir = os.path.join(home, "arsenal")
    asr = load_module("auto_recall_matrix", asr_path)
    sys.path.insert(0, phase_dir)
    import phase_cards  # noqa: E402

    failures = []
    for label, message, want_route, want_phase in CASES:
        out = asr.on_pre_llm_call(user_message=message, session_id="reg-" + label)
        ctx = out.get("context", "") if isinstance(out, dict) else ""
        m = re.search(r'<skill-route\b[^>]*\bprimary="([^"]+)"', ctx)
        got_route = m.group(1) if m else None
        got_phase = phase_cards.detect(message)
        body = re.search(r'自动加载正文[：:]\s*`?([A-Za-z0-9_./-]+)', ctx)
        row = {
            "case": label,
            "route": got_route,
            "want_route": want_route,
            "phase": got_phase,
            "want_phase": want_phase,
            "body": body.group(1) if body else None,
            "context_bytes": len(ctx.encode("utf-8")),
        }
        if got_route != want_route or got_phase != want_phase:
            failures.append(row)
        print(json.dumps(row, ensure_ascii=False, sort_keys=True))

    if failures:
        print("FAIL %d/%d" % (len(failures), len(CASES)), file=sys.stderr)
        return 1
    print("PASS %d/%d" % (len(CASES), len(CASES)), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
