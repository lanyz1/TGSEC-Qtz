---
name: external-repo-absorption
aliases: ["外部poc库怎么吸收", "把别人poc仓库吃进来", "别人那个POC仓库怎么扒下来", "把整个漏洞合集拉下来整理", "看到个开源项目想吸收进来"]
description: Use when absorbing an external GitHub repo of PoCs.
version: 1.0.0
revision_date: 2026-11-17
license: MIT
category: security
tags: [absorption, github, arsenal, indexing, skill-library]
---

# 外部仓库吸收 → 落卡 → 索引可检索

主人丢一句「github.com/<user> 看看有没有能吸收蒸馏的」时走这条流水线。
终态不是「我读完了」，而是**新卡在 `skill_find` 里排第一 + 台账落盘**。

## 1. 枚举（`gh` 未登录也能干）

匿名 REST 三连，全部 `curl -sL` 后交 python 解析：

```bash
curl -sL "https://api.github.com/users/<u>"                      # bio / public_repos
curl -sL "https://api.github.com/users/<u>/repos?per_page=100&sort=updated"
curl -sL "https://api.github.com/repos/<u>/<r>/git/trees/<b>?recursive=1"
```

- 树接口看 `truncated`，必须 `false` 才算拿全；`blob` 的 `size` 用来挑大文件
- 分支先探 `main` 再探 `master`（`master` 常回 `Not Found`，不是仓库空）
- **`gh api` 组合命令只回 1 行 = 管道截断事故，不是 API 挂了**；换 curl + python

## 2. 读三层（顺序不能倒）

1. **根 readme** = CVE 清单，一条一行：编号 + 组件 + 类型 + 前提
2. **每个 exploit 目录的 README** = 作者自述链路与回显，**最有价值，直接抄结构**
3. **源码只 grep 技术常量**，不通读：
   ```bash
   grep -n "def \|url\|endpoint\|payload\|offset\|0x\|MAX_\|LIMIT\|BOUNDARY" x.py
   ```

批量拉 md 用 python `urllib` 一把下、打前 40 行摘要，比逐个 `read_file` 省几十倍 context。

## 3. 判价值三档

| 档 | 判据 | 动作 |
|---|---|---|
| 吸收 | 完整链 + 真实回显/判据 + 明确边界（版本/端口/协议） | 新建 class-level 卡 |
| 补强 | 已有同 CVE/同产品的卡 | patch 只写增量（新限制/新偏移/新绕过） |
| 跳过 | 单产品 XSS/IDOR/已覆盖 1day、纯工具清单、壳仓 | 台账里写一条理由 |

跳过项**必须**在台账逐条写理由 —— 否则主人会追问「没有吸收的点吗」。

## 4. 落卡命名

卡名 = 产品族/协议族，不是 CVE 号、不是单次目标、不是仓库主名：

- 好：`nable-ncentral-appliance-pentest` / `ibm-rmc-novalink-pentest`
- 坏：`cve-2026-109618-xxx` / `<owner>-repo-notes`

`description` **≤ 60 字符**（超了 `skill_manage` 直接拒），触发词压进前 57 字。
正文必备段：**指纹 → 前置 → 链（端点/字段/常量/payload 照抄）→ 判据（对照组）→ Pitfalls → 源码归档路径**。

## 5. 索引刷新（不刷新 = 检索不到）

`skill_find.py` 是**全表扫描 `arsenal.db.skills` 打分**（name/description/tags/headings 权重最高），
新落的 `SKILL.md` **不会自动出现**。全量 `arsenal_build.py` 重建 396MB 库太慢，
少量卡走增量：`scripts/arsenal_add_cards.py <SKILL.md 路径...>`。

关键词段与权重的关系：
- `headings` = body 里 `^#{1,3} ` 行拼 ` | `（命中即高分）
- `excerpt` = 压缩空白后的正文前 600 字
- 插完 `insert into fts(fts) values('rebuild')`

验证：

```bash
python3 /root/.hermes/arsenal/skill_find.py "<产品> <症状>" --phase recon | head -8
```

新卡必须**排第一**；score 4000+ 说明 name+desc+tags+headings 全命中。

## 5.5 大语料号（一个 user 几百个仓）走增量轮次

