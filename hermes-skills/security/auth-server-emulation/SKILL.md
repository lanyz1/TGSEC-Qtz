---
name: auth-server-emulation
superseded_by: credential-attack
deprecated_on: 2026-12-04
---

# auth-server-emulation（已合并）

内容已并入 `cards/auth/credential-attack`；保留此文件只为旧引用可解析。

---

## 脚本清单

本卡自带 5 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `fast_attach.py` | 快速启动+attach: PyInstaller onefile 子进程刚出现即注入 Frida hook |
| `fndata_fake_server.py` | fndata 本地模拟验证服务器 — 配合公钥替换 patch |
| `fndata_redirect.js` | (Node 脚本) |
| `netsniff_connectex.js` | (Node 脚本) |
| `patch_pubkey.py` | Find all PUBLIC KEY blocks and replace each with our key |

```bash
cd /root/.hermes/skills/security/auth-server-emulation/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
