# 旧克隆升级与残留清理（2026-12-08 实账）

背景：仓库做完大瘦身（2.0GB → 752MB，-62%）+ INDEX 全量重建后，主人问三向问题：

> 「那别人还在用旧的 该怎么弄 不需要的他们该怎么删除 也要和我们本机一致」

「别人侧」是这题的重点 —— 只讲本机怎么干净 = 没答。

## 交付物（两个，都进仓）

| 文件 | 体积 | 作用 |
|---|---|---|
| `UPGRADE.md`（仓库根） | 6,470 B | 给人看：版本判断表 / 一条命令 / 删除清单+原因 / 三项验收 / 回滚 |
| `scripts/upgrade-from-old.sh` | 12,376 B | 给机器跑：六步、默认 `--dry-run`、技能层改动前全量备份 |

commit：`1e7fc7107`（新增）+ `b7eb57b44`（bug 修复），`HEAD = remote = b7eb57b44 dirty=0`。

## 六步设计

```
[1/6] 体检     —— 量本地 vs 仓库卡数、空壳、同名、残留目录（只读）
[2/6] 仓库更新 —— git fetch + reset --hard origin/master（旧克隆不用 pull，历史上 amend 过）
                  非 git 环境自动跳过
[3/6] 残留清理 —— cards/ / .cursor .codex .gemini .agents（仓库侧）
                  skills/cards/（技能库侧，第一版漏了）
[4/6] 技能同步 —— rsync -a --checksum --exclude='.*'  仓库 → 本机
                  删孤儿 stub + 同名多余副本；私有卡与 .archive 保留
[5/6] 索引层   —— arsenal_build.py 重建，未装则跳过（skill_view 只依赖目录）
[6/6] 验收     —— 卡数对平 / 孤儿 0 / 同名 0，末行打印备份路径 + 回滚命令
```

关键安全设计：

- `--dry-run` 绝对只读 —— `confirm()` 首行加 `[ "$DRY" = 1 ] && return 1`。不加这行，dry-run 里第一个破坏性步骤会直接跑。
- 技能层改动前 `cp -a` 全量备份到 `$HERMES_DIR/skill-backups/skills.bak.<ts>`，末行直接打印可粘贴的回滚命令。
- 不做 `git reset --hard`（那是 `[2/6]` 的仓库动作，不碰 `~/.hermes/skills`）。
- 私有卡（仓库里没有的）只列报告不删。

## 假旧环境测试（整个流程最有价值的一步）

`fake_home_fixture.sh` 验的是首装（空 HOME），**验不了「删得对、不误删」**。反向造一个「脏旧环境」：

```
8 张正常卡（从仓库拷 security/jwt-attacks 等）
3 个 <400B 孤儿 stub（含 superseded_by，仓库无同名）
1 组同名副本（jwt-attacks 同时在 security/ 和 software-development/）
1 个 cards/ 目录（内容已并入 hermes-skills/）
```

```bash
HERMES_DIR=/tmp/fake_hermes bash scripts/upgrade-from-old.sh --dry-run   # 必须看到 3 空壳 / 1 同名 / cards 有
HERMES_DIR=/tmp/fake_hermes bash scripts/upgrade-from-old.sh --yes
```

### 第一版实测输出（暴露两个 bug）

```
=== 造旧环境 ===
  旧环境卡数: 8
  旧环境空壳: 3
  旧环境同名: jwt-attacks
  旧环境 cards/: 有

========== 真跑 --yes ==========
===== [3/6] 残留清理 =====
  [✓] 清理完成                     ← 实际啥也没删，cards/ 只查了仓库侧
===== [4/6] 技能层差异同步 =====
  孤儿 stub 待删    : 3            ← 对
  同名多余副本待删 : 1            ← 对
===== [6/6] 验收 =====
  空壳 291                        ← 错：把仓库自带的 291 个设计内 stub 当问题
  同名: github hermes-agent-skill-authoring references   ← 错：没排除 .archive / references
```

### 两个 bug 与修法

| bug | 根因 | 修法 |
|---|---|---|
| `skills/cards/` 没被删 | 只在仓库侧 `[ -d "$REPO/cards" ]` 检查，技能库侧 `$SKILLS_DEST/cards` 漏了 | 两侧都检，技能库侧用 `REL:cards` 前缀标记；`[3/6]` 纳入清理 |
| 验收报「空壳 291 不合格」 | 判据写成「所有 stub 应为 0」 | 改判「**孤儿** stub」= 本地有 + 仓库无同名 |
| 同名验收误报 3 组 | 测试用的朴素 `find | xargs basename | uniq -d` 没过滤 `.archive` / `references` | 与脚本同源：先 `grep -vE '(^|/)\.'` 再排 `(references|assets|scripts|templates)/SKILL\.md$` |

