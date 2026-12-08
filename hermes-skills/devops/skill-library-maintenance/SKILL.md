---
name: skill-library-maintenance
aliases: ["改完卡搜不到了", "加载的还是旧版本", "一个技能族要补强"]
description: Use when 改卡后 skill_find 搜不到 / [D] 卡 load 到旧版 / 要补强一个技能族。
tags: [技能库, arsenal, skill_find, legacy, 壳层新增, 壳全文同步, 索引重建, FTS, 死链审计, 卡内指向, 中文检索, 检索错配, idf, 同义词补tags]
---

# 技能库维护 — 索引一致性 / 可检索性 / 族缺口

触发：技能卡改完搜不到、`skill_find` 0 命中、要刷新索引、要补强某个 skill 族、怀疑“写了但没用”。

## 一句话

**卡的真相有两层：磁盘上的 SKILL.md，和 `arsenal.db` 里的行。** 检索只认库，不认磁盘；
粗排只认四个字段，不认正文。任何「我写好了」在跑完反查之前都是未完成。

## 一、三层真相（不是两层）

| 层 | 位置 | 谁读它 |
|---|---|---|
| 壳 | `~/.hermes/skills/<cat>/<卡>/SKILL.md` | `skill_view` / `read_file` / 你编辑的那份 |
| 全文 | `<catalog>/references/legacy/<卡名>.md` | `[D]` 卡的 `load:` 行读的**就是这份** |
| 索引 | `~/.hermes/arsenal/arsenal.db`：`skills` 行 + `body_fts` + `fts` | `skill_find.py` / `route.py` |

改卡不刷库 ⇒ 磁盘变了、检索没变，等于没改。反过来库行陈旧 ⇒ 检索命中了，分数与正文对不上。
**第三条最阴：壳和全文是两个独立文件，改壳不改全文，`[D]` load 出来的还是旧版。**

### 1.1 壳 / 全文：本库 1816 张归档卡没有一张是对齐的

2026-11-21 全库实测：`status='disabled'` 且有 `legacy` 的 **1816 张**，逐张 diff ——
**内容一致 0 张**。其中 1771 张是「壳 1–7 KB + 全文 70–170 KB」（壳是指针，全文是正文，正常）；
但 **112 张壳里有 27–70 行全文没有的新打法**（`bug-bounty` 70 行、`crypto-mev-platform-pentest` 58 行、
`tg-bot-webhook-hijack` 45 行、`deserialization-testing` 31 行、`idor-testing` 30 行），
还有 **44 张壳被改厚但全文停在旧快照**（`ssti-server-side-template-injection` 壳 19,534 B / 全文 12,100 B，
壳里独有 82 行是 2026-09 的 Thymeleaf 3.1 绕过 —— 全文一个字没有）。

后果：9 月补的打法，11 月按 `load:` 行读出来还是旧的。知识没丢，存在壳里，读不到。
**「技能库残缺」的报障，九成是这个，不是缺卡。**

判据与动作（`--sync` 的三分支）：

- 壳 > 全文 且 全文独有行 ≤3（都是 `archived from …` 归档注记）→ 壳整体覆盖全文；
- 全文 > 壳 但 壳独有非空行 >3 → 在全文末尾追加 `## 壳层新增（<日期> 同步）`，**不覆盖**；
- 全文独有 >3 且壳更大 → 同样只追加（丢内容比不同步更糟，这类人工看）。

```bash
python3 <本卡>/scripts/legacy_sync.py --check        # 三类各多少张，0 才算干净
python3 <本卡>/scripts/legacy_sync.py --sync         # 对账 + 重建 FTS
```

验证不能只看文件大小，要**走 load 链路读一次**：
`skill_view(name='<catalog>', file_path='references/legacy/<卡名>.md')`，确认返回内容含刚加的那段。
机制细节与完整实测记录见 `references/shell-legacy-sync.md`。

### 单卡刷库（改一两张时别跑全量）

```bash
python3 <本卡>/scripts/refresh_card_index.py connectivity-exhaustion-proof
python3 <本卡>/scripts/refresh_card_index.py --all-changed   # mtime 近 24h
python3 <本卡>/scripts/refresh_card_index.py --dry-run <卡名>
```

