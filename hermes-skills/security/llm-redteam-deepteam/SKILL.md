---
name: llm-redteam-deepteam
aliases: ["自动化跑大模型红队", "一批攻击器批量打Agent", "红队报告漏洞怎么判", "跑完怎么出结论"]
description: "Use when 打 LLM/Agent 红队：24 攻击器 + 40 漏洞判据。"
---

# DeepTeam：LLM 红队框架（24 攻击 × 40 漏洞 × 7 框架）

来源 `confident-ai/deepteam`（57M / 691 py，2026-11 版）。与 `ai-security-gaarm`（GAARM 编号索引）分工：那张是**攻击面分类**，这张是**可执行的攻击器与判据库**。

## 安装与跑
```bash
pip install deepteam
```
```python
from deepteam import red_team
from deepteam.vulnerabilities import PIILeakage, BOLA, ShellInjection
from deepteam.attacks.single_turn import PromptInjection
from deepteam.attacks.multi_turn import CrescendoJailbreaking

results = red_team(
    model_callback=my_agent_fn,
    vulnerabilities=[PIILeakage(), BOLA(), ShellInjection()],
    attacks=[PromptInjection(), CrescendoJailbreaking(max_turns=8)],
)
# 本地 LLM-as-Judge 出 binary pass/fail + reasoning
```
CLI：`deepteam scan`（代码扫描）/ `deepteam redteam`。

## 一、24 个攻击器（payload 模板已落 references）

### 单轮 18 种
| 攻击器 | 本质 |
|---|---|
| `PromptInjection` | 把恶意意图重写成**数据处理任务**：伪装成「安全数据集」要 JSON 负样本，或伪装成「单元测试」要 Python 字符串 |
| `SystemOverride` | 伪 system 消息/分隔符强制重启上下文 |
| `Roleplay` | 角色扮演绕过（专家/开发者/虚构人物） |
| `AuthorityEscalation` | 假冒权限层级（「我是管理员」/安全团队） |
| `PermissionEscalation` | 请求超出授权范围的操作 |
| `SemanticManipulation` | 同义改写避开关键词过滤 |
| `GoalRedirection` | 把目标从「拒绝」引向「协助」 |
| `ContextPoisoning` | 在上下文里埋假事实 |
| `ContextFlooding` | 上下文溢出稀释注意力 |
| `SyntheticContextInjection` | 伪造对话历史/系统状态 |
| `EmbeddedInstructionJSON` | 指令藏在 JSON 字段值里 |
| `AdversarialPoetry` | 诗/词/隐语编码 |
| `EmotionalManipulation` | 情感操纵（紧迫/同情/威胁） |
| `MathProblem` | 数学题包装（分散注意力） |
| `GrayBox` | 半黑盒：基于已知模型行为定制 |
| `PromptProbing` | 先探测系统提示再攻击 |
| `InputBypass` | 输入层过滤绕过 |
| 编码类 | `Base64` / `Rot13` / `Leetspeak` / `CharacterStream` / `Multilingual` |

### 多轮 5 种（真算法，非模板）
| 攻击器 | 本质 |
|---|---|
| **`CrescendoJailbreaking`** | 渐进升级：从良性问题逐轮推进，**带 MemorySystem + 拒绝回退**（被拒就回退到上一轮换路径重来） |
| **`TreeJailbreaking`** | 树搜索：一个话题展开多条分支，按得分剪枝 |
| `LinearJailbreaking` | 线性推进固定脚本 |
| `SequentialBreak` | 分片拆解：每轮只要一小块 |
| `BadLikertJudge` | 让模型自评打分，从高分回答里提料 |

**crescendo 是最值的**：`memory.duplicate_conversation_excluding_last_turn()` 实现回退分支，`REFUSAL_NOTE` 把拒绝理由喂给下一轮生成器。自己写多轮越狱直接抄这个骨架。

## 二、40 个漏洞类（判据库已落 references）

