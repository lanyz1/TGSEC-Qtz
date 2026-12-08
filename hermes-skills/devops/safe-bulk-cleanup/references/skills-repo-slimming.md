# 技能库/知识仓瘦身（TGSEC-Qtzuu 类仓库实测）

适用：仓库里既有 `hermes-skills/`（技能卡镜像）又有 `domains/`（PoC 语料）、`cards/`（分类卡副本）时，
老板问「多余的 无关渗透的 还有没有可以删除掉什么」。
实测一役：工作树 1,610MB → 551MB，含 .git 2.0GB → 755MB（释放 1,096MB + gc 92MB），`dirty=0` 全程。

## 核心不变量：只删 untracked，dirty 必须恒为 0

每删一项前先验：

```bash
[ "$(git ls-files "$P" | wc -l)" = "0" ] && rm -rf "$P"
```

删完立刻 `git status --porcelain | wc -l` 应为 0。这一条把「清理」和「改仓库」彻底分开——
改仓库（删 tracked 文件）是另一件事，要单独 commit + 过脱敏闸 + push。

## 四类真实膨胀（按体积降序，全部实测）

### 1. AI 工具镜像目录 —— 最大头

`.claude/` `.cursor/` `.codex/` `.gemini/` `.agents/` 各存一份完整 skills 副本（本例 196MB × 5 = 980MB）。
`.gitignore` 里通常早就排了（`grep -nE '^\.(claude|agents|codex|cursor|gemini)' .gitignore`），tracked=0。

**删之前必须验「它们已经过期」**，不能只看体积：抽样 300 张同名卡比 md5：

```bash
# 全量或抽样算 same/diff；same=0 diff=296 说明是旧快照，删了无损失
find "$D" -name SKILL.md | head -300 | while read f; do
  rel=${f#"$D"/}; b="$REPO/hermes-skills/$rel"
  [ -f "$b" ] && [ "$(md5sum<"$f")" = "$(md5sum<"$b")" ] && echo SAME || echo DIFF
done | sort | uniq -c
```

`.claude/settings.json` 可能是 tracked → 只 `rm -rf .claude/skills`，保留 settings.json。

### 2. 批量 clone 残留（嵌套 .git）

`gh-2026-batch/`、`gh-2026-batch2/`、`_auto-poc/` 这类一次性 PoC 批量克隆：

```bash
find "$P" -name .git -type d | wc -l     # 本例 37 + 7 + 11 = 55
```

tracked=0 + 每个目录带自己的 `.git` = clone 副本，删掉不丢知识（要复跑按结项文档的仓清单重新 clone）。
顺手核对仓库根 `git ls-files | awk -F/ '{print $1}' | sort | uniq -c`：带引号的 `"domains` / `"hermes-skills`
是 `core.quotepath` 对中文路径的转义，**不是**污染文件名，别当垃圾删。

### 3. 运行时状态混进镜像目录

`hermes-skills/.curator_ledger.jsonl`（本例 15.9MB）、`.curator_state`、`.curator_suppressed`、
`.bundled_manifest`、`.disabled.json`、`.usage.json(.lock)`、`.hub/`、`.curator_backups/`。
这些是 Hermes 本机运行时账本，已被卡里点名为「仓库不该有」，tracked=0，直接删。
`diff_detail.py` 报的 `local_only=16` 若全是这些点文件，就是**正确排除**，不是遗漏。

### 4. 分类卡副本目录（含死指针陷阱）

`cards/<cat>/<name>/` 与 `hermes-skills/<cat>/<name>/` 是同一批卡的两种摆法。
本例 `cards/` 112 文件：99 张与镜像完全相同、11 张是镜像侧 stub 的真身、1 张镜像侧更新。

**陷阱**：镜像里有 `superseded_by: cards/<cat>/<name>` 的 200-250B 指针卡，真内容只在 `cards/`。
若直接把 `cards/` 删了，`skill_view` 就只剩一句「已合并」→ 卡等于丢了。

正确顺序：**先回填再删**。

```bash
# ① 找出所有 stub 及其指向
for f in $(grep -rl 'superseded_by: cards/' /root/.hermes/skills/); do
  echo "$(stat -c%s "$f") $(grep -m1 superseded_by "$f" | awk '{print $2}')"
done | sort -n | head -30
# ② 小于 ~600B 且指向 cards/ 的 = 空壳，从 cards/ 回填真身（本机 skills + 仓库镜像各一份）
# ③ 回填后逐张 md5 校验，再把 superseded_by 的路径前缀去掉：
sed -i 's|superseded_by: cards/[a-z]*/|superseded_by: |' "$f"
# ④ 最后才 rm -rf cards/
```

回填前后对照（本例 10 张，全部 `ok / fail=0`）：
`windows-persistence` 245B→29,601B、`attack-router` 217B→33,143B、`windows-lpe` 205B→26,224B、
`race-condition` 217B→22,881B、`k8s-container-escape` 247B→21,227B、`lateral-movement` 233B→20,597B、
`nosql-injection` 227B→18,112B、`ot-ics` 191B→15,326B、`account-takeover-chain` 251B→14,933B、
`hypothesis-ledger` 233B→11,303B。

## tracked 内容瘦身后：git gc 才真正回收

删 untracked 不动 .git；删 tracked 大文件（`git rm -r cards/`、3MB 级测试 txt）后再压：

```bash
git reflog expire --expire=now --all
git gc --aggressive --prune=now     # 本例 size-pack 279.65 MiB → 194.32 MiB，count 1127 → 0
```

## 收尾验证（缺一不可）

```bash
echo "HEAD=$(git rev-parse --short HEAD) remote=$(git ls-remote origin refs/heads/master|cut -c1-9) dirty=$(git status --porcelain|wc -l)"
du -sh --exclude=.git .   # 工作树
du -sh .                  # 含 .git
```

本机技能库 ↔ 仓库镜像对账用逐文件 diff，**跳过点目录**（`.archive`/`.curator_*`/`.hub`）：
`repo_only` 必须为 0；`local_only` 只剩点文件即正常。

## 坑

- **rsync 不带 `--delete`**：本机删掉的卡在镜像里会留下 → 出现「镜像多 2 张」。本例查明是
  `.archive/`（本机 gitignore 排除）造成的假差异，不是漂移。报差异前先 `comm -13/-23` 看具体卡名。
- **中文路径**：`git ls-files` 输出带引号转义（`"domains/\350\277\233..."`），这是 `core.quotepath` 显示层，
  不是脏文件名，别写脚本去「修」。
- **GBK 乱码文件名的 PoC 语料**（`awesome-poc-md` 9.7MB / 1,690 文件）：**旧结论「这是重命名工程、不是删除项」已被
  实测推翻**。乱码只是一部分（456 个来源），其中 453 个是干净目录的重复副本、可删，只有 2 篇是唯一内容要救回。
  正确处置（可逆性判定 → repr 取前缀 → 标题+字节对账 → `BAD_BIGGER==0` 放行闸 → 救回 → 备份）
  见 `references/mojibake-corpus-cleanup.md`。实测 1,690 → 1,186 文件 / 9.7MB → 6.8MB。
- **`.archive/` 里那 2 张卡**在镜像里有、本机被 `--exclude='.*'` 排除 → 正常。
- 删完要重建索引（`arsenal_build.py`）+ selftest，并把变更同步到 fleet 其余节点（tar 只打变更文件，本例 301 文件 / 108KB）。
