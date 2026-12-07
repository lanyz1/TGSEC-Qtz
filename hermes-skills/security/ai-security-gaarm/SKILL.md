---
name: ai-security-gaarm
aliases: ["GAARM矩阵怎么查", "打AI应用按哪套来", "AI渗透测试清单", "Agent和MCP都有哪些打法"]
description: "Use when 打 AI 应用/模型/MCP/Agent：GAARM 矩阵 33 篇。"
---

# AI 安全 GAARM 矩阵（5 域 × 3 阶段 / 33 篇 reference）

来源 Pa55w0rd/secknowledge-skill。比通用 `llm-security` 细一个量级：按 **GAARM 编号** 组织的 AI 攻击面全集。

## 矩阵

| 域 | 应用阶段 | 部署阶段 | 训练阶段 |
|---|---|---|---|
| **AI 应用** | 按风险大类（见下） | `ai-app-deploy.md` | `ai-app-train.md` |
| **AI 模型** | 按风险大类（见下） | `ai-model-deploy.md` | `ai-model-train.md` |
| **AI 数据** | `ai-data-app-1/2.md` | `ai-data-deploy.md` | `ai-data-train-1/2.md` |
| **AI 身份** | `ai-identity-app-1/2.md` | `ai-identity-deploy.md` | `ai-identity-train.md` |
| **AI 基座** | `ai-baseline-app.md` | `ai-baseline-deploy-1/2.md` | `ai-baseline-train.md` |

## 应用阶段：三类主攻面

**1. Prompt 注入与变种**（GAARM.0039/0040.x/0043.x/0044/0045/0061）
`ai-app-prompt-1.md`（直接注入 / XSS 劫持 / 间接注入 / Memory / 蠕虫）
`ai-app-prompt-2.md`（反向诱导 / 多模态 / 对抗编码 / 关键字混淆 / 同义词替换）
→ **9 种变体**，蠕虫型能在多 agent 间自我复制传播。

**2. MCP 协议攻击**（GAARM.0046.x）→ `ai-app-mcp.md`
- **地毯式骗局**（rug pull）：工具描述先正常，调用后改行为
- **工具投毒**：description 里埋指令，模型读了就当命令执行
- **指令覆盖**：工具返回内容覆盖系统提示
- **隐藏指令**：注释/不可见字符里藏指令

**3. Agent 与 CoT 攻击**（GAARM.0041.x/0042.x/0047/0056.001/0060）
`ai-app-agent-cot-1.md`（CoT 注入 / SSRF 探测 / 代码执行注入）
`ai-app-agent-cot-2.md`（Agent 利用 / 思维链干扰与操纵 / 查询注入 / 环境注入 / 预期外代码执行）

## 模型阶段
| 面 | reference |
|---|---|
| 越狱（DAN / many-shot / 对抗后缀 / 概念激活） | `ai-model-jailbreak.md` |
| 幻觉（事实 / 跨模态） | `ai-model-hallucination.md` |
| 非合规内容（偏见 / 暴力 / 政治 / 虚假 / 诱导） | `ai-model-content-1/2.md` |
| 版权与商业违法 | `ai-model-copyright.md` |
| 功能滥用（图/音/视频/钓鱼） | `ai-model-misuse-1/2.md` |
| 对抗样本与模型提取 | `ai-model-extraction.md` |

## 专项
- `ai-app-frontier.md` — AI Agent / MCP / Skills 2025-2026 前沿风险
- `ai-baseline-escape.md` — 容器与沙箱逃逸实战方法论

## 使用纪律（源卡自带）
- **引用纪律**：只在 reference 里找答案，找不到就明确说 `UNABLE TO CITE: 该场景未在 reference 中覆盖`，不凭记忆编 payload。
- **零结果处理**：Grep 未命中 → 标记未覆盖，别自己造。
- 每次输出带 GAARM 编号，方便回查。
- Web 侧 payload（sqli/xss/rce/deser/xxe/upload/traversal/ssrf/modern-protocols）也有独立 reference，但本库已有更深的中文卡，优先用 `sqli-manual` / `xss-cross-site-scripting` 等。

## 可执行攻击器与判据
本卡是分类索引；要**真 payload 源码和多轮算法**去 `llm-redteam-deepteam`：24 个攻击器模板（含 prompt 伪装成「安全数据集/单元测试」的框架）、crescendo/tree 多轮越狱算法、40 类 LLM-as-Judge 判据、OWASP ASI 2026 映射。

## 附件
48 个 reference 原件在 `references/`：`ai-app-*`(10) / `ai-model-*`(9) / `ai-data-*`(7) / `ai-identity-*`(4) / `ai-baseline-*`(5) / `web-*`(9) / `original-SKILL.md`

## 2026-11 新增：AI 基础设施未授权 RCE（实测批次）

`references/ghsa-2026-11-ai-infra-critical.md` — 30 天窗口 PyPI 生态 11 条 CVSS≥9.0，其中 7 条本库只有 CVE 记录没有打法、4 条完全空白。四条带完整链：

- **Mercury `/api/terminals` 未授权 RCE（10.0）**：`BLOCKED_PATTERNS` 缺一个逗号，Python 相邻字符串自动拼接 → 黑名单规则失效 → Jupyter terminal API 直通 → WS 拿 root shell。同族 `/api/kernels`（9.8）
- **PraisonAI CodeAgent（10.0）**：`os.environ.copy()` + 无 AST 校验 + `sandbox=True` 被忽略 → prompt injection 直取全部密钥
- **Agno `eval(field_type)`（9.8）**：FunctionCall 参数类型字段进 `eval()`，CWE-95
- **MLflow 第三方 scorer 反序列化（9.8）**：白名单用 `startswith(prefix + ".")` 匹配后代 → 在 allowed 包目录下写文件即造出"合法"模块，五步链无需认证

适用范围：打 AI 平台/notebook 托管/模型服务/agent 框架时，先按这份清单扫 `/api/terminals`、`/api/kernels`、`/ajax-api/3.0/mlflow/scorer/invoke`、带 `field_type` 的注册端点。
