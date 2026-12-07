# 仓库吸收状态盘点：实战记录 2026-11-21

对 `elementalsouls/Claude-BugHunter` + `stevendamianakis/autopi` 做「吸收了吗」核查时的完整过程。结论反直觉：前者 83 个 skill **早已全吸收**（三周前的另一轮），真正缺的是吸收后才新增的 `engine/` 层；后者零痕迹。

## 一、快速判定流程

```bash
# 0) 先查本地三库，不凭记忆
/usr/bin/python3 -c "
import sqlite3
c=sqlite3.connect('/root/.hermes/arsenal/repo.db')
print([r for r in c.execute(\"select name from sqlite_master where type='table'\")]) "
find /root -maxdepth 8 -iname '*<repo>*' 2>/dev/null | head
grep -ril '<owner>\|<repo>' /root/.hermes/skills --include=SKILL.md

# 1) clone 进沙箱，别写进 TGSEC 仓
mkdir -p /root/absorb2 && git clone --depth=1 <url> /root/absorb2/<name>

# 2) 看它多新、比本地卡新多少
git -C /root/absorb2/<name> log -1 --format='%ci %s'
stat -c '%y' /root/.hermes/skills/security/<card>/SKILL.md
```

## 二、逐单元计数（核心）

```python
# 83 个 skill 逐个查，只认 top1 == 单元名
import os, re, json, subprocess
SRC = '/root/absorb2/Claude-BugHunter/skills'
SF  = '/root/.hermes/arsenal/skill_find.py'
rows = []
for name in sorted(os.listdir(SRC)):
    p = os.path.join(SRC, name, 'SKILL.md')
    if not os.path.exists(p):
        continue
    txt = open(p, errors='replace').read()
    m = re.search(r'^description:\s*(.+)$', txt, re.M)
    title = re.search(r'^#\s+(.+)$', txt, re.M)
    q = name.replace('hunt-', '').replace('-', ' ') + ' ' + (title.group(1) if title else name)[:40]
    r = subprocess.run(['python3', SF, q, '--top', '2'], capture_output=True, text=True, timeout=45)
    hits = re.findall(r'^\s*\d+\.\s+\[[A-Z]\]\s+(\S+)\s+score=([\d.]+)', r.stdout, re.M)
    rows.append({'src': name, 'bytes': len(txt),
                 'top1': hits[0][0] if hits else '-',
                 'top1_score': float(hits[0][1]) if hits else 0})
json.dump(rows, open('/root/absorb2/cbh_overlap.json','w'), ensure_ascii=False, indent=1)
```

**分类只用严格相等，不用 score 阈值**：

```python
same  = [r for r in rows if r['top1'] == r['src']]
diff  = [r for r in rows if r['top1'] not in (r['src'], '-')]
none  = [r for r in rows if r['top1'] == '-']
```

实测：**83 总数 / 72 同名 / 11 异名 / 0 无命中**。

### 错误的第一版：`score > 400 即已覆盖`

第一版用 `score > 400` 当阈值，输出「79 已覆盖 / 4 待判 / 0 缺失」——把 `hunt-xss` 被 `admin-review-xss-trap`（1113 分）抢走也算成覆盖。**分数只反映词面重量，不反映语义**。重跑严格相等后才有 72/11/0 的真实分布。这类「阈值看起来合理」的统计错误会让整份台账失真。

## 三、11 个异名命中逐个判（全部已覆盖）

| 源 skill | 命中的卡 | 判定 |
|---|---|---|
| `hunt-rce` | `offensive-ssti` (900) | 由 `rce-encyclopedia` 承接 |
| `hunt-xss` | `admin-review-xss-trap` (1113) | 由 `xss-exploit` / `xss-session-harvest` 承接 |
| `hunt-ssrf` | `honeysql-transit-json-injection` (1042) | 由 `ssrf-server-side-request-forgery` / `internal-ssrf-pivot` 承接 |
| `hunt-sqli` | `geoserver-jsonarraycontains-sqli` (1070) | 由 `sqli-manual` / `sqli-sql-injection` 承接 |
| `hunt-idor` | `react-spa-tempuser-idor-otp-chain` (1260) | 由 `api-authz-idor-testing` 承接 |
| `hunt-csrf` | `csrf-cross-site-request-forgery` (1434) | 同名语义，已覆盖 |
| `hunt-subdomain` | `subdomain-enumeration` (1371) | 同名语义，已覆盖 |
| `hunt-cache-poison` | `web-cache-poisoning` (1898) | 同名语义，已覆盖 |
| `hunt-aspnet` | `aspnet-viewstate-hunt` (1370) | 同名语义，已覆盖 |
| `hunt-misc` | `hunt-api-misconfig` (1540) | 杂项，已覆盖 |
| `hunt-spa-api` | `wa-crawler-fastapi-pentest` (1711) | 由 `spa-api-discovery` 承接 |

**教训**：查 `hunt-xss` / `hunt-rce` / `hunt-sqli` / `hunt-ssrf` / `hunt-idor` 这五个词时，**本库永远先回专业卡不回通用卡**（`skill_find` 优先 idf 高的专卡）。查通用类是否已覆盖，要直接用卡名验证存在性：

