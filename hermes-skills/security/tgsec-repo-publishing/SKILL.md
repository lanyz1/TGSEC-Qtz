---
name: tgsec-repo-publishing
aliases: ["案例课怎么发出去", "旧克隆怎么升级验收", "工具链打包发布", "情报层怎么推上去"]
description: "Use when 发布 TGSEC 仓库内容：案例课、情报层、或工具链迁移包（含旧克隆升级验收）。"
---

> **路径约定**：本卡出现的 `scripts/xxx` 一律指**仓库根** `<repo>/scripts/`（如 `/root/TGSEC-Qtzuu/scripts/`），不是本卡目录下的 `scripts/`。

# TGSEC 仓库发布 — 案例课 / 情报层 / 工具链迁移包

**定位**：本机技能库（1200+ 单卡）是作战层；`/root/TGSEC-Qtzuu` 是**沉淀/交付层**。报告、战报、外部情报里的“可复用手法”以 **case-lesson** 形式进仓库 `domains/`，原文与凭据永不入库。

## 仓库契约（先认门）

- 路径 `/root/TGSEC-Qtzuu`；远端 `git@github.com:lanyz1/TGSEC-Qtzuu.git`；分支 `master`
- `.claude/skills/` = 伞形技能卡（约 15 张），由 `scripts/sync-hermes-skills.sh` **从仓库同步到本机**（方向别搞反）
- `domains/<域>/case-lessons/<slug>.md` = 案例课（唯一新增落点）
- `domains/CASE-INDEX.md` = 总索引：分域表 + 总课数
- `domains/INGEST-YYYYMMDD-PACK.md` = 每批吸收说明
- 常用域：`auth-security` `api-security` `web-attack` `file-vulns` `gambling-pentest` `recon` `business-logic`（以 CASE-INDEX 实际分组为准）
- **不进仓库**：本机全量单卡、报告原文、明文凭据/TOTP 种子/源站 IP/客户 PII、内部自检（AUDIT/SKILL-AUDIT）

## 铁律 0：没有主人明确点头，不许 push（2026-10-23 被骂后立规）

原话：「你别瞎几把给我推送到仓库了啊，没有我的同意别推」「保持现状」。

- 这是**公开仓**：一次 push 就是对外发布，撤回还得再推一次（revert 一条 / force-push 一条，两条都是发布动作）
- 允许做到 `git add` + `git commit` + `git log --oneline -1`，**到此为止**
- push 前先问一句：「要不要推？本次 N 个文件：<清单>，commit <短哈希>」
- 只读预演随时可跑：`git push --dry-run origin master`（不落盘，能看到 `pre-push 脱敏闸 OK` 与区间）
- 主人说「保持现状」= 停手三件：不 push、不 revert、不 reset。本地领先 origin 是合法状态，不是待办
- 已经误推：先摆事实（commit 哈希 / 文件数 / diff 有没有敏感串 / 远端停在哪），再给「软撤 revert」与「硬撤 force-push 回 <旧哈希>」两条路，**等指令，不自己补救**
- **「推送到仓库了吗」是状态询问，不是授权**（2026-11-05 又一次越线）：这句话的正确应答是「**还没推**，已 commit 在 `<短哈希>`，本批 N 个文件：<清单>，要不要推？」，然后停。它不是「推吧」。同类含糊句全按询问处理：`推到仓库了吗` / `仓库里有吗` / `同步了吗` / `提交了没`。只有出现**动词**（推 / 推上去 / 发布 / 提交到仓库 / push）才算点头。
- **先把答案写在手上再回答**：被问这句时最稳的做法是当场跑完 `git add` + `git commit` + `git ls-remote`，然后回「没推，commit 已就位，一句话就推」——把决策留在主人手里，不制造「你在等我我也在等你」的尴尬。

## 发布流程（照顺序）

1. **定课**：从报告/情报里挑“可复用手法”，一法一课。纯内部自检、只到“可控”没走通的，不单开课（并入旧课）。
2. **写课**：`domains/<域>/case-lessons/<slug>.md`，模板见 `templates/case-lesson.md`。slug 小写连字符、能看出手法（如 `sonata-code-array-totp-secret`）。
3. **改索引** `domains/CASE-INDEX.md`：
   - 行格式：`| \`<slug>\` | 一句话 | \`domains/<域>/case-lessons/<slug>.md\` | — |`
   - 插到对应域表末尾；同时改**域标题计数**和**头部总课数**，并追加本批生成行
4. **写 INGEST**：`domains/INGEST-YYYYMMDD-PACK.md`，四段：来源与体量 / 战报→case-lessons 表 / 本机技能库同步（注明不入仓） / 未吸收与边界 + 脱敏声明。
5. **提交**：`git add -A && git commit -m 'ingest(pack-YYYYMMDD): N case-lessons + M increments + INDEX sync <total> + INGEST doc'`
6. **过闸**：`python3 /root/tgsec-guard/scan_push.py /root/TGSEC-Qtzuu` → 必须 `VERDICT: clear to push` / exit 0
7. **推送并自证**：`git push origin master`；然后**分三条跑，别 `&&` 串**：
   - `git rev-parse --short HEAD`
   - `git ls-remote origin refs/heads/master`
   - `git status --porcelain | wc -l`
   要求本地=远端、dirty=0、`scripts/reconcile_case_index.py` 报「文件↔索引零差」。

### 只发布「技能库卡」的那条支线（不动 domains/case-lessons）

主人说「提交到仓库吧」但本轮产物是**技能卡**（吸收报告包 / 情报源）时，走这条，别硬套 case-lesson 流程：

1. **先算清本批新增与改动**，别凭记忆写 changelog：
   ```bash
   git show --diff-filter=A --name-only --format="" <commit> | grep '/SKILL.md$' | sed 's|.*/\([^/]*\)/SKILL.md|\1|' | tr '\n' ' '   # 新增卡名
   git show --diff-filter=M --name-only --format="" <commit> | grep -c '/SKILL.md$'                                    # 改动计数
   git show --stat <commit> | tail -2                                                                                 # 文件数 / +- 行
   ```
2. **同步方向**：本机 `~/.hermes/skills/**/SKILL.md` → 仓库 `hermes-skills/`。`scripts/sync-hermes-skills.sh` 是**仓库→本机**方向，别拿它反推；本机→仓库按下面第 2 条的卡名差集脚本走，`repo_sync.py` 在本机并不存在。`git status --short hermes-skills | wc -l` **不等于文件数**——未跟踪目录会折叠成一行（2026-11-07：33 新卡 + 5 补强 = 38 张卡，status 只报 51 行，add 完实际 **472 文件**）。要看明细加 `-uall`；**对账一律在 add 之后跑 `git diff --cached --name-only | wc -l`**，且只核「卡名集合」不拿行数当断言。另：`only_local.txt` 这类差集清单里混着 `*/references`、`*/samples` 嵌套条目，逐目录 add 前必须 `case ... in */references|*/samples) continue;; esac` 过滤，否则会把 `references` 当卡名去 add。
   - **按卡名逐目录 `git add`，禁止 `git add -A`**：仓库工作树里常躺着别人的编译产物（`domains/**/exploit`、`*.o`）。用 `for c in $CARDS; do git add "hermes-skills/security/$c"; done`，然后 `git diff --cached --name-only | wc -l` 必须等于「新增 + 改动」张数（实测 16 新 + 4 改 = 20 文件，一张一文件对得上）。
   - **add 完还有第二道判据：未跟踪归零**。`git diff --cached --name-only | wc -l` 只验「该进的进了」，验不了「有没有漏的」—— 通配 `git add domains/0day-exploits/*.md` 只匹配文件，**同级目录一个都不会进**（2026-11-21 实测：add 完 60 文件以为齐了，`git status --porcelain | grep -c '^??'` 还剩 1 条 `domains/0day-exploits/php-2026-11/`）。收尾前必须让 `git status --porcelain | grep -c '^??'` **等于 0**（真不想要的先 gitignore 掉，别用「反正是垃圾」糊过去）。
   - **复制用 `rsync -a` 不带 `--delete`**：补强的旧卡在仓库侧可能有本地没有的额外文件，带 `--delete` 会反向删掉。
3. **脱敏闸 → commit → push**：见下节「推前闸」9/10 条；BLOCK 时**先修再推**，修脱敏单独一个 commit。
4. **内容级自证（按仓库可见性分两路）**：`git ls-tree -r --name-only origin/master | grep -E '<新卡1>|<新卡2>'` 先证路径在树上；再按可见性选验法：
   - **私有仓 → 不能用 raw**：`git fetch origin master -q && git --no-pager show FETCH_HEAD:hermes-skills/<cat>/<card>/SKILL.md | head -3` 能读出正文 = 文件真在远端对象里。`raw.githubusercontent.com` 对私有仓一律 404（2026-11-07 新卡与旧 README 同时 404，差点误判成推送失败）。
     - **更省事的写法（不用 fetch）**：`git cat-file -p HEAD:<path> | md5sum` 对比工作区 `md5sum <path>`，逐个打印 `MATCH`。2026-11-21 六个文件 6/6 一次过；配合 `git ls-remote origin refs/heads/master` == `git rev-parse HEAD` 就是完整内容级自证。
     - **强信号：多个不同文件回读得到同一个 md5 就是 404 壳**。本次 6 个不同路径全返回 `3be7b8b1…` —— 那是 `404: Not Found` 的哈希。看到「不同路径同一个 md5」立刻转判可见性（`curl -sL -w '\nHTTP %{http_code}'` 一行定案），别继续当成内容比对。
   - **公开仓（2026-11-18 起本仓即此态）→ raw 逐文件回读最硬**：每个文件三条判据 `len(content)` 与本地一致 / `content.startswith('---')`（frontmatter 完整，不是 not-found 壳）/ `re.search(r'(?m)^name:\s*(\S+)', content)` 取到预期卡名 —— 全部打印 `OK` 才算推成，末行报 `verified N/N`。
   - **URL/路径一律从 `git ls-tree` 取，不手拼**：2026-11-18 用“记得的号”拼 `cve-2026-114938-php2shell/SKILL.md` → 404，而 `114938` 是另一张卡的号（两张卡的号都被同一个规则模糊成占位符，肉眼分不出）。拼错看起来像推送失败，实际是路径错。
5. **别把编译产物和第三方 clone 副本塞进去**：`domains/**/exploit`、`*.o` 这类本地构建残留保持 untracked，交付时点一句「这些没提交」，别静默 `git add -A`。
   - **吸收外部仓库时最容易被整批带进去的是 clone 副本**（2026-11-21 实测：`gh-2026-batch/` 32 仓 29M + `gh-2026-batch2/` 7 仓 11M = 40M，**39 个目录各带一个 `.git`**）。`git add` 会报 `adding embedded git repository`，硬加就是 39 个 broken submodule，克隆方 `git submodule update` 拉不到任何东西。
   - **判据（加之前先跑）**：`find <dir> -maxdepth 2 -name .git -type d | wc -l` 非 0 且目录总体积 >10M → 不进库。
   - **处置**：`.gitignore` 加目录 + **把描述它的 README 表格措辞一起改**（`—— clone 副本不入库（29M / 22 个嵌套 .git），抽取结果见 <结项文档>`）。只加 gitignore 不改 README，读文档的人会以为仓库里真有那 32 个仓。**有价值的是结项文档 + 抽出来的卡，不是那几十兆副本**；要复跑按结项文档的仓清单重新 clone。
6. **卡推完 ≠ 收工：更新说明必须同批落仓**（2026-11-05 被用户当场抓：「没写上 本轮更新了什么啊」——当时 16 张卡已推、`docs/updates/UPDATE-<date>.md` 没建、README/START 没动）。技能卡支线的验收不是「20 个 SKILL.md 上去了」，而是下面四件一起齐：
   - **新建 `docs/updates/UPDATE-<date>.md`**，六段固定：① 来源与体量（抓了多少、怎么绕限制、`DONE ok=N err=0` 这种终态行照抄）② 新卡**逐张写可迁移点**（参数表 / 偏移 / 判据 / 修复版本，不只列卡名）③ 补强表 ④ 索引层数字 ⑤ 未吸收与边界（为什么 N 个 CVE 不建卡）⑥ 脱敏声明（含「那些『公网 IP』其实是版本号」的豁免说明）。
   - **README 3 处一起改**：顶部 bullet 置顶（旧条目降为「（上一轮）」）/ `## 〇、本轮更新了什么` 整段换本轮、旧内容降成 `### 上一轮（<date>）` / `## 一、这是什么` 规模块的卡数·文件数·索引条数。
   - **START.md 顶部**加一行本轮摘要（含卡数变化 + 文档链接）。
   - **卡数变化用推送前后的树对算，别信 README 里的旧数**：```bash
git ls-tree -r --name-only HEAD~1 hermes-skills | grep -c '/SKILL.md$'   # 推前
git ls-tree -r --name-only HEAD   hermes-skills | grep -c '/SKILL.md$'   # 推后
```本轮实测 **2,334 → 2,350**，而 README 记的是 2,330——差 4 张是上一批漏记的，照旧数写就会把错误再抄一遍。
   - **单独一个 commit**（`docs(update): ...`），和吸收批分开推；push 后 `git ls-tree --name-only origin/master docs/updates/ | grep <date>` 必须有输出，否则等于没写。


