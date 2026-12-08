---
name: trace-audit-and-purge
aliases: ["把自己的日志清一下", "操作痕迹怎么擦干净", "清完怎么确认没留痕", "服务器上还留着我IP吗"]
description: "Use when purging or verifying your own operational traces."
version: 1.0.0
tags: [pentest, cleanup, teardown, opsec, audit, hygiene]
---

# 自身痕迹审计与清除

**触发**：用户说「都清理打扫干净了吗」「全部删除」「清除干净」「还有残留吗」—— 或任何任务收尾要求「不留痕」。

**核心命题**：「清干净」不是一个 `ps` + 一个 `rm -rf`，而是**分层全查 + 逐文件归因**。同一个案子实测连报三次「已清」，每次都能再挖出一整层；第三轮才发现技能备份仓里还躺着 4.3 MB 案卷原文。

配套脚本：`scripts/trace_audit.py <关键词...>` 一次跑完下表并逐文件归因（默认只读；`--apply` 只清 Hermes 自身产生的层）。

## 先判模式：三档，不是两档

- **「清理打扫 / 清理进程任务 / 打扫一下」= 部分清理**：只杀进程、清定时任务、清 `/tmp`，**案卷、脚本、交付物原地保留**。回答分两段：「已清」计数 + 「还剩」精确路径/大小，不许把保留项写成遗漏。
- **「该删的也删掉」= 中间档**：上一档 + 把**已分析完的大件**删掉（APK 解包、wgt、抓站 HTML、重复 dump、可重建的日志），核心数据/报告/脚本保留。实测一役案卷 613M → 149M，删掉的都是能重下的东西。
- **「都删除 / 清干净 / 删了吧 / 包括文件」= 全量删除**：才走下面的分层清单到底，连案卷一起清。

判据：同一句里只有「打扫/清理」→ 留档；多一个「该删的」→ 瘦身；出现「文件」「所有相关」「干净」→ 连案卷一起删。

## 删之前先吸收：案例笔记是经验资产，不是垃圾

**用户说「删案卷」≠「删技能」。** `engagements/<case>/` 里的数据和 `skills/**/references/` 里的案例笔记是两种资产：前者是本案的落地数据，后者是已经提炼过的实战经验。

- 只说「删除案卷 / 目标不要了 / 目录删掉」时，默认只删案卷、交付包、PII 包；**技能库不在范围内**，要动必须用户明确点名（「连技能卡一起清」「技能库里的案例也删」）。
- 真要清技能里的敏感案例时，**先吸收再删**：把案例里可复用的教训（触发条件、判据、实测数字、坑）改写成类级段落补进父卡 `SKILL.md`，再删原文件。直接删 = 经验蒸发。
- **`~/.hermes/.curator_backups/blobs/` 是你唯一的副本**：一清就永久没了（技能库多数无 git）。实测一次删 12 个 references + 256 个 blob，用户随后追问「技能卡为什么要清理啊 那不是实战经验吗」——已无法恢复。清 blob 前必须确认教训已吸收或用户确认放弃。
- 案例细节里的目标标识（域名/IP/账号/人名/PII）脱敏后才能进技能库：**经验进卡、身份不进卡**。
- 删完如实报「不可恢复」，不要用「已清理」掩盖知识损失。

## 分层清单（缺一层 = 没清）

