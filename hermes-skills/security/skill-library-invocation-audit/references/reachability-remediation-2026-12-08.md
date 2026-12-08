# 可达率口径修正 + actionability 整改（2026-12-08，2,663 卡实测）

对 SKILL.md 「全库反向可达实测」「调得到之外的第二问」两节的修正与增补。本文件数字覆盖 2026-10/11 旧基线。
> 注意：SKILL.md 里那行「全库反向可达 2,657 卡 … MISS 0」是**假账**，以本文件为准。

## 一、第五个死锁：`aliases` 字段字面量 `"None"` 打穿全库排序

四类死锁之外最阴的一型：**不是某张卡搜不到，是一次查询同时给全库每张卡加分**，而且不报错。

- 根因：`arsenal_build.py` 的 `alias_text()` 在 `meta.get('aliases')` 为 None 时直接 `str(None)`，DB 里 **2,663 行 `aliases` 全是字符串 `"None"`**（不是空串）。
- 放大器：`skill_find.py` 的 phrase 通道对「整条 alias 被 query 包含」给 `+2000`，`none` 只 4 字符，旧门槛拦不住。
- 现场：`skill_find "jwt alg none"` TOP1 = `smart-contract-onchain-audit`（2,349 分），正主 `jwt-attacks` 掉出前 6；`selftest` 29/30。
- 漏检原因：只在查询里出现 `none` / `null` 一类词时才爆。

修法（两边都改，只改一边不生效）：

```python
# builder：空值语义统一成空串，只有 list/tuple 才 join
if isinstance(v, (list, tuple)):
    a = " ".join(str(x) for x in v if x)
else:
    a = "" if v in (None, "None", "null", "nil") else str(v)

# finder：phrase 整条命中门槛 >= 6 字符；弱命中（query 是短语子串）>= 10 字符且只给 0.35 权重
```

修后 `selftest` **30/30**，`jwt alg none` TOP1 = `jwt-attacks`。

判据一行（非 0 就是数据污染，别调 idf、别加特例）：

```sql
select count(*) from skills where aliases in ('None','null','nil');
```

同型风险字段：`tags` / `description` / `headings` —— 任何 `str(None)` 落库路径都归这一类。

## 二、2026-12-08 真实三值 + 27 条 miss 的复核协议

```
全库      2,663 卡  TOP1 2,313 (86.9%)  TOP3 2,538 (95.3%)  TOP10 2,636 (98.99%)  miss 27
enabled     785 卡  TOP1   710         TOP3   754          TOP10   778           miss 7
disabled  1,878 卡  TOP1 1,603         TOP3 1,784          TOP10 1,858           miss 20
```

索引口径：磁盘 2,967 张 SKILL.md → 索引 2,663 条；差额 = 301 stub + 76 materials + 10 同名（正确跳过）。重建后 `selftest` 30/30、`aliases_rows 2,657`。

**27 条 miss 全是查询构造缺陷，真孤儿 0。** `full_reachability_audit.py` 用每张卡的**英文 description 切词**造查询（`auditing apis member`、`hides gate its`、`blocked captcha waf`），本库是中文口语库 —— 英文碎片打中文索引必然 miss。

复核姿势：拿卡自己写的中文 alias 原话重测，别自己造句。

```python
import sqlite3, subprocess
c = sqlite3.connect('/root/.hermes/arsenal/arsenal.db')
al = c.execute("select aliases from skills where name=?", (name,)).fetchone()[0]
for q in [p for p in al.split() if len(p) >= 4][:3]:
    out = subprocess.run(['/usr/bin/python3', '/root/.hermes/arsenal/skill_find.py', q, '--top', '3'],
                         capture_output=True, text=True).stdout
    print(q, '->', name in out)
```

本次抽 11 条重测 → **11/11 RANK1**。三段判据固定写法：卡名查 RANK1 + 卡自写中文口语 RANK1 + 审计英文片段 miss ⇒ **卡没缺陷，审计脚本有缺陷**。

报告纪律：

- 必须给 TOP1/TOP3/TOP10 三值 + miss 数，**禁止写「MISS 0」** —— 那行假账被现场对账抓出过。正确写法 = miss 数 + 复核方式 + 复核后的真实孤儿数。
- 复核全中只推出「卡自带说法能调到」，推不出「任意说法 100% 命中」。

## 三、actionability 整改：先分桶再决定改不改

`no_code` 本身不是缺陷。232 张 no_code 拆解：

```
A 有可跑 scripts/      54   ← 索引可见性，不是缺命令
B 只有 references/    118   ← 需 ## 参考文件 索引段
C 光秃秃              60   ← 多为 disabled 归档知识库
另：thin 20 · router_only 22
```

