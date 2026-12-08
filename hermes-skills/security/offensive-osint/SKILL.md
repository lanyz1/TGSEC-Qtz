---
name: offensive-osint
superseded_by: asset-family-expansion
deprecated_on: 2026-12-04
---

# offensive-osint（已合并）

内容已并入 `cards/recon/asset-family-expansion`；保留此文件只为旧引用可解析。

---

## 脚本清单

本卡自带 3 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `dashboard.py` | dashboard.py — local recon console for claude-osint. |
| `h1_reference.py` | h1_reference.py — HackerOne Hacktivity Reference Agent |
| `secret_scan.py` | Stdlib-only secret scanner. Mirrors the 48-pattern catalog from |

```bash
cd /root/.hermes/skills/security/offensive-osint/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
