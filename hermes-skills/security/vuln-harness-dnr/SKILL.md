---
name: vuln-harness-dnr
aliases: ["没告警怎么猎日志", "批量打补丁用哪个", "猎杀规则怎么跑起来"]
description: "Use when 无告警猎杀日志或批量打补丁：dnr-hunt/patch。"
---

# 检测响应 + 补丁流水线（Anthropic 官方参考实现）

来源 `anthropics/defending-code-reference-harness`（7712★，已停维护）。本库几乎全是攻击面，这条补的是**检测响应**和**修补**两块空白。

## 参考文件

本卡内容在 `references/`，共 28 件，前 20 件：

- `references/customize.md`（12.4K）— Customize the vuln-pipeline
- `references/dnr-hunt.md`（17.2K）— dnr-hunt
- `references/dnr-respond.md`（13.0K）— dnr-respond
- `references/patch.md`（25.0K）— patch
- `references/quickstart.md`（5.7K）— /quickstart
- `references/repo-README.md`（18.4K）— Defending Code Reference Harness
- `references/threat-model.md`（7.2K）— threat-model
- `references/triage.md`（44.0K）— triage
- `references/verify.md`（2.3K）— Verifying harness changes on a docker-less host
- `references/vuln-scan.md`（11.8K）— /vuln-scan
- `references/vuln-scan/SKILL.md`（11.8K）— /vuln-scan
- `references/dnr-hunt/README.md`（3.2K）— dnr-hunt
- `references/dnr-hunt/SKILL.md`（17.2K）— dnr-hunt
- `references/triage/README.md`（3.4K）— triage
- `references/triage/SKILL.md`（44.0K）— triage
- `references/threat-model/README.md`（5.1K）— threat-model
- `references/threat-model/SKILL.md`（7.2K）— threat-model
- `references/threat-model/bootstrap.md`（21.5K）— /threat-model bootstrap
- `references/threat-model/interview.md`（8.8K）— /threat-model interview
- `references/threat-model/schema.md`（6.7K）— THREATMODEL.md schema

其余 8 件分布在 `references/customize` / `references/dnr-respond` / `references/patch` / `references/quickstart` / `references/verify`，`ls references/` 看全量。

## 一、dnr-hunt：无告警入口的威胁猎杀

**入口假设**：没有人给你告警。问题是「这堆日志里有没有不该在的东西」。
**方法本身就是交付物**：先建基线，再假设→查询→支点，每一步都书面化。

### 硬规则（skill 开头就写死「不许放松」）
1. **假设台账强制**：每个假设写进 ledger，含提出依据、查询、结果、结论。没有台账的猎杀不算完成。
2. **先基线后异常**：Phase 1 先给语料画像（时间跨度、来源 IP 分布、路径分布、状态码分布、UA 分布），任何「异常」必须相对基线。
3. **源码确认**：日志里的可疑请求必须回源码找到对应 handler，证明可达。
4. **PoC 引爆才置 confirmed**：`confirmed_exploited` 只有本地 PoC 真跑通才给，日志可疑但没引爆的只能是 `suspected`。

### 五阶段
| Phase | 动作 |
|---|---|
| 0 | 定位并校验输入（日志目录 / 源码仓 / run 目录） |
| 1 | **语料画像**——先建基线，再提假设 |
| 2 | **猎杀循环**——假设 → 查询 → 支点，强制写 ledger |
| 3 | **源码确认**——回代码找 handler |
| 4 | **PoC 引爆**——只有跑通才 `confirmed_exploited` |
| 5 | **输出** `INCIDENTS.json` + `INCIDENT_REPORT.md` |

每阶段前后都 checkpoint 落 run 目录，中断可续。

## 二、patch：双模式打补丁

| 模式 | 什么时候 | 怎么干 |
|---|---|---|
| **执行验证模式** | 有可复现环境 | 交给 pipeline 跑，补丁必须让 PoC 失效 |
| **静态模式** | 只有代码 | 每个 finding 一个独立 subagent 出补丁，再走独立审查 |

流程：Phase 0 解析参数并判模式 → Phase 1 摄取归一（**field aliases 表**把各家扫描器的字段名映射到规范名）→ Phase 2 生成补丁 → Phase 3 独立审查（静态模式专有）→ Phase 4 输出。

输出三件：每 finding 的 `patch_result.json`、汇总 `PATCHES.json`、增量 `PATCHES.md`。

**独立审查**是关键：生成补丁的 agent 和审查补丁的 agent 必须是两个上下文，否则自己批自己。

## 三、harness 管线（recon → find → verify → report → patch）

- 目标：C/C++ 内存漏洞，Docker + **ASAN** 检测器。
- **沙箱强制**：pipeline 会执行目标代码，**不在 gVisor 沙箱里就拒跑**（除非显式 override）。
- 一套 `/customize` 用来移植到别的语言/检测器/漏洞类。
- 其余 skill：`/threat-model`（瞄准）→ `/vuln-scan`（扫）→ `/triage`（去重排序）→ `/verify`（复核）→ `/patch`。

## 什么时候用
- 拿到一堆访问日志要「找出有没有人打进来了」→ dnr-hunt。
- 手上几十个扫描 finding 要批量出补丁 → patch 静态模式。
- 要给自己搭一条源码审计流水线 → 抄 harness 的阶段划分和沙箱纪律。

## 附件
- `references/dnr-hunt.md`（17.6KB 全文，含硬规则与五阶段细节）
- `references/dnr-respond.md`（有线索入口的响应版）
- `references/patch.md`（25.6KB 全文，含 field aliases 与四阶段）
- `references/threat-model.md` / `verify.md` / `triage.md` / `vuln-scan.md` / `quickstart.md` / `customize.md`
- `references/repo-README.md` — 仓库说明（含 gVisor 沙箱与安全声明）
