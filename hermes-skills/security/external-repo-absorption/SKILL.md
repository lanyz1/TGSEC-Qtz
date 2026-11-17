---
name: external-repo-absorption
description: Use when absorbing an external GitHub repo of PoCs.
version: 1.0.0
revision_date: 2026-11-17
license: MIT
category: security
tags: [absorption, github, arsenal, indexing, skill-library]
---

# 外部仓库吸收 → 落卡 → 索引可检索

主人丢一句「github.com/<user> 看看有没有能吸收蒸馏的」时走这条流水线。
终态不是「我读完了」，而是**新卡在 `skill_find` 里排第一 + 台账落盘**。

## 1. 枚举（`gh` 未登录也能干）

匿名 REST 三连，全部 `curl -sL` 后交 python 解析：

```bash
curl -sL "https://api.github.com/users/<u>"                      # bio / public_repos
curl -sL "https://api.github.com/users/<u>/repos?per_page=100&sort=updated"
curl -sL "https://api.github.com/repos/<u>/<r>/git/trees/<b>?recursive=1"
```

- 树接口看 `truncated`，必须 `false` 才算拿全；`blob` 的 `size` 用来挑大文件
- 分支先探 `main` 再探 `master`（`master` 常回 `Not Found`，不是仓库空）
- **`gh api` 组合命令只回 1 行 = 管道截断事故，不是 API 挂了**；换 curl + python

## 2. 读三层（顺序不能倒）

1. **根 readme** = CVE 清单，一条一行：编号 + 组件 + 类型 + 前提
2. **每个 exploit 目录的 README** = 作者自述链路与回显，**最有价值，直接抄结构**
3. **源码只 grep 技术常量**，不通读：
   ```bash
   grep -n "def \|url\|endpoint\|payload\|offset\|0x\|MAX_\|LIMIT\|BOUNDARY" x.py
   ```

批量拉 md 用 python `urllib` 一把下、打前 40 行摘要，比逐个 `read_file` 省几十倍 context。

## 3. 判价值三档

| 档 | 判据 | 动作 |
|---|---|---|
| 吸收 | 完整链 + 真实回显/判据 + 明确边界（版本/端口/协议） | 新建 class-level 卡 |
| 补强 | 已有同 CVE/同产品的卡 | patch 只写增量（新限制/新偏移/新绕过） |
| 跳过 | 单产品 XSS/IDOR/已覆盖 1day、纯工具清单、壳仓 | 台账里写一条理由 |

跳过项**必须**在台账逐条写理由 —— 否则主人会追问「没有吸收的点吗」。

## 4. 落卡命名

卡名 = 产品族/协议族，不是 CVE 号、不是单次目标、不是仓库主名：

- 好：`nable-ncentral-appliance-pentest` / `ibm-rmc-novalink-pentest`
- 坏：`cve-2026-109618-xxx` / `<owner>-repo-notes`

`description` **≤ 60 字符**（超了 `skill_manage` 直接拒），触发词压进前 57 字。
正文必备段：**指纹 → 前置 → 链（端点/字段/常量/payload 照抄）→ 判据（对照组）→ Pitfalls → 源码归档路径**。

## 5. 索引刷新（不刷新 = 检索不到）

`skill_find.py` 是**全表扫描 `arsenal.db.skills` 打分**（name/description/tags/headings 权重最高），
新落的 `SKILL.md` **不会自动出现**。全量 `arsenal_build.py` 重建 396MB 库太慢，
少量卡走增量：`scripts/arsenal_add_cards.py <SKILL.md 路径...>`。

关键词段与权重的关系：
- `headings` = body 里 `^#{1,3} ` 行拼 ` | `（命中即高分）
- `excerpt` = 压缩空白后的正文前 600 字
- 插完 `insert into fts(fts) values('rebuild')`

验证：

```bash
python3 /root/.hermes/arsenal/skill_find.py "<产品> <症状>" --phase recon | head -8
```

新卡必须**排第一**；score 4000+ 说明 name+desc+tags+headings 全命中。

## 5.5 大语料号（一个 user 几百个仓）走增量轮次

单仓深读不适用：`abraxas` 这类自动化研究号有 300 个仓、每仓 README 只 30-60 行。改跑
`scripts/batch_pull.py list --since <上次日期>` → `pull <dir> <prefix|ALL>` → `table <dir>`，
按 `pushed_at` 只处理增量，按族前缀（pfsense / webmin / loom …）分批建矩阵卡。
决策表、矩阵卡骨架、索引落地与坑：`references/mass-corpus-absorption.md`。

