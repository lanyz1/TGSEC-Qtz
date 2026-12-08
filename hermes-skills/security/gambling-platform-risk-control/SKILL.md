---
name: gambling-platform-risk-control
aliases: ["包网平台风控怎么绕", "白标赌场怎么打", "RTP能不能改", "vendor接口怎么摸"]
description: 包网 gambling platform RTP risk-control, RTG/Gambit 白标赌场渗透, vendor API recon.
version: 1.1.0
license: MIT
platforms: [windows, linux, macos]

---

> 完整原文（含完整 CVE 表 / 变体矩阵 / 命令全集）：`skill_view(name='gambling-platform-risk-control', file_path='references/full.md')`

# 包网平台风控与 RTP 体系

分析大型博彩"包网"平台(白标赌博平台)的架构、RTP(玩家返还率)动态风控机制、游戏厂商 API 对接方式。用于授权审计/逆向理解这类平台的概率控制与风控链路。

<!-- split-index -->

## Section index

- [When to Use](references/split-01-when-to-use.md)
- [Prerequisites](references/split-02-prerequisites.md)
- [核心知识](references/split-03-section.md)
- [Procedure](references/split-04-procedure.md)
- [Pitfalls](references/split-05-pitfalls.md)
- [Verification](references/split-06-verification.md)
- [References](references/split-07-references.md)
- [2026-10 未授权游戏点控 / 养客杀客（ttzslots 类）](references/split-08-2026-10-ttzslots.md)

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `usdt_payment_scan.py` | 批量扫描赌场站点的 USDT/加密支付支持(并行快速版)。 |

```bash
cd /root/.hermes/skills/security/gambling-platform-risk-control/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
