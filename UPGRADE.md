# 旧版升级指南（UPGRADE）

本仓库在 **2026-12-08** 做过一次大瘦身和全量索引重建。你手上如果是 12-08 之前的版本，按本页处理。

一句话：**`git pull` 拉内容、脚本清残留、重建索引、验四项指标**。

---

## 一、先判断你手上是哪个版本

```bash
cd <你的仓库目录>
du -sh .                                  # > 1.5G 就是旧版
ls -d .cursor .codex .gemini .agents cards 2>/dev/null
head -5 INDEX.md
```

| 症状 | 说明 | 去 |
| --- | --- | --- |
| 体积 > 1.5G，有 `.cursor/` `.codex/` `.gemini/` | 2026-11-26 之前的全量副本版 | §二 |
| 有 `cards/` 目录 | 12-08 之前的旧卡目录版 | §二 |
| `INDEX.md` 写「技能卡 2,825 张」或 2,961 | 索引过期（当前 3,033） | §三 |
| `skill_view(xxx)` 报 `Ambiguous` | 同名双份卡 | §三 |
| 点开某张卡只有一行 `superseded_by: xxx` | 空壳指针卡，**正常设计**（291 张） | 不用管 |
| 点开某张卡正文是空的 | 旧 stub 指向已删卡 | §三 |

---

## 二、一条命令（推荐）

```bash
cd <你的仓库目录>
git pull --ff-only                            # 拉最新，git 自动处理所有删除
bash scripts/upgrade-from-old.sh --dry-run    # 先看它要做什么
bash scripts/upgrade-from-old.sh --yes --gc   # 执行（--gc 省 ~90MB，慢 2-5 分钟）
```

脚本跑六步：

```
[1/6] 体检      版本 / 体积 / 残留清单 / 新旧卡差异
[2/6] 仓库层    git fetch --prune → pull --ff-only（失败不硬来）
[3/6] 残留清理  只删已知旧产物，逐项显示原因和体积
[4/6] 技能层    差异同步，只删孤儿 stub 与同名多余副本
[5/6] 索引层    重建 arsenal.db（装了才跑）
[6/6] 验收      卡数 / 同名 / 孤儿 stub 三项硬指标
```

**不做破坏性操作**：

- 默认 `--dry-run`，什么都不动
- 技能层改动前全量备份到 `~/.hermes/skill-backups/skills.bak.<时间戳>`
- 不做 `git reset --hard`，本地改动冲突就停下让你自己处理
- 私有卡（仓库里没有、不是 stub）只报告，一个不删
- `.archive/` 历史归档不参与比对，不删

### 参数

```
--dry-run    只体检 + 报告
--yes / -y   无人值守（跳过所有确认）
--gc         附带 git gc --aggressive --prune=now
--no-git     非 git 拷贝（zip / rsync 来的），只做清理 + 技能同步
```

---

## 三、删什么、为什么

### 仓库侧

`git pull` 会自动处理所有已跟踪文件的删除。**非 git 拷贝**（zip 下载 / rsync）需要手动删：

| 路径 | 体积 | 为什么删 |
| --- | --- | --- |
| `.cursor/` `.codex/` `.gemini/` `.agents/` `.claude/skills/` | 各 ~196MB | 五套 AI 工具的全量副本；`.gitignore` 早已排除，内容是 2026-11-18 的旧快照 |
| `gh-2026-batch*/` `_auto-poc/` `*_auto-poc/` | ~94MB | clone 残留，55 个嵌套 `.git` |
| `.curator_ledger.jsonl` | 16MB | curator 运行时账本，不属于仓库内容 |
| `cards/` | 3MB | 旧卡目录，111 张已全部并入 `hermes-skills/` 对应位置 |
| `domains/ctf/**/1.txt` `2.txt` | 3.2MB | CTF 靶场测试数据 |
| `domains/0day-exploits/poc-catalog/awesome-poc-md/` 下 505 个乱码文件 | 2.9MB | UTF-8/GBK 双重编码错的乱码目录名，已按正文标题归位到正常中文章节 |

