---
name: antinet-provenance
superseded_by: evidence-index
deprecated_on: 2026-12-04
---

# antinet-provenance（已合并）

内容已并入 `cards/route/evidence-index`；保留此文件只为旧引用可解析。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `run_provenance.py` | provenance Skill 执行脚本（太史阁 / taishige）。 |

```bash
cd /root/.hermes/skills/security/antinet-provenance/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
