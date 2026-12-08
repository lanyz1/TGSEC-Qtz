# actionability 三档补法：no_code 250 → 196 的实操路径（2026-12-08）

配套 `scripts/actionability_scan.py`。它只告诉你「哪些卡正文没有可执行块」，这份文件讲**怎么补、补到哪算完、哪些根本不该补**。

## 0. 终点不是 `no_code = 0`

`no_code` 是「正文里没有 fenced 命令块」，不是「这张卡没用」。把 785 张启用卡全刷成有命令，代价是方法论卡/架构卡被塞进无关 curl，检索时靠 payload 词抢邻卡的位。**正确终点是两个数字一起报**：

```
no_code 剩余数 + 其中启用卡里有几张是「点开真的没东西」
```

2026-12-08 实测收敛：`no_code 196 / thin 17 / router_only 22`，196 张里启用卡只有 7 张，逐张看过全是方法论/架构/路由（见 §5），**「启用卡点开没东西」= 0**。这个结论比 `no_code = 0` 硬，也更省钱。

## 1. 三档分流（先分类，别一张张瞎补）

```bash
/usr/bin/python3 /root/.hermes/skills/software-development/skill-library-invocation-audit/scripts/actionability_scan.py
# 产出 /tmp/actionability.json： no_code / thin / router_only 三个 list
```

对 `no_code` 的每一张，按目录内容分四类：

```
卡目录有 scripts/*.py|*.sh|*.js   → 档 2：正文补「## 脚本清单」（补可见性，不补命令）
卡目录有 references/*.md          → 档 3：正文补「## 参考文件」（同上）
两者都没有 / 都为空              → 档 4：判 bare，逐张判该不该补
两者都有                          → 先档 2 再档 3，两段都写
```

实测分布（2026-12-08，250 张起点）：`scripts/ 45 张` + `references/ 120 张` + `bare 69 张` + 技术卡 16 张（内联命令，见档 1）。

## 2. 档 1：内联命令块（16 张技术卡）

只在「这张卡讲的是可执行动作，但正文只有描述」时做。写法和位置：

- 标题固定 `## 可直接复制跑的命令`（或 `## 可直接复制跑的三步` 之类带数字），放在第一个「方法论」小节**之前**，让开卡第一屏就能看见
- 每段必须有：真实端口/端点、可判定的指纹响应、`<占位符>` 而不是 `example.com`
- 结尾给「判据」三条：成功长什么样 / 失败但可判 / 完全打不进去各是什么响应

判据不是字数：**一个新会话照着这张卡能不能直接跑出结果**。写完自己回读一遍，把「参数取决于环境」这类句子全部替换成具体值。

## 3. 档 2：`## 脚本清单`（45 张，61 个脚本）

生成器逻辑（`/root/gen_script_manifest.py`，89 行，可复用）：

1. `glob` 卡目录 `scripts/**/*`，过滤 `__pycache__`、`.pyc`、隐藏文件
2. 每个脚本读前 900 字符当 docstring 窗口，正则优先抓 `用法:` / `Usage:` / `usage:` 那一行当说明；抓不到再退回第一行非空注释
3. 参数类型三态判定，决定清单里给哪种调用形态：
   - 有 `argparse` / `add_argument` → 列 `--flags`
   - 有 `sys.argv[1]` → 标 `--argv`（位置参数）
   - 有 `os.environ` / `os.getenv` → 标 `--env`（环境变量）
4. 插入到正文第一个二级标题之前，形成：

```markdown
## 脚本清单

| 脚本 | 大小 | 用途 | 调用 |
|---|---|---|---|
| `collector.py` | 4.1K | XSS 信标收集器 | `XSS_PORT=8080 python3 collector.py --out /tmp/x.log` |
```

**坑（当场踩过两次）**：

- docstring 正则窗口写 `.{0,200}?` 太窄 → 大多数脚本抓到空说明 → 清单全是「—」。改 `.{0,900}?` 并允许 `#!` / `#` 头注释。
- 只匹配 `\"\"\"` 会漏掉单引号 docstring 和纯 `#` 注释脚本，三种都要试。

## 4. 档 3：`## 参考文件`（120 张，2,240 个文件）

**必须按数量分档，否则会炸**：`security-encyclopedia` 有 930 个 references，全列出来这张卡能撑成一本电话簿。

```
refs ≤ 20    全列（文件名 + 大小 + 该文件首个标题）
refs 21–60   列前 20 + 一行「其余 N 个见 references/ 目录」
refs > 60    只给索引入口（references/INDEX.md 或 index-part-01..NN.md）
```

实测分档：`≤20 → 112 张` / `21–60 → 3 张` / `>60 → 5 张`（`security-encyclopedia` 930、`security-archive-index` 646、`injection-checking` 127、`general-archive` 102、`recon-for-sec` 92）。

抓「该文件首个标题」的方法是读每个 ref 的前 20 行找第一个 `#` 行，抓不到就用文件名。这一步的价值是：**模型不用 `skill_view(file_path=...)` 逐个试就能知道该开哪个**。

## 5. 档 4：bare 69 张 —— 大部分不该补

「没有 scripts、没有 references」不等于空壳。2026-12-08 逐张体检 69 张 bare：

