# 两仓同步验证（TGSEC-Qtzuu vs TGSEC-KB）— 2026-11-11 实测

## 结论先行

用户说「仓库已经更新了，先同步」，实测**远端没有新提交**：

```
git ls-remote origin  → 5013892408dd  refs/heads/master （只有这一个 ref，无 tag）
GitHub API repo       → pushed_at 2026-11-07T12:25:09Z, default_branch master
本地 HEAD             → 50138924  2026-11-07 12:24:58Z
HEAD..origin/master = 0 ；origin/master..HEAD = 0
git diff HEAD origin/master → 空
```

真正有新内容的是**另一个仓** `lanyz1/TGSEC-KB`（2026-11-06 建）。`lanyz1` 名下 4 个仓及其 `pushed_at`：

| 仓 | pushed_at | 说明 |
|---|---|---|
| TGSEC-Qtzuu | 2026-11-07T12:25Z | 权威主仓（2,382 卡） |
| TGSEC-KB | 2026-11-06T17:15Z | 军械库文本仓（2,364 卡 + domains 21,695 篇） |
| haidaochuan | 2026-10-30 | 无关 |
| Qtzuu-pentest-toolbox | 2026-08-31 | 无关 |

## 两仓拓扑

| | TGSEC-Qtzuu | TGSEC-KB |
|---|---|---|
| 角色 | 权威版，持续更新 | 早期 Windows 机器导出快照 |
| 技能卡 | 2,382（hermes-skills） | 2,364（hermes-skills） |
| domains | 444 MB / 15,138 篇 | 484 MB / 21,695 篇 |
| 行尾 | LF | CRLF |
| 用处 | 判新旧、覆盖本地 | 只用来补 Qtzuu 缺的卡 |

## 三阶段比对（全部逐名 md5，不用体积）

1. 本地 vs Qtzuu：同名 2,382 / 内容同 2,377 / 不同 5。
2. 本地 vs KB：同名 2,363 / 内容同 1,865 / 不同 498。
3. Qtzuu vs KB：同名 2,348 / 内容同 1,855 / 不同 493。

### CRLF 假差异判据

`active-directory-acl-abuse`：KB 9,622 字节 / Qtzuu 9,917 字节，差 295 = 行数；
KB `b'\r\n'` 计数 0，Qtzuu 295。

→ **字节差 ≈ 行数，且 CRLF 计数对得上 = 行尾差异，不是内容差异。**
真实增量要按「去 `\r` 后的长度」算：493 张里 Qtzuu 只有 11 张明显更长
（`jwt-attacks` 5,509 vs 2,275、`j4ck3lsyn-cve-pack` 5,546 vs 1,620、`infra-daemon-vuln-matrix` 9,364 vs 7,354、`cloud-security-pentesting` 12,689 vs 11,854）。KB 从未更长 → Qtzuu 是新版。

## 覆盖执行

五张本地落后的卡（仓库版全部更新）：

| 卡 | 仓库多出来的内容 |
|---|---|
| `thinkphp-legacy-pentest` | +68 行：TP5.0 / TP5.1+ / Laravel 三向区分表（`dd()`+`Sfdump` 是 TP5.1 不是 Laravel） |
| `visitor-chat-widget-pentest` | +20 行：`compileAssetsPath` 是占位符、`companySetting` 免 token、`fn` 上传可穿越 |
| `fleet-task-shutdown` | 监听类进程漏杀（`*_monitor.py` / `watch_*.py`） |
| `security-kb-ingest` | 嵌套目录陷阱（`security/security/` 2,023 张重复） |
| `php-core-dos-toctou-2026` | 覆盖后需重新给 description 加引号（裸 `C:` 冒号让 YAML 崩） |

三条例外（不覆盖 / 要补救）：

1. 本地修过仓库 bug → 保留修法（上表最后一条）。
2. 本地独有卡 144 张（仓库没有）→ 全保留。
3. Windows 路径卡 `tgsec-arsenal-router`（`C:\Users\Administrator\.dsh\`）→ 不装。

覆盖方式：`shutil.copytree(src, dst, dirs_exist_ok=True)` 整目录带 `references/`；只拷 SKILL.md 会丢脚本。

## 终态（实测）

```
skills      2,511 → 2,526（enabled 752 / disabled 1,774）
repo.db     0 → 6,422 条（之前是空库，repo 索引从没建过）
repo_kb.db  0 → 7,524 条
gate        GATE OK · 2526/2526 · selftest 30/30 · core96 TOP1 94/96 TOP3 96/96
keeper      cron */10，卡片变动自动重建并连带刷两个 repo 索引
```

## 附带修的两个工具 bug

1. `post_rebuild_gate.py` 的「磁盘 vs 索引」比对没排除 `references/`，把 `ghsa-skill-builder/references/samples/*`、`vuln-harness-dnr/references/*` 共 37 张算成假缺口 → 加 `_indexable()` 与 build 同口径。
2. `repo_build.py` / `repo_find.py` 写死单仓 → 加 `REPO_ROOT` / `REPO_DB` 环境变量 + `entries.root` 列，支持双库合并检索。
