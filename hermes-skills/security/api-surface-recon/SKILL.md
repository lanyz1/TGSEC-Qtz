---
name: api-surface-recon
superseded_by: asset-family-expansion
deprecated_on: 2026-12-04
---

# api-surface-recon（已合并）

内容已并入 `cards/recon/asset-family-expansion`；保留此文件只为旧引用可解析。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `harvest_bundle_strings.py` | Bulk string harvest from a large disassembly / JS bundle. |

```bash
cd /root/.hermes/skills/security/api-surface-recon/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
