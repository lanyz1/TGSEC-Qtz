---
name: challenge-waf-channel-ops
aliases: ["JS挑战型WAF过不去", "CF质询卡住怎么继续", "ACW挡着怎么打", "浏览器取数后怎么投递"]
description: Use when 打 JS 挑战型 WAF(ACW/CF 质询)挡住时. 通道矩阵+浏览器取数与投递.
---

# 挑战型 WAF：通道矩阵与浏览器作业

<!-- split-index -->

## Section index

- [触发指纹](references/split-01-section.md)
- [0. 铁律](references/split-02-0.md)
- [1. 通道矩阵（按性价比选）](references/split-03-1.md)
- [2. 改写回执 = 自证（每次必打）](references/split-04-2.md)
- [3. 两种假 oracle（别把噪声当成果）](references/split-05-3-oracle.md)
- [4. 求解器资产优先级](references/split-06-4.md)
- [5. CDP 驱动纪律](references/split-07-5-cdp.md)
- [6. 客户端白名单 ≠ 服务端放行面](references/split-08-6.md)
- [7. 侦察纪律](references/split-09-7.md)
- [8. 批量扫路径：逐路径 doc 导航，别用页内 fetch 扫](references/split-10-8-doc-fetch.md)
- [9. 拦截分层 = 免鉴权面的判决依据](references/split-11-9.md)

---

## 脚本清单

本卡自带 2 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `acw_ticket_http.py` | acw_ticket_http.py —— 挑战型 WAF（ACW 回跳票）的纯 HTTP 回放器 |
| `cdp_fetch.py` | 浏览器上下文 fetch 客户端（CDP）— 过 JS 质询 WAF 后打受保护端点的主工具。 |

```bash
cd /root/.hermes/skills/security/challenge-waf-channel-ops/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
