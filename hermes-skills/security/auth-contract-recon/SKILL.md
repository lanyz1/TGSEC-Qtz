---
name: auth-contract-recon
superseded_by: credential-attack
deprecated_on: 2026-12-04
---

# auth-contract-recon（已合并）

内容已并入 `cards/auth/credential-attack`；保留此文件只为旧引用可解析。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `cn_id_gen.py` | Generate a syntactically valid CN resident ID (18-digit, mod-11 check digit). |

```bash
cd /root/.hermes/skills/security/auth-contract-recon/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