处置优先级（顺序不能反）：

1. **enabled 里的真技术卡**才是「真缺口」。本次 16 张全补 `## 可直接复制跑的命令`，剩 0 张。
2. **架构 / 方法论卡不硬塞命令**。判据：正文讲职责边界 / 阈值 / 流程而非「打哪个端点」——`autonomous-pentest-agent-architecture`（15KB，六角色边界、cold graph 折叠阈值 R6/K2/N20/M8）加 curl 只会降质量。
3. **有 `scripts/` 但 SKILL.md 没贴** —— 插 `## 脚本清单`（脚本名 + 大小 + 一行用途 + 调用式）。本次 45 张 / 61 个脚本，`no_code` 232→198。
4. **只有 `references/`** 的 118 张，下一步同套路做 `## 参考文件` 段。

累计：`no_code 250 → 232 → 198`（技术卡补命令 -18，脚本清单 -34）。启用卡 fenced 命令覆盖率 **771/785 = 100%**（剩 14 张方法论卡）。

## 四、`## 脚本清单` 生成器三个关键点

写前 `shutil.copy2` 到 `SKILL.md.bak_<ts>`，dry-run 默认、`--write` 才落盘（生成器：`/root/gen_script_manifest.py`，89 行）。

```python
# ① docstring 正则上限给足：{0,200} 只吃到 28% 的说明，放宽到 600~900 才读全
DOC = re.compile(
    r'^[ \t]*(?:#![^\n]*\n)?[ \t]*(?:#[^\n]*\n)*[ \t]*'
    r'(?:"""|\'\'\')(.{0,900}?)(?:"""|\'\'\')', re.M | re.S)

# ② 优先取含「用法 / Usage / 示例」的那一行，没有才取首行
# ③ 参数形态四档探测，别一律写「无参数」
#    argparse parse_args()  -> 列 --flags
#    sys.argv[1]           -> 「位置参数，见上面用法」
#    os.environ            -> 列环境变量名（如 XSS_LOG / XSS_PORT / XSS_SPILL）
#    都没有                 -> 「无参数」
```

坑：靠 `os.environ` 取配置的脚本（`collector.py` 一类）写成「无参数」就是误导；`argv[1]` 类编不出参数名，只能写「位置参数，见用法」。写完回扫：`## 脚本清单` 段数 == 预期卡数，并抽一张看排版。

## 五、整改完的分发：`while read … ssh` 会静默只跑第一个文件

逐文件 scp 循环必踩：`ssh` / `scp` 会吃掉外层循环的 stdin，第一轮过后 `read` 立即 EOF，循环静默结束。实测 15 张卡只推了 1 张，后面的 md5 校验还像全过（exit 0）。

```bash
# 坏：只同步第一个文件
while read -r f; do sshpass -p "$FLEET_PASS" scp "$f" root@$H:/tmp/; done < list.txt
# 好：ssh -n（不读 stdin）+ scp 显式 </dev/null
while read -r f; do
  sshpass -p "$FLEET_PASS" scp -o StrictHostKeyChecking=no "$f" "root@$H:/tmp/" </dev/null
done < list.txt
```

几十张卡别循环 —— tar `-T` 一次搬：

```bash
SK=/root/.hermes/skills
tar czf /tmp/subset.tgz -C "$SK" -T /tmp/rel.txt      # rel.txt 由 Python 生成相对路径
for H in <host1> <host2>; do
  sshpass -p "$FLEET_PASS" scp -o StrictHostKeyChecking=no /tmp/subset.tgz "root@$H:/tmp/" </dev/null
  sshpass -p "$FLEET_PASS" ssh -n -o StrictHostKeyChecking=no "root@$H" \
    "tar xzf /tmp/subset.tgz -C /root/.hermes/skills && echo EXTRACTED"
done
```

判据：`files: N` 与预期一致 + 每台 `EXTRACTED` + 抽样 md5 `bad=0`。子集同步不改 name/desc/alias，**不必重建索引**；正文变了会让 `excerpt` / `body_fts` 落后，要清就三台都跑 `arsenal_build.py`（远端先 `pgrep -f arsenal_keeper` 避免撞车）。

## 六、交付话术：分层报，别混层

被问「都优化完了吗」时：

- 找得到：TOP1/TOP3/TOP10 + miss + 复核方式
- 照着能打：启用卡 fenced 命令覆盖率
- 分发了没：三机 md5 抽样 / 全量
- 还没做：只剩哪些桶、仓库是否已 push

「可达率 100%」与「自动调用已生效」是两件事，后者涉及插件重启，必须单列。
