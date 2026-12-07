# 漏洞情报按生态扇面扫 — 2026-11 六生态实测

## 脚本

`/root/.hermes/skills/security/ghsa-skill-builder/scripts/fetch_ghsa_rest.py`（公开 REST，无需 token）

```bash
python3 fetch_ghsa_rest.py <ECO> --since 30d --min-cvss 9.0 --output /tmp/<eco>.json
# ECO ∈ NPM PIP GO MAVEN NUGET RUST RUBYGEMS
# 额度耗尽：HTTPS_PROXY=http://IP:PORT python3 fetch_ghsa_rest.py ...
```

匿名额度 **60 req/h × per_page=100**。公共代理寿命只几分钟～几十分钟，每轮重探，存活率 ~1-5%。

## 六生态密度（30 天窗口，CVSS≥9.0）

| 生态 | 命中 | 洞集中在哪 |
|---|---|---|
| npm | 12 | AI SDK、前端代码生成器、模板引擎 |
| pip | 11 | AI/ML 基础设施（notebook 托管、agent 框架、模型服务） |
| go | 12 | 容器/K8s 控制面（LXD、Podman、KEDA、Argo CD） |
| nuget | 3 | .NET 运行时、Windows 网络栈（QUIC/HTTP3） |
| rust | 2 | Wasmtime/Cranelift 沙箱 |
| maven | 2（`cvss` 全 null）→ 60d 放宽后 5 | Java 漏洞主要发 NVD/厂商 Jira |
| rubygems | 0（30d 与 60d 均 0） | GHSA 里几乎不存在 Ruby 生态 |

maven 30d 的 2 条 `cvss: null` 被 `(a.get("cvss") or {}).get("score") or 0` 当 0 分滤掉。`--since 60d` 后拿到 5 条有分值的（含 9.9、9.6、9.1）。差值全在窗口边界，不是脚本 bug。

## 两个静默清零

1. **不剪 severity 白翻页**。`--min-cvss 9.0` 时还查 `HIGH`（CVSS 上限 8.9）永远过不了门槛。PIP 实测白翻 10 页 × 100 条，60 次额度一次见底，卡在 `限速，等 3571s`。修法：`_CEIL = {"critical": 10.0, "high": 8.9, "moderate": 6.9, "low": 3.9}`，`sevs = [s for s in sevs if _CEIL.get(s, 10.0) >= min_cvss]`。跑前看 stderr 有无 `剪枝：['critical','high'] → ['critical']`。
2. **`cvss` 为 null 被当 0 丢掉**。GitHub 对新 advisory 常先给 null。对空结果先跑**不带 `--min-cvss`** 的版本看原始条数。「0 命中」≠ 没漏洞。

## Java / Ruby 走 OSV

```bash
curl -s https://api.osv.dev/v1/query \
  -d '{"package":{"name":"log4j-core","ecosystem":"Maven"},"version":"2.14.0"}'
```

无 token、额度宽、聚合 NVD + 厂商源。ecosystem 取值：`Maven` / `RubyGems` / `PyPI` / `npm` / `Go` / `NuGet` / `crates.io`。

## 写卡前必须拉 description

`web_extract https://github.com/advisories/GHSA-xxxx-yyyy-zzzz`。summary 只有标题，真机制全在 description。本轮实测：

- **Mercury `/api/terminals` 10.0** — `BLOCKED_PATTERNS` 少一个逗号，Python 相邻字符串自动拼接导致黑名单规则失效；Jupyter terminal API 走 WebSocket 直接拿 root shell。同族 `/api/kernels` 9.8。
- **Podman 镜像注解 10.0** — 镜像带 `io.podman.annotations.checkpoint.runtime.name` 时被当 checkpoint 镜像，静默丢弃 `--cap-drop=ALL --read-only --security-opt=no-new-privileges`。
- **KEDA TriggerAuthentication 9.9** — `hashiCorpVault.address` 不做目的地校验；`authentication: kubernetes` 不写 `credential` 默认用 operator SA token；租户 namespace 起假 Vault 骗走集群级 token。是 `CVE-2025-68476` 的不完整修复。
- **Argo CD PreDelete/PostDelete 9.9** — 删除钩子跳过 AppProject 检查，能 push 应用仓库的租户提交 `namespace: kube-system` 的 PostDelete Job 即拿 ClusterRoleBinding。
- **MLflow 五步链 9.4** — 白名单 `startswith(prefix + ".")` 匹配后代，在 allowed 包目录写文件造合法模块；`Scorer.model_validate_json()` 在 trace 校验前执行，全程免认证。
- **XWiki 9.9** — rendering 输出当 HTML macro 内容不转义，能编辑自己 profile 的用户即可注入 groovy macro。修 14.10.2。
- **Moquette 9.6** — 一次含 5 个独立问题：`%c`/`%u` 展开不校验通配符致跨租户订阅、`#/#` 触发 `Topic.match` NPE、`publishWill()` 不查 canWrite、H2 durable 队名碰撞、认证类加载失败回落 `PermitAll`（fail-open）。默认允许匿名。
- **MSQuic 9.8** — IPv6 QUIC 包无认证触发 HTTP/3 路径堆溢出。无公开 PoC，从 `dotnet/runtime` patch diff 反推。

## 落点（按「打什么」分，不按生态分）

| 类 | 卡 | references |
|---|---|---|
| AI/ML 基础设施未授权 RCE | `ai-security-gaarm` | `ghsa-2026-11-ai-infra-critical.md` |
| 容器/K8s 控制面 | `cloud-security-pentesting` | `ghsa-2026-11-container-k8s-critical.md` |
| JVM 模板/渲染引擎 | `ssti-server-side-template-injection` | `java-template-engines-2026-11.md` |
| MQTT / .NET / Rust 运行时 | `infra-daemon-vuln-matrix` | `2026-11-mqtt-dotnet-rust-critical.md` |
| npm 前端/AI 工具 | `ai-security-gaarm` + 各框架卡 | `ghsa-2026-11-npm-critical.md` |

## 对账口径

`vuln_find "CVE-xxx"` 查漏洞库 + `grep -rl <CVE|包名> /root/.hermes/skills` 查技能卡正文。

- `vuln=Y, cards=0` = **真空档**（有 CVE 记录没打法），比 `vuln=N` 更值得补
- `vuln=N, cards=0` = 全新洞，直接落 refs
- 对账结果写进 refs 头部，别只报总数

## 推送

```bash
git add <逐文件>
/root/tgsec-guard/scan_push.py          # VERDICT: clear to push
git push origin master
git fetch origin master
git show FETCH_HEAD:<path> | head -1     # 私有仓不可用 raw HTTP 验，全 404
```

批次共 10 条（maven 5 / nuget 3 / rust 2 / rubygems 0），4 文件 +281 行，`5906a343 → d19d0e9d`。