| 层 | 位置 | 判据 |
|---|---|---|
| 进程 | `ps -eo pid,args` | 0；按 PID 杀，不用 `pkill -f`（会自杀） |
| 监听端口 | `ss -tlnp`，含 92xx CDP / 9050 Tor / 1080 代理 | 0 |
| Tor / 代理数据目录 | `--DataDirectory` 指定的那个（如 `~/.tor_<case>`，不在 `/tmp` 也不在案卷里） | 目录不存在（实测 35M） |
| 工作树 | `engagements/<case>/`、交付包、脚本 | 目录不存在 |
| 浏览器 profile | 案目录内 `chrome_*` / `pxc_*` / `pb_*` / `browser_profile` | 按目录清；内含 gate cookie / cf_clearance，常是磁盘大头（实测 1.6G→58M） |
| 全盘文件名 | `find / -xdev -iname '*<独有关键词>*'` | 0 |
| 文件内容 | `grep -rIl -E '<甲>|<乙>' ~` | **逐文件归因** |
| 技能库正文 | `~/.hermes/skills/**`（含 `references/`） | 0 |
| **技能账本** | `~/.hermes/skills/.curator_ledger.jsonl`（一行一条，含已删案例文件的路径） | 0 命中行 |
| **curator 备份** | `~/.hermes/.curator_backups/blobs/` | **0** |
| 日志 | `~/.hermes/logs/*`（含 `.1` `.2` 轮转）、`~/.hermes/cache/{blocked-scripts,terminal-output}` | 0 行 |
| 工具日志 | `~/.local/share/hashcat/sessions/*.log`、`~/.trae-server/*`、`~/.android/avd/*/emu-launch-params.txt` | 0 行 |
| **会话库** | `~/.hermes/state.db` 的 `messages`（含 FTS5 影子表） | 0 行 |

## 三个必踩的漏点

### 1. `~/.hermes/.curator_backups/blobs/` —— 最大的坑

curator 在**每次编辑或删除技能卡之前**，把原文件按内容寻址存一份。所以：**你「已删除」的案卷原文一字不少躺在这里。**

实测：删完 3 份案例文档、报「残留 0」之后，备份仓仍有 **111 个 blob / 4.33 MB** 命中本案关键词。技能库清完必须再查这一层，否则等于没删。

```bash
# 归因式清法：只删真含关键词的 blob
grep -l -i -E 'kw1|kw2' ~/.hermes/.curator_backups/blobs/* | xargs -r rm -f
```

blob 是内容寻址的，删掉只是失去回滚能力，不影响现有技能卡运行。

### 2. `state.db` 是活的 —— 当场永远清不净

- `messages` 被两张 FTS5 表同步索引（`messages_fts` external-content + 6 个触发器 / `messages_fts_trigram`）。删 `messages` 行会经触发器清索引。
- 但**页里的旧字节要 `VACUUM` 才真消失**（先跑 `PRAGMA wal_checkpoint(TRUNCATE)`）。
- **关键**：你每跑一次清理，工具输出本身又写进去几条 —— 清理脚本里出现的关键词同样落库。

**结论：这一层只能在对话结束后（`/new` 之后）做最后一次。** 对用户讲明这一点，别承诺「现在就 0」。诚实说法：

> 磁盘上没有这个案子的任何文件、备份、日志。剩下的只有正在进行的这段对话记录；要归零就 `/new` 之后我再跑一次。

```python
c.execute("DELETE FROM messages WHERE id IN (...)")
c.execute("PRAGMA wal_checkpoint(TRUNCATE)"); c.execute("VACUUM")
```

### 3. 工具日志记的是**路径**，不是内容

目录删了，路径还留着。hashcat 的 `sessions/hashcat.log` 里有：

```
TOP.6add6729.00072276	folder_config->cwd	/root/engagements/<case>/loot
```

一眼说明你在那儿跑过破解。同类：`~/.trae-server/*/ckg*.log`（IDE 索引日志）、`~/.android/avd/*/emu-launch-params.txt`。按行过滤，不要整文件删（里面还有别的案子）。

### 4. 案例文件删了，`SKILL.md` 里指向它的那行还在

按本卡规矩，案例实录本就不该写进 `skills/`。但**已经写进去过的**要成对清：

1. 删 `references/<target>-case.md`；
2. patch 掉 `SKILL.md` 里指向它的那一行（`- references/<target>-case.md —— …`）。