脚本按固定顺序做四件事，顺序不能反：

1. 重算 `headings` —— **跟踪 ``` 围栏，只认围栏外的 `^## `**，否则代码块里的注释和 `# comment` 会被当成标题，污染粗排；
2. 刷 `excerpt`（正文折叠空行后前 5500 字）；
3. 重写 `body_fts` 行：`DELETE WHERE rowid=?` → `INSERT(rowid, text)`，**`rowid` 必须等于 `skills.id`**（不是列表下标）；
4. `INSERT INTO fts(fts) VALUES('rebuild')` 重建外部内容索引。

新卡在 `skills` 表里还没有行时，先跑一次全量 `arsenal_build.py` 建行，再用它做增量。

## 二、粗排字段契约（最容易白干的地方）

读 `skill_find.py` 源码可确认：**粗排只读 `name` / `description` / `tags` / `headings`，不读 `excerpt` 也不读正文**；
`excerpt` 只在候选已经进榜后参与精排（`--deep` 默认开，`--fast` 走粗排）。

后果：正文写满关键词，粗排 0 分，结论变成「本库没这张卡」——而它明明就在磁盘上。

写卡/改卡铁律：

- 触发词**先进 description 前 57 字 + tags**，再谈正文；
- 给已有卡加类目/机制（比如一次补十个机制名）时，**名字同步进 tags 与 `## ` 标题**；
- 卡越长越要这样：大卡正文几乎永远不进粗排。

### 2.1 中文通用词会被 idf 稀释到「检索不到」（实测）

`skill_find "信息泄露 安全配置错误"` 修前 top1 是 `java-auth-config-audit`，
正主 `information-disclosure-methodology`（5 KB，desc 首句就是「敏感信息泄露检测与利用」）排 **40/171**。
同型：`竞态条件` top1 是 `1day-nuclei-kit`，46,975 B 的 `hunt-race-condition` 排不上；
`CSRF` 排不上 66,277 B 的 `csrf-testing`。**厚卡照样搜不到。**

机制：打分每列都乘 idf，而 idf 有 **0.35 下限**；「信息/配置/接口/业务/泄露」这类词 df 逼近全库，
全撞下限 → 171 张卡分数挤进 500–600 窄带 → 排序实际由 `use_count` 和字母序决定。
`terms_of()` 还会把 ≥3 字中文串拆 bigram（权重 0.45），进一步抹平差异。

诊断（两行，别猜）：

```bash
python3 /root/.hermes/arsenal/skill_find.py "<中文查询>" --top 20 | grep -n "<正主卡名>"
# 不在前 3 = 被稀释；不在前 20 = 召回层没进（词只写在正文）
```

修法：**不改脚本、不调 idf**，把该卡的业务语言别名追加进 `tags`（权重 40，不参与正文长度归一化）。
本次补 14 张，修后 top1 与实测分：信息泄露→`information-disclosure-methodology` 1159.6（原 810 且排 40）、
竞态→`race-condition-exploit` 1431.8、CSRF→`csrf-testing` 1279.1。
建新卡时同步写中文别名进 tags，比事后审计便宜十倍。
细节见 `references/zh-retrieval-tuning.md`。

### 2.2 查询串里的「库里不存在的 token」会把整条查询打成兜底排序（2026-11-21 实测修）

比 idf 稀释更狠的一型：`terms_of()` 原来的分割符只有 `[\s,，;；/|+]`，**不认冒号**。
指纹串 `Nginx:1.24.0,Ubuntu` 被切成 `nginx:1.24.0` / `ubuntu` 两个 token，前者在库里根本不存在。

后果不是「少召回一点」，而是**整条查询退化成按 idf 兜底**，返回库里最泛、最不相关的那几张卡，
而且不报错、不告警 —— 看输出像「库里有这几张卡」，实际是「你的词一个都没匹配上」：

```bash
skill_find "Nginx:1.24.0,Ubuntu"
# 修前 top3: offensive-basic-exploitation / php-var-destroy-uaf-rce / linux-privilege-escalation
```

修法（已落 `skill_find.py`，分割符补 `:：=@()（）[]{}<>"'`）：

