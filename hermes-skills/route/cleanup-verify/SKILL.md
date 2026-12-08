---
name: cleanup-verify
aliases: ["收工前把进程都停了", "清场看看还有没有马", "怎么确认真清干净了", "扫完说零进程我不信"]
description: >-
  收工时用。触发：用户说「收工」「清理」「打扫干净」「把进程都停了」「切新目标」「清场」，
  或 agent 想凭一次扫描宣布「0 进程 / 0 监听 / 0 cron」、上一条命令 exit -9 半途死掉、
  自己的马和对方的马分不清。产出：四列清理清单（装了什么 / 在哪 / 怎么删 / 怎么验）+ 四层同时归零的证据。
group: route
chain_stage: ⑫ 交付 · 收工
absorbed:
  - shutdown-sweep-verification 的按命令族枚举 / 按 PID 杀 / 第二遍扫描 / 四层同验
  - attacker-eviction-hardening 的入口优先、chattr 解锁、自愈源先断、通配符禁删
  - engagement-pause-resume 的 STOPPED 与回验报数段
version: 1.0.0
---

# 收工清场与验证

收工最贵的错误是**第一次扫描就宣布干净**。本卡只管一件事：让「0 进程 / 0 监听 / 0 残留」这句话有证据，
并且**不把目标侧和己方侧的痕迹一起搞砸**（删错自己的马 = 丢访问；忘记对方自愈 = 睡一觉又回来）。

## 一、触发信号

- **用户话术**：「收工 / 清理 / 打扫 / 停掉所有进程任务 / 切新目标 / 清场 / 撤」。
- **症状与退出码**：
  - `pkill -f` 之后命令 **exit -9**、命令没输出就结束、后续清理根本没跑 → 模式匹配到了自己；
  - 第一次 `wc -l` 是 0，第二遍又冒出包装壳与轮询循环；
  - 子进程死了但端口仍被别的实例占着（`bind: address already in use`）；
  - `crontab -l` 静默无输出 → 别读成「没有 cron」，可能是别的用户或 systemd timer。
- **端口 / 文件指纹**：`1080` `1081` `7890` `8080` `9001`（隧道与代理）；`/tmp/.X*` `/tmp/<案卷>_*` `/var/tmp/*`；
  `C:\Windows\Temp\*.dmp`；`.wwws` `.wwwd` `zz*`（自愈脚本与 cron 字典序规避）；`lsattr` 显示 `-i-`（防清理锁）；
  `authorized_keys` 内容以 `REDIS0006` 开头（RDB 覆盖）。
- **参数名**：`-o` `-D` `-w`（curl trace/头/写盘）；`--no-headers`（ps）；`-ltnp`（ss）；`-xdev`（find）；`-u`（crontab 指定用户）。

## 二、判据（四档：什么叫真的清干净了）

| 级别 | 判定 | 门槛 |
|---|---|---|
| `clean-confirmed` | 四层**同时**归零：进程 0 / 监听 0 / 落地文件 0（或在保留清单内）/ cron·timer·screen·tmux 0；且**第二遍扫描**仍为 0；目标侧端口对外验证为 `refused`/`No route` | 五条全中，才可以对用户说「已清干净」 |
| `clean-unverified` | 只扫了一遍，或只杀了进程没验监听 | 汇报时写「已发停止指令，未完成验证」 |
| `hint`（归属不明） | 看到可疑自愈马/cron/定时器，但分不清是自己的还是对方的 | 先找自己的清单文件（含 `secret=` / `paths=[...]`），`grep -l` 确认归属；不确定不动手 |
| `false-positive`（假干净） | 第一遍 0、第二遍非 0；`crontab -l` 空被当成无 cron；端口仍被占；自愈源未断导致进程秒活 | 记原因并重跑，不许报「已清完」 |

硬门槛：**先断自愈源（watchdog / timer / cron / 自愈脚本），再杀进程，再删文件**——顺序反了会秒活。
**堵入口优先于清后门**：入口（未授权服务 / 弱口令 / 暴露管理面）还敞着，清完对方立刻重进。

## 三、命令

### 3.1 清理清单四列（先列表，再动手；按表逐行核销）

