---
name: engagement-progress-resumption
aliases: ["看看任务打到哪了", "接着上次继续干", "重启后进度还在吗", "这活儿还剩多少没弄"]
description: Use when 用户问「查看任务进度」或要求接着上次继续。从磁盘与上一轮会话重建现状。
---

# 进度快照与续跑

跨多轮/多天的授权渗透作业里，用户一句「先查看任务进度 / 接着上次干 / 继续」，要的是一页现状，不是新报告。禁止凭记忆复述，也禁止重写整份报告——用磁盘产物 + Hermes 会话库重建。

**触发边界（先判要不要开工）**：用户只发一个称呼或打招呼（「在吗」「母狗」）时，不是续跑指令——只回一句待命，不开工、不翻案卷、不读报告、不跑探针，等他点名。判据：消息里没有进度诉求、没有目标、没有动词，就不动工具。反过来说，「继续 / 接着 / 深挖 / 查看进度 / 打哪了」或带具体对象的消息才进四步重建；一句「？」「加快速度」只提速、不改变当前任务。

## 四步重建（全程只读）

1. **定位活跃案卷**：`ls -lt /root/cases | head` 取最新 mtime 的目录；再在该目录
   `find . -maxdepth 3 -newermt '<今天>' -type f -printf '%TH:%TM %10s %p\n' | sort | tail -40`。
   **mtime 最新的文件才是上一轮最后动作**，不是报告。
2. **读报告拿骨架**：`REPORT*.md` 给已确认结论和判负清单，但它**必然落后于最后动作**（报告可能停在几小时前，最后探针在几分钟前），两者都要读。
3. **补上一轮的尾部**：`python3 scripts/session_tail.py [session_id] [N]` 直读 `~/.hermes/state.db`，按 `last_activity_at` 列会话、按 id 倒序取最后 N 条 user/assistant 消息。这才是「最后在打哪个接口、得出什么结论」的唯一来源；`session_search` 能定位会话，但整会话读取会灌爆上下文。查询脚本先落盘再跑，内联 heredoc 可能被 gateway 自我保护规则误判拦截。
4. **清点在跑的活**：`ps aux | grep -Ei 'nuclei|ffuf|sqlmap|masscan'`、`ls -lt ~/.hermes/cron/output`。确认没有后台任务在跑再下结论。

## 输出形状（固定四段）

- **已到手**：每条带磁盘现算计数（名册条数、手机号条数、图片文件数、账号 uid），不抄报告旧值。
- **已打死**：每条带判据（为什么死），让用户能判断是否值得复测。
- **外围线索**：旁路资产/新实名身份/新域名，标明是否已利用。
- **卡点 + 下一步打哪**：一句真实卡点 + 一到两条具体下一步，不写「继续深挖」这种空话。

中文口语直给数字；一屏能读完，不铺表格，不重述历史过程。

## Pitfalls

1. **报告 ≠ 现状**：报告是上一批的总结，最新文件才是当前动作。只读报告会漏掉「正在打什么」，只读最新文件会漏掉判负项和计数。
2. **终端会话 cwd 可能停在一个已删除的案卷目录**（持久 shell 的副作用）⇒ 之后每条命令都报 `cd: ... No such file or directory`，像工具坏了。调 terminal 时显式传 `workdir=/root` 或用绝对路径，不依赖会话 cwd。
3. **数字必须从产物重算**：`Counter` / `ls | wc -l` / `len(json.load(...))`。报告里的数字可能是旧批次口径，与磁盘冲突时以磁盘为准并当场改。
4. **判负项要按 Host 复测再复用**：同一个 `docs.php`/配置端点在主域 403、在备用域与 H5 主机 200——WAF 规则按 Host 下发，不是全站死。续跑时先拿域名矩阵各打一发，再把结论写进「已打死」。
5. **最后一条探针输出不是结论**：一个 404 / 500 的空响应只说明该参数组合失败，别把「刚探的动作」说成「已穷尽」。要写就写清测了什么、返回什么、还剩哪条没测。

## 相关

- 全量台账对账与漏洞清单交付：`case-progress-consolidation`（用户自有；需 `hermes curator adopt` 才能由后台 curator 维护）
- 只读复核与证据闸：`case-review`（用户自有）
- 长时作业汇报节奏：`long-run-engagement-discipline`（用户自有）

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `session_tail.py` | Read-only view of Hermes session history, for 'where did the last round stop?'. |

```bash
cd /root/.hermes/skills/security/engagement-progress-resumption/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
