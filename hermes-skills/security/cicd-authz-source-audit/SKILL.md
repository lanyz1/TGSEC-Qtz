---
name: cicd-authz-source-audit
aliases: ["CI流水线源码怎么审", "Operator鉴权有洞吗", "Web鉴权代码白盒看", "Operator权限能绕过"]
description: "Use when 白盒审 CI/CD、K8s Operator、Web 鉴权源码。"
---

# CI/CD 与 K8s Operator 鉴权审计（源码级）

源：`Zy0t1/auth-scan-skills`（2026-11）。方法基于 **86 条 CI/CD 鉴权 CVE 的三维度拆解 + 139 条鉴权相关 CWE（v4.20）精确落点**。

适用：拿到源码（Java/Go/Python 不限）要审鉴权面。不替代黑盒 BOLA 测试（那用 `api-authorization-and-bola`），也不管通用注入。

## 1. 心智模型：一切都在信任域交界处

CI/CD 本质是跨越多个信任域的流水线，鉴权漏洞几乎都出在交界：

```
外部贡献者 --PR--> 仓库 --Webhook--> CI 引擎 --RPC--> Agent/Runner --产物--> 部署引擎 --> 集群
  (不可信)        (半可信)          (可信)          (半可信)                     (高特权)
```

Web 应用同理：`外部请求 → 网关 → 认证过滤器 → 业务逻辑 → 数据层`，每层之间是边界。

K8s Operator 是第二条高特权链，也是**混淆副手（Confused Deputy, CWE-441）高发区**：

```
用户 CR --> API Server（认证+RBAC）--> Operator（高特权 SA 调谐）--> 集群资源/Secret
 (低权限)       (守门人，但只看 RBAC)      (拿用户数据当可信输入)            (高特权)
```

Operator 自己拿高权限 SA，却用**低权限用户提交的 CR 字段**去调下游 API —— RBAC 放行了 CR 创建，但没人校验 CR 内容里的"目标"是不是该用户能碰的。这是本类漏洞的核心形状。

## 2. 五个入口台账（Recon 阶段必产）

审任何鉴权代码前先把入口列成表，没有台账的审计必漏：

| 入口类 | 去哪找 | 记什么 |
|---|---|---|
| HTTP 路由 | `@RequestMapping`/`gin.GET`/`@app.route`/`router.add` | 路径、方法、中间件链、**鉴权注解在不在** |
| Webhook 接收 | `/hook`、`/webhook`、`/callback` | 有没有验签、验签用谁的密钥、是否可绕过 |
| RPC/内部 API | gRPC `service`、`@FeignClient`、Dubbo `@Reference` | 是否假设"内网即可信" |
| K8s 扩展点 | CRD `spec`、admission webhook、controller `Reconcile` | CR 字段流向、SA 权限 |
| 文件/定时 | 上传目录、`@Scheduled`、cron | 文件名/路径是否参与鉴权判断 |

**关键判据**：每个入口必须能回答"谁认证、谁授权、在哪一行代码"。答不出的那一行就是漏洞候选。

## 3. 检查类（A–F）

参考实现把检查分六类，其中 **F 类只在项目含 K8s Operator/Controller 时启用**：

- **A 认证绕过**：过滤器顺序、`permitAll()` 滥用、路径匹配大小写/尾斜杠/编码差异、`/actuator` 漏放
- **B 越权（IDOR/RBAC）**：资源 ID 是否绑定当前主体、`@PreAuthorize` 的 SpEL 是否可绕、角色继承漏洞
- **C 凭据与密钥泄露**：硬编码、日志打印、`toString()` 带 token、错误页回显
- **D 会话管理**：JWT 签名校验缺失、`kid` 注入、会话固定、注销不失效
- **E CSRF / 来源校验**：`Origin`/`Referer` 校验可空、`SameSite` 缺失、JSON 接口不做 CSRF
- **F 混淆副手（CWE-441）**：CR 目标域校验、RBAC 收敛、admission webhook 缺陷、Operator 的 SA 权限过宽

详细 grep 信号、CWE 映射、CVE 模式库按阶段按需加载（渐进式披露，不要全量拉）：
`references/code-signals.md`（Recon/Scan）、`check-*.md` + `references/cwe-map.md`（Triage/Finding）、`references/cve-patterns.md`、`references/agent-playbook.md`、`references/report-template.md`。

## 4. 五阶段编排（自己做也照这个顺序）

| 阶段 | 产出 | 纪律 |
|---|---|---|
| Recon | 信任域图 + 入口台账 + 优先审计路径 | 不读业务逻辑，先把面画全 |
| Scan | 带初判 CWE 的候选列表 | grep/规则集，不求精确 |
| Triage | 可信候选 + 最小证据 | **误报过滤在这里，不往后传** |
| Finding | 攻击链 + 结构化提交 | 每条要有"谁能利用+需要什么权限+影响哪层" |
| Verification | `confirmed` / `needs_validation` | 没有 PoC 不许写 confirmed |

## 5. 高价值 pattern（直接抄）

- **路径规范化差异**：`/admin/../user` 与守卫的匹配顺序不同 → 鉴权绕过。测尾斜杠、`%2e`、大小写、`;` 参数矩阵。
- **Webhook 验签**：密钥与代码同仓库（`config.yaml` 里一行）→ 任何看过源码的人都能伪造推送。
- **CR 目标域**：`spec.targetNamespace` 不校验 → Operator 用自己 SA 在别人命名空间建资源。
- **RBAC 收敛**：`ClusterRole` 里 `*/*` 配 `secrets:get` 是常见默认值。
- **Admission webhook**：`failurePolicy: Ignore` + 未认证端点 → 校验器整个失效。

## 6. 边界

这套是**源码级鉴权审计**。只有黑盒时：入口靠指纹和 JS 挖，越权靠双账号差分（`api-authz-idor-testing`），别拿这张卡硬套。