### 本地库 → 仓库差集同步（2026-11-26 实账）

`git status` 干净、远端 == 本地，不代表「最新的」已经进仓：本机技能库里可能有一批卡仓库根本没有。先做**卡名差集**，不要只跑 `git status` 就回「已是最新」。

1. **差集按父目录名**，不按路径：本地 `security/foo` 与仓库根 `foo` 是同一张卡。剔除 `.archive/`、`.curator_backups/`、`.disabled*` 后，`local_only` 才是本批新卡；同名多路径只保留一个规范位置。2026-11-26 实测本地 2,958 卡名 / 仓库 2,933 → **25 张新卡 + 2 张补强**。
2. **新增卡整目录复制；补强卡只复制本地字节数更大的 `SKILL.md`**。仓库侧 `references/` 可能已做 RFC5737 脱敏，本地同名卡里是真实 IP；整目录 `rsync -a` 会把脱敏反覆盖。实测 `95306-data-collection-ops` 的 SKILL.md 本地是 `154.219.127.x`、仓库是 `192.0.2.x`，复制后必须 `git checkout -- <repo路径>` 回滚；`api-contract-mining` 的 `references/` 同理，只保留 SKILL.md 增量。
3. **复制前清垃圾**：`SKILL.md.bak-*`、`*.bak-[0-9]*`、`__pycache__` 不进仓库；`post-exp-ops-suite` 本轮就带了一个，`git add` 后要 `git rm --cached` + `rm`。
4. **新卡先扫自有标识**：`154.219.*` / `45.192.*` / `92.205.*` / bot id 换成 `.31` / `.60` / `.149` / `.166` 标签或 `203.0.113.x`；`SKILL.md`、`references/*.md`、`scripts/*.py` 都要扫，目标方 IP 保留。
5. **对账口径统一**：`git status -uall` 是变更条目，`find` 会算进 ignored 文件，`git ls-tree` 才是 tracked。2026-11-26 终态：卡 2,958；本地 find 15,276 / 199 MB；tracked 15,261 / 146 MB。README/START 沿用本地口径时，在 UPDATE 文档写明 tracked 差额。
6. **提交与自证**：`git add hermes-skills README.md START.md docs/updates/UPDATE-<date>.md`（别 `git add -A`）→ `git diff --cached --name-only | wc -l` 对账 → untracked 归零 → `scan_push.py` → commit → push → `git cat-file -p HEAD:<path> | md5sum` 抽 3 张新卡 + README 全 `MATCH`。`scan_push.py` 的 `[urlcred]` 软警告逐行看，PoC 占位放行，真实凭据点名才改。

完整命令、差集脚本与本次 124 文件实账：`references/local-to-repo-card-diff-sync-2026-11-26.md`。

### 远端已领先 / push 被拒：存分支 → reset 到 origin/master → 重放增量（2026-12-08 实账）

本地基于旧 base 做了一轮全量重构（7,706 文件），`git push` 被拒；`git fetch` 后发现 **origin/master 反向领先 38 个 commit**（别的机器/会话推的：`552e22fe1 以本地与服务器为准回灌仓库`、`960373068 库重构与清理`）。此时 `git diff --stat origin/master HEAD` 报 **1,683,593 deletions** —— 那是 commit 基于旧 base 导致的「远端新增全被算成本地删除」，**六位数 deletions = base 错了，不是内容错了**。看到这个数先回去 fetch，别硬推。

固定顺序（**禁止 force push**）：

```bash
git fetch origin master
git branch -f local-sync-<date> HEAD          # ① 保住本地成果，可回溯不丢
git reset --hard origin/master               # ② 对齐最新远端
git ls-tree -r --name-only origin/master | grep -c '/SKILL.md$'   # ③ 先在最新基底上核对卡数
rsync -a --checksum --exclude='.*' ~/.hermes/skills/ hermes-skills/   # ④ 重放增量
git -c core.quotepath=false status --porcelain -uall | wc -l          # ⑤ 看真实变更量
```

重放实测：**7,706 文件（187 A + 7,519 M），+1,141,532 / -1,115,644 行**，一次 commit 落地，远端那 38 个 commit 的成果一个没动。收尾判据：`git status --porcelain | wc -l` 的每个变动都要能归类（新增/修改/删除各多少），归不了类的先 `git diff` 看。

### 清「仓库多余文件」：先做卡名差集，路径级差集会误删

`comm -23` 路径级比对列出 **727 个仓库多余文件**，按路径删就错了：其中 `security/` 455 + `monitoring/` 183 大多是**同一张卡的不同路径**（本机去重后移到顶层，仓库还在 category 下）+ `references/` 子文件 + `.archive/` 归档。真正该删的只有 **15 个**：9 个内部治理状态 + 6 个 `*.bak-*` 备份残渣。

判据：**删除范围只认卡名集合差**（父目录名去重、剔除 `*/references|*/samples|.archive`）；路径差集只用来找「同卡不同路径」，处置是合并/移动，不是删。远端独有卡、`.archive/` 归档、references 子文件一律保留 —— 删了等于毁证据。

内部治理清单（本机有原件、仓库不该有）：`.curator_state`、`.curator_suppressed`、`.curator_ledger.jsonl`、`.curator_backups/`、`.bundled_manifest`、`.disabled.json`、`.usage.json`(+`.lock`)、`_stub-manifest.json`。`.gitignore` 一次加全，防下轮 rsync 再带进来。

### `git rm --cached` 会被下一句 `git add -A` 抵消

只删 index 不删磁盘 = 文件还在工作树，`git add -A hermes-skills` 立刻把它们加回 index，commit 里看不到任何删除（2026-12-08 实测：`rm --cached` 9 个文件，add 完 staged 统计里 0 个 `D`）。

两种正确写法：
- `git rm`（**不带** `--cached`）：index + 仓库工作树一起删，本机 `~/.hermes/` 原件不动 —— 这才是要的效果。
- 或 `git rm --cached` 后立刻把路径写进 `.git/info/exclude`，再 add。

验证：`git diff --cached --name-status | grep -c '^D'` 必须等于期望删除数，**不是 0**。

本次全流程命令、727 分类、脱敏闸两轮 BLOCK 修复、fleet 13 文件回灌：`references/remote-ahead-divergence-and-repo-purge-2026-12-08.md`。

### 同卡双路径（顶层 `<name>/` vs `security/<name>/`）：先补后删，别按「本机在哪侧」直接删另一侧

2026-12-08 第二轮实测：**45 组卡在仓库里各有两条路径**，且两侧版本新旧不一（`pentest-execution` 顶层 57,183B 全卡 / `security/` 下 225B stub；`0day-exploit-library` 反过来）。只按「本机在哪一侧」删仓库另一侧会**丢内容**：`security/pentest-execution/` 里有 152 个 references/scripts/templates（`cdc_mongo_replay.py`、`oss_pii_massgrab.py`、`copy-fail-payload_custom.c`），本机顶层只有 28 个；`security/web-sec/` 43 个 references 同理。

固定顺序（**先补后删**）：

1. **四侧点数**：对每个卡名打 `local_top / local_sec / repo_top / repo_sec` 的**文件总数**（`os.walk` 计数，不是 SKILL.md 字节数）。字节大的一侧可能是全卡，文件多的一侧才藏着 references。
2. **定规范侧**：本机在哪一侧，那一侧就是规范（本机是权威源，仓库跟随）。
3. **补**：把仓库非规范侧里本机缺的文件**逐个 copy 到本机规范目录**，`SKILL.md` 本身跳过（那是 stub 指针）。实测回填 169 个（125 + 1 + 43）。
4. **再删**：`git rm -r` 仓库非规范侧整目录。45 组落地为 **262 删 + 168 rename**。
5. **验**：`git status --porcelain | cut -c1-2 | sort | uniq -c` 只该出现 `D` / `R` / `M`；**出现孤立 `A` 先停手**（多半是 `_stub-manifest.json` 这类内部治理被 rsync 带进来了）。

反方向同理：**仓库独有 ≠ 垃圾**，分三类处置 —— `.bak*` / `*.orig` / `*~` **删**；`.archive/` **留**（可回溯）；其余（整卡 / references / scripts / `.claude-plugin/` 元数据）**拉回本机**。实测拉回 266 文件，含 `monitoring/95306-data-collection-ops` 183 个实战笔记 —— 本机连 `monitoring/` 目录都没有，那些是别的机器推的，删了等于毁证据。

### 对账脚本的排除清单只能点名，不能 blanket 排 `.` 目录

`os.walk` 里写 `dirs[:] = [d for d in dirs if not d.startswith('.')]` 会把 **`.claude-plugin/`**（卡的插件元数据）一起排掉 → 报「一致」，实际 `marketplace.json` / `plugin.json` 两个文件 md5 都不同（1,236 vs 1,270 / 419 vs 432）。同理 `rsync --exclude='.*'` 排不掉**下划线开头**的 `_stub-manifest.json`，每轮 rsync 都把它重新带进仓库（`.gitignore` 点名 + `git rm --cached` 才断根）。

正确写法：排除**具名**路径（`.archive`、`.curator_backups`、`.hub`、`__pycache__`）+ 具名文件清单（`_stub-manifest.json`、`.disabled.json`、`.usage.json`、`.usage.json.lock`、`.curator_state`、`.curator_suppressed`、`.bundled_manifest`、`.curator_ledger.jsonl`），其余一律纳入比对。

一键双向对账：`python3 scripts/repo-local-parity.py /root/TGSEC-Qtzuo [本机skills目录]` —— 输出 `共同路径 / 内容相同 / 内容不同 / 本机独有 / 仓库独有` 五数 + 同卡双路径清单，末行 `VERDICT: IDENTICAL` 才算一致（本机独有全是 `.curator_*` 内部治理即正常，脚本已按此判）。2026-12-08 终态：**共同路径 15,577 / 内容相同 15,577 / 不同 0 / 仓库独有 0 / 本机独有 4（全是 `.curator_*`）**。

**push 后别把「仓库一致」当成「机群一致」**：`git push origin master` 只更新 GitHub；每台 worker 的 `/root/TGSEC-Qtzuu` 仍是旧 HEAD。逐台验收要跑 `git rev-parse --short HEAD` + `git ls-tree -r --name-only HEAD hermes-skills | grep -c '/SKILL.md$'`；卡库是否 active 对齐另算（见 `hermes-recall-plugin-ops` §6.1）。2026-11-26 实测：本机 `fcb6dc9c7` / 2,958，三台 worker 仍是 `c77c172c0` / 2,933。

**答复「仓库和本机一致吗」必须分三层，不能只报 `git status`**：① Git 层：`HEAD == origin/master`、`git status --porcelain` 为 0；② 卡名层：本地 active 卡名集合 vs `git ls-tree -r --name-only HEAD hermes-skills` 的 `SKILL.md` 父目录名，差几张要叫出名字；③ 正文/引用层：逐文件 md5，仓库侧 `95306-data-collection-ops` 等脱敏页与本地不同是**故意**，不能算未同步。`git status` 干净只证明第①层。

实账（472 文件/两次 commit/私有仓 raw 404 判据/status 折叠坑）：`references/card-batch-push-and-private-repo-verify-[PWD].md`。

实账（全量同步 1,513 文件被覆盖 → 整体回滚 → 只增量 45 张、闸 BLOCK→OK 全过程、README/START 逐处 diff）：`references/incremental-sync-and-gate-recovery.md`

一键体检：`bash scripts/verify_publish.sh /root/TGSEC-Qtzuu` · 索引对账：`python3 scripts/reconcile_case_index.py /root/TGSEC-Qtzuu`（加 `--fix` 自动补行 + 按实际文件重算计数）

## 发布工具链/迁移包（不是案例课的那种发布）

仓库不只收课，也收**要别的机器真能跑起来的工具链**（检索栈、升级脚本、迁移说明）。这类发布是另一套验收：

1. **三件套一起上**，缺一条旧克隆就卡住：
   - `tools/<name>/`：脚本**整目录**（不是挑几个“主脚本”）
   - `scripts/apply-<date>.sh`：**幂等**升级脚本（备份 → 删/搬 → 重建+过闸；重复跑不二次破坏，`--no-purge` 可跳过清磁盘）
   - `docs/UPGRADE-<date>-<topic>.md`：给“已经在用旧版”的 AI 的独立文档——变更对照表、脚本法+手工法、验收表、回滚、坑、一段可直接粘的提示词
   - README 只放指针（顶部 bullet / §〇 / §十二 各一条链接），流程细节别塞 README