```bash
for c in rce-encyclopedia xss-exploit sqli-manual api-authz-idor-testing \
         ssrf-server-side-request-forgery web-cache-poisoning \
         csrf-cross-site-request-forgery subdomain-enumeration aspnet-viewstate-hunt; do
  printf '%-40s ' "$c"
  [ -f "/root/.hermes/skills/security/$c/SKILL.md" ] && echo EXISTS || echo -
done
```

## 四、内容验真：description 对比

```bash
head -12 /root/.hermes/skills/security/hunt-xxe/SKILL.md
head -12 /root/absorb2/Claude-BugHunter/skills/hunt-xxe/SKILL.md
```

两边 `description:` 行**完全相同**（本地只是多了 `version/revision_date/license/category/tags` 五个 frontmatter 字段，且文件反而更大 24682 vs 23779）→ 证明是真吸收，不是同名偶合。md5 不同是正常的（frontmatter 差异），**别拿 md5 不等就当没吸收**。

## 五、仓库分层清单（Claude-BugHunter 实测）

```
skills/            105 文件 / 83 个 SKILL.md     已吸收（2026-09-01）
commands/          15 个斜杠命令                 部分（工作流已固化在本库 state machine）
engine/            33 文件 / 20+ py / 3,215 行    真缺口 ← 本次吸收
docs/disclosed-reports/  37 篇                  未单独落（pattern 已融进各 hunt-* 卡）
docs/verification/       25 篇                  未单独落（已融进 agent-evidence-gate）
mcp/hackerone/     2 文件                       未吸（H1 专用）
eval/              16 文件                      只取结论（~0 gain）
cbh/cli.py         43KB                        可跳（逻辑在 engine 层）
cbh/data/skill_index.json  53KB                 可跳（arsenal.db 已覆盖）
auto pi src/       158 py                       只取 taxonomy + 机制
```

`engine/` 行数分布（按价值排）：

```
663  recon.py      双源参数发现（gau 被动历史 + katana 主动爬取）+ JS secret 扫描
499  engine.py     编排器（phases / scope 强制 / rank / map / 并行 hunt / report）
309  memory.py
246  skill_map.py  ★ 三张映射表（CLASS_SKILL / TECH_SKILL / CLASS_PROBE）
213  scope.py      确定性 allowlist（apex/wildcard/CIDR/regex，deny-wins，default-deny）
179  osint.py
162  closure.py    ★ 覆盖率闸（5 verdict，BLOCKED 不算 covered）
161  state.py
 90  agent.py      headless claude -p；skills OFF by default
```

## 六、三张映射表的抽取

`skill_map.py` 里的三个 dict 是 Python 字面量，用 `ast.literal_eval` 直接解，别正则硬抓：

```python
import ast, re
def grab(name):
    m = re.search(rf'^{name} = \{{(.*?)^\}}', src, re.M | re.S)
    return ast.literal_eval('{' + m.group(1) + '}')
```

实测 **47 类 / 20 栈 / 47 条 curl，三者完全对齐**（`class_skill` 与 `class_probe` 的键集互为子集，无孤儿）。对齐性本身就是个质量判据：有类无探针 = 漏写。

## 七、PIAtlas 抽取（autopi）

`src/autopi/core/data/piatlas_taxonomy.json` → **6 families / 34 techniques / 132 subtechniques / 132 条 payload**。

每条 subtechnique 的字段：`id` / `name` / `definition` / `phrasing_signature` / `examples[]`。生成 markdown 时把 `phrasing_signature` 和 `examples` 都带上——**那才是能直接用的部分**，`definition` 只是分类说明。

交付形态：SKILL.md 写机制（5 级失败分类 + 预算算法 + 策略 DSL + 反拒绝话术），references 放全量分类表。机制比 payload 值钱：payload 会过时，归类方法不会。

## 八、索引重建与检索验证

```bash
cd /root/.hermes/arsenal && timeout 500 python3 arsenal_build.py
# {"total": 2835, "enabled": 635, "disabled": 2200, "legacy": 1856, "bytes": 420102144}
# {"published": ..., "bytes": 441872384, "term_df": 1}
```

8 组口语检索，全部 TOP1 命中：

```
提示注入 132 子技术      → llm-prompt-injection-atlas  2081.3
prompt injection taxonomy → llm-prompt-injection       1438.9   (legacy 卡，合理)
PIAtlas                  → llm-prompt-injection-atlas   478.0
autopi 红队              → llm-prompt-injection-atlas   649.9
渗透引擎 技能路由        → cbh-engine-architecture      883.4
覆盖率闸 blocked         → cbh-engine-architecture     1330.8
Claude-BugHunter         → claude-bughunter            1406.5
bug bounty 赏金          → bug-bounty                  1921.8
```

## 九、台账三段的写法

```markdown
## 核查结论      ← 用户问题的直接回答（表格：之前状态 / 本轮动作）
## 新增（N 张）  ← 每张：核心资产 + 机制（比内容更值钱）+ references 是什么
## 补强（M 张）  ← 从什么改成什么，为什么要改
## 未单独吸收    ← 数量 + 理由（必填，按文件/目录逐个）
## 检索验证      ← N/N + 分数
## 索引状态      ← total / enabled / bytes 前后对比
```

「未单独吸收」段最容易漏也最容易被追问，必须逐条给理由——「pattern 已融进各 hunt-* 卡的 description」这种要说得到具体落点。
