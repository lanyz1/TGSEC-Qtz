#!/usr/bin/env python3
"""Run the auto-skill-recall hook against a fixed query matrix.

Usage:
  python3 hook_matrix.py [plugin_path]

Exit 0 only when all expected markers are present.
"""
import importlib.util
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "/root/.hermes/plugins/auto-skill-recall/__init__.py"
spec = importlib.util.spec_from_file_location("asr_probe", path)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

CASES = [
    (
        "fastadmin",
        "目标是 FastAdmin 会员 H5 端，登录接口有验证码",
        {"route": True, "body": True, "host": False, "single": False, "arsenal": False, "weblogic": False},
    ),
    (
        "host-view",
        "你现在查看这台203.0.113.60",
        {"route": True, "body": True, "host": True, "single": False, "arsenal": False, "weblogic": False},
    ),
    (
        "host-attack",
        "203.0.113.31 Jenkins 8080 打一下",
        {"route": True, "body": True, "host": False, "single": True, "arsenal": False, "weblogic": False},
    ),
    (
        "image-meta",
        "[The user sent an image~ Here is what I see in the image: skills scan audit]\n"
        "我草你妈阿 为什么就是不会自己调用本地是知识库和技能库呢",
        {"route": True, "body": True, "host": False, "single": False, "arsenal": True, "weblogic": False},
    ),
]

failed = False
for name, query, expected in CASES:
    out = mod.on_pre_llm_call(user_message=query)
    ctx = out.get("context", "") if isinstance(out, dict) else (out or "")
    got = {
        "route": "<skill-route" in ctx,
        "body": "自动加载正文" in ctx,
        "host": "host-implant-triage" in ctx,
        "single": "single-host-external-pentest" in ctx,
        "arsenal": "arsenal-router" in ctx,
        "weblogic": "weblogic" in ctx.lower(),
    }
    ok = all(got[k] == v for k, v in expected.items())
    failed |= not ok
    print("%s len=%d ok=%s %s" % (name, len(ctx), ok, " ".join("%s=%s" % (k, got[k]) for k in expected)))
    if not ok:
        print("  expected: %s" % expected)
        print("  head: %s" % ctx[:160].replace("\n", " | "))

sys.exit(1 if failed else 0)
