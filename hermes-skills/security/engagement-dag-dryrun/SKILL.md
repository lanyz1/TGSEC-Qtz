---
name: engagement-dag-dryrun
aliases: ["重复的活怎么固化成流程", "作业能不能先空跑一遍", "把打法编成流程跑", "流程怎么变成可校验的"]
description: "Use when 把重复作业固化成可校验 DAG + dry-run。"
tags: [dag, dry-run, workflow, flow, sop, engagement-state, 作战进度, 打到第几环, 下一步, 断点续跑, 续跑, 状态机, 闭环, 渗透闭环, 编排, 进度, 案卷]
---

# 作业流 DAG 与 dry-run（把流程从文字变成可校验的图）

借鉴 ShengRenHacker/CyberStrikeAI 的 workflow 引擎（`internal/workflow/` + `docs/zh-CN/workflow-graph.md`）：
节点化 → 保存时严格校验 → dry-run 预演 → 高危自动插审批 → 断点续跑。

## 为什么要（我们的痛点）
1073 张卡解决了「怎么做」，但「一场作业按什么顺序做、哪步没做」散在文字/脑子里；
长时无人值守、接手别人案卷、多目标并行时必然漏步。把 SOP 固化成图，漏洞一览无遗。

## 定义格式（落 `<案卷>/flow.json`）

```json
{"id":"first-day-recon","nodes":[
  {"id":"s",    "type":"start"},
  {"id":"recon","type":"tool",  "tool":"httpx",  "in":["s"], "out":["assets"]},
  {"id":"class","type":"agent", "agent":"recon-classifier", "in":["assets"]},
  {"id":"gate", "type":"condition","expr":"high_risk_port_found", "in":["class"]},
  {"id":"hitl", "type":"hitl", "approver":"user", "in":["gate"]},
  {"id":"out",  "type":"output","template":"首日侦察小结", "in":["hitl","class"]}
]}
```

节点类型：`start / tool / agent / condition / hitl / output / end`。

## 硬校验（保存/开跑前必过，缺一不可）
1. ≥ 1 个 `start` **且** ≥ 1 个 `output|end`；
2. `start` 无入边；`output|end` 无出边；
3. **无环**（拓扑排序能跑通）；
4. `tool` 节点必须有 `tool` 名，`agent` 节点必须指名角色/卡；否则拒绝（它的原设计：未匹配到工具就降级并在 audit 里提示缺字段）；
5. 产物不丢：每个节点的输出必须有下游消费，或显式标记为 sink；
6. **高危语义节点后面必须紧跟 `hitl`**：执行/删除/封禁/爆破/资金/停机类，否则拒绝保存。

## dry-run 纪律
- 预演**只走数据流**：不真跑工具/Agent/审批，只打印「将要执行什么 + 缺哪些字段」。
- **试运行通过 ≠ 可以真跑**：真实开跑仍需授权闸 + 用户确认（尤其爆破/资金面）。
- 用自然语言生成草稿后必须人工改——生成器只给骨架，别拿去当 SOP 执行。

## 与已有卡配合
- 节点执行记录落到事实黑板：`python3 tools/ops/case_facts.py add <案卷> --key flow.recon --claim "httpx 跑完 43 资产" --evidence "p1_body_httpx.txt(41KB)"`。
- **断点续跑**：flow 里为每个节点记 `status`，重启后从**第一个未完成节点**继续；禁止整场重跑（重复投入是明确禁忌）。
- 组织面：跳过 `0day/` 这种长时挂单节点，避免整场卡死。

## 最小可用（5 分钟）
不用引擎也能用：把 SOP 写成上面格式的 JSON → 人肉跑第 1–6 条校验 → 写清楚 `flow.json` 并存进案卷 →
每完成一节点往事实黑板敲一条 fact。

---

## 已实现：13 环作战状态机（`engagement_state.py`）

上面的 DAG 是理论骨架；**2026-11-21 已落地成可执行状态机**，解决「打到第几环、下一步干嘛、中断怎么接」：

```bash
S=/root/.hermes/arsenal/engagement_state.py

python3 $S init <target>                       # 开案卷，环 01 自动置完成
python3 $S find <target> '{"ports":"22,80,443"}'   # 记一条发现（JSON 自由字段）
python3 $S done <target> <环号>                 # 标记环节完成
python3 $S status <target>                      # 看 12 环进度 + NEXT 建议 + 最近 5 条发现
python3 $S next  <target>                       # 只出下一步
python3 $S close <target>                       # 收网
```

**12 环定义与自动判据**（`have:` 检查 rings.data 或 findings 里的键）：

