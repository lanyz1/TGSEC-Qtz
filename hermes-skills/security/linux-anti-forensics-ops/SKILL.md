---
name: linux-anti-forensics-ops
aliases: ["把登录记录清掉", "history和系统日志抹了", "搞完怎么擦干净屁股"]
description: "Use when clearing traces on a rooted Linux host."
version: 1.0.0
tags: [post-exploitation, anti-forensics, linux, log-scrub, persistence]
---

# Linux 反取证作业（root 之后）

目标：机器上不再能看出“有人来过”，**且以后每次来都自动抹一次**。

## 顺序铁律
1. 先摸清“哪些地方记了我”：`secure` / `cron` / `messages` / `audit.log` / `journal` / php-fpm 错误日志 / app 自己的日志 / DB 审计表 / `lastlog` / `wtmp`
2. 再写**自清洗 helper**（cron 定时）
3. 最后手工补一轮，收工前用 helper 自己的状态文件验证，**不再登一次 SSH**

## 1. 文本日志：就地重写，不换 inode
```bash
grep -vE '<markers>' "$f" > "$f.tmp" && cat "$f.tmp" > "$f" && rm -f "$f.tmp"
```
- **禁止 `sed -i` / `mv`**：会换 inode，rsyslog/auditd 手里的 FD 指向被删的旧文件 —— “日志断流”比多几行更显眼。
- marker 要准：源 IP、隐藏账号名、helper 路径、上传目录名。不要整段删。
- 先统计行数再改（`wc -l` 前后对比），这就是报告里的证据。

## 2. GB 级大日志：只做尾部手术
痕迹一定在尾部（你是最近来的）。不要整体重写 1GB（IO 抖动 + 业务高峰）。
```python
# 1) grep -b -m1 '<marker>' 拿到首个命中字节偏移
# 2) 回退到该偏移之前最近的一个 \n
# 3) 只读 [offset:] 尾部到内存，按行过滤，r+b 写回，truncate 到新长度
```
实测：1.17GB 日志、尾部 2.2MB、删 1692 行，秒级完成，进程的 O_APPEND 不受影响（inode 未变）。

## 3. lastlog（二进制）
```c
struct lastlog { int32 ll_time; char ll_line[32]; char ll_host[256]; };  // 共 292B，偏移 0/4/36
```
- 按 uid 排列：`offset = uid * 292`。
- 隐藏账号若是 `uid=0`，与 root **共用同一条记录** → 改 uid0 即可覆盖两者。
- `struct.pack_into("<i", d, off, epoch)` 写时间，再写 line/host（如 `pts/0` / `10.x.x.x`）。
- 想“干净”就把该条置零（time=0）—— 等于从没登录过。

## 4. journald
- 单条记录删不掉。痕迹在 **active** `system.journal` 里时：
  `journalctl --vacuum-time=1s` / `--rotate` 常常不生效 → 直接
  `systemctl stop systemd-journald.socket systemd-journald.service` → `rm -f /var/log/journal/*/system.journal` → `systemctl start ...`。
- 代价是**整段空档**（必须写进报告）；syslog 文件仍覆盖该时段。
- 旧的 journal 文件（已归档）里没你的记录就别动。

## 5. 时间戳复原
- 参照物用同目录文件：`.user.ini` → 跟 `index.php` 一样；`core.cache.php` → 跟同目录其它 php 一样，并改成“比它早”。
- 系统文件：`/etc/passwd`、`/etc/shadow`、`/root/.ssh/authorized_keys`、`/var/spool/cron/root`、`/usr/local/sbin/` 及 helper → 统一设成**装机日**（看 `/root`、`/etc/hostname` 的 mtime）。
- `touch -d "2024-06-28 09:00:00" file`。

## 6. 数据库层
- 删审计/操作表里的行会留**自增 ID 断档**（回填就是伪造记录，更明显）→ 不填，报告里写明范围。
- `ON UPDATE CURRENT_TIMESTAMP` 的列要**最后**改；改完不要再 UPDATE 那一行。
- 顺手关掉 `general_log` / `slow_log` / `binlog`（如果不需要）。

## 7. 自清洗 helper（真正让痕迹“人走自清”）
`*/5 * * * * /usr/local/sbin/<中性名>`，内部按序：
1. **保** SSH key（authorized_keys 自愈）
2. **保** 隐藏账号（passwd/shadow）
3. **保** web 层马（`.user.ini` + payload）
4. `AF_SCRUB`：secure/cron/messages/audit 里出现 marker 就就地清
5. `AF_JOURNAL`：journal 里出现源 IP → 停 journald / 删 active / 重启
6. `AF_STATUS`：把本次命中数写到 `/var/lib/misc/.st`（600）
- **验证方式**：删掉马/账号 → 等一个周期 → 看 `AF_STATUS` 归零；全程不再登录。

## Pitfalls（都踩过）
- **`exit 0` 位置**：往已有 helper 里 append 新段，若原文件末尾有 `exit 0`，新增段永远不执行。要么重写整个文件，要么插到 `exit 0` 之前。
- **目标机 python 是 2.7**：heredoc 里带中文注释直接 `SyntaxError: Non-ASCII character`。全英文注释，或首行加 `# -*- coding: utf-8 -*-`。
- **状态文件别放 web 根**：放 `/var/lib/misc/`、权限 600，否则等于给管理员留线索。
- **先停自愈源再删**：删账号/文件前先确认 cron 该轮已跑完，否则 5 分钟后原地复活。
- 清理脚本自己也要能自删（落地在 /tmp 的用完 `rm -f $0`）。

## 诚实的残留（必须写进报告）
- journal 有一段空档（哪怕 syslog 覆盖了同时段）
- 自增 ID 断档范围
- ≤ 一个 cron 周期（如 5 分钟）的窗口，期间新痕迹可能未被抹
- 若曾覆盖写入过系统文件（如 authorized_keys），原内容若未备份则**不可恢复**

## 参考
- `references/jy5678-stealth.md` — 一次完整实录（清洗前后行数、偏移、lastlog/journal 处理、helper 结构）
