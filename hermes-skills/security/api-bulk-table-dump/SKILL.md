---
name: api-bulk-table-dump
superseded_by: api-bulk-dump
deprecated_on: 2026-12-04
---

# api-bulk-table-dump（已合并）

内容已并入 `cards/biz/api-bulk-dump`；保留此文件只为旧引用可解析。

---

## 脚本清单

本卡自带 4 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `jsdeob.py` | javascript-obfuscator 字符串数组还原（旋转 IIFE + 多解码器 + 全部别名）。 |
| `masked_phone_login_enum.py` | 打码手机解遮器（login 神谕 + 已知明文密码） |
| `md5_rockyou_bulk.py` | 批量 MD5 快打（纯 hashlib，不依赖 hashcat） |
| `random_window_saturation.py` | 随机窗口饱和采样器（page 被忽略型列表接口） |

```bash
cd /root/.hermes/skills/security/api-bulk-table-dump/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
