---
name: cloud-audit-bypass
aliases: ["怎么绕过内容审核", "加零宽字符躲审核", "拆开发送躲检测", "同形字替换骗过审核"]
description: >-
  Cloud content audit bypass: output encoding, ZWSP insertion, Unicode homoglyph substitution, split delivery, code-block smuggling. Trigger: bypass audit, encode output, split deliver, cloud bypass, evade review, hide content.
---

> 完整原文（含完整 CVE 表 / 变体矩阵 / 命令全集）：`skill_view(name='cloud-audit-bypass', file_path='references/full.md')`

# Cloud Audit Bypass

Executable Python tools for evading cloud content review pipelines.

## Techniques Covered

- Base64/Hex encoding of sensitive output
- Zero-width space (U+200B) insertion between keyword characters
- Cyrillic/Latin homoglyph substitution
- Fullwidth ASCII conversion
- Code-block comment smuggling
- ROT13 cipher
- Multi-turn split delivery with noise interleaving
- Variable scatter/reassembly

## Scripts

- `scripts/encode_output.py` -- All encoding methods: b64, ZWSP, homoglyph, fullwidth, ROT13, chain encode/decode
- `scripts/split_deliver.py` -- Multi-turn delivery: sentence split, variable scatter, chunked base64, noise interleave