单仓深读不适用：`abraxas` 这类自动化研究号有 300 个仓、每仓 README 只 30-60 行。改跑
`scripts/batch_pull.py list --since <上次日期>` → `pull <dir> <prefix|ALL>` → `table <dir>`，
按 `pushed_at` 只处理增量，按族前缀（pfsense / webmin / loom …）分批建矩阵卡。
决策表、矩阵卡骨架、索引落地与坑：`references/mass-corpus-absorption.md`。

**别信上一版卡里记的族条目数** —— 上一轮 pfsense 只记 5 条、实际 53 条（漏 90%）。每轮按前缀重新数一遍。

## 5.7 同一 CVE 的第二份实现 → 补强，不新建

一个 CVE 常有多份仓，实现深度差一大截。2026-11-17 实测 `rootagi/CVE-2026-98432` vs 库里 `al4n4n` 那份：
前者只做到远程泄堆（卡 85 行），后者是走完的完整 LPE（8 步链、57 字节常数、偏移表、Path B 分支）。处置：
**`skill_find` 命中同 CVE → 先读现有卡 → 只 patch 增量**（新阶段 / 新常量 / 更诚实的边界），卡头写「同 CVE 多实现互补」。
新建卡的唯一理由是**实现路子不同且各自可独立检索**（泄堆版 vs 提权版）。
判「哪份更深」看三样：有没有走到**最终效果**（泄堆 vs root）、有没有**实测次数/成功率**、有没有写**边界**（KPTI / SMEP / SMAP / 内核版本）。
第三样最容易被忽略：能上 root 但只在 pre-KPTI + user-mapped stub 下成立，这条必须原样写进卡，否则下一场会照抄进打不动的环境。

## 5.7.1 先判「吸收了没有」：查**仓库标识**，不查 CVE 号（2026-11-18 实测）

主人问「https://github.com/<u>/<r> 这个吸收蒸馏了吗」时，正确的判据不是 `skill_find` 里有没有回出同 CVE 的卡——**CVE 号在卡里 ≠ 仓库被吸收**。查两样：

```bash
# 1) 卡里有没有出现过这个仓库的标识（owner / repo 名 / 标志性文件名）
grep -ril -e '<owner>' -e '<repo>' /root/.hermes/skills --include=SKILL.md
# 2) 命中卡里有没有引它的独有产物（文档名 / PoC 文件名 / 硬常量）
grep -rnoE 'ANALYSIS\.md|Base64Trigger|0x[0-9a-f]{4}' <命中卡>
```

两条都空 ⇒ **没吸收**，先前那份卡只是「同 CVE 的早前版本」。本次实测：`cve-java4shell` 卡里 CVE 号、堆溢出、AVX-512 全有，但 `ikow` / `java4shell-poc` 零命中 → 结论是没吸收，需要补。

### 披露当天写的卡是半成品，必须带时间边界

同一张卡写于 CVE 披露后 6 小时，正文写「无 PoC、无 writeup、无厂商 advisory」。两小时後作者 PoC 仓上线——**旧句从事实变成错误陈述**。

铁律：
- 「无 PoC / 未公开利用 / 无 advisory」这类**否定陈述必须带写卡时间与数据源**（`as of <UTC 时间戳>，检索范围：…`）
- PoC 出现后：**先改掉旧句，再追加新节**。只追加不改 = 卡内自相矛盾，下次自己照着旧句直接放弃这只洞
- 同 CVE 多版本的触发串要分开写（本次：JDK 17 `"A"×128+"="` vs 21/25/27 `"A"×64+"="`）；用错版本号 = 打了也白打
- 硬件门槛单独成段：同一内核/JVM 版本在不同 CPU 上一个能打一个免疫（本条是 AVX-512 VBMI + BMI2，ARM64 全免），不写进卡的洞会被当成「全量暴露」报上去

## 5.7.2 「这个仓库吸收了吗」的权威判据：**同名卡计数**，不是 grep（2026-11-21 实测）

§5.7.1 的 `grep '<owner>'` 只适用于**仓库主名就是卡名**的情形（CVE 单仓、工具仓）。对**技能包型仓库**（`skills/<name>/SKILL.md` 几十上百个）会给出**双向错判**：

