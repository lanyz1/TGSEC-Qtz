---
name: auth-brute
superseded_by: credential-attack
deprecated_on: 2026-12-04
---

# auth-brute（已合并）

内容已并入 `cards/auth/credential-attack`；保留此文件只为旧引用可解析。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `extract_user_query_interfaces.py` | [已合并] scripts/extract_user_query_interfaces.py —— 2026-10-21 合并中未落盘，别当成可用工具。 |

```bash
cd /root/.hermes/skills/security/auth-brute/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