```python
raw = [t for t in re.split(r"[\s,，;；/|+:：=@()（）\[\]{}<>\"']+", q) if t]
```

修后同一条查询 4/4 落到产品卡：

```
Nginx:1.24.0,Ubuntu     → nginx-ui-preauth-takeover
Apache/2.4.52 (Ubuntu)  → apache-httpd-2026-cve-pack
PHP/8.1.2               → php-core-dos-toctou-2026
jQuery:3.6.0            → prototype-pollution-exploit
```

**判据**：任何带版本号的指纹（`httpx -tech-detect` 的直接产物就是这种串）拿去检索，
top1 必须是该产品的卡；命中一张「通用方法论」卡就是踩了这个坑，不是库里没卡。
自查一行：`skill_find "<产品>:<版本>" --top 3`，看 `hits=` 字段 —— 只命中 `body` 而 `name/tags` 全空，
说明 token 没进可检索面。

## 三、反查验证（交付前最后一步）

```bash
python3 /root/.hermes/arsenal/skill_find.py "mtu 黑洞" --top 3        # 实测 1111
python3 /root/.hermes/arsenal/skill_find.py "quic http3 握手" --top 3  # 实测 1153
python3 /root/.hermes/arsenal/skill_find.py "udp 静默" --top 3         # 实测 742
```

判据：**top1 必须是刚改的那张卡**。不是 → 关键词没进可检索面，回去改 description/tags/标题，别改正文。
交接里报的是**实测分数**，不是「我加了 tag」。同题材只写正文的卡：0 命中。

## 四、族能力缺口审计（用户问「这套 skill 还有加强的地方吗」）

顺序固定，别跳：

1. **盘点族成员**：`ls` 目标族目录，列出全部候选卡 + 各自正文字符数。
2. **量化覆盖**：把「应该覆盖的类目/机制」拆成关键词，对全库做 `grep -rli` 统计命中文件数与行数。**0 覆盖的就是缺口**；有覆盖的写明在哪张卡哪一节，不凭印象说「应该有」。
3. **只补 0 覆盖**：缺的写成 `references/<主题>.md`（机制表：症状 / 机制 / 判据命令 / 结论口径），主卡加一节指针 + 机制名塞进 tags。
4. **补可执行面**：能给脚本的就给脚本（探针/矩阵/二分），并在卡里贴**真回显**基线。
5. **能力边界写进卡**：本机测不了的类目（缺 v6、缺某协议栈、目标选错）一律写「未测 / INVALID」，禁止写成「关 / 不支持」。
6. **刷库 + 反查**（§一/§三），再用族里没出现过的词各查一次。

反面教材（本族实测）：脚本自己违反了卡里写的规则——`--udp` 对 123 端口发 8 字节垃圾包，
把能通的 NTP 判成静默。**卡定了判据，脚本必须逐个通道对已知阳性目标取正样本**，否则规则只写在纸上。

细节与实测记录见 `references/family-gap-audit.md`。

### 4.1 卡内指向必须实体化（死链审计）

卡上写的每一条命令/脚本路径，落地前 `test -e` 一遍。**「卡里写着跑这个脚本，脚本根本不存在」是真残缺，
而且比缺卡更坑**：读卡的人会照着跑，卡在第一步还以为环境问题。

本库实例：`internal-tunnel` 六条强制步骤里有三条指向 `tools/tunnel-kit/{install_tunnels.sh,tunnel_plan.py}` ——
目录整个不存在。补法不是删指针，是**把工具造出来**（200 行纯 stdlib，选型 + 双端命令生成，
六种 `--egress` 实测：http→chisel / 22→ssh-d / 53→dns / icmp→icmp / any→ssh-d），
顺带补上原本漏在矩阵外的 DNS 隧道（iodine / dnscat2）。

同批发现的第二型：**薄壳 0 命令**（`lateral-movement` 47 行、只有一张方式矩阵表，读完还是不会打）。
给壳补「先跑这三条」级别的最小可执行集，细节才交给二级卡。

审计口径：`for 每张 enabled 卡: grep 出卡内所有反引号路径 → test -e`，缺失数写进交付，不写「应该存在」。