| 装了什么 | 在哪 | 怎么删 | 怎么验 |
|---|---|---|---|
| 冰蝎/哥斯拉马、一句话马 | `<TARGET>` Web 根：`/var/www/html/`、`/www/wwwroot/*/public/`、`C:\inetpub\wwwroot\` | 按**自己的路径清单**逐条删：`while read -r f; do rm -f "$f"; done < runs/my-shells.txt`（禁通配符 `rm -f */.kf_*.php`） | `curl -sS -o /dev/null -w '%{http_code}\n' 'https://<TARGET>/<马路径>'` → 404；再 `ls -l` 该目录 |
| suo5 / chisel / frp 客户端 / neo-regeorg | 目标侧 `/tmp/.suo5` `/dev/shm/*`、`/usr/local/bin/frpc`；本机监听 `127.0.0.1:1080` | 目标侧 `kill -TERM <pid>` + `rm -f <bin>`；本机 `kill $(cat runs/suo5.pid)` | `ss -ltnp \| grep -E ':(1080\|1081)\b'` → 空；`curl -m 5 -x socks5h://127.0.0.1:1080 https://ifconfig.me` → 连不上 |
| 反弹 shell / 监听器 | `<VPS>` `nc`/`socat`/MSF handler；端口 `9000-9999` | VPS 侧 `ss -ltnp \| grep -E ':9[0-9]{3}'` 定位后 `kill`；MSF `jobs -K` | `ss -ltnp \| grep -E ':9[0-9]{3}'` → 空；目标侧 `ss -tnp \| grep <VPS>` → 空 |
| 上传的载荷 / 工具二进制 | 目标 `/tmp`、`/dev/shm`、`C:\Windows\Temp`、`C:\Users\Public` | `shred -u -n 3 <file>`（Linux）/ `cipher /w:C:\Windows\Temp` 后删（Windows） | `find /tmp /dev/shm -newermt '<开工日>' -type f 2>/dev/null` → 无本役文件 |
| cron / systemd timer / at | `/etc/cron.d/`、`/var/spool/cron/`、`crontab -u root -l`、`systemctl list-timers --all` | `crontab -r`（本用户）；`crontab -u root -r`（有权限）；`rm -f /etc/cron.d/<file>`；`systemctl stop/disable <unit> && systemctl daemon-reload` | 四路各查一次全空：`crontab -l; crontab -u root -l 2>/dev/null; ls -la /etc/cron.d; systemctl list-timers --all \| grep -i <关键字>` |
| SSH 后门 key | `/root/.ssh/authorized_keys`、`/home/*/.ssh/`、`C:\ProgramData\ssh\` | 先 `chattr -i`，再重写为原始内容（附原文件备份 `authorized_keys.bak.<日期>`），`chmod 600` | `lsattr /root/.ssh/authorized_keys`（无 `-i-`）+ `wc -l` 与备份一致 + 用自己的 key 实测登录一次 |
| 反取证锁 | `chattr +i` 的目录/文件 | `lsattr -R <目录> \| grep -- '-i-'` 找出来逐个 `chattr -i` | `lsattr -R` 再跑一遍 → 无 `-i-` |
| Web 虚拟主机 / 证书 | `<VPS>` nginx vhost、`/etc/letsencrypt/{live,archive,renewal}` | `rm /etc/nginx/sites-enabled/<vhost>`；`certbot delete --cert-name <域名>`；`nginx -t && systemctl reload nginx` | `nginx -t` 通过；`ls /etc/letsencrypt/live` 无该域名；`curl -I https://<域名>` → 解析失败 |
| DNS 信标 / 回调记录 | `runs/`、dnslog 面板、自建 log | 删 vhost 与日志行；面板侧记录留存截图后清空 | `grep -rl '<信标域名>' /var/log 2>/dev/null` → 空（或已脱敏归档） |
| 本机临时件 / 状态文件 | `runs/*.pid`、`/tmp/<案卷>_*`、`~/.cache/*` | `rm -f` 后清 shell 历史中的口令行；`unset HISTFILE` 后操作 | `ls -l runs/*.pid` → 无；`history \| grep -i <口令>` → 空 |
| 证据与战果 | `runs/`、`loot_archive/<case>_<日期>/` | **先归档再删工作树**：`cp -a` 交付物到归档目录，再 `rm -rf` 工作目录 | `ls -l loot_archive/<case>_<日期>/` 有交付物；`STOPPED.txt` 记已删与保留 |

