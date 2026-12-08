# 同步到最新版 + 清理垃圾

> 适用：你手上是旧版 TGSEC-Qtzuu（2026-12-08 之前拉的），要拉齐到 `076a6c629` 并把没用的删干净。
> 当前口径（**唯一标准，其他数字全作废**）：
> - 现役卡 **3,030**（全部 `SKILL.md` 3,170 − `.archive` 102 − `references/` 转储 38）
> - 索引 **2,663**（enabled 785 / disabled 1,878）
> - `body_path` 断链 **0** / 路由回归 **30/30** / ops 实现 **106/106**
> - 脚本卡体检 **509 张 / 1,395 脚本 / 0 异常**

## 一、两条命令

```bash
cd /path/to/TGSEC-Qtzuu

# ① 先清垃圾（默认 dry-run，只报告；确认后加 --yes）
bash scripts/purge-junk.sh
bash scripts/purge-junk.sh --yes

# ② 再同步（拉最新 + 技能层差异 + 重建索引 + 验收）
bash scripts/upgrade-from-old.sh
bash scripts/upgrade-from-old.sh --yes
```

顺序不能反：**先清再拉**。旧产物的体积会卡住 `git pull` 和索引重建。

## 二、`purge-junk.sh` 删什么

### 仓库侧（未跟踪的才删，git 跟踪的交给 `git pull`）

| 项 | 典型体积 | 为什么要删 |
|---|---|---|
| `.cursor/` `.codex/` `.gemini/` `.agents/` `.claude/skills/` | 各 ~196MB | 2026-11-18 的五套 AI 工具全量副本，内容已被 `hermes-skills/` 取代 |
| `cards/` | ~3MB | 旧卡目录，111 张已并入 `hermes-skills/` |
| `gh-2026-batch*/` `_auto-poc/` | 各 ~94MB | clone 残留（含嵌套 `.git`） |
| `.curator_ledger.jsonl` | ~16MB | curator 运行时账本，不属于仓库内容 |
| 仓库内 `__pycache__/` `*.pyc` `.DS_Store` | 几十 KB | 可再生 |

### 技能库侧（`~/.hermes/skills`）

| 项 | 典型体积 | 为什么要删 |
|---|---|---|
| `skills/cards/` | ~3MB | 旧卡目录副本，已并入分类目录 |
| 孤儿 stub（<400B + `superseded_by`，且仓库里没有） | 零星 | 指向已删卡的死指针 |
| 同名多余副本（同名两处以上） | 几十 MB | 会导致 `skill_view` Ambiguous 拒载 |
| 各卡 `__pycache__/` | 几 MB | 可再生 |
| `~/.hermes/skills_dups_archive/` | ~10MB | 同名卡归档，内容已合并或过期 |

### arsenal 侧

| 项 | 典型体积 | 为什么要删 |
|---|---|---|
| `arsenal.db.bak-*` / `vuln.db.bak-*` / `repo.db.bak-*` | 各 26–35MB | db 备份，只留最新 1 份 |
| `arsenal.db.new` / `.new-wal` / `.new-shm` | 可达几百 MB | 索引重建撞车的残留，**必须删否则重建失败** |
| `findcache.pkl` | ~49MB | 检索缓存，可再生 |
| `query.log`（>10MB 才删） | 几 MB | 检索日志 |
| `__pycache__/` | 200KB | 可再生 |

### 备份目录（每类只留最新 1 份）

| 项 | 典型体积 | 处置 |
|---|---|---|
| `skill-backups/*.bak.*` | 每份 175–300MB | 留最新，旧的全删 |
| `backups/state.db.*.gz` | 每份 ~128MB | 留最新，旧的全删（Hermes 每天自动生成） |
| `skills/.curator_backups/20*` | 每份 ~53MB | 留最新 |

**默认保留 1 份**，要留多份加 `--keep-backups 3`。

**绝对不动的**：任何 `SKILL.md` 正文、`.archive/`、`.curator_state`、私有卡、`~/.hermes/profiles/`、`state.db` 本体。

## 三、`upgrade-from-old.sh` 做什么

六步固定顺序：

1. **体检** —— 仓库体积 / 技能库体积 / 旧产物清单 / 新旧卡差异 / 孤儿 stub / 私有卡
2. **仓库层** —— `git fetch` + `git pull --ff-only`（**不覆盖你的本地改动**，分叉会报错让你手动处理）
3. **残留清理** —— 调 `purge-junk.sh` 同款清单（已并入，不用单独跑也行）
4. **技能层差异同步** —— 只更新有差异的卡；只删「孤儿 stub」和「同名多余副本」；私有卡与 `.archive` 一律保留
5. **索引重建** —— `arsenal_build.py` + `repo_build.py`，然后 `selftest.py`
6. **验收** —— 打印卡数 / 索引 / `body_path` 断链 / `route-hit`

### 三种情形

**A. 已经是 git clone，只是旧**

```bash
bash scripts/purge-junk.sh --yes
bash scripts/upgrade-from-old.sh --yes
```

