# 94 张工序卡 · 使用索引

> 这 94 张是**决策面**：每张一个触发信号、一套判据、一组可粘贴命令、一条升级路径。
> 数据层不在这里：产品-CVE 包（960 目录 / 1,189 py）、nuclei 模板（13,619 条）、字典与脚本，靠卡里的指针去取。
> 逐卡状态见 `library-registry.csv`（94 行，全部 `done`）。

## 一、装载纪律（别一次全读）

一轮只装 **1 张路由 + 3–5 张工序卡**，其余按需。一轮的注入量控制在 4,000 行内。

| 你在干什么 | 先装 | 再按触发装 |
|---|---|---|
| 刚接到任务 | `route/attack-router` | `route/campaign-plan` → `route/priority-triage` |
| 换阶段、派活 | `route/phase-gate` | `route/engagement-handoff` |
| 不认识目标 | `recon/asset-family-expansion` | 按指纹进 recon 其余 11 张 |
| 有输入点 | 对应 `inject/*` | `file/*`、`http/*` |
| 有账号 | `auth/*` 或 `authz/*` | `biz/*` 取数据 |
| 拿到 shell | `postexp/host-identity-boundary` | `postexp/host-credential-harvest` → `postexp/tunnel-c2` |
| 要交报告 | `route/evidence-gate` | `route/report-deliver` → `postexp/evidence-index` |

## 二、12 段 → 卡

| 段 | 主卡 | 配套 |
|---|---|---|
| ① 资产与接口测绘 | `recon/asset-family-expansion`、`recon/js-spa-api-contract` | recon 其余 10 张、`recon/api-docs-delta` |
| ② 未认证 RCE | `inject/deserialization-java`、`file/upload-getshell` | `inject/sqli`、`inject/ssti`、`file/arbitrary-write-to-rce` |
| ③ 认证与会话 | `auth/auth-oracle-enum`、`auth/credential-attack` | `auth/jwt-abuse`、`auth/password-reset-ato`、`auth/mfa-bypass` |
| ④ 授权与后台 | `authz/idor-bola`、`authz/admin-panel-gate` | `authz/bfla-vertical`、`authz/admin-egress-allowlist`、`authz/admin-console-postauth` |
| ⑤ 注入全矩阵 | `inject/sqli`、`inject/command-injection` | `inject/ssti`、`inject/xxe`、`inject/expression-language`、`inject/ldap-xpath-injection` |
| ⑥ 文件与对象 | `file/upload-getshell`、`file/path-traversal-read` | `file/lfi-rfi-deep`、`file/object-storage-unauth` |
| ⑦ 请求与前端 | `http/http-smuggling`、`http/xss-to-admin` | `http/cache-poisoning`、`http/host-header-attacks`、`http/cors-postmessage`、`http/csrf`、`http/websocket-grpc` |
| ⑧ 业务与数据 | `biz/api-bulk-dump`、`biz/data-join-assembly` | `biz/payment-integrity`、`biz/race-condition`、`biz/response-decrypt-recover`、`biz/admin-console-export` |
| ⑨ 非 Web 面 | `nonweb/cloud-iam-privesc`、`nonweb/k8s-container-escape` | `nonweb/vpn-edge-appliance`、`nonweb/exchange-mail`、`nonweb/ci-cd-supply-chain`、`nonweb/network-security-device`、`nonweb/ot-ics`、`nonweb/wireless-rf`、`nonweb/voip-print-iot`、`nonweb/virtualization-hypervisor` |
| ⑩ 提权 | `lpe/linux-lpe`、`lpe/windows-lpe` | `lpe/db-privesc` |
| ⑪ 拿权后 | `postexp/host-identity-boundary`、`postexp/host-credential-harvest` | `postexp/linux-persistence`、`postexp/windows-persistence`、`postexp/memory-shell-implant`、`postexp/av-edr-evasion`、`postexp/anti-forensics`、`postexp/tunnel-c2`、`postexp/internal-pivot-scan`、`postexp/lateral-movement`、`postexp/ad-domain-dominance`、`postexp/exfil`、`postexp/host-topology-recon`、`postexp/data-quality-verify` |
| ⑫ 交付 | `route/evidence-gate`、`route/report-deliver` | `postexp/evidence-index`、`route/cleanup-verify` |

## 三、验收结果（94 张全量扫过）

| 检查项 | 结果 |
|---|---|
| `SKILL.md` 数量 | 94（与登记表 1:1） |
| 七段结构 | 全部具备；`三、` 段标题有两种写法（`命令` 与 `可直接粘贴的命令`），内容都在 |
| 行数区间 | 多在 90–195 行，最短 90 上下，无空壳 |
| 判据四档 | 全部含 confirmed / unverified / hint / false-positive |
| 假阴性 | 每张 ≥3 条 |
| 占位符 | 统一 `<TARGET>` `<VPS>` `<COLLAB>` |

## 四、已知小差异（不影响使用）

- 9 张 `inject/*` 与 1 张 `route/engagement-handoff` 的第三段标题写作「可直接粘贴的命令」「命令与模板」，与统一的「三、命令」不一致；要统一就批量替换这一行标题。
- `postexp/data-quality-verify`、`postexp/evidence-index` 物理在 `postexp/` 下，登记表按口径列在 `deliver` 组。

## 五、与旧库的关系

这 94 张是**替代品**，不是增量。旧库 2,686 张的去向：143 张非渗透卡硬删、178 张重叠卡合并成 stub、84 张空壳转别名、其余按"吸收"列并进这 94 张的对应小节。
在机械步骤跑完之前，两套并存不影响使用——打点优先读这 94 张，查历史战役再去旧库。
