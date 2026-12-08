---
name: api-param-name-discovery
superseded_by: js-spa-api-contract
deprecated_on: 2026-12-04
---

# api-param-name-discovery（已合并）

内容已并入 `cards/recon/js-spa-api-contract`；保留此文件只为旧引用可解析。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `param_probe.py` | [已合并] scripts/param_probe.py —— 2026-10-21 合并中未落盘，别当成可用工具。 |

```bash
cd /root/.hermes/skills/security/api-param-name-discovery/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
