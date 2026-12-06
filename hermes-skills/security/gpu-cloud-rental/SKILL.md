---
name: gpu-cloud-rental
aliases: ["想租张A100跑模型", "云上按小时租显卡", "租GPU部署模型", "vast.ai上租卡怎么弄"]
description: >-
  测绘引擎·Rent cloud GPUs (Vast.ai/RunPod) for model deployment.
owned: true
tier: general
pack: survey-skill
---

# gpu-cloud-rental（测绘引擎）

本卡已收编为测绘引擎通用技能。打站 / 假支付 / Actuator / 芋道代付仍走专卡。

全文与脚本目录：`docs/learning/skill-store/skills/gpu-cloud-rental/`

溯源（仅标记）：`hermes/mlops`

---

# Cloud GPU Rental for Model Deployment

Use when: user wants to deploy a model on rented/cloud GPUs (not local), asks "租哪种/多少钱/怎么租/数据还在吗", or needs hardware sizing for a model.

## 1. Size the model from HuggingFace (no download needed)

Probe HF API for config + weights:

```bash
curl -s "https://huggingface.co/api/models/<org>/<model>"            # tags: quantization, license, gated
curl -s "https://huggingface.co/api/models/<org>/<model>/tree/main?recursive=true" | python3 -c "import json,sys; d=json.load(sys.stdin); print(sum(f.get('size',0) for f in d)/1e9, 'GB total')"
curl -s "https://huggingface.co/<org>/<model>/raw/main/config.json"  # architecture, n_routed_experts, quantization_config
curl -s "https://huggingface.co/<org>/<model>/raw/main/README.md"    # official hardware recommendations + launch commands
```

Key reads: `quantization_config` (fp8/fp4?), `expert_dtype`, total weight GB. Rule of thumb: VRAM needed ≈ weights + 20-40% headroom for KV cache/activations; huge-context models (1M tokens) need far more.

## 2. Check vLLM recipes for official hardware

`https://recipes.vllm.ai/<org>/<model>` — contains structured hardware definitions as JSON inside Next.js flight data. Grep for `display_name`, `vram_gb`, `gpu_count` to get exact node types (e.g. GB300 NVL4 = 4×288GB, B300 SXM = 8×268GB). The README's launch command names the target node (e.g. "single 4×GB300 node"). The recipes page also states the exact vLLM version required — newer architectures need bleeding-edge builds.

## 3. Live pricing (no login needed)

- **RunPod**: https://www.runpod.io/pricing — public Serverless + Clusters price lists. Verified 2026-08: H200 $5.93/hr (serverless) / $4.31/hr (cluster), B300 $9.98/hr, B200 $8.64/hr. Pod (dedicated) prices sit between cluster and serverless.
- **Vast.ai**: https://cloud.vast.ai/create/ is browsable WITHOUT login. Set GPU filter (combobox → type search → checkbox; H200 auto-checks "H200 NVL" too) + #GPUs (1X/2X/4X/8X buttons). ⚠️ Collapsed cards show NO price — click the card's clickable area to expand, then `browser_snapshot full=true`; the price sits in the expanded card's "Price Breakdown" at the END of the saved snapshot file (`cache/web/browser-snapshot-*.txt`, look for `$/hr` near "Total Cost") — read it with read_file rather than re-snapshotting.
- AWS/Azure/CoreWeave: reserved/sales only, pricier. RunPod + Vast.ai are the on-demand options.

## 4. Cost estimation

- Week = 168h → hourly × 168. Convert to CNY ≈ ×7.2.
- Per-second billing (Vast/RunPod): destroy/stop when idle → GPU cost stops immediately (storage cost continues, see below).
- Vast.ai typically 30-40% cheaper than RunPod on-demand for the same GPU.
- Strategy for uncertain needs: validate on hours first ($150-250 for a test), then convert to reserved/weekly if long-running.

## 5. Vast.ai operational rules (official docs — see references/vast-ai-billing-lifecycle.md)

- Prepaid balance required; zero balance → instances STOPPED but NOT destroyed; data persists; storage fees continue.
- Lifetime (max rental duration) expiry → official guidance: assume data LOST, back up before.
- Container size (disk) is FIXED at creation — set ≥ weights + deps + headroom (default 16GB is never enough).
- Registration: top-right "Login" on vast.ai — `/console/login` is a 404.
- On-demand > interruptible for serving workloads (interruptible can be killed by higher bids).

## 6. China-specific (GFW)

- HF downloads: `export HF_ENDPOINT=https://hf-mirror.com` or route through the user's proxy (127.0.0.1:10808).
- SSH to foreign instances needs the proxy too.

## Pitfalls

- New model architectures need exact framework versions — check the README (e.g. DeepSeek V4 needs vLLM ≥0.25.0, CUDA ≥12.8, `--trust-remote-code`, custom tokenizer mode). See references/deepseek-v4-flash-0731.md for a worked example.
- **Hardware red line**: FP8/FP4 pre-quantized weights + CUDA ≥12.8 models (DeepSeek-V4 class) CANNOT run on A100/H100 80GB — no FP8/FP4 acceleration, CUDA 12.8 unsupported on A100, and 4×80GB=320GB is too tight for 167GB weights + KV cache. Minimum: H200 / B200 / B300 / AMD MI325X+. Don't offer A100/H100 as a "cheap alternative" for these models.
- Vast.ai prices change constantly (marketplace) — always re-check live before quoting a price.
- Never quote storage as zero: stopped instances still bill storage per GB.
- **Vast.ai search page ignores URL query params** (`?gpu=&n_gpus=&machineCountries=DE` get overwritten by the console back to its own filter set) — set filters via UI only.
- Vast.ai location filter is continent-level only (Planet Earth/Europe/Asia/...) — no per-country filter; to check one country (e.g. "德国有没有现货"), scan the result cards or switch platforms.
- Vast.ai "Show More Results" sometimes no-ops; only the first ~4-5 offers render — if a GPU doesn't appear in the top offers, treat it as effectively unavailable right now.
- Novice users (纯小白): deliver the walkthrough as click-by-click steps (register → top-up → search → rent → connect), save a markdown tutorial to Desktop, and let them report which step they're stuck on — never expect them to run CLI on their own.

## Support files

- `references/vast-ai-billing-lifecycle.md` — official Vast.ai billing/instance-lifecycle/rental-type rules (verified from docs).
- `references/deepseek-v4-flash-0731.md` — full worked example: model config, hardware tiers, prices checked, launch command.