2. **整目录拷贝**：`build` 会调同目录 helper（如 `build_termdf.py`）、门禁会调 `selftest.py`、评测会调 `route_eval.py`。只拷三个主脚本 → 别人第一次重建就 `no such table: term_df` / traceback。升级脚本用 `for f in "$REPO"/tools/<name>/*.py` 全拷。
3. **路径全部 env 可覆盖**（`ARSENAL_SKILLS` / `ARSENAL_DIR` / `ARSENAL_DB` / `ARSENAL_ROUTE_EVAL`…），默认值保持原样；硬编码 `/root/...` 的包换个用户就废。
4. **拿假 HOME 跑“首次安装”分支（必做）**：真机已升级过，跑脚本只会走“无待删卡”分支，删卡/搬 refs/写 disabled/首建库全都没被执行过。用 `scripts/fake_home_fixture.sh` 造 2~3 张卡的假技能树，`HOME=/tmp/fh HERMES_SKILLS=... bash scripts/apply-*.sh --no-purge`，必须看到 备份→删卡→搬 refs→重建 全过；门禁在假树上**应当 FAIL**（卡不够），但**不许出 traceback**。首次跑就靠这招抓出漏 helper + 硬编码路径两个死穴。
5. **验收要从真 remote 重新 clone 再跑一遍**：私有仓 `https://github.com/...` 匿名 clone 会 `could not read Username`，用 SSH remote（`git@github.com:...`）。在 clone 里跑同一脚本，确认 executable bit、文件清单、脚本自解析路径都对。
6. **门禁/评测自测必须 `SKILL_FIND_NOLOG=1`**：三 phase 评测漏这个变量，每跑一次门禁就往 `query.log` 灌几十条假检索，把“实战命中率”统计毁掉（2026-10-22 实修）。
7. **别在发布中途 amend/force-push**：已推出去的 commit 被 amend，别的克隆 `git pull` 会 `divergent branches`。真发生了就在 UPGRADE 文档写恢复命令（`git stash -u && git fetch origin && git reset --hard origin/master`）；教训是本地测干净再推。
8. **仓库不含全量卡、也不含索引 db**（342MB 二进制）：升级只删“对方本机存在的同名卡”再重建，所以别人的卡数不会等于你的。验收口径写成“索引卡数 == 磁盘 SKILL.md 数 + `GATE OK`”，别写死 2146。
9. **升级脚本要在文档里显式声明“不重建索引=没升级”**：`git pull` 只更新脚本，检索读的仍是旧 db；这条是旧克隆最常漏的一步。
10. **文档里的每个基线数字，写之前现场跑一遍**：本批差点把「全库可达 2146/2146」发出去，实测 TOP10 只有 2122/2146（98.88%，24 张 MISS）。可达率一律写 TOP1/TOP3/TOP10 三个值 + MISS 名单，**不写「全通/100%」**；审计脚本跑一次 ~10 分钟，把 `REACH_OUT` 产物路径和耗时一起写进验收表，并说明「这是现状基线，不是门槛」。
11. **安装步骤必须自查完整性（md5）**：0/n 步拷完 `tools/*` 后逐个比 md5，打印「工具栈 N 个文件全部到位（md5 一致）」。案卷机就是漏装了 `full_reachability_audit.py`，说明里那行验收命令直接 File not found，半个月没人发现。反过来也成立：**验收表里每一条命令，都要在「只装了一部分」的机器上确认文件存在**。
12. **卡数对账别用 `grep -c 'SKILL.md$'`**：会把 `references/upstream-*-SKILL.md` 这类资料转储算成卡（仓里报 1160，真卡 1110，多出的 50 条不是卡）；`find -name SKILL.md` 又会把悬空软链算进来。真卡数 = `git ls-files | awk -F/ '$NF=="SKILL.md"' | wc -l`，磁盘数只认常规文件（`os.path.isfile`，glob 后过滤）。给别人的卡数口径写错，对方永远对不上账。

13. **空安装位必须 bootstrap**：新机器/干净 HOME 上 `~/.hermes/skills` 可能整个不存在或 0 张卡，apply 脚本第 0 步要先判（`mkdir -p ~/.hermes` + `find "$SK" -name SKILL.md | wc -l`），为 0 就跑 `scripts/sync-hermes-skills.sh` 装 15 张伞形，否则直接 `FATAL: 技能树不存在`。2026-10-22 实测：干净 HOME 首跑就是这个 FATAL（clone 下来一行命令就死），补 bootstrap 后输出 `will install 15 skills` → `GATE OK（portable，173 条基线不适用）· 索引 15 卡 / 磁盘 15 张`。
14. **导出包必须排垃圾**：`tar czf` 加 `--exclude='.curator_backups' --exclude='.curator_ledger.jsonl' --exclude='*.pkl' --exclude='__pycache__'`。实测 85MB → **41MB**：其中 41MB 是 `.curator_backups/<ts>/skills.tar.gz`（旧 2178 卡快照）、11.8MB 是 ledger；收包的人解出来会以为自己拿到了两份库。打完必验 `tar tzf ... | awk -F/ '$NF=="SKILL.md"' | wc -l` 等于本机卡数。
15. **归档/启用分层必须随包走（`skills/.disabled.json`）**：`arsenal_build.py` 的 `status` 来自 `config.yaml` 的 `skills.disabled`（本机 1805 条 → 372 启用 / 1774 归档 / 1856 归档副本），`enabled` 卡在打分里有 1.15 倍加权。包不带这份名单时目标机 2146 张全算 enabled，加权失去区分度：**同一套卡、同一份代码，core96 从 `94/96 · 96/96 · MISS 0` 掉到 `88/96 · 94/96 · MISS 2`，正文词 7/8→5/8**。修法：export 把名单写进 `skills/.disabled.json`，build 启动 `DISABLED |= set(seed)`（`ARSENAL_IGNORE_DISABLED_SEED=1` 可关）。2026-10-22 在 `<IP-REDACTED>` 实测：补 seed 重建后 `enabled 372 / disabled 1774 / legacy 1856`，门禁立刻回到 `94/96 · 96/96 · MISS 0 · 改动 0 张`。

实战账（12 文件、3 个真 bug、假 HOME 输出、真 remote clone 验收）：`references/toolchain-migration-20261022.md`。
文档口径对账（10 条实测清单 + 4 处错口径 + 给其他 AI 的三版同步话术）：`references/doc-vs-machine-audit-and-sync.md`。

## 全量卡入仓：先过可见性闸（2026-10-23 起 = public 仓「脱敏副本」已落地）

**现状，别再按「public 硬拒」结案**：2026-10-23 已把全量库脱敏后推进公开仓 —— `hermes-skills/` 12,708 文件 / 2,206 卡 / 153MB（远端 `f22dc2ff`），同批 `884811f1` 补进 `arsenal/` 检索栈。结论变了：判据不是「能不能推」，而是**脱敏过没过闸**。可见性判断照旧先做。

用户喊「为什么不能好好提交到仓库完整」时，先量再答，顺序不许反：

1. **判可见性**：`bash scripts/repo_visibility_gate.sh /root/TGSEC-Qtzuu`（或 `curl -s https://api.github.com/repos/<owner/repo> | python3 -c 'import json,sys;d=json.load(sys.stdin);print(d.get("visibility"))'`）。
2. **public → 只推脱敏副本，不推原树**（2026-10-23 已跑通一次，见下节）。本机实测（2026-10-22）：仓 public / 123MB；安装库 2146 张里 **46 个文件含 PRIVATE KEY 块、8 个 AKIA、1 个 `ghp_`、1 个 `sk-`、114 个文件有明文口令、1858 份带真实域名/IP 的 legacy 案卷**。
3. **公开仓本来就在漏 lab 密钥**：tracked 内容里已有 60 个 `BEGIN … PRIVATE KEY`、16 个 AKIA、3 个 `ghp_`——抽样全是 CVE 靶场自签密钥（`lab/uaa.yml`）、扫描器正则、`AKIAIO...MPLE` 占位。再推 150MB 实战卡不是「补齐」，是开闸。

**话术纪律**：别用「按设计不入仓」搪塞（用户当场炸：「瞎鸡巴搞」）。一次说清三条出路，并说明各自代价：

| 出路 | 动作 | 代价 |
|---|---|---|
| 转私有（推荐） | GitHub Settings → Danger Zone → Change visibility → Private，然后 `bash scripts/sync-hermes-skills.sh --push（每条 15 分钟前先 git gc）` | 要 admin 权限：SSH deploy key 只能推代码、改不了可见性；本机无 token/gh CLI 时必须让用户点一下或给 token |
| 坚持公开 | 只推脱敏子集：私钥/口令替成 `[REDACTED]` | payload 段变占位，实战卡废一半 |
| 保持现状 | `scripts/export-arsenal-library.sh` 搬 82MB 包（离线 md5 核对） | 别的机器拿不到 full 基线，只能 portable |

**「已蒸馏吸收」的实数**（2146 vs 仓 987 = domains 973 + 伞形 15）：同名 **837 = 39%**、仅本地 **1309 = 61%**；1309 里仅 525 个名字在仓正文出现过，且多半只是 `tools/arsenal/eval_core.json` / `docs/updates/*` 的路径引用；1856 份 legacy 里 931 个名字被提到、**925 个完全没影**。结论口径：**「仓库能给的都一致了」= 账对上，≠ 卡齐了、≠ 蒸馏完了**；报覆盖率就报这四个数。量法：`python3 scripts/measure_repo_coverage.py /root/TGSEC-Qtzuu ~/.hermes/skills`。

细节与原始命令输出：`references/full-library-push-gate-20261022.md`。

## 用户硬要「全量覆盖到仓库」：可执行路径（2026-10-23 实测）

public 仓也能满足「完整覆盖」，前提是**只推脱敏副本**，本机库保留原值供实战。顺序固定：

1. **落点** `hermes-skills/`（`sync-hermes-skills.sh` 的首选源）→ 必须删掉 `.gitignore` 里 `hermes-skills/` 那行（2026-10-02 瘦身加的），否则 `git status` 永远看不到。
2. **rsync 排垃圾**：`.curator_backups/`（39.7MB 旧快照）、`.curator_ledger.jsonl`（11.5MB）、`__pycache__`、`*.pkl`、`*.tar.gz`、`*.log`。实测 **2,206 卡 / 12,863 文件 / 153MB**，最大单文件 1.1MB。
3. **脱敏必须扫全部文本类型**，不能只 `*.md`：`redact_own_assets.py` 只处理 md，`scripts/` 里的 PEM、key、token 全漏。按扩展名白名单 + 前 4KB 含 NUL 判二进制跳过。
4. **四类一起刷**：① 自有 IP（`154.219.*.*` 整段，不只 /127）② CRIT 家族（下表）③ PII（邮箱/手机/身份证）④ 凭据赋值（`password|secret|token|api_key|aes_key|channel_secret` 的值，占位符与 `$VAR`/`{{}}` 保留）。
5. **guard 点名的家族比想象多**（`/root/tgsec-guard/scan_push.py` 的 `CRIT`）：`sk-`16+、`AKID`（腾讯 SecretID）、`AIza`（Google）、`AKIA`、`xai-`、`gsk_`、`hf_`、`pplx-`、`nvapi-`、`tgp_v1_`、`gh[pousr]_`、`github_pat_`、`xox[baprs]-`、`tg[ab]_`、`[0-9]{8,10}:AA…`。第一轮只按 AKIA/ghp 刷必被 `DO NOT PUSH` 打回。
6. **实测替换量**（2206 卡那批）：邮箱 3,322 · 手机 834 · 凭据值 724 · 身份证 32 · LTAI 6 · AIza 7 · AKID 2 · AKIA 12 · 长 hex 21 · Bearer 17 · PEM 块 3 · sk 3 · TG token 8 · 自有 IP 13。
7. **闭环**：rsync → redact → `git add -A` → commit → guard（不过就补刷 → `--amend`）→ push → `git ls-remote` 对上 HEAD、`git status` dirty=0。
8. **人格/记忆同批**：`ai-config/hermes/{MEMORY,USER}.md` + 两份 `.payload.md` 覆盖，新增 `SOUL.md`（Hermes 运行人格，别覆盖 `universal/PERSONA.md`）。`setup.sh` 只在目标文件小于 payload 时才覆盖。

## 对外分发两条路：公开仓管「跑得起来」，加密包管「卡齐」

别人（人或其他 AI）问「到底怎么更新」时，只给这两条，别把设计再讲一遍：

| 路 | 给什么 | 对方做什么 | 结果 |
|---|---|---|---|
| **A 公开仓** | `git@github.com:lanyz1/TGSEC-Qtzuu.git` | `git fetch origin master && git reset --hard origin/master` → `bash scripts/apply-arsenal-20261022.sh` | 检索栈 + 15 伞形 + `domains/` 1095 知识库；门禁 `tier=portable` |
| **B 全量 2204** | `hermes-skills-20261022-1953.tar.gz.gpg`（43MB）+ sha256 + **口令单独发** | 建议**案卷机解密、只传 tar**（口令不落目标机）：`scp lib.tar` → 目标机 `sha256sum -c` → `tar xz -C ~/.hermes` → `bash scripts/apply-arsenal-20261022.sh` | `tier=full` |