```
62 张 disabled 归档卡：正文 1.3–8KB，有实质内容，是翻阅型知识    → 不补
 7 张 enabled：
   hack-skills                          2,032B  Master→Category→Deep 路由表，路由表就是它的内容
   engagement-scope-gating              2,516B  方法论：目标资格三档判读
   engagement-status-cadence            3,090B  方法论：长跑汇报节奏
   finding-traffic-evidence-chain      11,955B  方法论：证据链五环
   pentest-platform-data-model         12,781B  架构：表结构 / 事务边界
   notify-channel-secret-masking       13,291B  方法论：凭据字段掩码
   autonomous-pentest-agent-architecture 15,044B 架构：六角色边界 / cold graph 阈值
```

**判据**：这张卡描述的是「做什么动作」还是「怎么判断 / 怎么组织」？后者补命令是自欺。判完把结论写进报告，别静默跳过——老板会问「那 69 张你打算怎么办」。

## 6. 半成品卡：只有 `[truncated]` 字面量才算真截断

**这是本类任务最容易翻车的地方。**

真截断的硬判据：**文件内容里真的存在字符串 `[truncated]`**（或 `<truncated>`），那是入库时被切留下的疤：

```bash
grep -rl 'truncated' /root/.hermes/skills --include=SKILL.md
```

**假阳性来源：你自己打印时截断。** 2026-12-08 用 `print(ln[:150])` 看卡尾，看到「`tool-gate-approval-interception` 对应」就以为是卡断了，动手补写 —— 结果是打印层切的，原文件 12,781B 完整。改完立刻造成重复句，只能从仓库副本回滚：

```bash
cp -v /root/TGSEC-Qtzuu/hermes-skills/security/<name>/SKILL.md \
      /root/.hermes/skills/security/<name>/SKILL.md
# md5sum 两边对比，字节数和 md5 都相等才算回滚干净
```

**纪律：判「截断」之前先 `wc -c` 拿真实字节数，再看最后一行是否以 `。` / `.` / `)` / 代码围栏闭合。** 结尾是「来源: ...」这种引文行也属正常闭合，不是断。

修补顺序永远是「先找全本，再补写」：

```
1) 本机原文件
2) 仓库副本 /root/TGSEC-Qtzuu/hermes-skills/...
3) 备份 /root/card_backup_*/...
三处挑最大且 md5 最全的，回填；只有三处都截断才手写补全
```

手写补全时把 `[truncated]` 所在的整句改写成完整段落，别只在后面接一句——接一句会留下半句残句。

## 7. 同步与复测

```bash
# 每批补完立刻同步，别攒（攒一批再同步，中途一断就要重来）
bash /root/sync_manifest45.sh      # tar 打包 + 两台解压 + 抽样 md5

# 同步完重建索引 + 自检，再跑 actionability 拿新数字
cd /root/.hermes/arsenal && /usr/bin/python3 arsenal_build.py && /usr/bin/python3 selftest.py
/usr/bin/python3 .../scripts/actionability_scan.py
```

`actionability_scan.py` 可能 exit 1 但 `/tmp/actionability.json` 数据有效 —— 单独读 JSON 取数，别因为退出码就判失败。

## 8. 报表纪律

每次回执给三行轨迹，不给单点数字：

```
               起点    补命令    补脚本清单   补参考文件   补半成品
no_code         250  →  232   →    198    →    198    →    196
thin             21  →   20   →     20    →     19    →     17
router_only      22  →   22   →     22    →     22    →     22
```

再给「196 张拆解成 120 references / 45 scripts / 69 bare」和「7 张启用 bare 逐张点名 + 为什么不补」。**只给一个 no_code 数字会被追问「那剩下的呢」**。

## 9. 节奏：这类活老板要「一次干完再报」

2026-12-08 被当面怼：**「不能一次性给我搞完吗？」** —— 按「补 13 张 → 报 → 补 45 张 → 报 → 补 120 张 → 报」的挤牙膏节奏走，每一轮都留了「下一步做 X」。

规矩：

- 只要整批活能在同一轮跑完（本机脚本 + 两台同步 + 复测，实测 10 分钟内），就**一轮全干完再开口**，不要拆成「先做 A，A 完再问要不要做 B」。
- 回执必须把剩余项**摊开写死**（多少张、分几类、哪几类不做及理由），让老板一眼看到「还剩什么」而不是「你还要几轮」。
- 结尾不要写「下一步我准备……」，写「已无剩余待办」或具体剩下哪一项及阻塞原因。

## 10. 跨机同步这一个动作的两个坑

- `while read` 循环里跑 `ssh` 会把 stdin 吃光，**第一条之后全部静默跳过且 exit 0**。`ssh` 一律加 `-n`，`scp` 一律 `</dev/null`；判据看 `SAME n/N` 的 n 是否等于 `files:` 行。
- 小批量（≤200 个 SKILL.md、<1MB）用 `tar czf -T rel.txt` + 一次 scp + 远端 `tar xzf -C` 比逐文件 scp 稳，再抽样 md5 对照。

## 11. 已知的 read-guard 限制（本卡自身）

`skill_view('skill-library-invocation-audit')` 在本库返回 `[ARSENAL FALLBACK]`，因此 SKILL.md 的 patch 一律被「content has not been loaded in this review turn」拒。变通：**只写新文件名的 references/ 文件**，不在 SKILL.md 加指针；回执时明说指针未加，或建议 `hermes curator adopt skill-library-invocation-audit`。
