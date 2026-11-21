"""mitmproxy addon: log LLM chat request settings and response reasoning summary.

Usage:
  mitmdump --mode reverse:https://api.deepseek.com -p 18080 \
    -s scripts/mitm_log_chat.py --set connection_strategy=lazy -q

Writes /tmp/hermes_req.log and /tmp/hermes_resp.log.
Set CAP_FULL=1 to include full response bodies (contains prompt/answer text).
"""

import json
import os
import re

from mitmproxy import http

REQ_LOG = "/tmp/hermes_req.log"
RESP_LOG = "/tmp/hermes_resp.log"
REQUEST_FIELDS = ("model", "stream", "reasoning_effort", "thinking", "reasoning", "temperature")


def request(flow: http.HTTPFlow) -> None:
    if "/chat/completions" not in flow.request.path:
        return
    try:
        payload = json.loads(flow.request.get_text())
    except Exception:
        return
    if payload.get("stream") is not True:
        return
    record = {key: payload[key] for key in REQUEST_FIELDS if key in payload}
    with open(REQ_LOG, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def response(flow: http.HTTPFlow) -> None:
    if "/chat/completions" not in flow.request.path:
        return
    try:
        payload = json.loads(flow.request.get_text())
    except Exception:
        return
    if payload.get("stream") is not True:
        return
    try:
        body = flow.response.get_text()
    except Exception:
        body = ""
    record = {
        "status": flow.response.status_code,
        "model": payload.get("model"),
        "reasoning_events": body.count("reasoning_content"),
        "reasoning_tokens": [int(x) for x in re.findall(r'"reasoning_tokens"\s*:\s*(\d+)', body)],
        "completion_tokens": [int(x) for x in re.findall(r'"completion_tokens"\s*:\s*(\d+)', body)],
        "has_reasoning_field": '"reasoning"' in body,
    }
    if os.getenv("CAP_FULL") == "1":
        record["body"] = body
    with open(RESP_LOG, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
