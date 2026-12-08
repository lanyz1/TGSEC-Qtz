---
name: crypto-web-campaign-patterns
superseded_by: payment-integrity
deprecated_on: 2026-12-04
---

# crypto-web-campaign-patterns（已合并）

内容已并入 `cards/biz/payment-integrity`；保留此文件只为旧引用可解析。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `evm_money_trail.py` | 链上定性探针：判断一个质押/理财盘是『授权盗U』还是『存款即变现庞氏』。 |

```bash
cd /root/.hermes/skills/security/crypto-web-campaign-patterns/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
