---
name: cbh-engine-architecture
aliases: ["想搭个自动化扫描引擎", "扫描加技能路由怎么设计", "覆盖率闸怎么卡", "自动化渗透引擎怎么分层"]
description: "Use when 建渗透自动化引擎：确定性扫描+技能路由+覆盖率闸。"
tags: [engine, automation, skill-routing, coverage-gate, deterministic, cbh, claude-bughunter, 引擎, 编排, 映射表, curl-probe, closure, 覆盖率, scope, 自动化渗透]
---

# CBH Engine 架构：确定性扫描 + 技能路由 + 覆盖率闸

来源：`elementalsouls/Claude-BugHunter` 的 `engine/`（3,215 行，2026-11-20 仍在更新）。

**核心反直觉结论（`eval/` 实测）**：把 83 个 skill 加载给 agent，**benchable 任务上的能力增益 ≈ 0**，代价是每个 agent 烧 12–15k token。真正的杠杆不在卡多，在于把模型的原始能力包成**安全的、确定性的、技能路由的、operator-in-the-loop 的引擎**。

## 设计五律

```
1. deterministic-first  广度（侦察/参数发现/密钥扫描/指纹/分类）= 纯 Python，$0，不烧 LLM
2. map-first           默认跑到 arsenal map 就停，交给人
3. show every stage    每阶段实时打日志，永远知道该聚焦哪
4. curl-first          主动测试用 curl；Burp MCP 只在 OOB/blind/fuzz 时开
5. safe by construction scope 是确定性 allowlist；agent 默认 read-only
```

```
    DEFAULT（确定性，$0，无 agent）              │  OPT-IN（--hunt）
 recon → rank → map ────────────────────────▶ │  hunt → validate → report
   │       │       └ surface → 技能库 +         │   │         └ 对抗式验证（read-only）
   │       │         curl-first 探针            │   └ 每个 (url,param,class) 一个 curl-first agent
   │       └ 类权重排序（secret 加权）           │
   └ 服务/技术 + JS 端点 + JS 密钥 + 全部参数（gau + katana），分类
```

## 三张映射表（可直接抄）

完整数据 → `references/cbh_maps.json`（47 类 / 20 栈 / 47 条 curl，三者完全对齐）

**① `CLASS_SKILL` — 47 个攻击类 → 该开哪张卡**
```python
"sqli": ["hunt-sqli"], "xss": ["hunt-xss", "hunt-dom"],
"auth-bypass": ["hunt-auth-bypass", "hunt-session"],
"ato": ["hunt-ato", "hunt-forgot-password"],
"info-leak": ["hunt-source-leak", "hunt-api-misconfig"],
"shadow-api": ["hunt-shadow-api", "hunt-source-leak"],
"exceptional-conditions": ["hunt-exceptional-conditions", "hunt-source-leak"],
```
**关键设计**：一个类可跨多张卡（`xss → hunt-xss + hunt-dom`）；`hunt-dispatch` 是内部 loader，故意不列（它自己不分派任何类）。

**② `TECH_SKILL` — 20 个技术栈 → 栈专卡**
```python
"next.js": ["hunt-nextjs"], "wordpress": ["hunt-sqli", "hunt-idor"],
"jenkins": ["hunt-cicd"], "teamcity": ["hunt-cicd"], "argo": ["hunt-cicd"],
"kubernetes": ["hunt-k8s"], "docker": ["hunt-k8s"],
```
**注意 wordpress 映射到 sqli+idor 而不是 ``hunt-wordpress``** —— 因为 WP 的高频实战就是这两类。

**③ `CLASS_PROBE` — 47 条 curl-first 首探针**

每条 60–160 字符，拿到 `(url, class)` 立刻能发。几个高价值的：