## 五、actionability 加固：让卡「点开就能照抄执行」

§四 解决「检索能不能命中」，本节解决「命中了、点开有没有东西可跑」。两件都过关才算实战可用；
用户口径原文是「我要的是你蒸馏的也确实能在实战渗透当中运用得上，能调用得到，而不是堆数量」。

### 5.1 口径：三类 + 三档

`skill-library-invocation-audit/scripts/actionability_scan.py` 的产物 `/tmp/actionability.json` 是 **dict 里三个 list**（不是计数），
读法 `len(d['no_code'])`：

```
no_code      正文无 fenced 命令块
thin         正文极薄且无命令（<~1KB）
router_only  路由卡（本来就不带命令，如 hack-skills / web-sec）
```

再按「内容到底在哪」拆三档，各档补法不同：

```
A  有 scripts/ 但 SKILL.md 没贴命令   → 补「## 脚本清单」
B  正文空但 references/ 有货          → 补「## 参考文件」
C  光秃秃（无脚本无参考）              → 补「## 可直接复制跑的命令」；方法论/架构/路由卡判为不该有命令，不补
```

2026-12-08 全库实测（2,663 卡 / 启用 785）：

```
no_code 250 → 232（补 13 张技术卡命令）→ 198（补 45 张脚本清单，-34）
thin     21 →  20 → 19        router_only 22 不变
```

收敛后：启用 785 张 = 771 张有可执行块 + 45 张脚本清单 + 120 张参考清单，剩 **8 张**是
方法论/架构/路由（`autonomous-pentest-agent-architecture`、`engagement-scope-gating`、
`engagement-status-cadence`、`finding-traffic-evidence-chain`、`notify-channel-secret-masking`、
`pentest-platform-data-model`、`hack-skills`、`exploitgrid-poc-index`）。**「点开发现没东西」的启用卡 = 0。**

判据：补完必须报「按内容在哪分档的明细」，只报 no_code 下降数会被追问「还有多少是空壳」。

### 5.2 「## 脚本清单」生成器：三个坑

读 `<卡>/scripts/` 每个文件 → 抽描述 + 判参数形态 → 生成清单段插到第一个 `^## ` **之前**。
本卡不随附生成器脚本（避免死链），核心不到 60 行，现写即可：

```python
import glob, os, re

SK = os.path.expanduser('~/.hermes/skills')

def find_dir(name):
    h = glob.glob(SK + '/**/%s/SKILL.md' % name, recursive=True)
    return os.path.dirname(h[0]) if h else None

def scripts_block(card_dir):
    sdir = os.path.join(card_dir, 'scripts')
    if not os.path.isdir(sdir):
        return None
    files = sorted(f for f in os.listdir(sdir) if os.path.isfile(os.path.join(sdir, f)))
    out = ['## 脚本清单', '', '本卡的可执行件在 `scripts/`，直接调，不用自己拼：', '']
    for f in files:
        t = open(os.path.join(sdir, f), encoding='utf-8', errors='replace').read()
        # 描述：先找含「用法/Usage/Examples/python3 x.py」的行；窗口必须 900（200 会大面积落空）
        m = re.search(r'(?:"""|\'\'\')(.{0,900}?)(?:"""|\'\'\')', t, re.S)
        body = m.group(1) if m else ''
        desc = ''
        for ln in body.splitlines():
            if re.search(r'(用法|Usage|Examples?|示例|python3 [\w./-]+\.py)', ln):
                desc = ' '.join(ln.split()); break
        desc = desc or ' '.join(body.split())[:110] or '（无 docstring，读源码顶部）'
        # 参数形态：argparse -> sys.argv[1] -> os.environ -> 无参
        args = re.findall(r"add_argument\(\s*['\"](--?[\w-]+)", t)
        envs = sorted(set(re.findall(r"os\.environ(?:\.get)?\(\s*['\"]([A-Z_][A-Z0-9_]*)", t)))
        if args:
            how = '参数 ' + ' '.join(args[:8])
        elif 'sys.argv[1]' in t:
            how = '位置参数，见上面用法'
        elif envs:
            how = '环境变量 ' + '/'.join(envs[:4])
        elif 'argparse' in t:
            how = '-h 看全参'
        else:
            how = '无参数'
        out.append('- `scripts/%s` — %s' % (f, desc[:110]))
        out.append('  `python3 scripts/%s` ｜ %s' % (f, how))
    return '\n'.join(out + [''])

def splice(text, block):
    if '## 脚本清单' in text:
        return None
    m = re.search(r'^## ', text, re.M)
    if not m:
        return text.rstrip() + '\n\n' + block
    return text[:m.start()] + block + '\n' + text[m.start():]
```