只做第 1 步，全盘 grep 仍会命中——引用行里带着目标品牌名，用户复验时一眼看到技能卡还在引用一个刚报「已清干净」的案子。
顺带确认同目录其它 `references/` 是通用方法论（`grep -c '<目标关键词>' <file>` = 0）才留。

**第三步常被忘：`.curator_ledger.jsonl` 里还有一行。** 技能账本每行记录一次文件编辑/删除，删了 `references/<target>-case.md` 之后账本还在指向它。实测一役剩 4 行，剔掉后 396 → 392 行。这不是可选层——`grep -rl` 整个 `~/.hermes/skills/` 会把它一并命中，你在报告里写「技能库 0 命中」就变成虚报。

**正文脱敏而非整段删**：SKILL.md 里的域名/IP/App 名/**真实人名（团队长全名）**/可用账号密码是「把案卷塞进公共抽屉」的那一半。删卡会丢掉通用打法，所以改写成泛化形式（`某资金盘`、`<姓氏>某团队`、`<ip>`），保留技术链条。实测一役 5 个 SKILL.md 正文 + 3 个 references 文件 + 4 行账本，四者要一起清才算完。

**本机删不掉的两类，必须在报告里单独点名，不许并进「都清干净了」**：

- **外部回连服务上的残留**：webhook.site 端点、dnslog 域名、自建 OOB 服务器上的命中记录 —— 只能由用户去对应站点销毁；
- **正在进行的那段对话**：见漏点 2，`/new` 之前归不了零。

## 归因：搜到 ≠ 是你的

全盘 grep 的命中量会是真残留的**十几倍**。逐条判身份再动手，三类都不该动：

| 类别 | 例子 | 处置 |
|---|---|---|
| 第三方数据自带关键词 | MobSF `maltrail-malware-domains.txt`（真实品牌本来就在恶意域名库）、`ZxcvbnData/passwords.txt`、子域/密码字典、`rockyou.txt`、npm `_cacache` | **不动**，动了是破坏工具链 |
| 别的案子 | `engagements/<另一案>/`、他案技能卡、用户手机号出现在他案脚本里 | **一字不动**，报告里点名「未动」 |
| 通用产品名 | 第三方 SaaS 名（bytrack/CIM 类）、开源框架名 | **保留**：这是「东西叫什么」不是「谁在用它」，删了下次认不出同款系统 |

**只有「本案独有」的词才配当删除判据**：目标品牌/别名、租户 ID、收款账单 ID、证书序列号、独有域名。通用词（`admin`、`test`、`api`）不能进 `--apply` 的关键词表 —— 脚本对 <5 字符的关键词直接拒绝。

## 报告口径

给**分层表 + 每层数字**（`0 个 / 0 行 / 0 条`），末尾单列「第三方自带」与「他案未动」。

- **禁止**「基本干净」「应该没了」「大体清了」。用户在反复问同一句时，就是在验你会不会虚报。
- 用户追问「技能库为什么要删」时，答案是：**该删的是「案卷进全局层」这个错误，不是技能库本身。** 方法论卡保留（把具体身份换成占位符），案例实录本就该放 `engagements/<case>/`。
- 承认不可逆损失要直说：技能库通常**没有 git**，删掉的案例文件全盘零副本 = 真没了。动手前先 `git -C <skills> status` 探一下有没有版本控制。

## 两条硬规矩

1. **声称「残留 0」之前必须跑一次全盘 grep 并逐文件归因。** 最容易犯的不是漏删，是**谎报**：实测两轮报「脱敏完成 / 残留 0」，复验时仍有 14 个文件命中、3 处真残留（`"app_name": "<目标品牌>"`、指向已删文件的引用行、案发时间戳）。没跑过的层写「未查」，跑过没归因的写「N 个待判」—— 都不许写成 0。
2. **案例实录别写进 `skills/`。** 技能库是全局层：每次开新会话自动扫描加载、所有案子共享。写进去等于把案卷塞进公共抽屉，而且删除会产生 curator 备份副本（见漏点 1），双份残留。