```bash
# CORS —— 必须 GET（不是 HEAD），且看 Allow-Credentials 是否 true
curl -sD - -o /dev/null "{u}" -H 'Origin: https://evil.example'

# 反序列化 —— 先找这些指纹再决定打不打
curl -s "{u}"   # rO0AB(Java) / O:8:(PHP) / gAS(pickle) / __VIEWSTATE

# HTTP 走私 —— 双头探测，确认要 Burp HTTP Request Smuggler
curl -s --http1.1 "{u}" -H 'Transfer-Encoding: chunked' -H 'Content-Length: 6'

# LDAP 注入
curl -s "{ur}*)(objectClass=*"

# 上传 —— 传完必须回取：
curl -s -X POST "{u}" -F 'file=@probe.jpg;type=image/jpeg'   # 回取看 .php/.svg 是否还活着
```

`{u}` = URL（FUZZ 已换成 1）；`{ur}` = 注入前缀（值之前的部分）。

## 覆盖率闸（`closure.py`，最有价值的一段）

**设计哲学原文**：
> A report that lists only findings silently implies everything else was checked and clean,
> which is the most dangerous default a pentest deliverable can have.

```python
# 只有这五个算“已覆盖”
COVERED   = {"clean", "finding", "not_applicable", "out_of_scope"}
# BLOCKED 故意不在里面 —— 它是 gap，gap 必须变成 caveat 写进报告
VERDICTS  = COVERED | {"blocked"}

def expected_coverage(state):
    """每个 (host, vuln_class) 都欠一个判决"""
    return {(_host(s["url"]), s.get("vuln_class", "")) for s in state.get("surface", [])
            if s.get("vuln_class")}

# CLOSE CLEAN  = 每个发现的 (URL, param, class) 都有 verdict
# 否则          = MARKED，gaps 作为 caveats 出货
# coverage_complete 是 HARD gate（一 host 被 geo-block 就永不 clean）
```

**`_host()` 必须容忍无 scheme 的输入** —— 记录器和期望集必须对 host 归一化达成一致，否则已覆盖的会静默读成从未测试。

## `scope.py` — 默认拒绝的 allowlist（213 行）

```python
# apex / wildcard / CIDR / regex 四类规则；deny-wins；default-deny
# 侦察和 hunt 双重强制
# 确定性 scope-audit：每个 confirmed finding 的 PoC 里扫越界 host，命中就标 ⚠
```

**规矩**：agent 只准打 in-scope host，**哪怕为了证明漏洞也不准碰第三方**。`--allow-intrusive` 默认 OFF（read-only），开了才允许改状态的 PoC。

## 状态机（`state.py`，161 行）

```
state.json          进度
arsenal.md          默认交付物：每行 endpoint/param → class → 该开哪张卡 → 现成 curl
evidence/           原始输出
engine.log          逐阶段日志
report.md           报告
```

`arsenal.md` 单行样例：
```
map:   redirect_to   https://t/wp-login.php?redirect_to=FUZZ   ssrf→hunt-ssrf  lfi→hunt-lfi  open-redirect→hunt-open-redirect
```

## 搬进本库的做法

本库的 `run_engagement.py`（339 行）有环 01–12，但**缺 CBH 的三块**：

| 缺什么 | 补什么 |
|---|---|
| 环 03 endpoints=0 | 双源参数发现：`gau`（被动历史）+ `katana`（主动爬取），去噪后按 class 分类 |
| 环 04 只有 tech→卡 | 加 `CLASS_SKILL`，按 `(param, class)` → 卡 + `CLASS_PROBE` 首探针 |
| 无覆盖率闸 | 搬 `closure.py` 五 verdict，`blocked` 不进 covered |
| 无 scope 强制 | 搬 `scope.py` 默认拒绝 allowlist |

## 相关卡

- `run_engagement.py` 的实现说明 → `engagement-dag-dryrun`
- 覆盖率合同 → `engagement-coverage-contract`
- 报告交付闸 → `agent-evidence-gate`
- 数据 → `references/cbh_maps.json`
