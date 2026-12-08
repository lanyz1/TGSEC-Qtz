---
name: llm-wire-verification
aliases: ["大模型参数真生效了吗", "改了配置怎么确认生效", "模型设置到底有没有应用", "调完参数没反应咋查"]
description: Use when asked if an LLM setting is really applied.
---

# LLM Wire Verification

Verify model settings at the provider boundary. Config keys, env vars, and CLI flags state what was *requested*; only the HTTP request and the provider response show what was *transmitted and honored*.

## 脚本清单

本卡的可执行件在 `scripts/`，直接调，不用自己拼：

- `scripts/mitm_log_chat.py`（2022B）— mitmdump --mode reverse:https://api.deepseek.com -p 18080 \ -s scripts/mitm_log_chat.py --set connection_strat
  `python3 scripts/mitm_log_chat.py` ｜ 无参数

占位符 `<host>` / `<token>` 按现场替换；带 `-h` 的先跑一遍看全参。

## Rules
- Read the config first, then treat it as a hypothesis. Report three separate facts: config value, wire field, response evidence.
- Always run a control: same prompt with the setting disabled, then diff wire fields and response usage. A single run cannot distinguish "honored" from "ignored".
- Capture both directions. Reasoning normally appears as streamed `reasoning_content` deltas plus `usage.reasoning_tokens`; the final answer text alone does not prove thinking happened.
- Log only selected metadata (model, stream, reasoning_effort, thinking, temperature). Never log Authorization headers, API keys, cookies, or full message bodies.
- HTTP 200 is not proof. Honor means the provider returns corresponding reasoning content/tokens or visibly changes behavior.
- Clean up: kill the proxy, drop temporary env overrides, delete captures that contain prompt text.

## Procedure
1. Find the provider base-URL override. For Hermes, provider overlays in `/usr/local/lib/hermes-agent/hermes_cli/providers.py` map each provider to a `*_BASE_URL` env var (e.g. `DEEPSEEK_BASE_URL`). Confirm the active model/provider with `hermes config get model` and `hermes config get agent.reasoning_effort`.
2. Start a reverse proxy to the real provider with `scripts/mitm_log_chat.py`:
   `mitmdump --mode reverse:https://api.deepseek.com -p 18080 -s scripts/mitm_log_chat.py --set connection_strategy=lazy -q`
3. Run one prompt through the proxy with the setting under test: `DEEPSEEK_BASE_URL=http://127.0.0.1:18080/v1 hermes -z '<multi-step prompt>'`.
4. Run the control with the setting off: `DEEPSEEK_BASE_URL=http://127.0.0.1:18080/v1 hermes --reasoning none -z '<same prompt>'`.
5. Compare captures: `reasoning_effort` / `thinking` in the request, and `reasoning_content` count + `reasoning_tokens` + `completion_tokens` in the response.
6. Report the exact JSON fields and token numbers, then state the conclusion and its limit: a setting is a request level, not a guaranteed amount of thinking.

## Pitfalls
- Auxiliary requests (titles, summaries) also hit `/chat/completions` and often disable thinking. Filter to `"stream": true` or match the prompt; do not attribute their fields to the main call.
- SSE bodies: `flow.response.get_text()` returns the whole stream. Regex works, but take `usage` from the last chunks; placeholder usage blocks may repeat.
- Some providers reject unknown request fields with 4xx. Capture the error body — it names the unsupported parameter.
- A trivial question makes every level look identical. Use a task that needs several steps when comparing effort levels.
- If the model is a flash/non-reasoning variant, a transmitted `reasoning_effort` may be accepted but produce no reasoning tokens. That is a provider/model limit, not a Hermes bug; report both facts.

## Support files
- `references/hermes-deepseek-capture.md` — concrete Hermes-to-DeepSeek capture recipe and observed request/response shape.
- `scripts/mitm_log_chat.py` — mitmproxy addon that logs selected request fields and a reasoning summary per streamed chat completion.