**合计省 1,096MB，2.0GB → 752MB（-62%）。** 再跑 `--gc` 再省 ~90MB（`.git` 279.65 MiB → 194.32 MiB）。

### 技能库侧（`~/.hermes/skills/`）

| 东西 | 处理 | 为什么 |
| --- | --- | --- |
| `cards/` 目录 | 删 | 222 张旧卡的全部内容已并入 `hermes-skills/` |
| 孤儿 stub（< 400B 且含 `superseded_by`，仓库里也没有） | 删 | 死指针，指向已经删掉的卡名 |
| 同名多余副本（同名两处、仓库只留一处） | 删多余那处 | `skill_view` 会报 `Ambiguous`，两个都不返回 |
| 卡正文为空 / 只有 200 字节 | 由 rsync 覆盖 | 旧 stub 被真卡覆盖 |
| `.archive/` 历史归档 | **保留** | Hermes 的 `rglob` 跳过点开头目录，与现役卡同名也不冲突 |
| 你自己的私有卡 | **保留** | 脚本只列在「私有卡」报告里 |

---

## 四、验收（三项硬指标）

```bash
# ① 卡数：本地现役 == 仓库现役（正数 = 你的私有卡）
L=$(find ~/.hermes/skills              -name SKILL.md | grep -vE '(^|/)\.' | wc -l)
R=$(find <你的仓库>/hermes-skills      -name SKILL.md | grep -vE '(^|/)\.' | wc -l)
echo "本地 $L / 仓库 $R"

# ② 同名重复（排除 .archive 与 references/）：应为空
find ~/.hermes/skills -name SKILL.md -printf '%h\n' | xargs -n1 basename \
  | sort | uniq -d | grep -v '__never__'

# ③ 索引一致（装了 arsenal 才有）
python3 ~/.hermes/arsenal/arsenal_build.py | tail -2
# 期望：total 2663 / enabled 785 / stubs_skipped 291 / name_collisions_raw 0
```

三项全过 + 开新会话后 `skill_view(tgsec-suite)` 能返回正文，就是对本机一致了。

---

## 五、常见问题

**Q：`git pull` 报冲突 / 分叉？**
说明你改过仓库内的文件。`git stash` → `git pull --ff-only` → `git stash pop`。改的是技能卡的话，考虑改成私有目录放外面。

**Q：我是 zip 下载的，没有 `.git`？**
`bash scripts/upgrade-from-old.sh --no-git` 只做清理 + 技能同步；仓库内容要重新下载一份最新的覆盖。

**Q：私有卡会被删吗？**
不会。仓库里没有的卡只列在「私有卡」报告里，脚本一个不动。

**Q：`arsenal.db` 必须重建吗？**
装了才跑这一步。`skill_view` 只依赖 `~/.hermes/skills/` 目录结构，不依赖 `arsenal.db`；`arsenal.db` 是 `skill_find` 全文检索用的。

**Q：升级完要重启吗？**
开新会话即可。常驻 gateway 的话：`systemctl --user restart hermes-gateway`（或对应服务名）。

**Q：升级后 `INDEX.md` 里写的 3,033 是什么口径？**
`hermes-skills/` 下两级结构的真卡：`<卡名>/SKILL.md`（54 张）+ `<分类>/<卡名>/SKILL.md`（2,979 张）。另有 `references/` 下 38 个 `SKILL.md` 属资料转储与子卡样例，不算卡。

---

## 六、回滚

脚本在技能层改动前会全量备份：

```bash
ls -d ~/.hermes/skill-backups/skills.bak.*     # 找到最新一个
rm -rf ~/.hermes/skills
cp -a ~/.hermes/skill-backups/skills.bak.<时间戳> ~/.hermes/skills
```

仓库侧用 git：`git reset --hard <旧 commit>`（自己记下升级前的 `git rev-parse --short HEAD`）。