`.sh` 换成 `bash scripts/x.sh`；`--write` 之前先 dry-run 打前 3 张样例核对，并备份到
`/root/card_backup_<kind>_<ts>/<卡名>/SKILL.md`。

- **描述**：优先 docstring 里含「用法 / Usage / Examples / `python3 xxx.py`」的那一行，否则 docstring 首句，否则首行注释。
- **参数形态按序判**：`add_argument('--x')` → 列参数名；`sys.argv[1]` → 「位置参数」；`os.environ.get('X')` → 列环境变量名；有 argparse 无参 → 「-h 看全参」；`.sh` → `bash scripts/x.sh`。

**坑一（真踩过）：docstring 正则窗口太窄。** `(.{0,200}?)` 对 61 个脚本里大半返回空 —— 长 docstring 直接不匹配，
清单全变成「（无 docstring，读源码顶部）」。放宽到 `.{0,900}?` 后 **61/61 全抓到**。
判据：生成完先看「无 docstring」占比，>10% 就是窗口不够，别信「这些脚本本来就没写说明」。

**坑二：`sys.argv[1]` 和 `os.environ` 都不等于「无参数」。** 只看 argparse 会把 `collector.py` 标成「无参数」，
实际它吃 `XSS_LOG` / `XSS_PORT` / `XSS_SPILL` 三个环境变量，照着「无参数」跑直接静默不落日志。

**坑三：插入位置决定看不看得见。** 插在第一个 `^## ` 之前（标题后第一屏）。追加到文末等于没写。

### 5.3 「## 参考文件」分档：别把 930 件的卡撑爆

按 refs 数硬分三档：

```
≤20     全列（相对路径 + 大小 + 首行标题）
21–60   列前 20 + 「其余 N 件分布在 references/<子目录>」
>60     只给索引入口（INDEX.md / index-part-*.md），写明「共 N 件，不逐个列」
```

实测分布：**112 张 ≤20（241 件）、3 张 21–60（102 件）、5 张 >60（1,897 件）**。
那 5 张是索引壳：`security-encyclopedia` 930、`security-archive-index` 646、`injection-checking` 127、
`general-archive` 102、`recon-for-sec` 92。全列 = 一张卡 900 行清单，撑爆上下文且没人读。

标题提取：`.md` 取首个 `^#{1,3}` 标题（去 `*` `` ` `` `_`），否则首个非空非表格行；`.json` → 「JSON 数据/配置」；
`.py` → docstring 首句；`.sh` → 「Shell 脚本」。**小于 100B 的文件跳过**（占位/空壳）。

### 5.4 半成品卡识别：正文真的含 `[truncated]`

```bash
grep -rl '\[truncated\]' --include=SKILL.md /root/.hermes/skills
```

命中即入库时被截断的卡。实例：`exploitgrid-poc-index` 只有 **374 B**，正文写 `本质：**GitHub CVE PoC 仓的自动聚...[truncated]`
—— `[truncated]` 是文件里真实存在的字，不是显示层。按主题补全（该卡补到 2,983 B：本地 `vuln_find` 优先 →
ExploitGrid 页面 → GitHub API → 判真假 → 记台账，五步 + 与其他 PoC 库的分工表）。

### 5.5 误判「文件被截断」——这次自己踩的

看到卡尾像断句（`…\`tool-gate-approval-interception\` 对应`）**先别改**：大概率是你自己打印时 `[:150]` 截的。
本次错改 `pentest-platform-data-model`，改完才发现原文件 12,781 B 完整无缺。

判据只用字节，不用行号切片：

