---
name: web-secret-scanning
superseded_by: source-leak-git-env
deprecated_on: 2026-12-04
---

# web-secret-scanning（已合并）

内容已并入 `cards/recon/source-leak-git-env`；保留此文件只为旧引用可解析。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `secret_scan.py` | secret_scan.py — 通用密钥/凭据扫描器（"Generic keys" 类正则的实用重写版） |

```bash
cd /root/.hermes/skills/security/web-secret-scanning/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