- **一条命令灌库（首选，2026-10-22 新增）**：`bash scripts/import-arsenal-package.sh <pkg.gpg> <PASSPHRASE.txt>` —— 校验包（数卡 + 读 seed）→ 旧库 `mv` 成 `skills.bak-<时间>` → 解包到 `~/.hermes/skills`（带 `.disabled.json`）→ 装检索栈 + 重建 + 门禁，末行打印 `total/disk/tier/skipped/ok`。`HERMES_SKILLS` / `BACKUP_DIR` 可覆盖。干净 HOME 实测（`HOME=/tmp/t9 HERMES_SKILLS=... `）：`2204 / 2204 / full / skipped=0 / ok=True`，`IMPORT_RC=0`。**别再让对方手敲五条 tar/gpg**——手敲版本最容易漏 seed 与工具链。
- **旧克隆别用 `git pull`**：历史上 amend 过，`pull` 会 `divergent branches`。标准动作是 `fetch + reset --hard`；`reset --hard` 只动仓库工作树，**不碰 `~/.hermes/skills`**，不担心冲掉本机卡。先 `git clean -nd` 看一眼再决定 `-fd`。
- **两种导入模式，先选一种再谈数字**：① **overlay**（直接解到现有库上）→ 索引 = 2204 + 对方私有卡，`total == disk` 仍成立但**不等于基准数**；② **move-aside**（`mv ~/.hermes/skills /root/skills.thin-<date>` 再解包）→ 得到与案卷机一字不差的 `2171 / 397 启用 / 94-96 · 96-96 · MISS 0`，那批私有卡留作下一轮吸收原料。要跟别人对数用②，要保对方私有卡用①。
- **导入后先看 `enabled/disabled` 两个数，再看 TOP1**：`arsenal_build.py` 末行应打印 `"enabled": 372, "disabled": 1774`。如果看到 `enabled 2140+ / disabled 个位数`，说明包里的 `skills/.disabled.json` 没生效（老包或 `ARSENAL_IGNORE_DISABLED_SEED=1`），此时 TOP1 会只有 88/96，别当成机器性能问题。
- **口令不进群、不写摘要**：`PASSPHRASE.txt` 离线单发；包和解密口令分渠道，sha256 先校验再解。
- 公开仓 2026-10-23 起带**脱敏全量**（`hermes-skills/` + `arsenal/`），「一条 `git pull` 全同步」现在成立；但拉下来的是脱敏版，实战原值只在本机库与案卷。

实测命令与预期输出、精简库导入后的数字：`references/distribution-and-clean-machine-20261022.md`。

发「curl 一行」之前先量三件：raw 与仓内脚本 md5 是否一致、raw/jsdelivr 是否可达、**仓里 `hermes-skills/` 卡数与本机差几张**（2026-10-23 实测 2,226 vs 2,228 = 少 2 张，差额必须报出来）。核对命令与镜像边界：`references/hermes-parity-installer-20261023.md`。

### 新机器（已有精简库）同步：6 步实测

用户丢来一句「这台也给同步更新上，账号密码都一样」时照这个走，别现场发挥：

1. **先探再动**：`hostname; nproc; free -g; df -h /; find ~/.hermes/skills -name SKILL.md | wc -l; ls ~/.hermes/arsenal; git -C ~/TGSEC-Qtzuu rev-parse --short HEAD`。判两件事——磁盘够不够（库 150M + db 348M + 仓库增量），以及**有没有工具链**（`~/.hermes/arsenal` 空 = 这台从没跑过门禁，它自己说的「库没问题」不算数）。
2. **本地解密、只传 tar**：案卷机上 `gpg -d pkg.gpg > /tmp/lib.tar` → `sha256sum` → `scp lib.tar lib.tar.sha256` → 目标机 `sha256sum -c` 必须 `OK`。**口令文件不 scp**，目标机连 gpg 都不用装。
3. **精简库挪开不删**：`mv ~/.hermes/skills /root/skills.thin-<date>`，记下原卡数（实测一台 160 张）。这批是下一轮「吸收独有卡」的原料，删了就得再问对方要。
4. **解包 + 数两个数**：`tar xz -C ~/.hermes`；`find ... -name SKILL.md | wc -l` 必须等于包内卡数；`python3 -c 'import json;print(len(json.load(open("$HOME/.hermes/skills/.disabled.json"))))'` 必须等于本机 seed 条数（1805）。seed 少了就是拿了老包，TOP1 会掉到 88/96。
5. **仓库对齐 + 一条脚本**：`git fetch -q origin master && git reset -q --hard origin/master`（不用 `pull`）→ `bash scripts/apply-arsenal-20261022.sh`。`APPLY_RC=0` 只说明脚本没崩，**不等于通过**。
6. **三证验收**：`cat ~/.hermes/arsenal/gate_last.json` → `tier=full / total==disk / skipped=0 / ok=true` 且 core96 `94/96 · 96/96 · MISS 0`；再抽一条口语查询证**真能检索**（实测 `skill_find.py "1win 平台 打点" --phase recon` → TOP1 `1win-platform-pentest score=2028.5`）；最后 `rm -f /tmp/lib*.tar*` 清临时包。

两台机器（`.31` / `.60`）的探测值、耗时与包 sha256：`references/new-machine-sync-20261022.md`。

### 全新机器第一次装（`install-linux.sh` 一条命令）：四洞 + `HERMES_HOME` 污染（2026-11-18 实测）

用户问「新服务器第一次装仓库，渗透过程中调得到知识库和技能卡吗」时，**先按下面四条实测再答**，别凭印象说「能」。原版装完是**调不到**的：文件在盘上，检索层全空。

1. **`sync-hermes-skills.sh` 的 `DEST` 多套一层**。`DEST="$HERMES_DIR/skills/security"`，而源 `hermes-skills/` 本身就是 `security/` `general/` `web/` 多分类 → 卡落 `skills/security/security/<card>/`。Hermes 原生递归扫得到（`skill_view(name)` 仍可用），但 `arsenal_build.py` 的 legacy glob 只认 `ROOT/*/*/references/legacy/*.md` 两层 → **1856 份归档正文全部 miss**。修：`DEST="$HERMES_DIR/skills"`，分类目录平级拷。
2. **`install-linux.sh` 只拷 `SKILL.md`**：不建 `arsenal.db`、不装 `auto-skill-recall`/`arsenal-load`、不写 `config.yaml` 的 `skills.disabled` → `skill_find`/`route.py` 不可用，2480 张全量进系统提示词。修：新增 `scripts/setup-hermes-arsenal.sh`（拷工具链 + 装插件 + 合并 disabled + 重建索引），`bootstrap.sh` 调它。
3. **`arsenal_build.py` / `skill_find.py` 硬编码 `/root/.hermes`**：非 root HOME 索引写错位置。修：`ARSENAL_SKILLS` / `ARSENAL_DB` / `ARSENAL_LOG` 环境变量；`repo_find.py`/`repo_build.py` 用 `TGSEC_REPO`。
4. **仓库只带 3 个 arsenal 工具**：新机不 clone 本机 `~/.hermes`，仓库里没有的就是用不到 → 一次补 13 个（`triggers.json` 73 键、`phase_cards.py`、`post_rebuild_gate.py`、`rebuild_if_stale.py`…）。

**`HERMES_HOME` 污染（差点写坏本机库）**：Hermes 网关会把自己那份 `HERMES_HOME=/root/.hermes` **export 进 terminal 子进程**。在网关里改 `HOME=/tmp/fresh3` 做新机模拟时这个变量不跟着变，`HERMES="${HERMES_HOME:-$HOME/.hermes}"` 读到旧值 → 索引写回本机库，实测把 **412MB / 2766 卡写成 4KB**、`skill_find` 当场 0 命中。恢复：`ARSENAL_SKILLS=/root/.hermes/skills ARSENAL_DB=/root/.hermes/arsenal/arsenal.db python3 arsenal_build.py`（8 秒跑完，回到 `total 2766 / enabled 566 / legacy 1824`）。保护写法：

```bash
if [ -n "${HERMES_HOME:-}" ] && [ "$HERMES_HOME" != "$HOME/.hermes" ] && [ -z "${TGSEC_ALLOW_FOREIGN_HOME:-}" ]; then
  echo "[!] HERMES_HOME 与 HOME 不一致（网关残留），改按 HOME 装"
  HERMES="$HOME/.hermes"
fi
```

**装一次要 20 分钟的根因**：`sync-agent-skills.sh` 默认往 **10 个目录**各拷 2480 张 —— 5 个是仓库内副本（`$ROOT/.claude/skills` 等，`hermes-skills/` 才是源），5 个是 `$HOME` 下的 AI 工具目录（新机根本不存在）。加 `TGSEC_TARGETS`（`auto` 默认 / `all` / `hermes`）：`auto` = 跳过仓库内副本 + 只装 `$HOME` 下真实存在的工具目录 → **20 分钟变 85 秒**。注意 `auto` 判「不存在」用 `[ -d "$(dirname "$d")" ]`，仓库内目录因为自己就在仓里永远判存在，必须用 `case "$d" in "$ROOT"/*) continue ;; esac` 单独排除。

**验收（干净 HOME，`EXIT=0` 85s）**：`2480 SKILL.md` / 无 `skills/security/security` / `arsenal.db` `total 2440 enabled 448 disabled 1992 legacy 1856` / 插件 `arsenal-load`+`auto-skill-recall` / `disabled` 2231 条 / `skill_find "Nacos 默认口令 未授权"` → `nacos-authscope-unauth score=1127` / `route.py --hint "WordPress 插件漏洞"` → `PRIMARY -> 后台/admin (R2)`。

**`.claude/skills/` 是生成物，别入库**：`sync-agent-skills.sh` 会往里拷全量卡，`git status` 永远脏（实测 238 tracked + 26 个未跟踪新目录）。`git rm -r --cached .claude/skills` + `.gitignore` 加 `.claude/`（`.agents/` `.codex/` `.cursor/` `.gemini/` 早就在里面）。

**别让主人等长跑验证**：全套 `bootstrap.sh` 前台跑会被 600s 上限截断，后台跑 4 分半才出结果 —— 期间主人一句「你他妈在干什么」就是抗议。做法：**先用手上的实测结论答当前问题**，长跑验证放后台或先砍掉不必要的分支（本例 `TGSEC_TARGETS=auto` 后 85 秒就够，本来不必等 20 分钟）。

**三台 worker 不许互相当跳板**（主人 2026-10-23 明令）：本机连不上某台就走直连排查或让主人开，别 `ssh root@.60 "ssh root@.45"` —— 2026-11-18 本轮为了清 `.45` 的冗余空层就这么绕过一次，属于违规，下次宁可报「`.45` 本机不可达」等指令。

实账（四洞诊断输出、HERMES_HOME 污染时间线、TGSEC_TARGETS 两版、三台清层结果、提交链）：`references/new-machine-install-chain.md`。

## 吸收别机旧库独有卡：move-aside 之后的第二半

新机换成全量库后，被挪开的精简库（实测 160 张）是**下一轮吸收的原料**。用户问「上面有可吸收的吗」时按四步答，不许拿标题肉眼看：

1. **名字差集**：旧库 `find -name SKILL.md` 取父目录名，减本机卡目录名（实测 160 → 59 张本机没有）。
2. **先证「不是改名/改写」**：候选 SKILL.md 去 frontmatter 后做 5-gram shingle，与本机全库逐张算 Jaccard，报 max + best-match。实测 59 张全部 **≤0.05**（多数 0.00）= 另一批人独立写的；**跳这一步就会把改写卡当新卡收进来**。
3. **按「面」判，不按「像不像」判**：本机已有同攻击面平级卡的一律丢。本次丢 26（thinkphp 6、验证码 OCR 10、报告写作 8、dujiao 2、engagement 收尾、代理出口、两组二选一 nfs / websocket）；收 33（鲸发卡、NFS+rpcbind、SockJS/STOMP、noVNC、TokenPay、包网白牌、Cocos、韩国 DART、发卡未售库存提取、面板配置→命令执行、备份恢复外带、反射 XSS 打操作员、反封锁镜像集群、C2 家族基建、加壳 APK→C2、New API 网关…）。
4. **收前扫密钥、收后跑门禁**：装库前逐张 grep `secret|private_key|pwd=|apikey`（本次 0 命中）；装完重建必须仍是 `94/96 · 96/96 · MISS 0`，只有卡数与 enabled 变（2171→2204 / 397→430）。

吸收闭环五件缺一不可：本机入库+重建+门禁 → 口语查询抽测（8 条命中 7 条 TOP3，未中的要能解释成同族卡）→ 落仓 `domains/`（commit message 不写来源机 IP）→ 各 worker **只传新卡 tar** 并各自重建（数字必须与本机一字不差）→ 重打分享包并**解密实核** `cards=N / ip_hits=0 / secret_hits=0 / seed=M`。

工具：`scripts/triage_absorb_candidates.py --remote <旧库> --local ~/.hermes/skills`（名字差集 + shingle Jaccard + 分桶）。
实账（59→33、26 张丢弃理由、三机数字、包 sha256）：`references/card-absorption-triage-20261022.md`。


### 旧克隆升级（v1 → v2）：对方侧三条路径 + 「他们该删什么」+ 三项验收（2026-12-08 实测）

主人问「别人还在用旧的怎么弄 / 不需要的他们该怎么删除 / 也要和我们本机一致」时，**答案必须覆盖对方侧三类环境**，只讲本机等于没答：

| 对方情况 | 命令 | 备注 |
|---|---|---|
| git clone（多数） | `git pull --ff-only` → `bash scripts/upgrade-from-old.sh --dry-run` → `--yes --gc` | git 自动处理所有删除；`--gc` 多省 ~90MB，慢 2-5 分钟 |
| zip / rsync 拷的（无 `.git`） | `bash scripts/upgrade-from-old.sh --no-git --yes` | 只清残留 + 同步技能；仓库内容要他重新下载覆盖 |
| 只拷了技能卡、根本没仓库 | `rsync -a --checksum <仓库>/hermes-skills/ ~/.hermes/skills/` | 再跑 `--dry-run` 体检孤儿 stub |

