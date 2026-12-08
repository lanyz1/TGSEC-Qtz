---
name: api-recon-runtime-harvest
superseded_by: asset-family-expansion
deprecated_on: 2026-12-04
---

# api-recon-runtime-harvest（已合并）

内容已并入 `cards/recon/asset-family-expansion`；保留此文件只为旧引用可解析。

---

## 脚本清单

本卡自带 8 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `build_perm_tree.py` | build_perm_tree.py <JSDIR> <OUTDIR> [--config recon/config.json] |
| `extract_route_map.py` | extract_route_map.py <JSDIR> <OUTDIR> |
| `harvest_static.py` | harvest_static.py <BASE_URL> <OUTDIR> |
| `package-lock.json` |  |
| `package.json` |  |
| `preload.js` | (Node 脚本) |
| `runtime_harvest.js` | (Node 脚本) |
| `spider_mpa.py` | spider_mpa.py <BASE_URL> <OUTDIR> [--cookie "k=v; k2=v2"] [--max 200] [--depth 4] |

```bash
cd /root/.hermes/skills/security/api-recon-runtime-harvest/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
