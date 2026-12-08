---
name: api-scope-bypass-mass-export
superseded_by: api-bulk-dump
deprecated_on: 2026-12-04
---

# api-scope-bypass-mass-export（已合并）

内容已并入 `cards/biz/api-bulk-dump`；保留此文件只为旧引用可解析。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `key_harvest_pkcs7.py` | AES 密钥收割器 — 从二进制/strings 包里找出解密远程配置的 key。 |

```bash
cd /root/.hermes/skills/security/api-scope-bypass-mass-export/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