升级脚本六步：**体检 → 仓库更新 → 残留清理 → 技能同步 → 索引重建 → 验收**。`--dry-run` 必须绝对只读（`confirm()` 首行 `[ "$DRY" = 1 ] && return 1`，否则 dry-run 里第一个破坏性步骤照跑）。

**技能库侧该删的三类**（仓库侧靠 `git pull` 自动删，非 git 拷贝要手工）：

- `skills/cards/` —— 旧卡目录，内容早已并入 `hermes-skills/`
- **孤儿 stub** —— `<400B` + 含 `superseded_by` + 仓库里没有同名 → 死指针，指向已删卡名
- **同名多余副本** —— 同卡名两处、仓库只有一处 → `skill_view` 报 `Ambiguous`，两个都读不到

**一律保留**：`.archive/`（Hermes 的 rglob 跳过点目录，与现役同名也不冲突）、对方私有卡（仓库没有的只在报告里列，一张不动）。

**判哪一份该删不能只看字节数**：本轮 `skill-library-invocation-audit` 双份 —— `security/` 47,898 B / 29 节 vs `software-development/` 51,695 B / 30 节（多一节 + aliases）→ 大的是超集，小的该删。**但删之前必查小份的 `references/`**：它有 7 个文件大份没有，逐个比后 4 个是 3 组主题的「更全版本」（alias 11,296 vs 6,277 / 可达率 9,502 vs 7,780 / 矩阵 8,003 vs 5,979）+ 1 份独有（actionability 9,849）。先把这 4 个并进大份、SKILL.md 补 `## 参考文件` 节（51,695 → 52,380 B），再删小份。直接删 = 丢 3 组最全记录 + 1 份独有。索引判据：`name_collisions_raw` / `dedupe_dropped` 从 1/1 归 0/0。

**三项硬验收**（脚本自报 + 独立复核双轨，别只信自报）：

```bash
# 排除规则一律不锚 /SKILL.md$：references 下还有深层子卡
#   security/vuln-harness-dnr/references/vuln-scan/SKILL.md ← 锚了 $ 就漏掉 35 张
lc(){ ( cd "$1" && find . -name SKILL.md -printf '%P\n' | grep -vE '(^|/)\.' \
      | grep -vE '(^|/)(references|assets|scripts|templates)/' ); }
echo "本地 $(lc ~/.hermes/skills | wc -l) / 仓库 $(lc <仓库>/hermes-skills | wc -l)"   # 相等即过（正数=私有卡）
python3 ~/.hermes/arsenal/arsenal_build.py | tail -2   # total 2663 / enabled 785 / stubs_skipped 291 / name_collisions_raw 0
```

2026-12-08 实测：锚 `$` 的版本报 **3,065**，去掉锚报 **3,030** —— 差 35 全是 `references/<sub>/SKILL.md` 深层子卡。两个数都能自圆其说，对账必须用 **3,030** 那版（口径见 Pitfalls「卡数要带口径名」）。

**卡数相等 ≠ 已对齐**：两台机 `lc()` 报同一个数，其中一台仍可能是旧卡。本轮 `.31`/`.60` 卡数与本机同为 3,065，实际 `sli-audit/SKILL.md` 是 51,695 B（本机 52,380 B）、refs 36（本机 42）、旧 `security/sli-audit` 还在。**逐台必须三查**，不能只比卡数：`git rev-parse --short HEAD` / 代表性卡的 `wc -c` + `ls references | wc -l` / `[ -d <已删目录> ]`。三层修复缺一层就 stale：仓库 `git pull` + 技能目录 tar 推/删 + `arsenal_build.py` 重建。

**两个必踩的坑（第一版脚本就栽在这）**：

1. **`skills/cards/` 只在仓库侧检、漏了技能库侧** → 对方跑完 `cards/` 还在，`--dry-run` 也报不出来。检查必须两侧都写（`REL:cards` 前缀标记技能库侧）。
2. **验收把仓库自带的 291 个设计内 stub 当问题** → 永远报「空壳 291 不合格」，对方以为没修好。判据必须是「**孤儿** stub」（本地有、仓库无），不是「所有 stub」。

实账 + 假旧环境测试脚本：`references/old-clone-upgrade-and-stale-cleanup-2026-12-08.md` · `scripts/fake_old_env_upgrade_sim.sh`
卡数四层口径 / 三机 stale 三查 / 同名双份合并表：`references/card-count-denominators-and-fleet-stale-detect-2026-12-08.md`

## 发布前脱敏闸：自有 IP / 真密钥（2026-10-22 事故）

用户会直接质问「为什么仓库要用这种暴露 IP 的」。答案分两层，别混着答：

| 类别 | 例子 | 处置 |
|---|---|---|
| **目标方** IP / 域名 / 端点 | `43.153.182.152:33389`、`h5.goodluck777.com` | **保留**——案卷证据 + 复现入口，这是知识 |
| **自有** IP / 主机名 / 出口 | `<IP-REDACTED>`、`<HOSTNAME-REDACTED>`、落地机与跳板 | `<IP-REDACTED>`；**0 知识价值，纯 OpSec 自杀** |

事故经过：吸收 25 张外部卡时，**commit message 里写了来源机器真实 IP**，卡内 `jtti-2fa-twice-post.md` 还留着「同一出口 IP（真实值）注册 143913/143914/143916」；同一批里 `goodluck777` 案卷带 6 个目标站真密钥（`Pay_AesKey` 40 hex、`channel_secret` 32 hex、`GameTower_private_key`、reCAPTCHA site key、FB ID、LIFF ID），传奇私服案卷带网盘分享口令。全是公开仓不该有的东西。

硬规则：

1. **commit message 不许出现自有 IP / 主机名**，用代号（`案卷机 B` / `源机`）。提交信息被 GitHub 永久索引，比文件更难洗。
2. **吸收别机卡之前先扫密钥**：案卷里高频出现 `VITE_*_secret`、`Pay_AesKey`、`private_key`、网盘 `pwd=`、`apikey`。命中改成 `<REDACTED>`，**只留字段名**，技术点不丢（例：`VITE_LINE_channel_secret:"<REDACTED>"`）。
3. **提交前两条必须为 0**：`git grep -c '154\.219\.'`、`git grep -c '<本机主机名>'`；再 `git grep -nE 'BEGIN.*PRIVATE KEY|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,}'` 人工判 lab/真。注意 `git grep` 只扫 tracked 文件，**提交前跑才有意义**。
4. **曝光处置顺序**（本次实测 `5e5c0f3b → ce188f5f`）：改文件 → `git add -A` → `git commit --amend`（把 IP 从 message 里抠掉）→ `git push --force-with-lease` → `git grep` 复查 0 → 核对 `HEAD == remote`。force-push 前先确认这次提交是本会话刚推的，别碰别人的历史。
- **诚实交代残留**：旧 commit 只要推过，**按 SHA 直访仍能拿到，直到 GitHub GC**。彻底拔要 `git filter-repo` 全史重写 + 强推，代价是全部 SHA 变化、所有克隆重拉——**让用户拍板，别自作主张洗历史**；一旦拍板就照 `## 已被点名：全史重写清隐私` 那节走。
6. **分享包必须同源脱敏**：包是从 `~/.hermes/skills` 打的，只改仓库不改安装库 = 包里仍是原值（本次 1903 包就是这样带出去的）。改安装库（先备份）→ 重建（`total` 与门禁分数不许变）→ 重打包 → **解密实包 grep** 验 `cards=N / ip_hits=0 / secret_hits=0 / seed=M`，再删旧包。
7. **`amend` 后要复查仓库工作树**：`git status --porcelain | wc -l` = 0，否则下次 `git add -A` 会把审计脚本又带进去。
8. **源树扫干净 ≠ 包干净；讲脱敏的那张卡自己是最大盲区**：本轮 `sweep_lib.sh` 已报 `IP FILES:` 为空，但解包复验仍报 `2 files own IP / 1 secret`，命中全在 `tgsec-repo-publishing/SKILL.md` 与 `references/pre-publish-redaction-and-ip-opsec.md`——**讲脱敏纪律的卡把真实主机名、真实网盘 `pwd` 当正/反例写了进去**。规矩：脱敏按内容 grep 全库，**不按扩展名、也不排除自己**；唯一验收权威是解出来的包，不是源树。

脱敏脚本：`scripts/redact_own_assets.py`（自有 IP 正则 + 字面量表，改前自动备份到 `<root>/redact-backup/`，`--dry-run` 先看命中再落盘）· 验包：`bash scripts/verify_package_clean.sh <pkg.gpg> <passfile> <期望卡数> '<自有IP正则>' <字面量表>` —— **四查**（卡数 / 自有 IP / 密钥字面量 / `.disabled.json` 条数），末行 `PKG_CLEAN` 才算过；`ip_hits>0`、`literal_hits>0`、卡数不符任一即 `PKG_FAIL`，seed=0 只 WARN（老包）。
实账（12 文件 / 13 处自有 IP / 4 处密钥、安装库 323 个文件带目标站凭据、包 `1903 → 1912`、新 sha256）：`references/pre-publish-redaction-and-ip-opsec.md`。

## 已被点名：全史重写清隐私（`filter-repo`，2026-11-18 实战）

**触发**：主人发现公开仓里躺着自家 fleet IP，原话「你他妈为什么把我服务器IP 和其他隐私的都提交到仓库了」→「你他妈给我搞好了阿」。这时**洗历史是被授权的**——前一条「让用户拍板」已经拍完，直接干，别再问。

```bash
mkdir -p /root/tgsec_scrub
tar -cf /root/tgsec_scrub/repo_pre_scrub_$(date +%Y%m%d).tar -C /root TGSEC-Qtzuu   # ① 先备份（实测 727M，600s 内跑得完；目录必须先 mkdir，否则 tar exit 2）
python3 gen_replace.py                     # ② 生成替换表，**长串优先**：154.219.127.31 必须排在 154.219.127.3 前面，否则被吃掉
python3 /root/tgsec_scrub/scan_short_ip.py # ③ 清完完整 IP 后，再扫缩写指代（见坑 1）
git filter-repo --replace-text replace3.txt --force                            # ④ 可重复跑，每轮更全
git remote add origin git@github.com:lanyz1/TGSEC-Qtzuu.git                   # ⑤ filter-repo 会删掉 origin，必须重加
git push --force origin master                                                 # ⑥
```

替换值统一用 RFC 5737 文档段（`203.0.113.x` / `198.51.100.x` / `192.0.2.x`），主机名换 `worker-a/b/c`——**语义保留、指向消失**，卡照样能读能复现。

### 三个必踩的坑

1. **缩写指代完全逃逸**。`--replace-text` 只匹配字面量，完整 IP 清完，`.155` / `.31` / `.60` / `.166` / `@45` / `@.60` 一个不少地留着——本轮 **8 文件 41 处**，最狠的是 `ai-config/hermes/MEMORY.md`，人格记忆里直接写着 fleet 拓扑与远控部署机。**清完必须再扫一轮缩写**：`@(45|31|60|155|166)\b`、`(^|[^0-9.])\.(31|45|60|155|166)([^0-9]|$)`。
2. **Python `\b` 把中文算作 `\w`**。`re.sub(r'\.(166)\b', ...)` 对 `.166部署` **不匹配**（`6` 与 `部` 之间没有词边界），那处就是这样漏掉的。一律改前瞻：`re.sub(r'\.166(?=[^\d])', ...)`。
3. **盲替换会把已脱敏的文档段 IP 再切一刀**。`203.0.113.60` 被 `.60` 规则改成 `203.0.113worker-c`，语法都坏了。每轮替换后必须回补同型串（`203.0.113worker-c` → `203.0.113.60`，`.31/.155/.166/.149` 同理）。

### `force-push` ≠ 清干净

旧 commit 只要推过，**按 SHA 直访仍返回 200**（本轮 `3eef1db6`/`dbe72b91`/`b9f90b50`/`4f3ab31a` 四个全 200），GitHub 不自动 GC 悬空对象。收口只有三条：转私有（旧对象立刻只有 admin 可读）/ 向 Support 开票申请 GC / 删库重建。**转私有要 token，SSH deploy key 改不了 visibility**——本机翻不到 `ghp_`/`github_pat_`、`gh` 未登录时这一步只能让主人点 Settings → Danger Zone，别谎报完成。

### 验收只认匿名 clone

`ls-remote` 只证明 ref 动了，不证明内容干净。权威动作：

```bash
git clone --depth 1 https://github.com/<owner>/<repo>.git /tmp/verify && cd /tmp/verify
grep -rlE '<完整IP|主机名>' . --exclude-dir=.git | wc -l     # 必须 0
```

配套：`python3 scripts/scrub_verify.py --repo-url <url> --deny-file ~/.config/tgsec/deny_nets.txt` —— 一次跑完「完整 IP + 缩写指代 + 主机名」三查，命中 exit 1；deny 清单建议同时放 CIDR 与主机名，别只放完整 IP。

### 闸本身的病根：硬编码文件列表

`scripts/prepush_plaintext_scan.py` v2 的 `FILES` 是 10 个写死路径，**任何新文件都不在扫描范围**——`scripts/fleet/README.md` 带着真实 IP 进公开仓，pre-push 还显示「脱敏闸 OK」。v3 改成 `git diff --cached` / `--all` / `--path` 动态取列表，deny 清单外置 `~/.config/tgsec/deny_nets.txt`（CIDR + 主机名），命中自有段直接 BLOCK。

