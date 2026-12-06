---
name: hermes-runtime-tuning
aliases: ["运行时模型怎么换", "推理力度调多少合适", "运行时开关在哪改"]
description: Use when tuning Hermes runtime knobs (effort, model).
---

# Hermes runtime tuning (config → what the gateway really uses)

Changing a knob is two jobs: writing it, and proving the runtime resolves the value you intended. Most of the value of this skill is the second job.

## Where the knobs live

`~/.hermes/config.yaml` (per profile: `~/.hermes/profiles/<name>/config.yaml`):

- `model.default`, `model.provider` — active model and provider
- `fallback_providers:` list of `{provider, model}`
- `agent.reasoning_effort` — effort level (`none|minimal|low|medium|high|xhigh|max|ultra`)
- `agent.max_turns` — tool-call ceiling per turn chain
- `display.show_reasoning` — whether reasoning streams into the UI

## Procedure

1. Read the current value first, so the change is a diff and not a guess:
   `hermes config get agent.reasoning_effort`
   (raw fallback: grep the key in `~/.hermes/config.yaml`).
2. Write with the CLI, not an editor:
   `hermes config set agent.reasoning_effort max`
   It validates, keeps `config.yaml.bak-*` backups, and is idempotent.
3. Read back: `hermes config get agent.reasoning_effort` must equal the requested value.
4. **Prove resolution** — run the same resolver the gateway calls, in the bundled venv:
   `bash scripts/verify_reasoning_effort.sh <model-id>` from this skill, or
   `~/.hermes/hermes-agent/venv/bin/python -c` importing `hermes_constants.resolve_reasoning_config`
   with the parsed YAML and the model id. Expect `{'enabled': True, 'effort': 'max'}` for the model you named — not just for the default model, because per-model overrides win.
5. Check the provider wire vocabulary and report the value that actually ships (see below), then state **when** it applies.

## Pitfalls

- `hermes config set` can answer `⚠ '<key>' is not a recognized config key — it was saved anyway`. That is the CLI's static schema table missing a dynamically-read key, not evidence the runtime ignores it. Resolve the value (step 4) and report the result; do not tell the user it did not take.
- `xhigh` and `ultra` are not universally wire values. DeepSeek's ladder is `low|medium|high|max`, with `xhigh` rounded up to `max`; `ultra` is a Hermes-internal tier that no provider accepts. Always name the post-clamp value when the user asked for an exotic level.
- Clamping is silent. A level outside the provider's set resolves to the nearest supported level rather than raising, so a config read-back alone can look correct while the wire differs.
- Don't restart the gateway just to apply a reasoning change: the gateway re-resolves `agent.reasoning_effort` **per turn** (`_resolve_session_reasoning_config` → `_load_gateway_runtime_config`), so the next message already uses it. Model/`max_turns` changes generally need a new session or process restart — say which of the two you did.
- Prefer `hermes config set` over rewriting YAML; hand edits skip the backup and the key hint.
- Precedence is per-model override > global `agent.reasoning_effort`; `false` in YAML means reasoning disabled, which is not the same as `none`.

## Live change without editing files

The gateway exposes `/reasoning` in chat: bare `/reasoning` prints the live effort, `/reasoning <level>` is session-scoped, `/reasoning <level> --global` persists. Recommend it when the user wants to A/B a level without touching config.

## Support files

- `scripts/verify_reasoning_effort.sh` — prints the resolved reasoning config for a given model id using the bundled runtime.
