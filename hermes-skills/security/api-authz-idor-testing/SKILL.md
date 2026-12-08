---
name: api-authz-idor-testing
superseded_by: idor-bola
deprecated_on: 2026-12-04
---

# api-authz-idor-testing（已合并）

内容已并入 `cards/authz/idor-bola`；保留此文件只为旧引用可解析。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `audit_perm.py` | 权限覆盖率分析: 找出「没有调用权限检查」的 API handler (Go 项目通用)。 |

```bash
cd /root/.hermes/skills/security/api-authz-idor-testing/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