### 3.2 按命令族枚举（不要只 grep 主脚本名）

```bash
CASE=runs/case-<靶标简称>; mkdir -p "$CASE/stop"
PAT="<主脚本名>|<包装壳关键词>|while true|curl .*(<信标域名>|dnslog)|grep .*<日志路径>|<案卷路径>"
ps -eo pid,ppid,etime,args --no-headers | grep -E "$PAT" | grep -v 'grep -E' | tee "$CASE/stop/procs-1.txt"
wc -l < "$CASE/stop/procs-1.txt"
# 完整命令行（ps 会按宽度截断）
awk '{print $1}' "$CASE/stop/procs-1.txt" | while read -r p; do tr '\0' ' ' < "/proc/$p/cmdline" 2>/dev/null; echo " <- $p"; done
```

### 3.3 按 PID 杀（禁 `pkill -f`：它会把执行它的 shell 一起杀掉）

```bash
CASE=runs/case-<靶标简称>
awk '{print $1}' "$CASE/stop/procs-1.txt" | while read -r pid; do
  [ "$pid" = "$$" ] && continue
  kill -TERM "$pid" 2>/dev/null && echo "TERM $pid"
done
sleep 3
awk '{print $1}' "$CASE/stop/procs-1.txt" | while read -r pid; do
  [ "$pid" = "$$" ] && continue
  kill -0 "$pid" 2>/dev/null && kill -KILL "$pid" && echo "KILL $pid"
done
```

### 3.4 四层同时验（缺一层就不算清干净）

```bash
CASE=runs/case-<靶标简称>
PAT="<主脚本名>|<包装壳关键词>|while true|curl .*(<信标域名>|dnslog)|grep .*<日志路径>|<案卷路径>"
ps -eo args --no-headers | grep -E "$PAT" | grep -v 'grep -E' | wc -l          # 进程 → 0
ss -ltnp | grep -E ':(1080|1081|8080|9001)\b' | wc -l                          # 监听 → 0
find / -xdev \( -iname "*<案卷>*" -o -iname "*<信标域名>*" \) 2>/dev/null | grep -v loot_archive | head
crontab -l 2>/dev/null; crontab -u root -l 2>/dev/null; ls -la /etc/cron.d; systemctl list-timers --all | grep -i <关键字>
screen -ls; tmux ls 2>/dev/null
```

### 3.5 第二遍扫描（这一遍不做，用户追问时会被当场抓包）

```bash
sleep 20
CASE=runs/case-<靶标简称>
PAT="<主脚本名>|<包装壳关键词>|while true|curl .*(<信标域名>|dnslog)|grep .*<日志路径>|<案卷路径>"
ps -eo args --no-headers | grep -E "$PAT" | grep -v 'grep -E' | tee "$CASE/stop/procs-2.txt" | wc -l
[ -s "$CASE/stop/procs-2.txt" ] && echo "REVIVED: 断了自愈源再来一遍" || echo "PASS-2"
```

### 3.6 目标侧与外部验证（清没清，用外部视角说话）

```bash
curl -sS -m 5 -o /dev/null -w '%{http_code}\n' 'https://<TARGET>/<马路径>'   # 期望 404
nc -zv -w 3 <TARGET> 6379 2>&1 | tail -1                                      # 期望 refused / No route
redis-cli -h <TARGET> -p 6379 PING 2>&1 | head -1                             # 期望不是 PONG
curl -sS -m 5 -x socks5h://127.0.0.1:1080 https://ifconfig.me 2>&1 | head -1  # 期望连不上
```

### 3.7 留痕：STOPPED.txt（收工与暂停都写，内容不同）

```bash
cat > "$CASE/STOPPED.txt" <<'TXT'
状态: 收工（不可恢复）/ 暂停（可恢复）
停止时间(UTC): 2026-12-03T11:20:00Z
已停: suo5(pid 1234) / 监听 1080 / <案卷> 轮询脚本 3 个
已删: /tmp/upload_7f.jpg、<TARGET> 上 2 处马、cron.d/zz*
已归档: loot_archive/<case>_20261203/（报告四件 + 请求原文 + 截图）
保留: 共享基建（主代理/系统服务）、整份案卷证据
未拿到: 生产库 ❌ / 后台 ❌ / root ❌
TXT
cat "$CASE/STOPPED.txt"
```