`git pull --ff-only` 快进到 `076a6c629`，技能层只同步有差异的卡。

**B. 没有 git，是压缩包解出来的**

```bash
cd ~ && git clone https://github.com/lanyz1/TGSEC-Qtzuu.git security-suite
cd ~/security-suite
bash scripts/purge-junk.sh --yes
bash scripts/upgrade-from-old.sh --yes
```

原来的技能库留着对比，确认新库好用了再删。

**C. 本地改过卡，不能直接 pull**

```bash
git -C /path/to/TGSEC-Qtzuu stash          # 或 commit 到你的分支
bash scripts/purge-junk.sh --yes
bash scripts/upgrade-from-old.sh --yes
git -C /path/to/TGSEC-Qtzuu stash pop      # 冲突就手动合
```

## 四、验收判据（跑完必须全绿）

```bash
cd /path/to/TGSEC-Qtzuu
git rev-parse --short HEAD                                  # 必须是 076a6c629 或更新
git status --porcelain | wc -l                              # 必须是 0

# 现役卡（正确口径：排掉 .archive 和 references/assets/scripts/templates 层）
find ~/.hermes/skills -name SKILL.md -printf '%P\n' \
  | grep -vE '(^|/)\.' \
  | grep -vE '(^|/)(references|assets|scripts|templates)/' | wc -l   # 3030

# 索引
/usr/bin/python3 -c "
import sqlite3, os
c = sqlite3.connect(os.path.expanduser('~/.hermes/arsenal/arsenal.db'))
t, e = c.execute('select count(*), sum(status=\"enabled\") from skills').fetchone()
broken = sum(1 for (p,) in c.execute('select body_path from skills') if p and not os.path.exists(p))
print('total=%d enabled=%d body_path_broken=%d' % (t, e, broken))"   # 2663 / 785 / 0

# 路由回归
/usr/bin/python3 ~/.hermes/arsenal/selftest.py | tail -2      # route-hit 30/30

# ops 实现覆盖
/usr/bin/python3 ~/.hermes/skills/software-development/skill-library-invocation-audit/scripts/audit_enabled_ops_coverage.py | tail -2
# scope=enabled cards=906 unique=106 implemented=106 missing=0 / refs=321/321 coverage=100.0%
```

**五个数全对才算同步完成**：`3030` / `2663` / `785` / `0` / `30/30`。

## 五、这一版比上一版新了什么

| 项 | 旧版 |  `076a6c629` |
|---|---|---|
| 现役卡 | 3,033 或 3,065（口径错） | **3,030**（正确口径） |
| ops 实现 | 97/106（缺 9 个，另有 9 个自环死壳） | **106/106**（18 个全部真实现） |
| 脚本卡体检 | 只抽 45 张 | **509 张 / 1,395 脚本全量，0 异常** |
| 脱敏污染 | 69 张卡的示例值被写成 `<EMAIL-REDACTED>` | 全改成 `user@example.com`，可直接跑 |
| 检索器 | `tags` 权重 40，泛词把分数拉平 | `name 110→150` / `tags 40→62` / 新增「整 token 命中 tags +80」 |
| 可达率（真口语 df≤100） | TOP10 87.6% | **TOP10 100%** |
| `awesome-poc-md` | 1,690 文件 / 乱码目录名 | 1,186 文件 / 6.8MB，按正文标题归位 |
| 仓库体积 | 2.0GB | **763MB**（-62%） |

## 六、常见问题

**Q：`git pull` 报 `fatal: refusing to merge unrelated histories`**

A：说明你那边的仓库不是从同一个 remote clone 的。别硬合：
```bash
git clone https://github.com/lanyz1/TGSEC-Qtzuu.git ~/security-suite-new
# 把你的私有卡拷过去
cp -r ~/.hermes/skills/<你的私有卡> ~/security-suite-new/hermes-skills/
```

**Q：`arsenal_build.py` 报 `database is locked`**

A：有别的进程在用 db（网关、keeper、另一个 agent）。先停：
```bash
pkill -f '[a]rsenal_build.py'; sleep 2
rm -f ~/.hermes/arsenal/arsenal.db.new*
/usr/bin/python3 ~/.hermes/arsenal/arsenal_build.py
```

注意 `pkill -f 'arsenal_build.py'` 会匹配到执行它的 shell 自身，模式要写成 `'[a]rsenal_build.py'`。

**Q：`skill_view` 报 Ambiguous**

A：同名卡两处以上。跑 `bash scripts/purge-junk.sh --yes`，它的「同名多余副本」段会处理。

**Q：清理后 `~/.hermes` 还是很大**

A：`profiles/`（多 profile 会话库）和 `state.db` 不在清理范围，那是 Hermes 自己的数据。要瘦身走 `hermes` 自己的归档命令。

**Q：我改了卡想保留**

A：`purge-junk.sh` 只删「孤儿 stub」和「同名多余副本」，正常卡一张不动。你自己的私有卡（仓库里没有的）也不会被删。
