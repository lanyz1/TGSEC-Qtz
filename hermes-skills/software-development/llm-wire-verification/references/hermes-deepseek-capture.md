# Hermes to DeepSeek wire capture

Purpose: prove what Hermes actually sends for `agent.reasoning_effort`, and whether the provider honors it. Config reads alone are not evidence.

## Setup
- mitmproxy 12.x in a venv, e.g. `/root/.venvs/mitm/bin/mitmdump`.
- Addon: `scripts/mitm_log_chat.py`.
- Provider base URL env var comes from the provider overlay in `/usr/local/lib/hermes-agent/hermes_cli/providers.py` (`deepseek` -> `DEEPSEEK_BASE_URL`; other providers follow the same `*_BASE_URL` pattern).

## Run
```bash
rm -f /tmp/hermes_req.log /tmp/hermes_resp.log
/root/.venvs/mitm/bin/mitmdump --mode reverse:https://api.deepseek.com -p 18080 \
  -s scripts/mitm_log_chat.py --set connection_strategy=lazy --set flow_detail=0 -q &

DEEPSEEK_BASE_URL=http://127.0.0.1:18080/v1 hermes -z '<multi-step prompt>'
DEEPSEEK_BASE_URL=http://127.0.0.1:18080/v1 hermes --reasoning none -z '<same prompt>'
```

`hermes -z` is the one-shot prompt form; `--reasoning LEVEL` overrides the configured effort for that run.

## Observed shape (deepseek-flash via Hermes)
Main request with max:
```json
{"model":"deepseek-flash","stream":true,"reasoning_effort":"max","thinking":{"type":"enabled"}}
```
Control:
```json
{"model":"deepseek-flash","stream":true,"reasoning_effort":null,"thinking":{"type":"disabled"}}
```
The max response carried `reasoning_content` deltas and a positive `usage.reasoning_tokens`; the none response carried zero `reasoning_content` and no `reasoning_tokens`. One observed run on a two-step arithmetic prompt: max = 72 `reasoning_content` deltas, `reasoning_tokens` 70, `completion_tokens` 138; none = 0 reasoning deltas, 40 completion tokens. Numbers vary by prompt; treat them as the shape of a positive result, not a benchmark.

## Interpretation
- Parameter transmitted and reasoning tokens returned means the setting is honored at the provider boundary.
- `max` controls the requested effort, not the number of tokens the model chooses to spend. Use a multi-step prompt when comparing levels; a trivial question produces little reasoning at any level.
- Auxiliary calls (title generation, summaries) appear as separate `/chat/completions` requests with thinking disabled. Filter to `"stream": true` or match the prompt before attributing fields to the main call.

## Cleanup
Kill the mitmdump process, drop the per-command env override, and delete `/tmp/hermes_*.log` if they contain prompt text.
