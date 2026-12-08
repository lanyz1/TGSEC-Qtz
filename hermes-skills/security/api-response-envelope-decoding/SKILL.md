---
name: api-response-envelope-decoding
superseded_by: response-decrypt-recover
deprecated_on: 2026-12-04
---

# api-response-envelope-decoding（已合并）

内容已并入 `cards/biz/response-decrypt-recover`；保留此文件只为旧引用可解析。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `decode_envelope.py` | 通用 API 响应包络解码器。 |

```bash
cd /root/.hermes/skills/security/api-response-envelope-decoding/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