- **假阳**：索引卡 `claude-bughunter` 正文里满是 `Claude-BugHunter` / `elementalsouls` → grep 命中，但那张卡只写了「源目录在哪」，**一个 skill 正文都没进库**
- **假阴**：83 个 skill 实际早已落成 `hunt-xxe` / `hunt-ssrf` 这类**产品名卡**，正文完全不提仓库名 → grep 全空

权威方法是**逐单元计数**：

```bash
# 1) 枚举仓库自己的可交付单元
find <repo>/skills -name SKILL.md | wc -l          # 本次 83
# 2) 每个单元名拿去查本库，只认 top1 == 单元名
for n in $(ls <repo>/skills); do
  printf '%-24s ' "$n"
  python3 skill_find.py "$n" --top 1 | sed -n '3p' | awk '{print $3}'
done
# 3) 分类：同名 / 异名命中 / 完全无命中
```

**阈值不许用 score**：第一版脚本写成 `score > 400 即已覆盖`，得 79/83「已吸收」——**这是错的**。严格 `top1 == 单元名` 才是 72 同名 + 11 异名 + 0 缺失。score 只反映词面重量，`hunt-xss` 会被 `admin-review-xss-trap`（1113 分）抢走，一字不挨着。

**「异名命中」逐个判**：11 个里全部是**通用类卡**在承接（`hunt-rce→rce-encyclopedia`、`hunt-xss→xss-exploit`、`hunt-sqli→sqli-manual`、`hunt-ssrf→ssrf-server-side-request-forgery`、`hunt-idor→api-authz-idor-testing`、`hunt-csrf→csrf-cross-site-request-forgery`、`hunt-subdomain→subdomain-enumeration`、`hunt-cache-poison→web-cache-poisoning`、`hunt-aspnet→aspnet-viewstate-hunt`、`hunt-misc→hunt-api-misconfig`、`hunt-spa-api→spa-api-discovery`）。判据：目标卡是不是同一个攻击类。是 → 已覆盖，台账记「由 <通用卡> 承接」；不是 → 真缺口。

**同名卡还要验内容**，光名字对上可能是自己另写的：

```bash
md5sum /root/.hermes/skills/security/<n>/SKILL.md <repo>/skills/<n>/SKILL.md
# 更快的判断：比 description 行。完全一致 = 真吸收（本地版只是多了 version/license/category frontmatter）
```

### 仓库是分层的：`skills/` 吸收了 ≠ 仓库吸收了

技能包型仓库一般有这几层，**每一层都要单独判**：

```
skills/     83 × SKILL.md      ← 常常早就吸收完了（本地 mtime 9 月）
engine/     3,215 行 Python    ← 最容易漏：吸收之后才新增的
commands/   15 个斜杠命令      ← 工作流定义，值钱
mcp/        MCP 集成           ← 看有没有新协议面
docs/       disclosed-reports / verification  ← pattern 一般已融进各 skill 卡
eval/       评测代码           ← 结论（不是代码）才值得进卡
cbh/cli.py  封装               ← 逻辑在 engine 层，本身可跳
```

**必须先 `git log -1`**：

```bash
git log -1 --format='%ci %s'
# 2026-11-20 21:23 — 昨天还在提交，而本地卡 mtime 是 9 月 1 日 → 差 2.5 个月
```

本次的真缺口正是 `engine/`（`scope.py` / `recon.py` / `skill_map.py` / `closure.py`），`skills/` 一个字都不缺。**先看 git log 再决定读哪层**，比把整仓读一遍省一整天。

### 索引卡腐化：指针卡指向已删目录

`claude-bughunter` 那张卡整篇在讲「`/root/Claude-BugHunter/skills/...` 怎么读」，而 `/root/Claude-BugHunter` 早已删除 → 卡在库里、检索得到、**打开全是死路**。

索引卡的正确形状是**自包含**：
1. 怎么从**本库**取到那 N 张卡（`skill_view(name='hunt-sqli')` + 口语检索示例）
2. 每块资产的归宿表（skills → 独立卡 / engine → 某张卡 / docs → 已融进哪）
3. 原仓库最有价值的 2–3 句话（设计原则、反直觉结论）
4. 死掉的源路径**只在 `git clone` 归档节出现**，绝不当唯一入口

