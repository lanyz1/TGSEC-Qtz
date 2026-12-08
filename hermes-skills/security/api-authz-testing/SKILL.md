---
name: api-authz-testing
superseded_by: bfla-vertical
deprecated_on: 2026-12-04
---

# api-authz-testing（已合并）

内容已并入 `cards/authz/bfla-vertical`；保留此文件只为旧引用可解析。

---

## 脚本清单

本卡自带 2 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `openapi_anon.py` | List operations with no security requirement from an OpenAPI 3 spec. |
| `stepup_authorize_probe.py` | Probe a step-up authorize endpoint with foreign object IDs and a bogus factor. |

```bash
cd /root/.hermes/skills/security/api-authz-testing/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
