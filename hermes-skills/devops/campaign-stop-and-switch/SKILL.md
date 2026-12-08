---
name: campaign-stop-and-switch
aliases: ["换目标怎么切过去", "打不动了收工换站", "先停一下别打了"]
description: "Use when stopping a campaign or switching targets."
---

# 停战役 + 切目标：先过续跑门，再报可验证的零态

触发：「停止」「清理打扫」「切换新目标」「别给我串了」，以及会话开头发现半截作业想续跑的时刻。

本卡管一条完整流水：**判断能不能续 → 杀进程 → 四层零态 + 串扰核验 → 清体积件 → 归档写 STOPPED → 只报数字**。

## 1. 续跑门（第一判断，比杀进程更重要）

- **唯一的续跑授权 = 操作员明确说「继续 <该案>」。** checkpoint、还在涨的日志、今天的 mtime 只是现场证据，不是启动许可——上一轮可能已经下过停机令，你看到的只是没清干净的残骸。
- 先找停机标记：工作目录/案卷里的 `STOPPED.txt`、`STATUS.md` 末段的硬指标与「已停」记录、memory 里的停机条目。任一命中 ⇒ 只汇报现状，不动一行续跑命令。
- 自己上一轮起的进程同理：用户说停之后，先全停、再问、再动。续跑被抓包的代价是用户对你全部汇报的信任，不是那几十分钟算力。

## 2. 杀进程：按 PID，永不 `pkill -f`

`pkill -9 -f <pattern>` 和 `pgrep -f <pattern>` 都会匹配到**执行它的那条命令自身**（cmdline 里含 pattern），结果是 shell 被 SIGKILL：exit -9、命令没输出就结束、后面的清理根本没跑。

```bash
# 用脚本，读 /proc/*/cmdline，跳过自身与父 shell，只杀解释器/工具进程
python3 scripts/stop_and_verify.py --list enum_shard pull_kyc
python3 scripts/stop_and_verify.py --kill enum_shard pull_kyc
```

- 枚举 pattern 要覆盖四类：主脚本名、包装壳（`bash -lic set +m; cd <case> && python3 ...`）、`while true` 循环里的内层命令（curl 信标、grep 日志）、案卷名/域名关键词。
- 杀完必须**第二遍复扫**：包装壳与隔夜遗留只在第二遍出现。
- 杀完才验监听：`ss -ltnp`，子进程死了端口可能仍被别的实例占着。

## 3. 四层零态 + Hermes 面 + 串扰面

```
进程   python3 scripts/stop_and_verify.py --list <pattern族>   -> 0
监听   ss -ltnp | grep -E ':<port>'                            -> 0
cron   crontab -l / /etc/cron.d / systemctl list-timers        -> 无自建项
Hermes ~/.hermes/cron/jobs.json 的 jobs 为空；~/.hermes/processes.json == []；
       ~/.hermes/runtime/active_sessions.json 除当前会话外无条目
```

切目标前再加一层「不串」：`env | grep -i proxy` 无输出、`/etc/hosts` 只剩默认行、`iptables -t nat -L -n` 无 DNAT/SNAT/REDIRECT、`ip link` 无 tun/tap/ppp。静态 ssh config 里的旧跳板条目可以留（不产生连接），但要在回复里点名，免得下个会话当成活动隧道。

## 4. /tmp 碎屑：小件归档，大件直接删

大扫描日志（几十 MB 的 goroutine/heap dump）、探测二进制、旧 tar、技能全量包都是可再取的体积件：

```bash
du -sh /tmp
mkdir -p /root/loot_archive/_tmp_purge_<date> && cp -p <小脚本/日志> <归档目录>/
rm -f <大件>; rm -rf xvfb-run.* .X*-lock
```

`du -sh /tmp` 前后差值写进回复（实测 430M → 4.9M）。别删 Hermes 运行时（`hermes-*`、`safe-rm/sandbox flags`、`node-compile-cache`）。

## 5. 归档与 STOPPED（删工作树之前）

```bash
mkdir -p /root/loot_archive/<case>_<date>_STOPPED && cp -r <工作目录>/data ...
# STOPPED.txt：停止时间 / 已杀任务 / 保留清单 / 恢复需用户明确指令 / 硬指标三否
rm -rf <工作目录>
```

工作树不归档就删 = 下次无法恢复；但归档只保数据与脚本，不保 100MB+ 的可再取产物。

## 6. 汇报口径：只给数字

- 「0 进程 / 0 cron / 0 监听 + 磁盘余量 + 清理前后体积」才算账；不带数字的「已清理」视为假账。
- 检查命令自身含关键词会自匹配出现在结果里——报告前排除自己（`ps|grep` 与 `/proc` 扫描都踩过）。
- 删除当前目录后再跑命令会报 `getcwd: cannot access parent directories`，把后续命令钉在 `workdir=/root`。

## Pitfalls

- **半截作业 + 上次已下令停机 = 绝对不续跑**：先报现状问一句，比“贴心地自动续上”正确一万倍。
- **`pkill` 自杀三表现**：exit -9、无输出即结束、后续命令未执行——看到任一先怀疑 pattern 命中了自身。
- **只杀进程不删自愈源**：cron / Hermes job / systemd timer 会把进程拉回来；先断调度再杀。
- **删除案卷前未确认交付物已归档**：先 cp 再 rm，STOPPED.txt 是唯一凭据。

## 脚本

- `scripts/stop_and_verify.py` —— `--list` / `--kill` / `--verify`（进程、监听、cron、Hermes 状态、网络污染一次打印）。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `stop_and_verify.py` | Stop a campaign and verify a zero state. |

```bash
cd /root/.hermes/skills/devops/campaign-stop-and-switch/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