```
01 目标接入      have:target       →  02
02 侦察/指纹     have:ports|tech   →  03, 05
03 攻击面映射    have:endpoints    →  04, 05
04 打法检索      have:cards        →  06
05 PoC 定位      have:pocs         →  06
06 前置条件核对  have:precond      →  07
07 执行探针      have:probes       →  08, 09
08 利用链拼接    have:chain        →  10
09 后渗透        have:foothold     →  10, 11
10 数据收割      have:data          →  11, 12
11 取证/证据闸   have:evidence      →  12
12 报告/收网     have:report        →  （收网）
```

状态文件 `/root/.hermes/arsenal/state/<target>.json`，**中断后重跑 `status` 就从第一个未完成环接上**，不需要回忆。

### 实测边界（2026-11-21 全环路演练）

`/root/closure_audit.py` 13 环体检结果：**10 自动 / 2 需人工判断 / 1 缺（已补）**

```
A(自动)  01 目标接入 / 02 侦察 / 03 面映射 / 04 检索 / 05 PoC / 07 探针 / 09 后渗透 / 10 收割 / 11 取证 / 12 报告
M(人工)  06 前置条件核对（版本区间/触发面成不成立）
         08 利用链拼接（低危怎么拼成严重链）
X → 已补 13 全链路编排（engagement_state.py，本次落地）
```

**06 和 08 必须人判断，不要自动化**——这两环自动化就是假阳性工厂。状态机只负责「记住到哪了 + 给候选」，不替人下结论。

### 与人工判断的接口
```bash
python3 $S status <target>     # 输出 NEXT + 对应卡名，人看完再决定跑不跑
```

配套：`case_ledger.py`（案卷）/ `evidence_gate.py`（证据闸）/ `case_report.py`（报告）——
状态机管进度，这三个管交付物，不要混用。

---

## 一条命令跑完 10 个自动环：`run_engagement.py`

状态机管「记住到哪」，`run_engagement.py` 直接「把能自动的环真跑一遍」：

```bash
python3 /root/.hermes/arsenal/run_engagement.py <target>            # 全流程（nmap -p-）
python3 /root/.hermes/arsenal/run_engagement.py <target> --fast     # top200 端口，先看结果
python3 /root/.hermes/arsenal/run_engagement.py <target> --resume   # 断点接上
```

**真跑的环**（每一步都落原始输出到 `state/<target>/evidence/`）：

```
01 nmap -Pn -T4 --min-rate 1500 --open -oG      → nmap.gnmap
02 httpx -silent -tech-detect -title -status-code → httpx.txt（无真 httpx 自动回退 curl+Server 头）
03 curl 首页/robots/sitemap/security.txt + JS bundle 抽端点 → endpoints.json
04 skill_find <tech> → 命中卡名 → cards.json
05 vuln_find <tech> → POC/CARD 计数 → vuln_find.txt
11 全部证据 md5 建索引 → evidence_index.json
12 生成 REPORT.md（侦察事实+命中卡+人工待办+证据清单）
```

**不自动发的环**（输出 `evidence/handoff_todo.md` 等人）：

```
06 前置条件核对   07 执行探针   08 链拼接
09/10 后渗透/收割 —— 无 chain 自动 SKIP
```

### 实测（2026-11-21，target=154.219.127.155 --fast）

```
ports=22,80,111,631  tech=Nginx:1.24.0,Ubuntu  http=200  title=Welcome to nginx!
cards=['nginx-ui-preauth-takeover','nginx-misconfig','nginx-rift-cve-2026-42945']
pocs=8  evidence=12 files  REPORT.md 1817 B
```

### 两个真实坑（已修，别再踩）

1. **`httpx` 名字冲突**：`/usr/local/bin/httpx`、venv 里全是 Python httpx 库，跑 `-silent` 直接报
   `No such option '-s'`。真 ProjectDiscovery httpx 要 `go install github.com/projectdiscovery/httpx/cmd/httpx@latest`，
   落地在 `/root/go/bin/httpx`。**而且它不接位置参数 URL，必须 stdin 喂**：
   `printf "%s\n" http://x | /root/go/bin/httpx -silent -tech-detect`。
2. **`skill_find` 分词不认冒号**：`Nginx:1.24.0,Ubuntu` 被切成单个 token `nginx:1.24.0`，库里不存在 → 退化成
   idf 兜底，返回库里最泛的无关卡（`offensive-basic-exploitation` 之类）。2026-11-21 已修 `terms_of()` 分割符
   加 `:：=@()（）[]{}<>"'`，修后 `Apache/2.4.52 (Ubuntu)` / `PHP/8.1.2` 都能正确落到产品卡。
   **任何带版本号的指纹检索都受此影响，这是全库级 bug，不是个案。**
