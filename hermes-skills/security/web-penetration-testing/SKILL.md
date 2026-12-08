---
name: web-penetration-testing
superseded_by: attack-router
deprecated_on: 2026-12-04
---

# web-penetration-testing（已合并）

内容已并入 `cards/route/attack-router`；保留此文件只为旧引用可解析。

---

## 脚本清单

本卡自带 2 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `forge_payment_callback.py` | 通用支付回调伪造验证脚本 — TG 博彩平台(KK 型)无限充值链 |
| `tg_miniapp_api_client.py` | TG 小程序博彩平台 API 客户端模板(KK/Qzino/kkzonghe 类) |

```bash
cd /root/.hermes/skills/security/web-penetration-testing/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