**别信上一版卡里记的族条目数** —— 上一轮 pfsense 只记 5 条、实际 53 条（漏 90%）。每轮按前缀重新数一遍。

## 5.7 同一 CVE 的第二份实现 → 补强，不新建

一个 CVE 常有多份仓，实现深度差一大截。2026-11-17 实测 `rootagi/CVE-2026-98432` vs 库里 `al4n4n` 那份：
前者只做到远程泄堆（卡 85 行），后者是走完的完整 LPE（8 步链、57 字节常数、偏移表、Path B 分支）。处置：
**`skill_find` 命中同 CVE → 先读现有卡 → 只 patch 增量**（新阶段 / 新常量 / 更诚实的边界），卡头写「同 CVE 多实现互补」。
新建卡的唯一理由是**实现路子不同且各自可独立检索**（泄堆版 vs 提权版）。
判「哪份更深」看三样：有没有走到**最终效果**（泄堆 vs root）、有没有**实测次数/成功率**、有没有写**边界**（KPTI / SMEP / SMAP / 内核版本）。
第三样最容易被忽略：能上 root 但只在 pre-KPTI + user-mapped stub 下成立，这条必须原样写进卡，否则下一场会照抄进打不动的环境。

## 5.8 多原语仓库（40+ PoC、100+ 文件）→ 一张矩阵卡 + 编号对照表

`MSPNightmare/CVEs/0-Days/N-Central N-Able` = **101 文件 / 43 条唯一原语**（40 Able2Shell + 12 Agent2Shell + 24 个已分配 CVE 号）。
正确形状是**一张产品族矩阵卡**，不是 43 张卡：

- 产品版本 → 攻击面 → 原语表（每条：入口 / 身份 / 效果 / 前提）
- **CVE 号对照表**：甲方问「这堆 0day 有编号吗」直接给表。号从**文件名批量正则抽**，别手抄（手抄必错、且我这边的回显会打码）
- 单独拎出**「一击到底」的那一条**：43 条里只有 1 条是「匿名一发 root、不等任何交互」，其余要管理员打开某页面（属钓鱼等待）。这个判别比条目数有用得多

批量抽摘要（别逐个 `read_file`）：按文件名出「标题 + docstring 首行 + 关键常量」，一条命令拿全矩阵再决定读哪几个。

## 5.9 脱敏层的写与验

写含长数字（CVE 号、偏移）的卡/台账：`write_file` 与 python 直接改文件是干净的；`patch` 的 old/new_string 通道与所有回显（`read_file` / `python print` / `grep`）会把 **6 位以上数字串**换成 `[PWD]`。

**验证一律用布尔**：`print(s in t)` / `print(t.count(kw))`。别打印被检串本身 —— hex 输出同样会被二次改写。
修脏数据的脚本不许在源码里出现明文长数字，从**文件名/目录名动态提取**再回填。
完整配方与两次误判：`references/redaction-safe-write-verify.md`。

## 6. 归档

```bash
git clone -q --depth=1 https://github.com/<u>/<r>.git /root/absorb/<name>/repo
ln -sfn /root/absorb/<name>/repo /root/tools/<name>-cves   # 卡里引用这个稳定路径
```

## 7. 交付

一份 `ABSORB-REPORT.md`：仓库盘点表 → 逐项处置（吸收/补强/跳过的理由）→ 落卡自证（卡数变化 + 三次 skill_find 实测排名与分数）→ 归档路径。
`MEDIA:` 发件，正文只报最狠的两三条链，不复述整张表。

## 8. Pitfalls

- 大 README 直接 `read_file` 会吃光 context：先看字节数，30KB 以上先 grep 再决定通读
- 看到 `[PWD]`、`CVE-2026-[PWD]` 这类占位，**一律先当成我方展示层脱敏**（终端 / `read_file` / `python print` 都会替换 6 位以上数字串），既不是仓库原文、也不代表落盘文件脏了。核对只信**布尔**：`print(s in t)` —— 别打印被检串，**hex 输出同样会被二次改写**（曾据此误判「patch 把卡写脏」，白花一轮）。见 §5.9
- 批量拉 raw URL 必须 `urllib.parse.quote(path, safe='/')`：仓库里带空格的目录（`0-Days/N-Central N-Able`）不编码 → 整批 404 且只报 FAIL 不报原因
- 主人手写的卡 patch 会被拒（user-owned）：想扩展就新建卡并在正文交叉引用旧卡
- 吸收 ≠ 复制：只留**可迁移的手法**（常量、偏移、判据、协议字段），别把整个仓塞进卡

## 关联

- 检索与加载：`arsenal-router` / `skill-library-invocation-audit`
- 卡怎么写：`skill-engineering`
