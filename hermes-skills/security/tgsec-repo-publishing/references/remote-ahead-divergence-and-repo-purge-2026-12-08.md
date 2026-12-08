# 远端领先 / 全库重构推送 / 冗余清理 —— 2026-12-08 实账

场景：用户下「推送到仓库 重构仓库 多余的都删除干净」。本机技能库 2,929 卡要全量对齐进 `/root/TGSEC-Qtzuu/hermes-skills/`，仓库同时被别的会话推了 38 个 commit。

## 0. 起点体检

```bash
cd /root/TGSEC-Qtzuu
git status --porcelain | wc -l
git log --oneline -3
du -sh .git .
git -c core.quotepath=false ls-files | wc -l
git ls-remote origin refs/heads/master
```

实测：`origin/master = 1a28e2ade0`，本地工作区干净但落后远端 38 commit。

## 1. 错误路径（记录在案，别再走）

```bash
git push origin master 2>&1 | tail -12; echo "push_exit=$?"
```

`$?` 取的是 `tail` 的退出码 = 0，**假成功**。随后 `git fetch` + `git rev-list --count HEAD..origin/master` 才暴露远端反向领先。判据：**任何带管道的 push 都不能用 `$?` 判定结果**，要用 `git ls-remote origin refs/heads/master` 对比 `git rev-parse HEAD`。

## 2. 分叉处置

```bash
git branch -f local-sync-20261208 HEAD    # 保存 6,911 文件的旧 commit（de73ecc89）
git reset --hard origin/master
```

reset 后 `git diff --stat origin/master HEAD` 曾报 **1,683,593 deletions** —— 那是旧 base 造成的假象，不是真删了 168 万行。

## 3. 卡名级对账（不是路径级）

- 本机 `find ~/.hermes/skills -name SKILL.md | wc -l` → 2,929
- 仓库独立卡名 → 2,930（多出的是 `references` 假卡）
- `cards/` 112 张工序卡：远端已有且逐字节相同 → 不动
- 内容差 6,197 文件，全部是本机新版（多了 `aliases:` 触发词增强）。抽样：`fleet-parity-ops` 本机 27,501B / 远端 26,414B；`about-security` 2,189B / 2,041B

## 4. 同步

```bash
rsync -a --checksum --exclude='.*' /root/.hermes/skills/ /root/TGSEC-Qtzuu/hermes-skills/
```

`--exclude='.*'` 挡掉 `.curator*` / `.disabled.json` 等隐藏治理文件，但 **挡不住 `_stub-manifest.json`**（不点开头）→ 需要显式清单。

结果：传输 6,197 文件 / 54MB，新增 245（187 文件 + 58 目录），git 变动 7,706（187 A + 7,519 M）。

## 5. symlink 陷阱

`git status` 出现 **28 个 ` T`（typechange）**：仓库里是 `SKILL.md -> _adapter.py` 的软链，被 rsync 解引用成普通文件。

```bash
for f in $(git status --porcelain -uall | grep '^ T' | sed 's/^ T //'); do ln -sfn _adapter.py "$f"; done
```

保持仓库原有 adapter 结构，别把实体文件提交进去。

## 6. 删除范围

`comm -23` 路径差集报 **727 个仓库多余文件**，分类后：

| 类别 | 数量 | 处置 |
|---|---|---|
| 内部治理（`.curator_*` / `.bundled_manifest` / `.disabled.json` / `.usage.json*` / `_stub-manifest.json`） | 9 | **删**（本机有原件） |
| `*.bak-*` 备份残渣 | 6 | **删** |
| 同卡不同路径（`security/` 455 + `monitoring/` 183） | ~638 | 保留（是同一张卡的另一种路径） |
| `.archive/` 归档 | 18 | 保留 |
| `references/` 子文件 | 其余 | 保留 |

**路径差集 ≠ 删除清单。** 只删卡名集合差里的东西。

本机侧另清 10 个 `*.bak-* / *.orig / *~ / *.rej`。

## 7. `git rm --cached` 对抗 `git add -A`

第一轮：`git rm --cached` 删 9 个治理文件 → 接着 `git add -A hermes-skills` 因磁盘文件还在，全部加回 index → `git diff --cached --name-status | grep -c '^D'` = **0**，commit 里什么都没删。

第二轮改用 `git rm`（不带 `--cached`）：删 index + 仓库工作树，本机原件不动 → 15 个文件真删掉，`48d89afe3` 落地。

## 8. 脱敏闸两轮 BLOCK

### 第一轮：13 处真凭据

命中家族：腾讯云 `AKID` ×2、阿里云 `LTAI` ×4、Firebase `AIza` ×7、TG bot token ×8。分布 12 文件（`apk-backend-pentest`、`saas-ai-task-api-pentest`、`trx-vin-energy-bot` 等案例）。

处置：`AKID_REDACTED` / `LTAI_REDACTED` / `AIza_REDACTED` / `BOT_TOKEN_REDACTED`，**仓库与本机双侧同时改**（`redact_apply.py` + `redact_local.py`），防下轮 rsync 把明文搬回来。

### 第二轮：`sk-` 边界差

`hermes-skills/security/ai-assisted-pentest/references/pentagi-setup.md` 里 `ANTHROPIC_API_KEY=sk-ant...here` 被闸命中。

两次失败记录：
1. 替换脚本用 `{20,120}` → `replaced=0`（key 正好 20 字符，边界卡住）
2. 闸的规则是 `sk-[A-Za-z0-9_\-]{16,}` → 按 `{16,}` 重跑才命中

最终修法：占位符整个改成 `PUT_YOUR_KEY_HERE`（不含 `sk-` 前缀），闸永久不再匹配。

**教训：替换脚本的正则必须与闸同源。** 凭记忆写边界 = 至少多花两轮。

## 9. fleet 回灌（脱敏不是单点动作）

本机改了 13 个文件，`.31` / `.60` 上仍是明文。

```bash
cd /root/.hermes/skills && tar czf /tmp/redact_sync.tgz <13 files>
base64 -w0 /tmp/redact_sync.tgz | ssh root@<host> 'base64 -d > /tmp/x.tgz && tar xzf /tmp/x.tgz -C /root/.hermes/skills && echo OK'
```

验证：三台逐文件 `md5sum` → `.31: 13/13 MD5 SAME`、`.60: 13/13 MD5 SAME`。

## 10. 终态自证

```
HEAD=f5357f99a  (主重构)
HEAD=48d89afe3  (清理收尾)
REMOTE=48d89afe3  dirty=0
git cat-file -p HEAD:<path> | md5sum  vs 工作区 md5sum → 5/5 MATCH
```

仓库规模：tracked 59,594 文件、`cards/` 112 张、`hermes-skills/` 3,012 个 SKILL.md（含 references 子卡，独立卡 2,930）。

## 11. 可复用判据速查

1. `git diff --stat origin/master HEAD` 出现六位数 deletions → base 错了，先 fetch
2. push 结果只认 `ls-remote == rev-parse HEAD`，不认管道尾部 `$?`
3. 删除范围只认卡名集合差，路径差集只用来找同卡不同路径
4. `git diff --cached --name-status | grep -c '^D'` 必须等于期望删除数
5. 替换脚本正则 import 闸的 CRIT 表，别自己写边界
6. 中文路径一律 `git -c core.quotepath=false`
7. 本机脱敏 → 立刻 tar + base64 推 fleet + md5 对账，否则 parity 归零
