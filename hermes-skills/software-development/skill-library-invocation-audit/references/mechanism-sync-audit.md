# 机制入库完整性对账（2026-11-17 实测记录）

问题原话：「现在这个在渗透过程中会自动调用技能卡知识库 也推送到仓库了吗」

## 结论：推了一半

| 项 | 运行时 | 仓 | 判定 |
|---|---|---|---|
| 卡 SKILL.md | `/root/.hermes/skills/software-development/skill-library-invocation-audit/SKILL.md` 64,795B | `hermes-skills/.../SKILL.md` 47,898B | 残缺，缺整段 R27（grep 关键词 9 处 vs **0** 处） |
| 卡 references/ | 33 个 md | 同 | 一致（`diff -rq` 只报 SKILL.md 与 templates 两处） |
| 卡 templates/ | `pre_llm_call_skill_recall.py` 5,458B | 同 | 一致（精简示范版） |
| 机制 route.py | `~/.hermes/arsenal/route.py` 182 行 | `arsenal/` 无 | **缺失** |
| 机制 routing.json | 742 行 / 31 族 | `arsenal/` 无（只有 `domains/recon/config/routing.json`，是别的东西） | **缺失** |
| 机制 test_route.py | 12 条回归 | `arsenal/` 无 | **缺失** |
| 插件 auto-skill-recall | 331 行 / 11,221B | 无 | **缺失** |
| 插件 arsenal-load | 111 行 | 无 | **缺失** |
| 检索层 skill_find.py | 14,086B | `arsenal/skill_find.py` 14,086B | 一致（10-22 快照） |

## 仓库拓扑（踩坑点）

```
/root/TGSEC-Qtzuu/            ← 唯一的 .git（44,310 tracked）
├── hermes-skills/            ← 普通目录，13,916 个被 track，**没有自己的 .git**
├── arsenal/                  ← 检索栈 + 引擎脚本
├── domains/                  ← 域知识
└── scripts/
```

`cd /root/TGSEC-Qtzuu/hermes-skills && git remote -v` 有输出是因为 git 向上查父仓。
错误结论链：看到 `git status` 空 + `rev-list --left-right --count origin/master...HEAD` = `0 0`
→ 以为「hermes-skills 子仓已同步」→ 实际是父仓状态，与子目录内容是否最新**毫无关系**。

正确判法：

```bash
ls -ld hermes-skills/.git           # No such file → 无独立仓
git -C /root/TGSEC-Qtzuu rev-parse --show-toplevel
```

## 修复（commit 8b8d54c5，2026-11-17）

10 files changed, 1638 insertions(+)

```
A  arsenal/route.py                                  182 行
A  arsenal/routing.json                              742 行
A  arsenal/test_route.py                              32 行
A  arsenal/plugins/auto-skill-recall/__init__.py     331 行（生产版）
A  arsenal/plugins/auto-skill-recall/plugin.yaml
A  arsenal/plugins/arsenal-load/__init__.py          111 行
A  arsenal/plugins/arsenal-load/plugin.yaml
A  scripts/prepush_plaintext_scan.py                  49 行
M  arsenal/README.md                                   +24（文件表 + 自动召回部署段）
M  .../skill-library-invocation-audit/SKILL.md        +151（补回 R27 段）
```

## 验证（远端回读，不看 push 返回值）

```
git rev-parse --short origin/master            → 8b8d54c5
git ls-tree -r origin/master --name-only | grep arsenal/(route|routing|test_route)  → 3/3 命中
git show origin/master:.../SKILL.md | grep -c "routing.json\|规则路由层"             → 9
从 origin 取出的 route.py --hint "后台进不去 admin 口令不知道"                      → R2 score=2 high
从 origin 取出的 test_route.py                                                      → 12/12 pass
```

## 明文闸命中处置（本次 4 个文件命中，全部豁免）

| 命中类型 | 实例 | 处置 |
|---|---|---|
| domain | `github.com/zhaoxuya520/reverse-skill`（卡内引用的公开仓） | 豁免 |
| domain | `arsenal-package.sh`（`.sh` 被域名正则当 TLD） | 正则假阳性，豁免 |
| digits_6plus | `cve-2026-126187-react-server-components-rce`（卡名数字段） | 豁免 |
| digits_6plus | `20261022`（备份目录日期）、`trim_20261022.tar.gz` | 豁免 |
| secret_kw | `token` / `secret` 出现在 `must:` 关键词定义与变量名里 | 豁免 |

真需拦截的：真实目标 IPv4、手机号/身份证号、`sk-*`、TG bot token（`\d{8,10}:[A-Za-z0-9_-]{30,}`）、`-----BEGIN * PRIVATE KEY-----`、`password=` 明文。脚本 `scripts/prepush_plaintext_scan.py` 覆盖这七类。

## 一条可复用的判据

> 「推没推」不看 `git status` 空不空，看**从 origin 取出来的东西能不能独立跑**。

本次的完整验收链：`--check` 绿 → 回归 12/12 → 从 origin 取文件重跑同一套 → 全绿才算推齐。
只报「push 成功 / 工作区干净」会被下一次追问打回。
