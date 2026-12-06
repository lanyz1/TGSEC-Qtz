# 仓库 `hermes-skills/` ↔ 本机 `~/.hermes/skills` 内容级回流（2026-11-21 实战）

场景：四机 skills 树已逐字节一致、仓库 HEAD 也已 ff 到同一 SHA，但老板问「也和仓库一致了吧」——此时**仓库里的卡内容仍落后本机**。本次实测落后 294 张，两轮回流 1,441 文件归零。

## 一、三层判据（顺序不能反）

```
① 路径级 diff        → 741 miss / 543 extra / 1,212 diff   ← 噪声，只用来发现存在性差异
② 卡名级对齐(basename) → 同名卡 2,919 / 差异 313            ← 真口径
③ 归一化终判          → 真差异 294 → 0                      ← 交付口径
```

路径级为什么是噪声：同一张卡在仓库是 `hermes-skills/1day-nuclei-kit/`、在本机是 `security/1day-nuclei-kit/`，仓库有的卡在根、有的在分类目录下；路径一比满屏假差异。按卡名（卡目录 basename）对齐后差异从 1,212 掉到 313。

比较单位是**卡目录整体**：`SKILL.md` + `references/` + `scripts/` + `templates/` 全算。只比 `SKILL.md` 会漏掉 references 里成片的补推（`api-contract-mining` 一次缺 24 个引用文件）。

## 二、归一化函数（剥脱敏层再比）

```python
import re
BANNER = re.compile(r"^(?:<!--.*?-->\s*|>\s*归档卡[^\n]*\n?)+", re.S | re.M)

def norm(t: str) -> str:
    t = BANNER.sub("", t)                                  # 仓库侧归档 banner
    t = re.sub(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", "<IP>", t)  # 公网/私网统一
    t = re.sub(r"(?i)(password|passwd|pwd|token|secret)\s*[:=]\s*\S+", r"\1=<SEC>", t)
    t = re.sub(r"[ \t]+", " ", t)                          # 空白折叠
    t = re.sub(r"\n{2,}", "\n\n", t)
    return t.strip()
```

不折叠空白会怎样：首跑报「2 行空行差异」，看着像内容落后，其实是写回时多插了空行。加 `[ \t]+ → ' '` 和 `\n{2,} → \n\n` 后归零。**报告『0 差异』必须用归一化口径**，否则永远差几张。

## 三、回流方向与写回规则

方向：**本机为准**（本机卡新、仓库落后），本机 → 仓库。逐文件写回，不整树 rsync。

- 保留仓库侧归档 banner（`<!-- archived from ... -->`、`> 归档卡 ...`），只替换正文 —— 直接覆盖会把归档标记冲掉。
- 公网 IP 转文档段：`198.51.100.x` / `203.0.113.x` / `192.0.2.x`，用 md5(原 IP) 定段和末位，同一 IP 稳定映射；私网 10./172.16-31./192.168. 与 127. 不动。
- 凭据字面量：`AKIA[0-9A-Z]{16}`、`ghp_*`、`sk-*`、`xoxb-*`、`-----BEGIN .* PRIVATE KEY-----` → `[REDACTED]`。
- 卡内相对路径保持不变（`references/legacy/*.md` 原样落位）。

## 四、pre-push 脱敏闸：必须循环到绿

仓库 `.git/hooks/pre-push` + `.git/secret-denylist.txt`（字面量黑名单，值不落日志/不回显）。

```bash
bash .git/hooks/pre-push origin git@github.com:<owner>/<repo>.git   # 手动跑，拿 RC 和命中清单
```

本次实况：
- 首轮 commit 后 push 被拦；手动跑钩子报 **15 文件 / 23 处**明文（跳板机口令、卡商口令、证书脚本；`ip-ban-bypass/scripts/mjump.py` 一处 4 条）。
- 全树按字面量替换 `[REDACTED]`（跳过 `.pyc/.png` 等二进制），重跑钩子 → `pre-push 脱敏闸 OK`。
- 替换后文件计数变了（1,143 → 1,158）→ `git commit --amend` 改计数再 push。
- `scripts/prepush_plaintext_scan.py --all` 全量扫会 **exit 124 超时**，分段/过滤跑；钩子本身是权威判据。

## 五、两轮推送节奏

| 轮次 | commit | 规模 | 内容 |
|---|---|---|---|
| 一 | `55d02e3b` | 294 卡 / 1,158 文件 | 主体回流，公网 IP 转文档段、凭据占位 |
| 二 | `7c2c6d4f` | 18 卡 / 283 文件 | 复检补漏（`api-contract-mining` 缺 24 引用、`security-archive-index` 缺 112 legacy） |

一轮做完全量再复检，剩下的用第二轮补，别一次大改导致定位困难。每轮后都跑归一化终判，直到「仅本地 0 / 仅仓库 0 / 归一化差异 0」。

## 六、本机重复卡目录

本机可能同时存在 `security/api-contract-mining/` 和顶层 `api-contract-mining/`。对齐时**按仓库相对路径找落点**，内容取文件数多的那份（本次 `security/` 那份 24 个 references 更全）。不要在回流时顺手删重复目录 —— 归 `skill-library-maintenance` 的副本治理。

## 七、交付核验：HEAD 到了 ≠ 内容到了

```bash
git push origin master
git ls-remote origin master          # 与本地 rev-parse 同 SHA
# 三台远端
git fetch origin -q && git merge --ff-only origin/master -q
# 四机同：HEAD / dirty=0 / ls-files 同数（本次 45,423）
```

再在远端抽查**文件内容**（不是 HEAD）：

```bash
ssh .31 "cd /root/TGSEC-Qtzuu && grep -c '2,923' README.md START.md \
  && grep -c '八、同日后续' docs/updates/UPDATE-2026-11-21.md"
```

## 八、自述三件套（同轮必做）

老板会问「今天都更新了什么，自述里也更新了吗」。只写 `docs/updates/` 不算数：

```
README.md    顶部今日条目 + 「本轮更新」指针 + 规模段数字
START.md     第 3 行今日条目 / 规模体感 / 「本轮更新」段（上一轮降级） / 末尾「最新 UPDATE」链接
docs/updates/UPDATE-<date>.md   全天每个 commit 短哈希 + 数字，一节不落
```

数字必须实测：

```bash
git ls-files hermes-skills | wc -l                       # 仓库侧文件数
find hermes-skills -name SKILL.md | wc -l                 # 卡数（含 .archive）
find domains -type f | wc -l                              # 域内文件数
ls -d domains/*/ | wc -l                                  # 主题域数
sqlite3 arsenal.db "select status,count(*) from skills group by status"
```

本次基准值：仓库 2,923 张卡 / 15,104 文件 / 196 MB；domains 31,753 文件 / 30 域；arsenal 2,883（683 启用 / 2,200 归档）；路由 34 族。

踩过的硬伤：`START.md` 末尾「最新 UPDATE」指针还挂在 `UPDATE-2026-10-12`，跨了三个批次没人改。每次改自述顺手 grep 一遍旧日期。