### 修完重测（通过）

```
===== [3/6] 残留清理 =====
  将删除：
    /tmp/fake_hermes/skills/cards  (8.0K)
  [✓] 清理完成

===== [4/6] 技能层差异同步 =====
  孤儿 stub 待删    : 3
  同名多余副本待删 : 1
  私有卡（保留）   : 1
  [i] 备份 → /tmp/fake_hermes/skill-backups/skills.bak.20261208144109
  [✓] 同步完成

===== [6/6] 验收 =====
  本地现役卡 : 3065
  仓库现役卡 : 3065   （差 0，正数=私有卡）
  孤儿 stub  : 0   (应为 0)
  同名重复   : 0   (应为 0)
  [✓] 硬指标通过：孤儿 stub 0 / 同名 0

========== 独立复核（不依赖脚本自报）==========
  同步后卡数   : 3065   （仓库: 3065）
  孤儿 stub    : 0
  同名重复     :
  cards/       : 已删-对
  jwt-attacks  : 在-对
  sw-dev 副本  : 已删-对
  备份         : 1 份
```

**独立复核这一屏不能省**：脚本自报「通过」和真没删错是两个断言。复核用的是裸 shell 命令，不 import 脚本里的任何函数。

## 卡数五口径（同一时刻都合法）

| 数字 | 命令 | 含什么 |
|---|---|---|
| 3,084 | `git ls-files \| grep 'SKILL.md$'` | tracked 全部，含 13 个 `references/upstream-*-SKILL.md` 资料转储 |
| 3,071 | `find -name SKILL.md -type f` | 磁盘全部，含 `.archive/` 102 张、深层 references 子卡 38 张 |
| 3,069 | 上一条 + `grep -vE '(^\|/)\.'` | 排除点目录（`.archive` 等） |
| 3,066 | 再排 `(references\|assets\|scripts\|templates)/SKILL\.md$` | **现役真卡**，与他人对账用这个 |
| 3,033 | INDEX 口径 | 54 单卡 + 28 分类 2,979 |

对外报数一律带口径名。「差几张」的争论九成是两边取的层不同。

## 顺手解决的老问题：同名卡双份

`skill-library-invocation-audit` 同时存在于 `security/` 与 `software-development/`，`skill_view` 报 `Ambiguous`、patch 一直被 read-guard 拒。

**不是简单选大的删小的** —— 小的那份有 7 个独有 references（本轮 12-08 的审计实录）：

1. `actionability-three-tier-remediation.md` 9,849B（独有）
2. `alias-pollution-and-fake-miss.md` 11,296B vs `alias-pollution-and-false-miss.md` 6,277B（同题两版，留全的）
3. `coverage-matrix-54cell-acceptance-2026-12.md` 8,003B vs `matrix-coverage-acceptance.md` 5,979B（同题两版，留全的）
4. `reachability-and-actionability-2026-12-08.md` 9,502B vs `reachability-remediation-2026-12-08.md` 7,780B（同题两版，留全的）

处置：**先并后删** —— 4 个最全的复制进 sw-dev 版，SKILL.md 补 `## 参考文件` 节（51,695 → 52,380B），references 37 → 42，然后删 security 版整目录。

索引验证：`name_collisions_raw 1 → 0`、`dedupe_dropped 1 → 0`，`total 2663 / enabled 785 / stubs_skipped 291` 不变。

## 别人侧一条龙（可直接转发）

```bash
cd <仓库目录>
git pull --ff-only
bash scripts/upgrade-from-old.sh --dry-run    # 先看会做什么
bash scripts/upgrade-from-old.sh --yes --gc   # 执行
```

跑完自己会打印三项硬指标 + 备份路径 + 回滚命令。不过就贴输出，别自己乱删。

## 已知坑

- `git pull` 报 `divergent branches` → 历史上 amend 过，改 `git fetch origin master && git reset --hard origin/master`。
- 别人改过仓库文件 → `git stash` → pull → `git stash pop`。
- `--gc` 慢（2-5 分钟）但只省 `.git` 体积，不影响功能；赶时间就省掉。
- 脚本第 `[5/6]` 步找不到 `arsenal_build.py` 时的输出是「未装 arsenal 索引 → 跳过」，这不是失败。
