---
name: sector-recon-methodology
superseded_by: asset-family-expansion
deprecated_on: 2026-12-04
---

# sector-recon-methodology（已合并）

内容已并入 `cards/recon/asset-family-expansion`；保留此文件只为旧引用可解析。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `parallel_sector_probe.py` | Parallel sector probe script — OPSEC-controlled batch scanning for new sectors. |

```bash
cd /root/.hermes/skills/security/sector-recon-methodology/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
