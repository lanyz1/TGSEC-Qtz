---
name: shutdown-sweep-verification
aliases: ["后台任务真停了没", "收工前确认进程清干净", "扫完怎么确认没残留"]
description: "Use when declaring background tasks stopped or cleaned."
---

# 停机清扫：把"已全部清理"变成可验证的结论

用户下"清理打扫所有进程任务"之后，**最贵的错误是第一次扫描就宣布干净**。本卡只管一件事：让"0 进程 / 0 监听 / 0 cron"这句话有证据。

**同一个清扫动作也是限流测量的前置条件。** 长会话里反复"停掉旧脚本、换个名字重跑"不会退掉旧的：同名脚本的历代版本、改名重写的继任者、以及每轮调试剩下的观察者会叠在一起，全部驻在同一出口 IP 上。所以在**任何限流/锁定/配额测量之前**先跑本卡第 1–2 步并确认计数为 0，否则测到的是己方进程互相抢额度（表现为 `x-ratelimit-remaining` 从 3 直接跳到 0），还会把它误读成"有第三方在打同一账号"。清完用单一写入者验证一次基线递降（4→3→2→1→0）再谈测量。

## Procedure

1. **按命令族枚举，而不是按主脚本名。** 一次 `ps -eo pid,args` 列出所有相关进程，但 grep 的 pattern 要覆盖四类：
   - 主脚本名（`mp_fast.py`、`collector.py`）
   - 包装壳（`bash -lic set +m; cd <case> && python3 <script> ...`）
   - `while true` 轮询循环里的**内层命令**（`curl <webhook-url>`、`curl <dnslog-url>`、`grep <log路径>`）——这类循环的 cmdline 里没有主脚本名，按主脚本 grep 永远搜不到
   - 日志/数据关键词（case 目录名、信标域名）

   读 `/proc/<pid>/cmdline` 拿完整命令（`ps` 输出会按宽度截断）。

2. **按 PID 杀，不用 `pkill -f`。** 终端里执行的命令自身 cmdline 也含 pattern，`pkill -f "collector.py"` 会把执行它的 shell 一起 SIGKILL（表现为 exit -9、命令半途死亡、后面的清理没跑）。用一段 Python 扫 `/proc/*/cmdline`，命中就 `os.kill`，并显式跳过自身 pid。

3. **杀完立刻验监听，不只看进程。** `ss -ltnp | grep -E ':<port1>|:<port2>'`——子进程死了但端口仍被其他实例占着是常态。

4. **第二遍扫描。** 第一遍"0 进程"后，再用第 1 步的完整 pattern 族扫一次；包装壳、轮询循环、隔夜遗留任务往往只在第二遍出现。这一遍不跑，就会在用户追问"全部都清理干净了吗"时被当场抓包。

5. **四层一起验，缺一层就不算清干净：**
   ```
   进程   ps -eo args | grep -E '<pattern族>' | grep -v grep | wc -l   -> 0
   监听   ss -ltnp | grep -E ':<port>' | wc -l                        -> 0
   文件   find / -xdev \( -iname '*<case>*' -o -iname '*<domain>*' \) 2>/dev/null | grep -v <archive>
   cron   crontab -l; systemctl list-timers --all; screen -ls; tmux ls
   ```

6. **删前先归档，写 STOPPED.txt。** 先 `cp` 交付物到 `loot_archive/<case>_<date>/`，再 `rm -rf` 工作目录；STOPPED.txt 记停止时间、杀掉的任务、已删内容、未拿到的东西。

7. **信标/证书/日志也是清扫对象。** 自建信标：删 nginx vhost（sites-available + enabled，`nginx -t` + reload）、`certbot delete --cert-name <域名>`、清 `/etc/letsencrypt/{live,archive,renewal}` 残留、把 `/var/log/letsencrypt` 里含该域名的行剔掉、清 `/tmp/*.jpg|*.png|*.html|*.cookie`。

## Pitfalls

- **`find -iname 'hds_*'` 这类宽 pattern 会命中无关文件**（如 Go 模块里的 `hds_*.pb.go`）。命中后先看路径，逐个定性再删，别直接 `-delete`。
- **`pkill` 自杀的三种表现**：exit -9、命令没输出就结束、后续命令根本没执行。看到其中任一，先怀疑 pattern 匹配到了自己。
- **进程杀光后 cron/Hermes job 仍可能重启它们**：`crontab -l`、Hermes 的 `jobs.json`、systemd timer 都要看。
- **删除案例目录前确认交付物已复制**；用户要删"相关所有"时，先问清是否包含战果归档，再动手（默认归档留存）。
