---
name: open-sourcing
superseded_by: report-deliver
deprecated_on: 2026-12-04
---

# open-sourcing（已合并）

内容已并入 `cards/route/report-deliver`；保留此文件只为旧引用可解析。

---

## 脚本清单

本卡自带 2 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `check_readiness.sh` | Reports release-readiness indicators for the current repository. |
| `detect_org.sh` | Detects whether the current repository belongs to an organization with an |

```bash
cd /root/.hermes/skills/security/open-sourcing/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
