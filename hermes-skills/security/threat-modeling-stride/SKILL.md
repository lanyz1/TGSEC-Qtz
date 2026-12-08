---
name: threat-modeling-stride
aliases: ["开发问威胁建模咋写", "按STRIDE过一遍设计", "架构图拆成威胁点", "设计阶段看哪能被打"]
description: "Use when 要 STRIDE 威胁建模：P1-P8 流水产出 11 件。"
---

# STRIDE 威胁建模流水线（P1→P8，11 个交付件）

来源 fr33d3m0n/threat-modeling v3.2.0。8 阶段流水，每阶段落 YAML 交接给下一阶段，最终产出可直接当渗透测试依据的 11 份文档。

## 阶段链
```
P1.yaml → P2.yaml → P3.yaml → P4.yaml → P5.yaml → P6.yaml → P7.yaml → P8.yaml
```
每阶段读 `.phase_working/{SESSION_ID}/data/P{N-1}_*.yaml` 作输入。

| 阶段 | 干什么 |
|---|---|
| **P1 项目理解** | 技术栈、入口、角色、资产面 |
| **P2 调用流 & DFD** | 画数据流图，给每个元素分配 **DFD Element ID** |
| **P3 信任边界** | 标出跨边界点（外部→DMZ→内网→数据层） |
| **P4 安全设计评审** | 对设计层面的控制做一次评审 |
| **P5 STRIDE 威胁** | 逐元素套 STRIDE 六类枚举威胁 |
| **P6 风险验证** | 威胁 → 风险，给可验证判据 |
| **P7 缓解规划** | 每个风险配缓解措施 |
| **P8 报告生成** | 汇总 |
| **P8R 详细报告**（可选） | `--detailed` 触发，逐风险出详细分析 |

## 4 门控协议（每阶段强制输出，防 LLM 跳步）
每阶段都必须显式走一遍：
```
THINKING → PLANNING → EXECUTION → REFLECTION
```
P5/P6/P7 还额外有 **CHECKPOINT**：枚举/验证/规划完成后停下来请求确认。

## 11 个交付件（默认模式）
```
{PROJECT}-RISK-ASSESSMENT-REPORT.md    ← 主报告（P8）
{PROJECT}-RISK-INVENTORY.md            ← 风险清单（P6）
{PROJECT}-MITIGATION-MEASURES.md       ← 缓解措施（P7）
{PROJECT}-PENETRATION-TEST-PLAN.md     ← 渗透测试计划（P6）★
P1-PROJECT-UNDERSTANDING.md
P2-DFD-ANALYSIS.md
P3-TRUST-BOUNDARY.md
P4-SECURITY-DESIGN-REVIEW.md
P5-STRIDE-THREATS.md
P6-RISK-VALIDATION.md
P7-MITIGATION-PLAN.md
```
**加 `--detailed` 出 `detailed/` 目录，逐 VR 一份分析报告。**

## 工程约束（防漏的关键）
- **Count Conservation（P5→P6 威胁计数守恒）**：P5 枚举了 N 条威胁，P6 必须不多不少收 N 条进风险清单。数量对不上就是漏项，打回重做。
- **Data vs Report 分离**：`.phase_working/` 下是中间数据，`deliverables/` 下才是给人看的报告。混在一起会丢审计轨迹。
- **Finding vs Gap 语义边界**：已确认问题算 Finding，未覆盖区域算 Gap，不许把 Gap 写成 Finding 充数。
- 每阶段报告（P1-P7-*.md）全留，作审计轨迹。

## 什么时候用
- 拿到源码/架构文档，要产出**可执行的渗透测试计划**而不是上来就扫。
- 需要给甲方交正式威胁建模报告（DFD + 信任边界 + STRIDE + 风险 + 缓解）。
- 大系统分工：P5 的威胁表可以拆给多人并行。

## 附件
- `references/P1-PROJECT-UNDERSTANDING.md` … `P8-REPORT-GENERATION.md`（9 份阶段原文，含每阶段的 4 门控模板）
- `references/original-SKILL.md` — 源 SKILL 全文 22KB（含 CLI 参数、目录结构、命名规范）
- `references/WORKFLOW.md` — 工作流定义
- `references/security-controls/` — 控制集知识库（认证/授权/输入校验/输出编码…）
- `scripts/phase_data.py` — 阶段数据工具

---

## 脚本清单

本卡自带 5 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `module_discovery.py` | Module Discovery Script for STRIDE Threat Modeling (P1 Phase). |
| `phase_data.py` | Phase Data Manager for STRIDE Threat Modeling Workflow. |
| `report_generator.py` | Report Generator: Batch Markdown → HTML converter for threat modeling reports. |
| `stride_matrix.py` | STRIDE per Interaction Matrix Calculator. |
| `unified_kb_query.py` | Unified Security Knowledge Base Query Tool for STRIDE Threat Modeling. |

```bash
cd /root/.hermes/skills/security/threat-modeling-stride/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
