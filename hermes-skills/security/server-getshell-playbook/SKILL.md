---
name: server-getshell-playbook
superseded_by: upload-getshell
deprecated_on: 2026-12-04
---

# server-getshell-playbook（已合并）

内容已并入 `cards/file/upload-getshell`；保留此文件只为旧引用可解析。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `mk_plugin_zip_0755.py` | Build a plugin-install archive whose entries carry an execute bit (0755). |

```bash
cd /root/.hermes/skills/security/server-getshell-playbook/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
