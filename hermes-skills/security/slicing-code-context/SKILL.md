---
name: slicing-code-context
superseded_by: skill-retrieval
deprecated_on: 2026-12-04
---

# slicing-code-context（已合并）

内容已并入 `cards/route/skill-retrieval`；保留此文件只为旧引用可解析。

---

## 脚本清单

本卡自带 4 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `build_slice_packet.py` | Build a bounded, graph-informed source packet with Trailmark. |
| `pyproject.toml` |  |
| `test_build_slice_packet.py` | Tests for the Trailmark source-slice packet builder. |
| `uv.lock` |  |

```bash
cd /root/.hermes/skills/security/slicing-code-context/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
