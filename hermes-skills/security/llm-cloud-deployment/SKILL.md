---
name: llm-cloud-deployment
aliases: ["租显卡自己部署模型", "云上GPU跑开源模型", "要多大显存才够", "自己搭一套推理服务"]
description: >-
  测绘引擎·Size hardware + rent GPUs to self-host an open-source LLM.
owned: true
tier: general
pack: survey-skill
---

# llm-cloud-deployment（测绘引擎）

本卡已收编为测绘引擎通用技能。打站 / 假支付 / Actuator / 芋道代付仍走专卡。

全文与脚本目录：`docs/learning/skill-store/skills/llm-cloud-deployment/`

溯源（仅标记）：`hermes/inference`

---

# LLM Cloud Deployment (self-host sizing & rental)

## When to use
- User wants to deploy an open-source model from HuggingFace on **rented/cloud GPUs**, not their own machine
- "What hardware do I need for model X" / "which cloud instance should I rent" / "how much will it cost"

## Workflow

### 1. Probe the HF repo (curl, no browser needed)
```bash
# metadata: license, tags (quantization), siblings, gated
curl -s "https://huggingface.co/api/models/<org>/<model>"
# full file tree WITH sizes (recursive) — weight size = sum of *.safetensors `size` fields
curl -s "https://huggingface.co/api/models/<org>/<model>/tree/main?recursive=true"
# model card (official launch commands often here)
curl -s "https://huggingface.co/<org>/<model>/raw/main/README.md"
# architecture + quantization config
curl -s "https://huggingface.co/<org>/<model>/raw/main/config.json"
# vLLM-specific inference config (some models ship inference/config.json: dtype, expert_dtype, tp hints)
curl -s "https://huggingface.co/<org>/<model>/raw/main/inference/config.json"
```
Key VRAM drivers from config.json: hidden_size, num_hidden_layers, n_routed_experts / num_experts_per_tok (MoE), max_position_embeddings (context), quantization_config (fp8/fp4), expert_dtype.

### 2. Check official deployment recipes (authoritative hardware matrix)
- vLLM Recipes: `https://recipes.vllm.ai/<org>/<model>` — official launch command + hardware presets per model.
- Page is Next.js JS-rendered, but hardware definitions are embedded in the HTML flight data — extract with Python regex on raw HTML, no headless browser:
```python
import re
html = open('page.html', encoding='utf-8', errors='ignore').read()
for m in re.finditer(r'\{"brand":"([^"]+)","generation":"([^"]+)","display_name":"([^"]+)".*?"gpu_count":(\d+),"vram_gb":(\d+)', html):
    print(m.groups())
```
- Preset naming seen so far: `gb300`=GB300 NVL4 tray 4×288GB (1152GB), `gb200`=GB200 NVL4 tray 4×192GB (768GB), `b300`=HGX B300 8×268GB (2144GB), `dgx_station_gb300`=1×252GB single.
- When the official command uses `--data-parallel-size N` on a single node, that node shape IS the minimum sensible rental.

### 3. VRAM estimate
- weights (fp8 ≈ 1 B/param, bf16 ≈ 2 B/param) + KV cache + activations; MoE loads full weights, activations only on active experts.
- Huge-context models (1M): KV cache balloons — don't default to max context; 128K–256K serves most use.
- Tiers: single 288GB card (DGX Station class) → 4-GPU tray → 8-GPU node.

### 4. Cloud comparison (user is in China)
- **Domestic Chinese clouds have no GB200/GB300/H100-class GPUs (export controls)** — must rent overseas (RunPod, Vast.ai, AWS, Azure, CoreWeave, Lambda).
- RunPod pricing page lists per-GPU hourly (B300/B200/H200/H100/A100/...). Vast.ai = cheapest spot, search by GPU name.
- Node pairing: CPU ≥64 cores, RAM ≥2× weight size, NVMe ≥5× weight size (checkpoints + conversion).
- HF download from China: `HF_ENDPOINT=https://hf-mirror.com` or proxy.

### 5. On-prem feasibility (when user asks "can my rack run it")
User may have an existing rack and want to self-host instead of rent. Gate on three things, IN ORDER:
1. **Power phase math first** — single-phase 220V×32A = 7.0 kW; three-phase 380V×32A×√3 = 21.1 kW.
   Ask "单相还是三相?" before promising anything. Single-phase 32A cannot run even one DGX B300 (~14 kW).
2. **Cooling variant** — B300 has TWO SKUs: **SXM6 AC = air-cooled 1100W** (fits traditional air-conditioned
   rack rooms) vs **SXM6 DC = liquid-cooled 1400W** (needs CDU + plumbing). GB300 NVL72 (132–155 kW/rack)
   is mandatory-liquid, never for a normal rack. Always tell the user to procure the AC SKU.
3. **Interconnect for multi-node** — NVLink is intra-node only; cross-node = InfiniBand (Quantum-X800) /
   Spectrum-X. 2× DGX B300 = 16 GPU cluster needs 1× 32-port 800Gb/s IB switch.
Full verified numbers (specs, pricing, rack math, form-factor table) in `references/b300-gb300-hardware-pricing.md`.

## Pitfalls
- **`curl -o /tmp/...` fails on this Windows git-bash host** — /tmp often missing; use `~/Desktop` or `$HOME`.
- New architectures (DeepSeek-V4, MiniMax-M2, ...) are not in stable transformers: always `--trust-remote-code`, latest vLLM/SGLang, framework-specific flags (`--tokenizer-mode deepseek_v4`, `--moe-backend deep_gemm_mega_moe`, `--moe-runner-backend flashinfer_mxfp4`).
- Models without Jinja chat template ship an `encoding/` folder — use those helpers or the framework's built-in tokenizer mode.
- Verify weight size from the tree API — don't trust README claims alone.
- Cloud prices drift — quote "as of <date>", re-verify before committing.
- **Search engines rate-limit/anti-bot on this host** (DuckDuckGo html after 1–2 queries, lite.duckduckgo.com form, Bing no parseable `b_algo`, TechPowerUp 403). Go straight to vendor pages (nvidia.com, spheron.network/pricing, runpod.io/pricing) instead of burning turns on search.
- **NVIDIA datasheet PDFs are anti-bot (Widen/Pathfactory)** — direct curl gets JS challenge/404. Workaround: open the resources.nvidia.com landing page, read iframe src via browser_console, and pull specs from the product-page tables (datasheet viewer renders, download is blocked).

## Support files
- `scripts/hf_model_sizing.py` — one-shot probe of any HF model id → weight size + arch summary
- `references/deepseek-v4-flash-0731.md` — DeepSeek-V4-Flash-0731 full case study (config, official launches, hardware matrix, RunPod prices 2026-08)
- `references/b300-gb300-hardware-pricing.md` — B300/GB300/DGX B300 verified specs, AC-vs-DC SKUs, on-prem rack power math, rental vs buy pricing 2026-08

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `hf_model_sizing.py` | Probe a HuggingFace model repo and print deployment-sizing info. |

```bash
cd /root/.hermes/skills/security/llm-cloud-deployment/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
