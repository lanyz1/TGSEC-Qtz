---
name: api-user-data-mass-harvest
superseded_by: api-bulk-dump
deprecated_on: 2026-12-04
---

# api-user-data-mass-harvest（已合并）

内容已并入 `cards/biz/api-bulk-dump`；保留此文件只为旧引用可解析。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `tolerant_gunzip.py` | Tolerant gunzip: recover data from gzip files with truncated members. |

```bash
cd /root/.hermes/skills/security/api-user-data-mass-harvest/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
