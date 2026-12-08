---
name: security-audit-method
aliases: ["全库源码怎么审", "审计台账怎么记", "finding三态怎么定"]
description: "Use when 全库源码审计：覆盖台账 + 三态 finding 契约。"
---

# 源码安全审计流程规范（Cloudflare 官方）

来源 `cloudflare/security-audit-skill`（668K / 22 文件）。这是本库唯一一张"管审计本身怎么跑"的卡——其他卡管怎么打，这张管**怎么保证不漏、不假、不污染**。

**核心立场**：找一个违反真实信任边界、并给出源码证据、安全复现、优先级、最小有效修复的洞。**候选没有具体受害主体/资源/安全结果 = 不是 finding。**

## 一、两种模式（先判）

| 模式 | 触发 | 行为 |
|---|---|---|
| **guidance** | 问安全题、单点 review、triage、查具体 finding | 只用相关片段，**不跑六阶段、不建输出目录、不写审计产物** |
| **full audit** | 明确说"审计/渗透这个代码库"、"全量/端到端 review"、要报告产物 | 跑完六阶段，落 7 个文件 |

判不了就问一句再动手。默认是 guidance。

## 二六阶段

```
P1 Reconnaissance        → architecture.md + coverage-ledger.json（确定性覆盖单元）
P2 Hunting waves         → 按 ledger 分配 hunter，每波后强制 coverage-critic
P3 Validate candidates   → 每个候选一个全新 verifier
P4 findings.json         → 写+跑 validate-findings.cjs
P5 Fresh-eyes verify     → 每条 confirmed / needs_validation 再一个新 verifier
P6 Report                → REPORT.md / FINDINGS-DETAIL.md / NEEDS-VALIDATION.md
```

父进程独占 7 个共享文件：`run-metadata.json`、`architecture.md`、`coverage-ledger.json`、`findings.json`、`REPORT.md`、`FINDINGS-DETAIL.md`、`NEEDS-VALIDATION.md`。

## 三、覆盖台账：四元组

每个单元 = **surface × boundary × subsystem × attack_class**。

- 状态机：`planned → in_progress → candidate / covered / blocked / deferred / out_of_scope`
- 同一个 ID 冲突 → **fail，不合并**
- `reassign_id` 必须归档原 attempt 的 checks/artifacts/fingerprints，新 owner 拿空证据重跑，**绝不能把旧证据拷进新 attempt**
- **"跑完一轮"不等于覆盖完**。没有 prior ledger 就在报告里明说；scoped/quick 必须自报"部分覆盖"

### prior run 六条
1. 光看 source ref 相同不算未变，要比对相关源码
2. 未变的 prior `confirmed` 可带过来，但仍需走当前 P5 验证
3. 相关源码变了 → 建当前 revalidation 单元，**不进 hunter 排除表**
4. prior `needs_validation/deferred/blocked/out_of_scope` **永不压制**当前单元
5. prior `rejected` 只压制那个未变的失败声明，不压制覆盖
6. prior `quick`/scoped 只提供证据与缺口，**不能推导出"其余没问题"**

### Coverage-critic 波
每波 hunter 后必须花一次调用跑一个**全新 research critic**，返回：
```json
{"missing_units":[{surface,boundary,subsystem,attack_class,starting_paths,selected_companion_blocks,excluded_blocks,reason}],
 "reassign_ids":[], "resolved_prior_leads":[], "stop":false}
```
Critic 只提覆盖，不提 finding。`stop=true` **不单独构成收敛**——父进程的循环条件才算。standard/deep 还要再跑一个独立的 final-clean critic，它也交白卷才算覆盖完。

### 三档 profile
- `quick`：一轮 hunter + 一次 final critic，后续全部 `deferred`
- `standard`：默认
- `deep`：按 subsystem × lifecycle mode 拆单元，critic 跑到干净为止，`prior_covered_same_source` 额外独立二遍

Profile 只改广度和冗余，**不改证据标准**。

## 四、Candidate gate（七条）

