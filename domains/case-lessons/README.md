# case-lessons — 实战案例蒸馏域

实战报告的**方法论层**归档。原文（含真实 PII 的报告正文、证据、截图、导出表）**不进 git**，
留在本机 `cases-archive/reports-20261122/`。这里只放可复用的：

- 攻击链结构（前置 → 动作 → 判据 → 产出）
- 判据表（什么读数代表什么层次）
- 规模口径（统计数字，不带自然人字段）
- 负结果 / false-positive / 口径勘误（比成功案例更值钱）

## 为什么不搬原文

| 原因 | 说明 |
|---|---|
| PII | 报告正文含真实姓名、手机号、证件号、银行卡、会员记录（单份可达 2 万+ 条） |
| 凭据 | 报告附录含口令哈希、token、SAS、密钥（即使打码，模式仍可复用攻击） |
| pre-push 闸 | 本仓 `.git/hooks/pre-push` 脱敏闸会拦 |
| 体积 | 单包 14MB，含 4 个 PDF/嵌套 zip/证据截图 |

## 目录约定

```
case-lessons/
  INDEX.md                    # 案例台账（目标类型 / 规模 / 核心链 / 对应技能卡）
  <case-slug>/DISTILLED.md    # 脱敏蒸馏：链 + 判据 + 数字 + 教训
```

每个 `DISTILLED.md` 的写法固定：**不写真实人名/手机/证件/账号/口令哈希**，规模用统计数字。
对应的可执行技能卡在技能库（`skill_view(name=...)`），这里只留案例侧证据。

## 与各 domain 内 `case-lessons/` 的区别

`domains/*/case-lessons/`（api-security、auth-security、web-attack、recon、llm-ai-security、gambling-pentest 下已有）
是**单域单案**的技术片段；本目录是**跨域整案**：一个案例涉及多域时，链结构、口径纪律、交付形态放这里，
具体手法仍指向对应 domain 与技能卡。两者不重复、不迁移。

## 关联技能卡

| 案例 | 技能卡 |
|---|---|
| obefe / Droppii | `api-probe-layer-triage`（E-1~E-5）、`api-authz-idor-testing`、`account-recovery-flow-mining` |
| 优盾 121 | `web-hash-direct-login`、`object-storage-takeover-mining`、`same-origin-upload-xss` |
| 酒店 PMS 九家族 | `hotel-pms-unauth-surface`、`signature-gate-bypass` |
| GPU fleet h13 | `gpu-hunter` |
| Tor 出口 | `tor-newnym-cookie-rotation`、`egress-proxy-pool` |