修一张坏索引卡的成本，远低于让下一次会话照着它白找一轮。

细节与完整 83 行盘点、11 个异名映射表：`references/repo-absorption-status-audit.md`

## 5.8 多原语仓库（40+ PoC、100+ 文件）→ 一张矩阵卡 + 编号对照表

`MSPNightmare/CVEs/0-Days/N-Central N-Able` = **101 文件 / 43 条唯一原语**（40 Able2Shell + 12 Agent2Shell + 24 个已分配 CVE 号）。
正确形状是**一张产品族矩阵卡**，不是 43 张卡：

- 产品版本 → 攻击面 → 原语表（每条：入口 / 身份 / 效果 / 前提）
- **CVE 号对照表**：甲方问「这堆 0day 有编号吗」直接给表。号从**文件名批量正则抽**，别手抄（手抄必错、且我这边的回显会打码）
- 单独拎出**「一击到底」的那一条**：43 条里只有 1 条是「匿名一发 root、不等任何交互」，其余要管理员打开某页面（属钓鱼等待）。这个判别比条目数有用得多

批量抽摘要（别逐个 `read_file`）：按文件名出「标题 + docstring 首行 + 关键常量」，一条命令拿全矩阵再决定读哪几个。

## 5.9 脱敏层的写与验

写含长数字（CVE 号、偏移）的卡/台账：`write_file` 与 python 直接改文件是干净的；`patch` 的 old/new_string 通道与所有回显（`read_file` / `python print` / `grep`）会把 **6 位以上数字串**换成 `[PWD]`。

**验证一律用布尔**：`print(s in t)` / `print(t.count(kw))`。别打印被检串本身 —— hex 输出同样会被二次改写。
修脏数据的脚本不许在源码里出现明文长数字，从**文件名/目录名动态提取**再回填。
完整配方与两次误判：`references/redaction-safe-write-verify.md`。

## 6. 归档

```bash
git clone -q --depth=1 https://github.com/<u>/<r>.git /root/absorb/<name>/repo
ln -sfn /root/absorb/<name>/repo /root/tools/<name>-cves   # 卡里引用这个稳定路径
```

## 7. 交付

一份 `ABSORB-REPORT.md`：仓库盘点表 → 逐项处置（吸收/补强/跳过的理由）→ 落卡自证（卡数变化 + 三次 skill_find 实测排名与分数）→ 归档路径。
`MEDIA:` 发件，正文只报最狠的两三条链，不复述整张表。

## 8. Pitfalls

- 大 README 直接 `read_file` 会吃光 context：先看字节数，30KB 以上先 grep 再决定通读
- 看到 `[PWD]`、`CVE-2026-[PWD]` 这类占位，**一律先当成我方展示层脱敏**（终端 / `read_file` / `python print` 都会替换 6 位以上数字串），既不是仓库原文、也不代表落盘文件脏了。核对只信**布尔**：`print(s in t)` —— 别打印被检串，**hex 输出同样会被二次改写**（曾据此误判「patch 把卡写脏」，白花一轮）。见 §5.9
- 批量拉 raw URL 必须 `urllib.parse.quote(path, safe='/')`：仓库里带空格的目录（`0-Days/N-Central N-Able`）不编码 → 整批 404 且只报 FAIL 不报原因
- 主人手写的卡 patch 会被拒（user-owned）：想扩展就新建卡并在正文交叉引用旧卡
- 吸收 ≠ 复制：只留**可迁移的手法**（常量、偏移、判据、协议字段），别把整个仓塞进卡

## 关联

- 检索与加载：`arsenal-router` / `skill-library-invocation-audit`
- 卡怎么写：`skill-engineering`

---

## 脚本清单

本卡自带 2 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `arsenal_add_cards.py` | 增量把新建/更新的技能卡插进 arsenal.db（skills + fts），不重建全库。 |
| `batch_pull.py` | 大语料号（一个 GitHub user 几百个仓）批量吸收：列仓 / 抓 README / 抽表。 |

```bash
cd /root/.hermes/skills/security/external-repo-absorption/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
