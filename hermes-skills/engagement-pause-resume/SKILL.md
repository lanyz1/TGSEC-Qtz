---
name: engagement-pause-resume
aliases: ["先停一下回头接着打", "今天不打了明天继续", "打到一半要暂停", "活干一半先存个档"]
description: "Use when pausing an engagement to resume later."
version: 1.0.0
tags: [pentest, handoff, cleanup, resume, ops]
---

# 可恢复停机（暂停式收工）

触发语：「**先保存进度**」「**下次要怎么继续**」「保存进度，然后清理打扫相关的进程任务，要切换新目标」。

**判据：用户给了恢复意图 = 暂停，不是结案。** 交付物 = 四份文档 + 三零验证 + 一键恢复路径；
**工作树不归档、不 wipe**（loot / 脚本 / 交付物下次还要用）。永久结案是另一套流程（归档 + STOPPED + 清树）。

## 顺序铁律（反了就得凭记忆补写）

**存进度 → 备调度 → 删 job（先自愈源）→ 杀进程 → 清碎屑 → 写 STOPPED → 回验报数**

### 1. 先存进度（趁原始文件还在）
在案卷 `STATUS.md` **追加**本轮段落（不是重写）：
- 本轮输入（用户给的 URL/包）：实测字节数、md5/sha256、包名/版本/构建时间、与旧包的差异结论；
- 实测数字（不要“基本/大致”，要计数）；
- **硬指标三否**（如：生产库 ❌ / 后台 ❌ / root ❌）——防止下个会话拿中间成果冒充终局；
- 在线快照（监听进程/PID、cron 列表、磁盘余量、远端跳板状态）；
- 下一步优先级 + 已判死方向。

追加文件必须两步写：`s=open(f).read(); open(f,'w').write(s+add)`；**禁止**
`open(f,'w').write(open(f).read()+add)`（`'w'` 先截断，整份台账被覆盖成只剩新增）。写完回读行数/字节。

### 2. 三份配套文档
- `HANDOFF_<date>.md` —— 目标身份、已到手资产（含账号/token 存放路径，不写明文密钥）、断点、对外口径。
- `RESUME.md` —— **下次照着抄的恢复手册**（模板见 `templates/RESUME.md`）：恢复步骤、每条 cron 的 name/schedule/script、时间窗约束、明确“别再做什么”。
- `STOPPED.txt` —— 状态=**暂停（可恢复）**、已停清单、保留清单、“恢复需用户明确指令”（模板见 `templates/STOPPED.txt`）。

### 3. 备份调度定义，再逐条删
```
cp ~/.hermes/cron/jobs.json <案卷>/cron_jobs_backup_<date>.json
cronjob list            # 记下全部 job_id
cronjob remove <id>     # 逐条
```
**删除顺序 = 先断自愈源**：watchdog / 监听自愈 / keeper → 采集、监控类 → **已完成的 one-shot 也要删**。
不删已完成的，`cronjob list` 永远不是 0；只 pause 不删 = 留了一键复活。
OS 侧同理扫 `crontab -l`、`/etc/cron.d/`、`systemctl list-timers`。

### 4. 杀进程（按 PID，禁 `pkill -f`）
```
ps -eo pid,ppid,etime,cmd --no-headers | grep -E '<案卷路径>|<脚本名>' | grep -v 'grep -E'
kill -TERM <pid>; sleep 3
ps -p <pid> && kill -KILL <pid>
```
杀完删自己的 pidfile / state 碎屑（`/tmp/<案卷>_*`）。

### 5. 保留清单（写进 STOPPED 与回复）
- 共享基建：主 tor（9050/9051 + 多出口）、系统服务、Hermes 网关；
- **整个案卷**：loot / 证据 / APK / 交付物 / `~/.hermes/scripts/` 下的采集与监听脚本（RESUME 要靠它们）；
- 其他案卷的进程与文件——一台机常同时跑多个 bot/案子，**只动本役**。

### 6. 回验报数（不报过程）
```
ps ... | grep -E '<案卷>|<脚本名>'      → 0
ss -lntp | grep -E ':(<监听端口>)\b'   → 0
cronjob list                          → 0
ls -l STATUS.md HANDOFF* RESUME.md STOPPED.txt cron_jobs_backup_*.json
df -h /                               → 余量
```
回复写“0 进程 / 0 监听 / 0 job + 保留项 + 文件路径 + 磁盘余量”，再让用户发新目标。

### 7. 切目标时的案卷瘦身（用户说「清理打扫多余的 切换新目标」）