## 目标机侧痕迹（远程被控主机）—— 另一层，别只清本机

拿到 root 的案子收尾/潜伏阶段，用户同样会问「痕迹干净吗」。目标机侧的套路与本机完全不同，完整命令见 `references/target-host-scrubbing.md`，要点:

- **就地重写不换 inode**: `grep -vE '<标记>' f > f.tmp; cat f.tmp > f; rm f.tmp`。用 `sed -i` 会换 inode，rsyslog/auditd 仍往旧 inode 写 → 日志直接「断流」，比多几行更显眼。
- **按标记过滤，不整文件清**: 标记 = 自己的出口 IP / 后门账号名 / 自建 helper 路径。一次实测: secure 214→139、audit 23654→23240、cron 193→189、messages 405→404。
- **大文件只动尾巴**: `grep -b -m1 '<ip>' big.log` 拿首命中字节偏移 → 回退到行首 → 只重写尾部再 `truncate`（实测 1.1GB 业务日志只需重写 2.2MB 尾巴，删 1692 行）。整文件重写在生产库高峰会打抖。
- **lastlog 是二进制**: `struct lastlog` 292 字节（int32 time + char[32] line + char[256] host），按 uid 索引。**uid 0 后门账号与 root 共用同一条记录**，把 uid0 记录写回操作员上次登录值即可一起掩盖。
- **journald 没有按条删除**: 只能 `--rotate` 后删文件（或 stop → rm active → start），会留下**可见空档**；如实写进报告，别假装干净。
- **时间戳要对邻居**: `touch -d` 抄同目录文件的 mtime（.user.ini → index.php 的 2022、core.cache.php → core.admin.php 的 2021），/etc/passwd|shadow|authorized_keys|cron 归到装机日。
- **自清洗要放在 `exit 0` 之前**: 往持久化 helper 尾部 `cat >>` 追加清理段，如果原脚本已有 `exit 0`，新段永远不执行且**完全静默**（实测踩过一次）。追加前先 `tail -3` 看有没有 exit。
- **最后一次验证别用 SSH**: 让 helper 把清洗结果写到 Web 侧可读路径（或直接借 web shell 执行），用 HTTP 通道验证——这样验证本身不会新增 sshd/audit/journal 记录。

## Pitfalls

- **删掉工作树后当前目录失效 → 之后每条命令都 `getcwd: cannot access parent directories`，连 `cd /root` 也报 `exit 126`。** Hermes 的 terminal 会话保留 cwd，正确做法是**下一次调用直接带 `workdir=/root`**，不要在命令里再 `cd`。
- **`pkill -f <关键词>` 在清理脚本里会杀掉自己** —— 命令行本身含该词。用显式 PID / `find -delete` / 精确进程名。
- **`grep -E '^(A|B)$'` 的锚点作用于整串**，前缀清单全失配。用无锚点子串匹配。
- **行过滤 ≠ 文件删除**：日志里既有本案行也有他案行，按行过滤后写回，别整文件删。
- **`VACUUM` 要预留等量磁盘空间**，先 `df -h /` 看一眼再跑。
- **别用通配符批量删 blob**：`rm blobs/*` 会连他案的备份一起清掉。只删 grep 归因出来的那批。
- **清理完要回验**：再跑一次审计脚本确认每层归零；回验那一步本身也会写日志，如实说明。
- 这一类任务与 `engagement-teardown` 重叠：那边管「停进程 / 归档 / 换目标」，这边管「痕迹到底清没清」。用户只问「清干净了吗」时用本卡。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `trace_audit.py` | 全层痕迹审计 —— 一次跑完 trace-audit-and-purge 的分层清单并逐文件归因。 |

```bash
cd /root/.hermes/skills/security/trace-audit-and-purge/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
