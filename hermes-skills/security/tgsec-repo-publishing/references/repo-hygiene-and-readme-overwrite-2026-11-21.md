# 仓库自检 / 派生目录 / 自述覆盖 —— 2026-11-21 实账

触发：用户「那你仓库弄好阿」+「自述覆盖掉上次，简单点」。本文件记四个可复跑动作与判据，SKILL.md 只留结论。

## 1. 仓库自带体检：`check-large-files.sh` 必须 ALL PASS

```bash
cd /root/TGSEC-Qtzuu && bash scripts/check-large-files.sh > /tmp/clf.log 2>&1; echo "rc=$?"
grep -E '^\[|FAIL|PASS|ALL PASS|== ' /tmp/clf.log
```

原始判据有三处会假红，已修：

- `[3/3]` 段把 `hermes-skills/` 也当「重复技能镜像」→ 现在 `hermes-skills/` 是**唯一技能源**，不算镜像；只拦派生副本 `^(\.agents|\.codex|\.cursor|\.gemini)/` 与 `^\.claude/skills/`。
- `.claude/CLAUDE.md`、`.claude/settings.json` 是配置不是镜像 → 白名单放行（实测 tracked 只剩这 2 个文件）。
- `hermes-skills/.curator_ledger.jsonl`（1.6MB）落进「>500KB 非白名单」→ `.jsonl` 归入正文型后缀（`.md/.json/.jsonl/.txt/.cpp/.php`）走 WARN。

修完输出末行 `== ALL PASS ==`，`rc=0`。

## 2. 逐文件对账：`git ls-files` 必须 `-z`

```python
raw = subprocess.run("git ls-files -z domains", shell=True, cwd=L, capture_output=True).stdout
files = [p.decode("utf-8", "surrogateescape") for p in raw.split(b"\0") if p]
```

不带 `-z` 时 git 按 C 风格给非 ASCII 路径加引号并转义（`"domains/.../(Documentaci\\303\\263n)"`），拿去 `os.path.isfile` 全部报缺 —— 本轮假 missing **7,583/29,918**，改用 `-z` 后 `same 29918 / clone-missing 0 / content-diff 0`。

## 3. 自述数字口径：domains 用入库数，不用 find 数

| 口径 | 命令 | 本轮值 |
|---|---|---|
| 入库（写自述用） | `git ls-files domains | wc -l` | **29,918** |
| 本地全量 | `find domains -type f | wc -l` | 31,753 |
| 非隐藏 | `find domains -type f -not -path '*/.*' | wc -l` | 30,132 |

差额是未入库脚本副本 + 隐藏文件。自述写 find 数会与克隆方永远对不上；写成「29,918（入库口径；本地实测 31,753 含未入库副本）」。

## 4. 派生目录刷新（`TGSEC_TARGETS=auto` 会跳过仓库内副本）

```bash
cd /root/TGSEC-Qtzuu && TGSEC_TARGETS=all bash scripts/sync-agent-skills.sh --project-only
```

- 默认 `auto` 只往 `$HOME` 下真实存在的 AI 工具目录拷，**仓库内 5 个副本一律跳过** → `.claude/.cursor/.agents/.codex/.gemini` 会停在旧卡数（本轮实测 2,495 / 2,480）。
- `--project-only` + `TGSEC_TARGETS=all` 才会刷仓内 5 个目录；耗时 ≈ 10 分钟（5 × 2,923 张，每张 SKILL.md 走一次 python 重写路径说明），后台跑 + `notify`。
- 日志里 `rsync: cannot delete non-empty directory: pentest-redteam` 是正常的：该目录被 `ensure-claude-pentest.sh` 依赖，脚本随后 `已在源位置，跳过`，收尾仍是 2,923。
- 验收：`for d in .claude .cursor .agents .codex .gemini; do find $d/skills -name SKILL.md | wc -l; done` 五个都等于 `hermes-skills` 卡数；`git status --porcelain | wc -l` 仍 0（`.claude/` 等已在 `.gitignore`）。

## 5. 公开仓终验：fresh clone 逐文件比

```bash
git clone --depth 1 git@github.com:lanyz1/TGSEC-Qtzuu.git /tmp/tgsec_verify
```

本轮终值：`git ls-files` **45,423** · `find hermes-skills -name SKILL.md` **2,923** · `git ls-files -z domains` 全量 sha256 与工作区**全等**（0 miss / 0 diff）· denylist 字面量 0 命中 · README/START 里 `2,923`、`29,918` 都能命中。

hermes-skills 侧本地比 clone 多 15 个文件，全是 `.hub/audit.log` 与 `__pycache__/*.pyc`（已被 gitignore），不算内容差。

## 6. 自述覆盖的实测尺寸

- README `- 2026-*` 三段历史（含「上一轮」块）→ 6 条短 bullet：**25.6KB → 12.7KB**（352 → 343 行）
- `## 十、融合批次` 保留 `### 本轮：2026-11-21（技能库 2,923）` 7 条 + 一句历史指路：删掉 11-19 整块
- START 顶部十余条历史 bullet + 「本轮/上一轮」长段全删：**31.3KB → 6.1KB**（244 → 197 行）

写回用 Python 锚点切片，不用 patch 逐段（锚点：`- 2026-`、`> **@TGSEC社区`、`\n仓库：https://github.com`、`**本轮更新（`、`\n---\n\n## 第 1 步`）。