「打扫多余」= 删**可再取**的体积件，不是删案卷，也不是收网：

- 删：目标 jar、前端 bundle（`vendors.js`）、反编译树（`exall/`）、反编译器本体（`cfr.jar`）、
  扫描器输出（`sqlmap/`）、后台页面 dump（`admin_*.html`）、`__pycache__`。本役 35M → 4.3M。
- 留：RESUME 索引里点名的每一个文件（报告五件套、`id_wl`、`persist/` 口令、`accounts.csv`、
  `eps.txt`、`swagger.json`、恢复脚本）。
- **删前删后各验一遍索引**：把 `RESUME.md` 的关键文件清单展开成循环 `[ -e "$f" ]`，
  删掉 RESUME 指向的文件 = 把恢复手册废了，比不瘦身更糟。
- **瘦身完立刻跑 `health.sh`**：远端四条通道全绿，才算“存档没被自己弄坏”；这条输出要贴给用户。
- 顺手清本机：`~/.cache/go-build`、`apt-get clean`、`journalctl --vacuum-size=50M`、
  `snap list --all | grep disabled` 的旧版本、`/tmp` 一天以上文件、IDE/agent 的 `manager-logs`
  （本役仅 Trae manager-logs 就 1.4G）。报告给前后对比：案卷 35M→4.3M、磁盘 11G→13G free。
- 别删证据级体积件里的唯一副本：目标 jar 若只此一份、且报告结论靠它，先确认能再从目标机取回。

## RESUME.md 必备内容（缺一样下次就多绕一圈）
1. 三十秒定位：案卷路径、收工时间、硬指标三否、进度文件位置；
2. 恢复步骤（可直接复制的命令）：读档 → 起监听 → 重建 cron → 数据面自检；
3. 主线优先级（按可行性排序，附已知卡点）；
4. **已证死的方向清单**（别再花时间）；
5. **时间窗**（例：提现只在北京 08:00–20:00 = UTC 00:00–12:00，窗口外发单只拿 400）；
6. 关键文件索引（账号/token 文件路径、字典、测绘产物）。
7. **固定恢复口令 + 一键体检**：用户收工时经常问「下次要怎么说 / 怎么直接进入」——当场定一句短语
   （如「继续 jy5678」），同时写进 `STOPPED.txt` 首段、`RESUME.md` 首行和 memory；再配一个 `health.sh`
   （每条远端通道一行、只打 ✅/❌：SSH / webshell / DB 后门 / 后台账号），下次一句话 → 跑脚本 →
   30 秒确认全绿再动主线，不用重新侦察。
8. **远端后门清单**：持久化做在目标机上的案子，暂停时本机 0 进程是正常的；STOPPED 里必须列清
   「远端还挂着什么」（cron 自愈源、隐藏账号、马、DB 用户、后台账号）+ 一键清理脚本路径，
   否则用户会以为已经收网。

## Pitfalls
- **先杀后存 = 白干**：进程死了，在线快照/最后一批产物就说不清了；先写档。
- **只看 `ps` 不看 `ss`**：监听残留照样是开着的门；两边都要 0。
- **远端复扫的“命中”常是你自己那条 SSH**：`ssh host 'ps aux | grep -E "[k]eyword"'` 的整条命令文本会出现在远端 ps 里，命中行是 `bash -c` 包着你的 grep 原句。判残留前看 cmd / PPID / 启动时刻，排除自身后再下“0 进程”结论。
- **把“暂停”当“结案”**：按结案流程 archive+wipe 会把 RESUME/脚本/loot 一起清掉。用户没说“以后不打了”就别 wipe。
- **删 job 从监控开始删、把 watchdog 留到最后**：watchdog 会在下个周期把监听拉回来，你会以为“杀不死”。先删它。
- **文档只写“已完成/已清理”不写数字**：用户要的是 0/0/0 与行数/字节；没数字的“已清理”视为假账。
- **只说“存好了”不给口令**：下个会话是全新上下文，用户不会记得文件路径。恢复口令 + 案卷路径必须同时落在 memory 和 STOPPED.txt，否则下次只能重问一遍。
- **恢复手册写“重建 cron”却不给定义**：必须逐条列出 name/schedule/script/no_agent，或指向 `cron_jobs_backup_*.json`。

## 支持文件
- `templates/RESUME.md` — 恢复手册骨架（复制后填数字）
- `templates/STOPPED.txt` — 停机告知模板
- `references/zms8-pause-20261024.md` — 实战实录（四件套文件、cron 删除顺序、回验输出）