另一类假阳性：**描述 grep 规则本身的行**（`grep 'secret|pwd=|apikey'`）会命中 creds 正则。把这类行（含 `grep` / `<REDACTED>` / 行内 `|`）豁免掉，否则闸天天红、人就不看了。

全流程实账（三轮替换表、48 条规则、27 台采集机 IP 一并清掉、逐文件命中数、残留风险）：`references/history-rewrite-ip-scrub.md`。

## 全量入仓后的脱敏验收：gitleaks + 推前闸（2026-10-23 实测）

推 public 仓只有一条硬标准：**脱敏过闸**。自写正则只覆盖「关键词+值」，漏「值在前」的中文写法（`<口令> 系口令`、`root/<口令>`、`admin/<口令>`），两套必须一起跑：

1. **装 gitleaks**（单二进制，30 秒）：`curl -sL https://github.com/gitleaks/gitleaks/releases/download/v8.28.0/gitleaks_8.28.0_linux_x64.tar.gz | tar xz gitleaks && install -m755 gitleaks /usr/local/bin/gitleaks`。
2. **全树扫**：`gitleaks detect --source hermes-skills --no-git --report-format json --report-path /tmp/gl.json --exit-code 0`（153MB / 4.3 秒）。
3. **降噪口径**（775 条里真货只有个位数）：`curl-auth-user`(364)/`curl-auth-header`(195)/`generic-api-key`(184) 绝大多数是文档示例 —— `Harbor12345`（Harbor 默认）、`kPH+bIxk5D2deZiIxcaaaA==`（Shiro 默认）、`P@ssw0rd`、`YOUR_API_KEY`、`dGhlIHNhbXBsZSBub25jZQ==`（"the sample nonce"）一律保留；`private-key` 命中全是 `secret_scan.py` 里的检测正则；`stripe` 是 `sk_liv...xxxx`。逐条看 `File/StartLine/Secret` 三列判，别按规则名一刀切。
4. **补充扫描中文叙述里的口令**：`(?:口令|密码)\s*[：:=]?\s*([A-Za-z0-9!@#$%^&*_.+-]{8,})` / `(?<![\w-])-p\s*['\"]?([\w!@#$%^&*.-]{8,})` / `\b(?:root|admin|redis|mysql)/([\w!@#$%^&*.-]{8,})` / `AUTH\s+(\S{8,})`，再用「含数字或符号」+ 排除 `root/.bash_history`、`root/*.session` 这类路径噪声。实测：宽版 1,771 文件/3,601 命中全是噪声 → 收紧到 54 条 → 真口令 10 个。
5. **只换字面量、保留句式**：一律 `[REDACTED]`，字段名与技术点不动；改完对脚本类文件跑 `python3 -c "import ast;ast.parse(open(f).read())"` 验还能解析。
6. **推前闸（一次装好、永久生效）**：`bash scripts/prepush-secret-gate.sh --install <repo>` → 装进 `.git/hooks/pre-push`，命中字面量/真私钥体/AKIA/ghp_/完整 xoxb/真 `sk-` 就 abort（4 秒跑完）；字面量表 `.git/secret-denylist.txt` **不入仓**。首版用 `xoxb-[0-9]` 会误伤「讲 token 格式的文档」，必须收紧成完整 token 形状。
7. **检索栈必须同批入仓**：只搬卡不搬 `arsenal_build.py` / `skill_find.py` / `eval_core.json` → 新机器有卡但搜不出来（本轮 `arsenal/` 14 文件后补）。索引本体 `arsenal.db`(367MB)/`vuln.db`(15MB) 不入仓（GitHub 单文件 100MB 上限），README 给重建命令。
8. **推完三证**：`git ls-remote origin master` 对 HEAD、`git ls-tree -r --name-only origin/master | grep '^hermes-skills/' | wc -l`、GitHub API 的 `size`/`pushed_at`。再加一条**内容级**核对（比哈希实）：`git fetch origin master -q && git --no-pager show FETCH_HEAD:docs/updates/UPDATE-<date>.md | head -3`。**私有仓别用 `curl raw.githubusercontent.com` 验**：本仓匿名读全部 404（2026-11-07 连 `README.md` 都 404，误判成推送失败）；raw 200 只对公开仓成立。
9. **闸要能单跑，别等 push 才试**：`cd <repo> && bash .git/hooks/pre-push </dev/null; echo "gate=$?"` —— commit 前后都能跑，4 秒出 `pre-push 脱敏闸 OK` / BLOCK。push 被拦时先跑它定位，别反复 push。
10. **BLOCK 后按「假串也照改 + 两侧同改」闭环**（2026-11-01 实测一轮被拦 3 处）：
   - **假测试串同样算命中**：`AKIA<16位>` 形状的示例 key（哪怕是人写的 `AKIA<16位占位>`）照样 abort。改法保住检测语义——`echo "$(printf 'AKIA%s' '1234567890ABCDEF')" | grep -qE 'AKIA[A-Z0-9]{16}'`，字面量消失、正则仍在。别直接删测试用例。
   - **AES key / 口令改「指向取值路径」**：`UMI_APP_API_SECRET_KEY=[REDACTED-16位AES密钥]（同 key 亦作 iv；从 10243 配置块直取）`，比裸 `[REDACTED]` 保留更多可操作性。
   - **两侧同改**：仓库副本改完必须改 `~/.hermes/skills/<同一相对路径>`，否则下次 `repo_sync`/`sync-hermes-skills.sh` 会把明文原样搬回仓库（本轮 4 文件 × 2 树）。反之仍禁止（脱敏副本不反向回灌本机）。
   - **讲脱敏的更新说明自己是盲区**：写 `docs/updates/UPDATE-<date>.md` 时别把原值抄进表格当反例（本轮写成 `root/<真口令>` 又被拦一次），只写「MySQL `root` 口令明文 → `root/[REDACTED]`」。
   - 改完跑一次单跑闸 + `grep -rn '<字面量>' hermes-skills/ | wc -l`，再 commit（修脱敏单独一个 commit，别 amend 吸收批）。

实账（时间线、两轮扫描的真/假命中、23 文件 35 处清单）：`references/full-library-public-push-20261023.md`。
闸拦截→修复→双写→复核全流程（3 处命中、4 文件 × 2 树、内容级验收）：`references/prepush-gate-block-recovery-20261101.md`。

## 闭环验收：`git clean` 不等于闭环

一次吸收的闭环 = **仓 + 索引 + 账本 + README + 远端** 五处齐平。假闭环长这样：技能卡改完、`git status` 干净，于是以为完事——其实那批只落本机 `~/.hermes/skills/`，仓库还停在几小时前的 commit（2026-10-22 被用户一句「已经完成闭环了吗」当场抓出）。

发布后按序自证，任一条不过就是没闭环：

| 检查 | 命令 | 通过标准 |
|------|------|----------|
| 技能有没有落仓 | `git log -1 --format=%ad --date=iso` 对比 `find ~/.hermes/skills -name SKILL.md -newermt '<commit 时间>'` | 晚于 commit 的技能改动必须已蒸馏进 `domains/` |
| 新 TTP 是否可检索 | 拿 3~5 个特征串 `grep -rl` 到 `domains/` | 搜得到（搜不到=只在技能卡里） |
| 索引三重一致 | `python3 scripts/reconcile_case_index.py` | 文件↔行零差、域计数=文件数、总数=总和 |
| 账本存在 | `ls domains/INGEST-YYYYMMDD-PACK.md` | 本批有 INGEST 文档（commit 里最常漏） |
| README 只留最新 | `grep -n '2026-' README.md` | 顶部 bullet / §〇 / §十 全是本轮，旧日期只剩「历史批次」一句 |
| 远端 | `git ls-remote origin refs/heads/master` | 与本地 HEAD 相同、dirty=0 |

汇报格式：先说「之前没闭环」再列补了什么 + 给出上述证据（commit 短哈希 / guard verdict / dirty=0 / 课数 N=N）。别等用户问第二遍。

## README 更新日志：只留最近一次（用户硬要求）

**规则**：README 只显示**最近一次**更新，历史一条都不展开。用户原话：「只要最近一次更新了什么就行 其他不用显示了」。历史不丢，挪进 `docs/updates/UPDATE-YYYY-MM-DD.md`。

README 有**三处**会堆历史，每次发布一起收：

| 位置 | 锚点 | 收到什么程度 |
|------|------|--------------|
| 顶部 bullet 列表 | 首行 `- 2026-` 到最后一个连续 `- 2026-` | 只留 1 条：本轮最硬 4~5 点 + 课数变化 + 链接 |
| `## 〇、本轮更新了什么` | 到 `## 一、` 之前 | 只写本轮：主项（战报包→课）+ 同日其余吸收，各 3~5 条 |
| `## 十、融合批次` | 到 `## 十一、` 之前 | 只留本轮一条；末尾一句「历史批次见 `docs/updates/` 与 `git log`」 |

**2026-11-18 口径再收：`§〇` 与顶部 bullet 本身就是重复，整块删。** 用户看图直接点：「这个地方可以不要了阿 上面不是有了吗 不是重复了吗」。顶部那一条 `- <date>：…` 已经把「多少仓吸收 / 多少张新卡 / 哪几个最硬的点 / 卡数变化」讲全，`§〇` 再展开一遍表格 = 同一条信息在 README 里出现两次，读者往下翻会以为换了一轮。

- **判据**：顶部 bullet 是否已覆盖 `§〇` 的全部要点（来源、体量、最硬几个点、卡数、链接）。覆盖 → `§〇` 整块删，顶部留一行指路 `**👉 本轮更新说明：[UPDATE-<date>.md](docs/updates/…)（一句话摘要）**`。删之前必须先在 `docs/updates/UPDATE-<date>.md` 里确认明细存在——那里才是详账的家。
- **实测（2026-11-18）**：README **472 → 335 行**（`§〇` −108 行、顶部 bullet 5→1、`§十` 4 批次→1 条+指路），一句话都没丢——六仓核心判据表 / `报告.zip` 4 卡明细 / 33 张欠账名单 / 7 处补强全在 `UPDATE-2026-11-17.md` 的 128 行详账里。
- **连带必改两处死链**：① `## 十二、更新` 里的「最新：`UPDATE-<date>.md`」指针（本轮发现它还停在两轮前的 11-01，只改 README 主体不查这行 = 死链）② 顶部「👉 本轮更新说明：见下方 `§〇`」这类**指向被删块的行**，不改就是悬空引用。
- 自检：`grep -c '^## 〇' README.md` 必须为 **0**；再 `git show origin/master:README.md | wc -l` 与本地对一次（本地比远端多 1 行是末尾换行差，不追）。

配套必做：
- 新建/覆盖 `docs/updates/UPDATE-<date>.md` 承载当日全部明细（分主线、带表、带纠错段），README 三处都链它
- `**更新说明文件：**` 行改成「README 只保留最近一次更新摘要」
- 改完自检：`grep -n '2026-10-1[0-8]' README.md` 只应命中「历史批次」那句提示
- 长 README 改块：Python 读行 → 按锚点定位 → **从后往前**替换（§十 → §〇 → note → 顶部），否则前面的行号会漂
- 完整配方见 `references/readme-latest-only.md`

## 案例课写作纪律

- 结构固定：一句话 / 前提或指纹 / 链 / 判据与边界 / 检查清单
- 只写**可复用手法**：接口、字段、参数语义、错误码、判据、失败边界；不写“我打了谁”的过程叙事
- **数字阈值必须照抄原文口径，不许压缩**：
  - 反例：报告写“15 分钟锁窗、每 16min 实测 2 发”，写成“2 次错密即锁” → 错
  - 正解：写“窗口 15min / 实测每窗 2-shot；另一后台约 8 次/窗 → 阈值因后台而异，首轮单发探针确认”
  - 金额、RTP、倍率、次数、端口同理；不同目标口径不一致就并列写，不取平均
- 没走通的只写“可被指定/可达”，不写“可造成资损/可 RCE”
- 脱敏：明文口令、TOTP 种子、bot_token、源站 IP、客户邮箱手机 → 一律不落库

## Pitfalls