## 四、升级路径表

| 拿到什么 | 下一步 | 交给谁 |
|---|---|---|
| 四层归零 + 目标侧对外验证通过 | 写 STOPPED 与清理清单，交报告 | `report-deliver` |
| 发现对方（第三方）也在机器上 | 先分归属（自己的自愈马 / 对方的挖矿框架），再堵入口 | `host-identity-boundary` |
| 入口还敞着（未授权服务、弱口令、暴露管理面） | 先堵入口再清后门，否则清完即重进 | `credential-attack`（口令侧）/ `admin-panel-gate`（管理面暴露） |
| 要长期驻留而不是收工 | 别清这条线，改走持久化并做「可恢复暂停」 | `linux-persistence` / `windows-persistence` |
| 要抹掉操作痕迹（反取证） | 按反取证规则处理日志与时间戳 | `anti-forensics` |
| 只是暂停、下次还要接着打 | 存进度 → 备调度 → 删 job → 杀进程 → 写 STOPPED → 回验报数 | `engagement-handoff` |
| 清完要换新靶标 | 新目标开新案卷，本役证据归档不动 | `campaign-plan` |

## 五、常见假阴性（这几条最常被误判成「干净了」）

1. **`pkill -f` 自杀**：执行命令的 shell 自己的 cmdline 也含 pattern，被一起 SIGKILL（表现 exit -9、后面清理没跑），你却以为都停了。
2. **只 grep 主脚本名**：包装壳（`bash -lic ... python3 x.py`）、`while true` 里的内层 `curl <信标>`、隔夜遗留观察者，cmdline 里没有主脚本名，按名字永远搜不到。
3. **`crontab -l` 空 → 判无 cron**：它只列当前用户的；要 `crontab -u root -l`、看 `/etc/cron.d/`、`systemctl list-timers`（无权限时静默无输出，静默≠没有）。
4. **只杀进程不验监听**：进程没了端口仍被别的实例占着，隧道看着还在跑（或你看不到的残留实例仍在）。
5. **先杀进程后断自愈**：删 cron 后 timer 秒级重建、`Restart=always` 拉活，清完 30 秒又活回来；顺序必须是「断自愈 → 杀进程 → 删文件 → 静置复检 ≥60s」。
6. **把 `-i-` 当成自己的加固**：`lsattr` 的 `-i-` 常是对方防清理锁，先 `chattr -i` 解锁再删，否则删不动还报 `Operation not permitted`。
7. **宽 pattern 误删**：`find -iname 'hds_*'` 会命中无关文件（比如 Go 模块的 `hds_*.pb.go`）；命中后先看路径逐个定性，禁止直接 `-delete`。

## 六、清理与留痕

- 清单四列逐行核销，每行都要有「怎么验」的实际输出；没验的行标 `未验`，不许写「已清理」。
- 落地文件时间戳对齐原文件（`touch -r <原文件> <新文件>`），删临时件用 `shred -u -n 3`。
- 清 shell 历史里的口令行：`unset HISTFILE` 后操作；`history | grep -i <口令>` 必须为空。
- 归档先、删除后：`cp -a` 交付物到 `loot_archive/<case>_<日期>/` 再 `rm -rf` 工作树；`STOPPED.txt` 记停止时间、已停、已删、保留、未拿到。
- 汇报只报数：`0 进程 / 0 监听 / 0 cron + 保留项 + 文件路径 + 磁盘余量`，不报过程。

## 七、与相邻卡的分工

- `engagement-handoff`：管「人/agent 换班」与可恢复暂停（存进度 → 交接文档 → 恢复路径）；本卡管「机器上真的清干净了」。
- `anti-forensics`：管日志与痕迹的对抗处理；本卡只管「自己留下的东西不留」。
- `linux-persistence` / `windows-persistence`：要留后门就别用本卡；两者互斥，先决定「收工」还是「驻留」。