1. 候选需要完整 repo 相对源码 trace + 根因证据 + 最强可见防护层
2. `confirmed` 需要：有界本地实测结果 + 跨声明边界的有意义影响 + 完整条件 + 无可见阻断层
3. **不许升级**：crash 不能写成代码执行，正常工作不能写成共享可用性故障，同主体操作不能写成提权
4. 决定性事实不在源码/本地可见范围 → 用 `needs_validation`，**不猜**；不给 severity
5. 没有受害主体/资源的最佳实践缺失 = 加固建议，不是 finding；被源码否证的候选不是 needs_validation
6. fingerprint 从源码派生，同一根因跨状态不变；格式 `^[A-Za-z0-9][A-Za-z0-9._:/@+-]*$`，**不得含行号/波次/agent/severity/verdict**
7. 一条都不过就返回空数组

## 五、三态契约（字段严格互斥）

| 状态 | 必用字段 | 禁用字段 |
|---|---|---|
| `confirmed` | `root_cause` `intended_behavior` `conditions` `execution` `remediation` `severity` `confidence` | `claimed_root_cause` `blockers` `validation_plan` `reason` |
| `needs_validation` | `claimed_root_cause` `trace` `evidence` `blockers` + ≥1 个非空的 `validation_plan.local` 或 `.deployment` | severity、execution、remediation、reason、confirmed 根因 |
| `rejected` | `claimed_root_cause` `trace` `evidence` `reason` | severity、execution、remediation、blockers、validation_plan、confirmed 根因 |

- `additionalProperties: false`，写之前先读 `report-schema.json`
- trace：多步以 `entrypoint` 开头、`sink` 结尾，`propagation` 只放中间
- **Overall severity 不得超过已展示的影响**
- `needs_validation` 的每个 blocker 必须是决定性的、且本地确实答不了；validation_plan 要精确到 fixture 或让 owner 观察哪一项配置/身份/路由/策略

## 六、P5 独立验证（最容易偷工的地方）

每个 `confirmed` / `needs_validation` 配一个**没参与猎杀和 P3 的新 research verifier**，并行跑。它检查**结构化记录**，不看 hunter 的叙述。

返回只能两种：
```json
{"decision":"verified","fingerprint":"..."}
{"decision":"replace","reason":"...","record":{...}}
```

**关键纪律**：如果 replacement **升级了结论**（任何升到 confirmed）、或实质性改了根因/trace/执行输入/观察结果/影响/severity → **不能直接采用**，要再给一个全新 verifier（既没猎杀、也没做 P3、也没提这个 replacement）复现后才能落地。如果预算或独立性不够 → 把争议记录从 findings.json 拿掉，ledger 单元保留为未解决候选，`run_status: "incomplete"`。

不要只验 confirmed。误导性的 needs_validation 交接浪费 owner 时间，还会固化错误前提。

## 七、Promotion 11 步（防沙箱逃逸）

scratch 里是目标可控内容，提升到 artifacts 必须走 no-follow 路径校验：
1. 校验相对路径（拒绝对路径、空、`.`、`..`、符号链接组件）
2. 从保留的 scratch-root fd 逐级 no-follow 走
3. leaf 用 no-follow + nonblocking 打开
4. `fstat` 验：普通文件 + link count 恰好 1 + 在单文件/累计字节限内
5. 读时再执行一次限额
6. 只拷验证过的字节数，再 `fstat`，变了就拒
7. 目标侧同样从 artifacts-root fd 逐级 no-follow，已存在的组件必须是真目录
8. leaf 独占创建不跟链接，验证 link count=1，从已验证 fd 拷
9. 非 POSIX 用等效 race-safe API
10. **绝不递归拷贝/glob scratch、不把归档解到 artifacts、不提升符号链接/FIFO/socket/设备/目录/硬链接/变化中的文件/超限文件**
11. 任一检查不可用 → 丢弃该条；若是决定性证据，保留 `needs_validation` 并写清 blocker

## 八、沙箱边界

