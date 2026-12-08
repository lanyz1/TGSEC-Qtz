---
name: web-asset-secret-harvest
superseded_by: asset-family-expansion
deprecated_on: 2026-12-04
---

# web-asset-secret-harvest（已合并）

内容已并入 `cards/recon/asset-family-expansion`；保留此文件只为旧引用可解析。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `secret_scan.py` | secret_scan.py — 客户端资产密钥扫描器（双通道：KV 上下文 + 裸 key 前缀） |

```bash
cd /root/.hermes/skills/security/web-asset-secret-harvest/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
