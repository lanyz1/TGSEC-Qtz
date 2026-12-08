---
name: v2rayn-proxy-ops
superseded_by: waf-id-baseline
deprecated_on: 2026-12-04
---

# v2rayn-proxy-ops（已合并）

内容已并入 `cards/recon/waf-id-baseline`；保留此文件只为旧引用可解析。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `probe_relay.py` | Probe a relay proxy node to classify its state. |

```bash
cd /root/.hermes/skills/security/v2rayn-proxy-ops/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
