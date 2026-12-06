# 技能卡批次推仓 + 私有仓验证（2026-11-07 实账）

场景：把 11 个外部仓库吸收产出的 33 张新卡（12 本轮 + 21 历史欠账）+ 5 张补强从本机 `~/.hermes/skills/` 推到 `/root/TGSEC-Qtzuu`，并同批补更新说明。

## 一、整批数字

| 阶段 | 命令 | 输出 |
|---|---|---|
| 同步 | `bash /root/j4ck_absorb/sync_repo.sh`（逐卡 `rsync -a`，无 `--delete`，跳过 `*/references`、`*/samples`） | 472 文件 |
| 分批 add | `stage_add.sh`（`for c in ...; do git add hermes-skills/$c; done`） | 472 文件 staged |
| 吸收批 commit | `git commit -F /tmp/cmsg.txt` | `651fa732` / 472 文件 / **+134,588 −359** |
| 文档批 commit | `git add docs/updates/UPDATE-2026-11-07.md README.md START.md && git commit -F /tmp/cmsg2.txt` | `360d0b9d` / 3 文件 / +112 −9 |
| 两次 push | `git push origin master` | `351ee7e7..651fa732`、`651fa732..360d0b9d` |

卡数：`hermes-skills/` **2,350 → 2,421 张 SKILL.md**，13,503 文件 / 163 MB，启用 616 + 归档 1,805（`.disabled.json` 是 list，`len()` = 1,805）。

## 二、`git status` 行数 ≠ 文件数（踩坑）

```
$ git status --porcelain hermes-skills | wc -l
51
# 但实际是 38 张卡（33 新 + 5 补强）
# add 之后:
$ git diff --cached --name-only | wc -l
472
```

原因：未跟踪目录在 porcelain 输出里折叠成一行 `?? hermes-skills/security/xxx/`，不管里面几个文件；已跟踪目录的改动才逐文件列。

**正确断言**：
- 明细：`git status --porcelain -uall hermes-skills | wc -l`
- 对账：add 之后 `git diff --cached --name-only | wc -l`
- 卡名集合：`git diff --cached --name-only | grep '/SKILL.md$'` 逐条比对，不数行数

## 三、`scan_push.py` 在 commit 前的假白

```
$ python3 /root/tgsec-guard/scan_push.py /root/TGSEC-Qtzuu
== no new commits vs origin/master (351ee7e7f1) — nothing to scan; clear to push.
EXIT=0
```

**这不是通过，是没东西可扫**——guard 扫 `origin/master..HEAD`，工作区改动它看不见。必须先 commit，再跑 guard：

```
$ python3 /root/tgsec-guard/scan_push.py /root/TGSEC-Qtzuu   # commit 651fa732 之后
... VERDICT: clear to push
```

软告警两类，均为教学示例假数据，非阻塞：`phone11` 9 文件（卡内示例号码）、`urlcred` 6 文件（`http://user:pass@` 协议示例）。

## 四、私有仓 raw 全站 404（重点）

```
$ curl -s -o /dev/null -w "HTTP %{http_code}\n" https://raw.githubusercontent.com/lanyz1/TGSEC-Qtzuu/master/hermes-skills/security/security-audit-method/SKILL.md
HTTP 404
$ curl -s -o /dev/null -w "HTTP %{http_code}\n" https://raw.githubusercontent.com/lanyz1/TGSEC-Qtzuu/master/README.md
HTTP 404          # ← 旧文件也 404，说明不是「新卡没上去」
$ curl .../hermes-skills/security/pentest-execution/SKILL.md
HTTP 404
```

判据：**仓库是私有的，raw 匿名读一律 404，与 push 成败无关。** 只要 README.md 也 404，就不要再怀疑推送。

替代验证（走 SSH 凭据，读的是远端对象）：

```
$ git fetch origin master -q
$ git --no-pager show FETCH_HEAD:hermes-skills/security/security-audit-method/SKILL.md | head -4
---
name: security-audit-method
description: "Use when 全库源码审计：覆盖台账 + 三态 finding 契约。"
---
$ git --no-pager show FETCH_HEAD:docs/updates/UPDATE-2026-11-07.md | head -3
# UPDATE 2026-11-07 · 11 个外部仓库吸收 + 21 张历史欠账补齐 + 技能库 2,350 → 2,421
```

三条独立自证（分开跑，别 `&&` 串）：

```
git rev-parse --short HEAD                          # 360d0b9d
git ls-remote origin refs/heads/master | cut -c1-45  # 360d0b9d2dab797d28e5fdb17530d75ce5a0ce19	refs
git status --porcelain | wc -l                      # 9（编译产物，本就该 untracked）
```

## 五、同批文档落仓的实际改动点

旧清单说 README 5 处 / START 3 处；本轮实际动手是 `grep -n 'UPDATE-2026-11-05'` 反查出来的：

README（5 处）：
1. 顶部 bullet 列表置顶（旧条降「（上一轮）」）
2. 第 15 行 `**👉 本轮更新说明：**` 指针 ← **不在旧清单里**
3. `## 〇、本轮更新了什么（date）` 标题 + 整段换本轮，旧内容降 `### 上一轮（date）`
4. `## 十、融合批次` 加一条置顶
5. 规模块：`2,350 → 2,421` / `13,044 → 13,503` 文件 / `155 → 163 MB` / 启用 `525 → 616` / 触发词 `49 → 61` / 索引 `2,367 → 2,381`

START（3 处）：顶部 bullet、`规模体感` 行、`**本轮更新（date）：**` 段（旧的降 `**上一轮（date）：**`）。

**结论：按 `grep 'UPDATE-<旧日期>'` 找指针，不按处数清单找。**

## 六、没动的脏文件

`git status --porcelain` 常年 9 条，全是 `domains/0day-exploits/linux-kernel/RustyTux-espintcp-uaf/exploit/` 下的编译产物（`exploit`、`*.o`）与两处本地源码改动。**共享仓里这些保持 untracked，逐目录 add 天然绕开；汇报时点一句「这些没提交」。**