**允许**：离线构建（依赖已在本机）、隔离 loopback 进程 + dummy 状态、单测/集成测试、小 fixture、sanitizer、有界 fuzz/回归、确定性并发检查、本地浏览器/模拟器 + dummy 账号、渲染清单与策略评估 + dummy 身份、mock 外部/付费调用。

**禁止**：真实/已部署流量、非本次启动的服务、联网装依赖、真实账号凭据、生产数据、共享队列/云资源/runner/registry/签名发布服务、发布、压测/饱和/刷成本、超过最小 dummy 边界结果后的任何动作。

沙箱必须：无外网、空环境（白名单显式填充）+ scratch 本地 HOME/临时/缓存、目标只读 + 只能写 scratch、显式低 CPU/内存/进程/文件大小/磁盘/墙钟限额。

**任何一条控制做不到 → 不跑目标代码**，报 `needs_validation` + 安全验证计划。

## 九、校验器

```bash
node scripts/validate-findings.cjs <output-dir>/findings.json
node scripts/validate-coverage-ledger.cjs <output-dir>/coverage-ledger.json
```
限：5 MiB / 1000 条 finding / 64 层嵌套，错误输出最多 100 条。**校验器过只证明格式与台账一致，不证明 finding 为真。**

## 十、领域文档（references/）

| 文件 | 覆盖 |
|---|---|
| `RECONNAISSANCE.md` 16K | 覆盖单元的稳定定义 |
| `HUNTING.md` 22K | 猎杀方法、candidate gate、critic 波 |
| `VALIDATION-AND-REPORTING.md` 18K | P3-P6 全文、三态契约、报告模板 |
| `ATTACK-CLASSES.md` 16K | 攻击类别表 |
| `WEB-PROTOCOL-AND-AUTH.md` 12K | Web/协议/认证 |
| `AI-AND-LLM.md` 11K | AI/LLM 面（配 `llm-redteam-deepteam`） |
| `MEMORY-SAFETY-AND-BINARY.md` 11K | 内存安全/二进制 |
| `CLIENT-SIDE.md` 8.6K | 客户端 |
| `CLOUD-AND-DEPLOYMENT.md` 8.3K | 云与部署 |
| `DATA-ISOLATION-AND-LIFECYCLE.md` 7.8K | 数据隔离/生命周期 |
| `PROTOCOLS-RPC-AND-MESSAGING.md` 7.5K | RPC/消息 |
| `RESOURCE-EXHAUSTION-AND-AVAILABILITY.md` 7.5K | 资源耗尽/可用性 |
| `SUPPLY-CHAIN-AND-RELEASE.md` 7.3K | 供应链/发布 |
| `DESKTOP-MOBILE-AND-LOCAL-IPC.md` 8.7K | 桌面/移动/本地 IPC |
| `report-schema.json` 14K | findings.json 顶层契约 |

## 十一、与本库其他卡的分工

| 卡 | 管什么 |
|---|---|
| **本卡** | 整个审计运行的覆盖完整性、finding 状态机、证据提升安全 |
| `pentest-finding-verification` | 单条 finding 的六门验证 |
| `triage-validation` | 写报告前的 7 问校验 |
| `zero-write-endpoint-proofing` | 零写入三档取证 |
| `data-ledger-integrity` | PII 台账计数与合并 |

实战用法：要交正式代码审计报告、要被追问"你确定覆盖全了吗"、要给甲方证明"每条 finding 都独立验证过" → 用这套。打站不需要。

## 附件
`references/` 16 件（11 领域文档 + HUNTING/VALIDATION/RECON/ATTACK-CLASSES + schema + 仓库 README）
`scripts/` 4 件（2 个校验器 + 2 个自测）
本地全量：`/root/j4ck_absorb/repos/security-audit-skill/`

---

## 脚本清单

本卡自带 4 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `validate-coverage-ledger.cjs` |  |
| `validate-coverage-ledger.test.cjs` |  |
| `validate-findings.cjs` |  |
| `validate-findings.test.cjs` |  |

```bash
cd /root/.hermes/skills/security/security-audit-method/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