```bash
wc -c <SKILL.md>                       # 真实字节
tail -c 400 <SKILL.md>                 # 真实尾部
grep -c '\[truncated\]' <SKILL.md>     # 只有这个 = 真截断
```

恢复来源优先级：`TGSEC-Qtzuu/hermes-skills/<cat>/<卡>/SKILL.md` → `skills_dups_archive/` → `.curator_backups/`。
**仓库与本机字节相同 = 截断在源头，只能补不能恢复。** 恢复后两边 md5 必须一致才算清。

### 5.6 批量同步到 fleet：ssh 会吃掉 `while read` 的剩余行

补 N 张卡要同步 `.31` / `.60`，第一次跑只同步了 **1 个文件**就退出——经典坑：

```bash
while read -r f; do
  sshpass -p "$FLEET_PASS" ssh ... "root@$H" "md5sum ..."   # ← ssh 读 stdin，吞掉剩余行
done < /tmp/list.txt
```

修法：`ssh -n`（不读 stdin）+ `scp ... </dev/null`。文件多时直接打包：
`tar czf /tmp/batch.tgz -C <skills根> -T <相对路径列表>` → 两台各 `scp` + `tar xzf -C <skills根>`。
抽样每 8–15 个比一次 md5，**`bad=0` 才算同步完**，别只看 `EXTRACTED`。

## 六、坑

- **围栏感知**：算标题/统计 `## ` 时必须跳过 ``` 与 ~~~ 区块，代码块里的 `#` 注释会假报标题。
- **rowid 不是下标**：`body_fts` 用 `skills.id`；用 `enumerate` 下标会覆盖别人的行。
- **压缩会剪技能正文**：`skill_view` 返回 `[SKILL_PRUNED]` 属正常（长会话压缩），用 `arsenal_load` 或 `--json` 里的 `body_path` 直接 `read_file`，不要以为卡坏了。
- **名字冲突**：`skill_view('x')` 报 `Ambiguous skill name` 时传分类路径（`security/x`）；两处同名的卡报给用户合并。
- **检索器分档**：`[E]` 启用卡直接 `skill_view`；`[D]` 归档卡按 `load:` 行读 `references/legacy/<卡名>.md`，不要自己拼路径。
- **`[D]` 卡改壳无效**：改 `skills/<卡>/SKILL.md` 不会影响 `load:` 读到的内容，两者是不同 inode 的独立文件（实测壳 inode 1034569 / 全文 1033118，1856 份 legacy 全是普通文件、0 个 symlink）。改完必须 `legacy_sync.py --sync`，再用 `skill_view(..., file_path='references/legacy/...')` 回读确认。

- **`arsenal_build.py` 重建偶发 `arsenal.db.new` FileNotFoundError**：根因不是磁盘、不是并发，
  而是收尾只清 `DB-wal` / `DB-shm`，**`.new-wal`（实测 421 MB）留在地上**；下次 build 打开 `.new`
  会去恢复这个陈旧 WAL，主文件状态错乱，`os.path.getsize(NEW)` 直接抛错。
  修法：`for base in (DB, NEW)` 两边都清。判据：`ls arsenal.db*` 里出现 `.new-wal` / `.new-shm` 就是没清干净。
  **验收必须连续跑两次 build**，两次都出 `published` 且 `ls` 只剩一个 `arsenal.db` 才算修好。
  详见 `references/index-build-pitfalls.md`。

## 文件

- `scripts/refresh_card_index.py` —— 单卡/多卡/近 24h 变更刷进 arsenal.db（含 `--dry-run`）。
- `scripts/legacy_sync.py` —— 壳/全文对账与同步（`--check` / `--sync` / `--rebuild-fts`），同步后自带 FTS 重建。
- `references/family-gap-audit.md` —— 族审计量化模板 + 一次完整实测记录。
- `references/shell-legacy-sync.md` —— 两级存储机制、1816 张全量对账结果、三类断差判据与回读验证。
- `references/zh-retrieval-tuning.md` —— 中文通用词被 idf 稀释的机制、排名诊断、补 tags 修法与实测前后对比。
- `references/index-build-pitfalls.md` —— arsenal.db 重建失败（`.new-wal` 残留）与检索兜底排序（分词缺冒号）的根因、修法、验收命令。
