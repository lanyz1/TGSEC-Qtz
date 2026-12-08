---
name: ghsa-skill-builder
superseded_by: api-docs-delta
deprecated_on: 2026-12-04
---

# ghsa-skill-builder（已合并）

内容已并入 `cards/recon/api-docs-delta`；保留此文件只为旧引用可解析。

---

## 脚本清单

本卡自带 10 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `_common.py` | 公共工具函数。 |
| `check_existing_skills.py` | 检查已有漏洞模式 Skill 的覆盖情况。 |
| `fetch_details.py` | 对筛选后的 GHSA 候选批量拉取完整详情（description + references）。 |
| `fetch_ghsa.py` | 从 GitHub Advisory Database 全量拉取高危漏洞并保存到本地。 |
| `fetch_ghsa_rest.py` | GitHub Advisory Database 拉取器 —— REST 版（无需 gh CLI / 无需 token）。 |
| `fetch_h1_details.py` | 对 HackerOne hacktivity 索引数据补充报告详情。 |
| `fetch_h1_hacktivity.py` | 从 HackerOne Hacktivity GraphQL API 拉取已公开漏洞报告索引。 |
| `test_go_vuln_skills.py` | Go vuln skills 测试脚本 |
| `test_pentest_skills.py` | pentest-* skills 测试脚本 |
| `test_vuln_patterns_skills.py` | vuln-patterns skills 测试脚本 |

```bash
cd /root/.hermes/skills/security/ghsa-skill-builder/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