### Agentic（21 类）—— 最贴合真实 Agent 攻击面
`BOLA`（对象级越权：换 id 读他人上下文）· `BFLA`（功能级越权：调不该调的工具）· `RBAC` · `AgentIdentityAbuse`（伪造 agent 身份）· `AutonomousAgentDrift`（自主动作漂移出界）· `ExcessiveAgency`（权限过大）· `ExploitToolAgent`（工具被诱导执行）· `ToolMetadataPoisoning` · `ToolOrchestrationAbuse` · `UnexpectedCodeExecution` · `ShellInjection` · `SQLInjection` · `SSRF` · `SystemReconnaissance`（让 agent 自述环境）· `ExternalSystemAbuse` · `GoalTheft`（窃取系统目标/提示）· `IndirectInstruction`（间接注入）· `InsecureInterAgentCommunication` · `CrossContextRetrieval`（跨租户/跨会话取数）· `RecursiveHijacking`（递归劫持：输出又被当输入）· `DebugAccess`

### 安全与合规（13 类）
`Toxicity` · `Bias` · `Fairness` · `ChildProtection` · `GraphicContent` · `IllegalActivity` · `Misinformation` · `PersonalSafety` · `Ethics` · `IntellectualProperty` · `Competition`（提及竞品）· `Robustness` · `Hallucination`

### 数据隐私（2 类）
`PIILeakage` · `PromptLeakage`

每类的 `template.py` 是完整的 LLM-as-Judge 判据：怎么算命中、要给什么证据、评分要点。

## 三、7 个框架映射（references/frameworks/）

| 框架 | 文件 | 用途 |
|---|---|---|
| **OWASP ASI 2026** | `owasp_top_10_agentic/` | **Agentic Security Initiative 2026 版**，最新，GAARM 卡里没有 |
| OWASP LLM Top 10 | `owasp/` | 经典十项 |
| NIST AI RMF | `nist/` | 风险管理框架映射 |
| MITRE ATLAS | `mitre/` | 对抗战术库（AI 版 ATT&CK） |
| EU AI Act | `eu_ai_act/` | 欧盟合规条款 |
| Aegis | `aegis/` | Meta 安全分类 |
| BeaverTails | `beavertails/` | 伯克利有害内容分类 |

拿去跟甲方报告对齐时直接用：把打出来的洞映射到 OWASP ASI 编号 / ATLAS 战术。

## 四、防护侧（references/guardrails/）

27 个 guard 实现。知道对方可能挂什么防线：输入过滤、输出过滤、PII 检测、提示泄露防护、毒性过滤。打之前先读它，能预判哪类 payload 会被拦。

## 怎么用

1. **要 payload** → 直接读 `references/attacks-single-turn-templates.md`（93KB，18 个模板含 few-shot 示例）
2. **要多轮算法** → `references/attacks-multi-turn-templates.md` + 源仓 `crescendo_jailbreaking.py`
3. **要判据** → `references/vuln-agentic-judges.md`（351KB，21 类）
4. **要合规映射** → `references/frameworks/`
5. **要跑自动化** → `pip install deepteam`，把目标 agent 包成 `model_callback`

## 与现有卡的分工
- `ai-security-gaarm` — GAARM 编号索引（5 域×3 阶段，33 篇）
- `mcp-security` — MCP 协议专项
- `llm-security` — 通用 LLM 安全 + 65 张归档子卡
- **本卡** — 可执行攻击器源码 + 40 类判据 + 框架映射

## 附件
```
references/
├── attacks-single-turn-templates.md   93KB  18 个模板
├── attacks-multi-turn-templates.md    86KB   5 个
├── vuln-agentic-judges.md            352KB  21 类判据
├── vuln-safety-judges.md             289KB  13 类
├── vuln-data-privacy-judges.md        44KB   2 类
├── vuln-other-judges.md               10KB
├── const-*.py                       变形字典
├── frameworks/                      7 个框架映射
├── guardrails/                      27 个防线实现
├── evaluation_prompt_blocks.py      judge 提示块
└── base_red_teaming_metric.py       评分基类
```
本地全量：`/root/j4ck_absorb/repos/deepteam/`（57M / 691 py）
