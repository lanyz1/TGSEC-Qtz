# 生成型索引 INDEX.md 全量重建（2026-12-08 实账）

仓库 `INDEX.md` 是**生成物**（目录树推导），但里面藏着两段手工资产。这份记录是「整份重建而不丢手工资产」的完整实测：35,819 行 / 3.21MB / 2 秒，commit `0f623e7cd`。

## 一、旧 INDEX 烂在哪（拆开才知道）

| 段 | 旧版写的 | 实际 | 差 |
|---|---|---|---|
| `### security（2724）` | 声明 2,724 张，**正文只列 2,566 条** | 2,780 张 | **214 张卡压根没进索引** |
| 作战卡章节 | 43 个手册 / 1,487 标题 | **43 个路径全部指向不存在的文件** | 手册已并进 `post-exp-ops-suite/references/cards/` |
| 文件级清单 | 16,109 个 md | 28,475 个 md | **少 12,366 个** |
| 域地图 | 31 域 / 33,038 文件 | 30 域 / 42,689 入库 | 少 9,651 |

`### security（2724）` 那条是最操蛋的：**分类头数字按目录数算，条目却按另一套口径只输出 2,566 条**。拿这玩意儿 grep 定位，一 grep 一个空。

**判据（每次重建前必跑）**：逐分类打印 `声明数 vs 正文 `- \`` 条目数`，不等就停下查生成器。

## 二、七段数据源

| 段 | 数据源 | 终值 |
|---|---|---|
| 头部口径 | `git ls-files` + `os.walk` | 3,033 卡 / 30 域 / 42,689 入库 / 28,475 md / 索引 2,663（785 + 1,878） |
| ① 域地图 | `domains/*/` | 30 行表格，文件数 + md 数，全千分位 |
| ② 技能卡 | `hermes-skills/` + `arsenal.db.status` | **3,033 条**（54 单卡 + 28 分类 2,979），`[归档]` 标 1,876 |
| ③ 红队作业 | **旧文件切片保留** | 25 条 |
| ④ 域内目录 | `domains/` 1-2 层 | 2,344 条（30 域 + 2,314 子目录） |
| ⑤ 口语触发词 | **旧文件切片保留** | 73 条 |
| ⑥ 文件级清单 | `domains/**/*.md` | **28,475 个** |
| ⑦ 作战卡章节 | `post-exp-ops-suite/references/cards/*.md` | **38 卡 / 1,482 标题** |

## 三、手工资产怎么保

**按标题边界字节级切，不按行号**（行号随内容漂）：

```python
def slice_between(text, start_pat, end_pat):
    i = text.find(start_pat)
    if i < 0:
        raise SystemExit('slice 起点没找到: %s' % start_pat)
    j = text.find(end_pat, i + len(start_pat))
    if j < 0:
        raise SystemExit('slice 终点没找到: %s' % end_pat)
    return text[i:j].rstrip('\n') + '\n'
```

两段要保：
- `## 红队作业技能` → `## 域内目录`（25 条，数据源 `~/.dsh/redteam/skills` 已不存在）
- `## 口语触发词` → `## domains 文件级清单`（73 条人话关键词，纯手工写）

找不到起点/终点就 `raise`，**别静默返回空串** —— 那等于悄悄把手工资产删了。

## 四、`^#` 抓标题必须剔围栏

卡正文里的 `#` 是 shell 注释：

```bash
# 先探存活
curl -s -o /dev/null -w '%{http_code}' http://<host>/admin/
```

不过滤就会把这几行当小节名写进索引。做法是逐行扫 ```` ``` ```` 开关，围栏内的行一律跳过。

## 五、段级数据源会整体死亡

旧 §7 那 43 个 `domains/*/post-exp-ops/*.md` 路径 **`find` 全部无结果**：

```bash
find domains -name 'AD-ATTACK-CHAIN.md'        # 空
find domains -name 'ANTI-FORENSICS-MANUAL.md'  # 空
```

换成 `hermes-skills/security/post-exp-ops-suite/references/cards/*.md`（`ad-chain.md` 等 38 张），其 `^#` 标题即小节名。**验证方式是 `find` 实际路径，不是「旧文件里这个字符串还能 grep 到」** —— 索引里当然还有那几个字符串，那正是它骗人的地方。

## 六、自洽校验（3 秒，替代人工翻 3 万行）

```
§6 文件条目数 + §4 目录条目数 == grep -c '^- `domains/' INDEX.md
卡条目数 == 54 单卡 + Σ分类
```

本次：28,475 + 2,344 = **30,819**，实测 `grep -c` **30,819** 逐字对上。对不上就是某段遍历漏了根级散文件（`domains/` 根下 17 个 md 最容易漏，第一次生成就少了这 17 个）。

## 七、卡数三口径

```
3,033  ← 真卡目录结构：<card>/SKILL.md 54 + <cat>/<card>/SKILL.md 2,979   （INDEX 口径）
+  38  ← references/ 下的 SKILL.md（vuln-harness-dnr 子卡 9 + ghsa 样例 26 + 资料 3）
─────
3,071  ← 全部 SKILL.md 文件（find hermes-skills -name SKILL.md -type f）  （README 口径）
+  13  ← 文件名带 SKILL.md 的资料转储（original-SKILL.md / upstream-ctf-skills-SKILL.md）
─────
3,084  ← git ls-files hermes-skills | grep 'SKILL.md$'
```

三个数全部自洽。同名卡 3 组（`.archive/github` vs `software-development/github`、`.archive/hermes-agent-skill-authoring` vs `security/…`、`skill-library-invocation-audit` 已知双份）→ set 去重后 3,030，**正常，别「修」**。

`domains/` 两口径：`git ls-files domains` = **42,689**（入库，README/INDEX 用这个）vs `os.walk` 实扫 **42,690** + 根下 19 散文件。

## 八、落地顺序

```bash
cp INDEX.md /root/INDEX_backup_$(date +%Y%m%d).md
python3 scripts/rebuild_index.py /root/TGSEC-Qtzuu        # 只写 /tmp/INDEX.new.md
# 看过自洽校验后
python3 scripts/rebuild_index.py /root/TGSEC-Qtzuu --write
git add INDEX.md docs/updates/UPDATE-$(date +%F).md
git commit -F /root/msg_index_rebuild.txt
git push origin master
git rev-parse --short HEAD; git ls-remote origin refs/heads/master; git status --porcelain | wc -l
```

远端验证（私有仓）走 `git show origin/master:INDEX.md | sed -n '1,10p'` + `git cat-file -s origin/master:INDEX.md`，别用 raw/API（private 仓一律 404）。

## 九、坑

- **数字漏千分位**：头部写 `3033` 与 README 的 `3,071` 并排，像两个口径在打架。全部 `{:,}`。
- **`domains/` 根下散文件**：`os.walk(DM/d)` 只走子目录，根下 17 个 md 要单独补，否则 §6 少 17 个。
- **直接盖原文件**：先写 `/tmp/INDEX.new.md` + 备份，diff 过再 `cp`。
- **§4 目录数比旧版少**：本次 2,344 vs 旧 2,668，`probe` 实测 1-3 层目录只有 2,314 + 30 域 = 2,344 —— **新版是对的**，旧版口径不明（可能是 11-24 的 31 域结构）。要报差异时先说清旧版是怎么算的，别默认自己错。
- **UPDATE 文档连节号一起改**：插入「六、INDEX 全量重建」后，原六/七/八/九 要顺序 +1；`str.replace` 从上往下逐个改，且锚点要带节标题全称（`## 七、终态数字（本机实测）`），否则 `## 七、` 会命中两个。