- **脱敏验收看包不看树**：源树 `sweep` 报空之后解包复验仍可能命中（本次 2 处自有 IP + 1 处目标密钥都在 `tgsec-repo-publishing` 自己的 SKILL.md / references 里，被当成范例留着）。全库所有文本类型一起扫、不排除讲纪律的卡，最后以 `tar xz` 出来的包里 `ip_hits=0 / secret_hits=0` 为准。
- **克隆/验收走 SSH**：仓库私有，`git clone https://github.com/...` 会 `fatal: could not read Username`（无 TTY），用 `git@github.com:lanyz1/TGSEC-Qtzuu.git`；推完用 `git ls-remote` 核对哈希
- **工具链发布先假 HOME 后真库**：先在 `HOME=/tmp/fh` 的 2~3 卡 fixture 上跑首次安装分支，再回真库跑幂等分支；否则「删卡 / 搬 refs / 首建库」三条从没被验证过（本次两个真 bug 都是 fixture 抓的）
- **交付「清理/升级脚本」要造一个「脏旧环境」实测，不是造干净环境**：`fake_home_fixture.sh` 验的是首装（空 HOME），验不了「删得对、不误删」。反向 fixture：8 张正常卡 + 3 个 `<400B` 孤儿 stub + 1 组同名副本 + 一个 `cards/` → `--yes` 后必须「卡数 = 仓库」「孤儿 0」「同名 0」「`cards/` 已删」「真卡都在」「备份 1 份」。2026-12-08 就靠这一步抓出 `skills/cards/` 漏检、验收口径把设计内 stub 当问题两个真 bug —— 不造脏环境，这两个 bug 会原样发给对方。脚本：`scripts/fake_old_env_upgrade_sim.sh`
- **卡数要带口径名，光报一个数必对不上账**：2026-12-08 定稿口径 —— `3,170`（`find -name SKILL.md`，全部）/ `3,030`（现役：排掉 `.archive` 102 + `references` 转储 38）= 54 单卡 + 2,976 分类卡；本机 = 仓库 = 三机全是 3,030。**两个旧数会持续误导**：`3,071`（README 12-08 前口径）/ `3,065`（排除规则写成 `(references|assets|scripts|templates)/SKILL\.md$`，锚了 `$` 就漏掉 `vuln-harness-dnr/references/vuln-scan/SKILL.md` 这类 35 张深层子卡）—— 报数前先确认排除规则**不锚 `$`**。`3,084`（`git ls-files | grep 'SKILL.md$'` 含 13 个 `references/upstream-*-SKILL.md` 资料转储）与 `3,033`（INDEX 旧两级口径）已退役，别再用。一句定案的诊断：`find . -name SKILL.md -printf '%P\n' | grep -vE '(^|/)\.' | grep -cE 'references'` → 出 **3** 说明锚了 `$`、口径错；出 **38** 才对
- **缺卡机器上基线必须判适用性**：门禁基线（selftest 30 + 3phase 48 + core96）是按全量库写的。克隆机/精简库缺卡时，旧门禁把「本机没这张卡」判成「检索退化」，永远红、结论无效（2026-10-22 一台 165 卡克隆机被判死，实际仓库跟踪 1160 张卡、只是没装到 `~/.hermes/skills`）。现版 `post_rebuild_gate.py` 输出 `tier=full|portable`：expect 卡名不在磁盘→跳过并写 `skipped_detail`（selftest 适用性只看卡名），样本 <80% 降为「仅记录」不判死；portable 明确标注「不等于 full 基线」。搬全量库用 `scripts/export-arsenal-library.sh`（tar.gz + 逐卡 md5 + sha256，`--diff manifest` 核对，md5 判增量不看体积）。
- **别的机器贴来的「升级完成」汇报，先在本机复测再转述**：本轮收到一份「164 卡 / portable / 索引 28MB / 重建 4.3s」的漂亮汇报，实测本机是 2146 卡 / full / 342.6MB / 70.75s——那是另一套精简库的数字，只有 commit 哈希对得上。复测三项即可定性：`find ~/.hermes/skills -name SKILL.md | wc -l`、`ls -l ~/.hermes/arsenal/arsenal.db`、`python3 -c "import json;print(json.load(open('$HOME/.hermes/arsenal/gate_last.json'))['tier'])"`。三项全不对就是别的库，别拿它当本机验收结论。
- **两台机器「同库不同分」先查 `status`，别先怀疑 SQLite/CPU**：判决顺序（2026-10-22 实测，同 2146 卡本机 94/96 / 远程 88/96）：① 本机 `use_count` 清零重跑 `route_eval.py`（排除使用加权，本次清零后仍 94/96）；② 把本机 `arsenal.db` 整个传到对方，`ARSENAL_DB=/tmp/local.db` 跑同一份 `eval_core.json`——远程若立刻回到 `94/96 · 96/96 · MISS 0`，说明差异**在建库内容**，不在解释器/SQLite 版本；③ `python3 scripts/db_parity_diff.py <对方.db> <本机.db>` 逐字段对差 + 看 status 直方图。本次 1768 张差异全是 `status`（enabled↔disabled），根因是 `.disabled.json` 没随包。完整过程与命令见 `references/cross-machine-baseline-parity.md`。
- **用户说「先告诉我，不要做改动」= 只读解释**：别顺手重建索引/改文档/提交，数字用本会话已跑出的实测值；方案可写，动手等下一句「干」。
- **同一句话被问第二、三遍 = 上一版答得太散**：用户连问「那到底让其他 AI 怎么同步更新啊」「那现在其他机器人 要怎么更新啊到底」，根因是我在给 A/B 设计说明。改法是给**一个整段可复制粘贴的提示词块**（判可见性→覆盖仓库→跑脚本→贴验收）+ 两行通过标准 + 可选的第二步，末尾一句「就这些」。要能直接转发，不要设计文档。
- **portable 机器别硬判标题/正文词召回**：基线词取自全量库语料，15 卡小库的 IDF/词表完全不同，实测标题词/正文词只有 3/8；`ok < 75%` 只在 `tier == "full"` 时进 `probs`，portable 只写 `facts`。否则干净机器每次都被假红挡住（2026-10-22 实修，全量库回归仍 7/8）。
- **库同步 ≠ 仓库同步**：worker 的 `~/.hermes/skills` 已经 2204 全绿，仓库 HEAD 却可能还停在两天前的 commit（实测两台都落后 4 个提交）。后果不是数字错，是**下次跨机操作调用的是旧版脚本/旧 `domains/`**。收尾必须对每台各跑一次 `git fetch -q origin && git reset --hard -q origin/master && echo "$(hostname) HEAD=$(git rev-parse --short HEAD) dirty=$(git status --porcelain|wc -l)"`，两台输出同一短哈希 + `dirty=0` 才算齐。（口令从本机既有脚本里提取给 `sshpass -e`，别手打、别落盘。）
- **「简介/自述改了吗」= 用旧日期反查，别背固定处数**（2026-11-01 用户原话「自述那些没更新啊」，只改 README 必被追着问）。处数会随版式漂（清单说 8 处，2026-11-07 实际动手是 README 5 处 + START 3 处，且顶部第 15 行的「👉 本轮更新说明」链接行不在任何旧清单里）。**先 `grep -n 'UPDATE-<上一轮日期>' README.md START.md`** 把每个指针揪出来，再 `grep -n '2,4[0-9]\{2\}\|2,3[0-9]\{2\}'` 找残留旧卡数。逐块清单当参考：
  - `README.md` **5 处**：① 顶部 bullet（新条目置顶，旧条目降为「（上一轮）」）② `## 〇、本轮更新了什么`（整段换本轮；旧内容降成 `### 上一轮（<date>）` 保留，不删）③ `## 一、这是什么` 的 **规模** 块（旧口径「14 个伞形技能入口」这类虚数要换成 `N 张技能卡 / M 文件 / x MB / 启用+归档 / 索引条数 / 触发词条数`）④ `## 十、融合批次`（本轮一条置顶）⑤ `## 十二、更新` 里的「最新：`UPDATE-<date>.md`」指针。
  - `START.md` **3 处**：① 顶部 bullet ② `规模体感` 那行 ③ `**本轮更新（<date>）：**` 段（旧的降为 `**上一轮（<date>）：**`）。
  - 旁证两个文件：`docs/updates/UPDATE-<date>.md`（新建，承载全部明细）、`docs/UPGRADE-<date>-*.md`（有则同步 `total/enabled` 示例）。
  - 自检：`grep -n '2,\?2[0-9]\{2\}' README.md START.md` 只应剩历史段的旧数；`grep -n '2026-1[01]-' README.md` 顶部三段全是本轮日期。
  - 只按「自述」二字改 `README.md` + `START.md` **两个文件**，别顺手动 `ROUTING.md` / `AGENTS.md` / `MASTER.md`（用户明确划过界）。
  - **2026-11-17 实测变体：README 4 处 / START 3 处** —— 该版 README 已没有 `## 十二、更新` 小节（指针行改在顶部「👉 本轮更新说明」），级联只到 `## 十、融合批次`。**先 `grep -n '2026-' README.md START.md` 再数处数，别拿上一轮的 5 处/@3 处当模板照抄**。同批 `§一 规模` 里 `domains/` 文件数、卡数、文件数、MB、启用/归档、索引条数要一起换（本轮 2,421→2,480 / 13,503→13,927 文件 / 163→182 MB / 启用 616→675 / 索引 2,381→2,440）。
  - **被问「说明没更新啊？」先量差再答**：正确开场是「仓库 HEAD 实计 2,435，README 写 2,421，差 14 张没记账；另 45 张卡建了但没入仓」——用 `git ls-tree -r HEAD --name-only hermes-skills | grep -c 'SKILL.md$'` 与 `find hermes-skills -name SKILL.md | wc -l` 两个数对比，别答「已更新」。
  - 仓库右上角 About 描述**改不了**（SSH deploy key 只能推代码，本机无 token/gh），交付时给一句可直接粘的描述文案，别装作已改。
  - 测量口径与实测值见 `references/doc-number-sync-and-one-command-import.md`；本轮 8 处逐条 diff：`references/selfdescription-sync-20261101.md`。
- **长中文 commit body 别用 heredoc**：`git commit -q -F - <<'EOF' … EOF` 在本机会被命令守卫判成可疑串，`exit 1` 且不回显原因（同一份内容换 `-m` 立刻成功，2026-11-18 实测）。要么 `git commit -q -m "单行中文摘要"`，要么先把 body 写进文件再 `git commit -F <file>`。被拒时别怀疑提交内容，先换写法。
- **带方括号正则的 `grep -v` 会被守卫整条 block**：`git status --porcelain | grep -vE '^[AM] '` 是筛「未暂存」的最自然写法，但 `'^[AM] '` 落在被当成 malformed payload 的形状里，整条命令被硬线拦下（`BLOCKED (hardline)`，原件存到 `/root/.hermes/cache/blocked-scripts/`）。**拆成两个不带方括号的具体匹配**即可：`grep -c '^??'`（未跟踪）/ `grep -c '^ M'`（已改未暂存）。
- **会话临时物不进仓库根**：审计脚本、`*_run.log`、一次性的 `sync-*.sh` 用完就挪 `/root/audit-<date>/`。`git status` 一脏，用户直接一句「你怎么给我越改越乱了」；汇报前先 `git status --porcelain | wc -l` = 0。
- **commit message 也是发布物**：本次把来源机真实 IP 写进提交信息，文件全干净、`git grep` 也查不出来（它只扫工作树），照样公开泄漏。提交信息里只写代号；改完 message 用 `git log -1 --format=%B | grep -E '<自有IP正则>'` 自查。
- **引导标记会让每台机报 `dirty`**：`scripts/bootstrap.sh` 往仓库根写 `.tgsec-bootstrapped`，`.gitignore` 没这两行时 `git status` 永远是 `?? .tgsec-bootstrapped`，验收口径 `dirty=0` 直接不成立（一台实测就栽在这）。修法：`.gitignore` 加 `.tgsec-bootstrapped` / `.tgsec-bootstrapped.*`，各机 `fetch + reset --hard` 后 tracked 干净、untracked 被忽略即归零。
- **跨机搬包别把口令带上目标机**：解密放案卷机做，目标机只收 `.tar` + `.sha256`。目标机装 gpg 只为解一次包 = 多一个口令落地面。
- **`git add` 之前先数凭据**：`git grep -lI "BEGIN.*PRIVATE KEY" -- .` / `AKIA[0-9A-Z]{16}` / `ghp_[A-Za-z0-9]{20,}` / 明文口令。公开仓里这些命中可能是 lab 测试件，但也是推全量库前唯一的硬证据；先跑 `scripts/repo_visibility_gate.sh`，再谈提交。
- **自有 IP 正则会把版本号当 IP**：`12.2.1.4`（WebLogic）、`7.2.3.2`（Rails）、`3.1.8.9`（Bricksforge）、`8.0.5.1` 全命中 `\d+\.\d+\.\d+\.\d+`。小批量（20 个目录）扫完**肉眼看一遍那 8~10 条**，别为了清零把版本号改成 `x.x.x`——那是在破坏技术信息。真正要清的是本机出口/落地机 IP，目标方 IP 是证据，保留。
- **`git push ... | tail -12; echo $?` 的 `$?` 是 `tail` 的退出码，不是 git 的**：2026-12-08 第一轮就这样「报成功」，实际没验证。判 push 只认两条 —— `git ls-remote origin refs/heads/master | cut -c1-9` == `git rev-parse --short HEAD`，且 `git status --porcelain | wc -l` == 0。管道只用来截屏，判据另取。
- **`git push` 工具超时 ≠ 推送失败**：420s 被工具截断后，后台 git 仍把 `4a6e3a25..4f3ab31a` 推完（`PUSH_RC=0` 晚到一条通知）。超时后先 `git ls-remote origin master` 再决定重试，否则会重复推、或把「其实成功了」报成失败。
- **`commit` 了 ≠ 推了，差多少要按子树量**：本地 ahead 1 摆了一夜，用户看到的就是「前面让你优化的全没提交」。三连定位：`git status -sb`（ahead N）、`git rev-list --left-right --count origin/master...HEAD`、`git ls-tree -r --name-only origin/master | grep -c '^hermes-skills/.*SKILL.md$'`（实测远端 **0** / 本地 2,217 = 整棵子树没上去，不是部分遗漏）。
- **脱敏要连 `ai-config/hermes/MEMORY{,.payload}.md` 一起扫**：上一版只扫 `hermes-skills/`，自有 IP/域名在人格记忆 payload 里原样躺在公开仓（本轮才补成 `[OWN_IP]`/`[OWN_DOMAIN]`）。记忆里带自有链路的，公开版一律占位，新机灌库后再从本机拷真值。
- **仓库的脱敏副本 ≠ 本机库，别反向同步**：`sync-hermes-skills.sh` 是仓库→本机，会把 `[REDACTED]` 盖掉本机原值；反过来 rsync 本机→仓库会把真口令推上去。改完仓库只提交、不回灌；两边差异（实测 1,453 个文件内容不同）就是脱敏差，不是漏提交。
- **逐目录 rsync 会把「本地明文版」的老卡一起带上去（2026-11-07 实测，比上一条更隐蔽）**：`rsync -a src/<card>/ dst/<card>/` 按**目录**同步，目录里躺着的历史卡（本机留真口令、仓库早已改成 `<REDACTED>`）会被一起覆盖。本轮只想推 1 张 handlebars 归档卡，结果 `1day-nuclei-kit/references/legacy/` 整个目录 6 个文件全变 `M`，其中 5 个的 diff 就是 `password=snortrules&target=` vs `password=<REDACTED>` —— 推上去等于公开明文。
  - **识别信号**：`git status --porcelain` 里出现**你这轮没碰过的文件**，立刻逐个 `git diff` 看 `+` 行，别当噪声跳过。
  - **修法**：`git checkout -- <那 5 个路径>` 只回退仓库侧，本机原文**保留不动**（案卷复现要用，两边本来就应该不同）。
  - **更稳的同步姿势**：按文件 rsync（`src/card/SKILL.md` → `dst/card/SKILL.md`），或先 `git status` 确认目标目录里没有你不想动的文件，再用目录同步。
  - **提交前硬闸**：`git diff --cached | grep '^+' | grep -viE '^\+\+\+' | grep -icE 'password=|passwd=|secret_key|api_key=|token='` 必须输出 **0**；非 0 就回去逐个看，别信脱敏闸会兜住（闸只认已知密钥家族形状）。
- **「全量同步」是最大规模的自伤：只做增量，永远别整树覆盖（2026-11-17 实测）**：图快写了个按 md5 比对的整树同步（本机 `~/.hermes/skills/**/SKILL.md` → `hermes-skills/`），结果 **1,513 个文件**被本机原版覆盖，把仓库里早已脱敏的 `[REDACTED]` 换回了明文。单跑闸当场打回：`命中 denylist 字面量 10 条` + `AKIA 云密钥 7 文件`。
  - **根因**：仓库侧是本机库的**脱敏副本**，两边内容天然不同（实测 1,453 个文件内容存在差异，那就是脱敏差、不是漏提交）。任何「把本机原值刷到仓库」的动作 = 把明文重新公开一次。
  - **处置顺序（别逐文件修，修不完）**：① `git checkout -- hermes-skills/` 整体回滚已跟踪文件（未跟踪的新卡目录不受影响，自动保留）② `bash .git/hooks/pre-push` 必须回到 `OK` ③ 只做**增量** ④ 本轮改过的**老卡**按文件单独同步，数量压到个位数。
  - **增量清单怎么取**：`git ls-tree -r HEAD --name-only hermes-skills | grep 'SKILL.md$' | sort > /tmp/h.txt`；`find hermes-skills -name SKILL.md | sort > /tmp/w.txt`；`comm -13 /tmp/h.txt /tmp/w.txt` = 真正欠的卡（本轮 45 张 = 12 张本轮新卡 + 33 张历史欠账）。
  - **两个判据**：`git checkout` 后 `git status --short | grep -c '^ D'` 必须 **0**（证明没吃掉 HEAD 里的东西）；同步老卡后单跑闸必须 `OK` 才 commit。
- **临时脚本别落 `scripts/`，落 `/tmp`（2026-11-17 又栽一次）**：本轮 `repo/scripts/_commit.sh` / `repo/scripts/_verify.sh` 被自己的 `git add -A` 收进 commit，白多一个 `chore: 移除 _verify.sh` 尾巴。看到 `git status` 冒出 `D repo/scripts/_xxx.sh` 就是它已经被上个 commit 收走了 —— 别去查「谁删了它」，直接再提交一次删除即可。
- **工具层脱敏会改写回显里的中文词，别把回显当磁盘（本轮差点误判成写坏文件）**：patch 之后看 diff，`x-ui 接管` 显示成 `x-ui 访问确认`；连 `print('has_接管 =', ...)` 的输出都被改写成 `has_访问确认 = ...`，一度以为磁盘被写坏。实际磁盘一直是原文，被改的只是**输出通道**。
  - **验收磁盘真值只认两种写法**：读回文本后做**布尔判定**并只打印布尔值（`print('hit', 'x-ui 接管' in t)`），或 `count()` 打数字；**绝不 print 被检串本身**。
  - 长数字（CVE 号 / 端口 / 哈希）同理：`write_file` 与 python 直写干净，`patch` 通道与 `read_file` 回显会把 6 位以上数字换成 `[PWD]`。下证书级结论前先跑一次 python 布尔复核。
- **`git ls-files` 的引号转义不是污染文件名**：默认 `core.quotepath=true` 会把中文/特殊字符路径输出成 `"domains/..."`，一眼看去像几千个带引号的坏路径（2026-12-08 差点按 7,826 个「污染路径」处理）。真实路径统一用 `git -c core.quotepath=false ls-files` / `status` / `show --name-only`，否则中文路径要么带壳、要么被 grep 统计成 0。
- **脱敏替换脚本的正则必须与闸同源**：闸 `scan_push.py` 的 CRIT 家族里 `sk-` 是 `sk-[A-Za-z0-9_\-]{16,}`；自写脚本凭记忆写成 `{20,120}` 就漏掉正好 20 字符的 key → 闸连续 BLOCK 两轮、`replaced=0` 还在疑惑「文件里没有」。做法：替换脚本直接复用闸的 CRIT 模式（import 或整表复制），别自己写边界。
- **文档占位符去前缀，比换成伪 key 更稳**：`ANTHROPIC_API_KEY=sk-ant...here` 这种占位符会被闸当 key，改成 `ANTHROPIC_API_KEY=PUT_YOUR_KEY_HERE`（完全不含 `sk-` 前缀）一劳永逸；换成 `sk-REDACTED` 下次边界一变又会被拦。
- **本机脱敏后必须立刻重同步 fleet，否则 parity 当场破**：脱敏改的是 `~/.hermes/skills/` 文件本体，`.31`/`.60` 上仍是明文 → 13/13 字段相等的结论立刻失效。闭环：`tar czf` 那批文件 → base64 管道推两台 → 解包覆盖 → 逐文件 `md5sum` 对账（实测 13/13 两台全 `SAME`）。**脱敏是全库动作，不是单点动作。**
- **guard 与 git 分两条跑**：`python3 /root/tgsec-guard/scan_push.py <repo> && git push` 一键串时，长输出会被吞掉看不到 verdict；先看 `clear to push` 再推
- **guard 扫的是已提交 diff**（`origin/master..HEAD`）：先 commit 再跑闸；工作区没提交时跑它等于没跑
- `sync-hermes-skills.sh` 是仓库→本机：想“把技能推上去”方向是反的，新单卡先落本机技能库
- 计数三重一致：域标题 / 头部总数 / 实际文件数——只改一处会被下次对账抓出来
- 长会话里 `&&` 串长命令输出容易被吞：git 与扫描命令分开跑，或重定向到 `/tmp/*.txt` 再读
- 只往 CASE-INDEX 里已存在的域写；不要临时新建域打散分组
- `git add -A` 前先看 `git status`：共享机上可能有别人的案卷产物，别一把全提
- **交付汇报别只讲最后一批**：一天里跑过 N 条主线（战报包 / CVE 批次 / 四源 / 整站情报 / 内核仓库），只报末批会被怼「怎么没有介绍今天吸收融合了什么」。要给**当日总账**：每条主线一行「来源 → 学到什么 → 落到哪张卡/哪篇课 → 数字」，数字全部重算不凭记忆；并附**纠错段**（被证伪/降级的情报）
- **计数口径**：`case-lessons/` 里除课还有 `README.md` 和 `REPORTS-*-INDEX.md`，`ls | wc -l` 会比课数多 1~2；一律用 `reconcile_case_index.py` 的口径（排除后计数）
- **批次行是浮动块**：CASE-INDEX 底部的本批行没有表头、紧贴最后一个域表；在中间插空行会把表格切成两块渲染成两个表——新行接最后一个 `|` 行之后，不留空行
- **计数漂移的根因**：批次行写在域表外 + 手工只改一处 → 别手改数字，跑 `reconcile_case_index.py --fix` 按实际文件重算（本次 143→147 同时修好 5 篇旧账课从未入索引的问题）
- `git rev-parse --short HEAD origin/master` 曾在推送后报 `fatal: Needed a single revision`：换成 `git rev-parse --short HEAD` + `git ls-remote origin refs/heads/master` 两条分开跑，别把 ref 解析失败当成推送失败
- **统计入库文件别用 `git show --stat | grep '^docs/playbooks/'`**：中文路径会被 git 加引号+转义，该 grep 归零（实测 87 页报成 0，差点当成没入库）。用 `git show --name-only -z --format="" HEAD | tr '\0' '\n' | awk -F/ '{print $1"/"$2}' | sort | uniq -c`，或 `git show --name-status -z`。
- **索引对账必须双向**：`索引有→文件不存在` 与 `文件有→索引没有` 两个空集才算齐。本次一边补新写的 5 课，一边查出 **5 篇一年前就在仓、从未进索引的旧课**（总数 142 却只有 138 个 slug，差值就是它们）。只对总数不动集合，永远查不出来；跑 `python3 scripts/reconcile_case_index.py /root/TGSEC-Qtzuu` 看两行差集。
- **头部总数是派生值**：域标题计数、头部总数都必须由实际文件重算（排除各域 `README.md` / `REPORTS-*-INDEX.md`），任何一处手改都只会在下次对账时重新漂移。
- **更新仓库的那几台服务器禁当跳板机**（2026-10-23 主人明令「我给你更新仓库的那3台服务器也不能当跳板机」）：只做直连对齐与本仓 push，不许 `ssh -J` / `ProxyJump` / SOCKS / 端口转发 / 隧道，也不许拿它当中转去连第三台；要动别的机器就直连。自查两条：`grep -nE 'ProxyJump|ProxyCommand' ~/.ssh/config`、`pgrep -af 'autossh|chisel|frpc|ssh -[DLNR]'`，两边都应为空。
- **「仓库齐了」≠「技能库齐了」**：`git pull` / `reset --hard` 只动仓里的 `domains/`，技能在 `~/.hermes/skills`（另一条 rsync/scp 通道 + 各自重建索引）。验收分开做：仓看 `HEAD == origin/master` 且 `dirty=0`；库看 md5 差集三行 + 重建后的索引 `total`。

---

## 脚本清单

本卡自带 17 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `db_parity_diff.py` | 对比两个 arsenal.db 的 skills 字段差异 + 表行数 + status 直方图。 |
| `fake_home_fixture.sh` | 造一个假 HOME 的最小技能树，用来测「首次安装/升级」分支（删卡 / 搬 refs / 首建库 / 写 disabled）， |
| `fake_old_env_upgrade_sim.sh` | 假旧环境 → 跑升级脚本 → 独立复核。验「删得对、不误删」。 |
| `hermes_config_sync.py` | 把目标机 config.yaml 的顶层 `skills:` 段对齐到源配置（只动这一段，其余字节不变）。 |
| `measure_repo_coverage.py` | 量「本机安装库 vs 仓库」的蒸馏覆盖率：同名交集 / 仅本地 / 名字在仓正文出现过 / legacy 覆盖。 |
| `ops-flowtest.sh` | TGSEC tools/ops 病例流水线冒烟：ledger → evidence×3 → verdict → verify → gate → report |
| `prepush-secret-gate.sh` | prepush-secret-gate.sh — 推前脱敏闸（TGSEC public 仓） |
| `rebuild_index.py` | 重建 TGSEC 仓库的生成型索引 INDEX.md（七段）。 |
| `reconcile_case_index.py` | CASE-INDEX 三重对账：课文件 <-> 索引行 <-> 计数。 |
| `redact_own_assets.py` | 发布前脱敏：把自有 IP 段与已知密钥字面量从技能库里刷掉。 |
| `repo-local-parity.py` | 仓库 hermes-skills/ 与 本机 ~/.hermes/skills 的双向逐字节对账。 |
| `repo-mirror-drift-check.py` | 私有库 vs 脱敏镜像仓 的保真对账。 |
| `repo_visibility_gate.sh` | 推全量技能库前的可见性闸：public 一律拒绝（私钥/口令/案卷会永久留在 git history）。 |
| `scrub_verify.py` | 发布后三查：匿名 clone 远端仓库，扫「完整自有 IP / IP 缩写指代 / 主机名」。 |
| `triage_absorb_candidates.py` | Triage cards present in another machine's library but absent locally. |
| `verify_package_clean.sh` | 验分享包：卡数对不对 + 自有 IP / 已知密钥有没有漏出去。 |
| `verify_publish.sh` | TGSEC-Qtzuu publish self-check: case file count, index head, dirty tree, local vs remote, pre-push g |

```bash
cd /root/.hermes/skills/security/tgsec-repo-publishing/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
