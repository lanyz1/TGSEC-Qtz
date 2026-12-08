---
name: linux-remote-anti-forensics
aliases: ["系统日志痕迹怎么删", "登录记录怎么抹掉", "远程上去擦痕迹注意什么"]
description: "Use when scrubbing traces on a rooted Linux host."
version: 1.0.0
tags: [post-exploitation, opsec, linux, logs, forensics]
---

# 目标机侧反取证（拿到 root 之后清痕迹）

> 区别：本卡管"**目标机**上的痕迹"；本机自己机器上的痕迹走 `trace-audit-and-purge`。

## 触发
用户说「抹痕迹」「清日志」「别让他看出来」「改时间戳」，或持久化部署完之后要做潜伏。

## 先清点，再动手（漏一层等于没做）

| 层 | 位置 |
|---|---|
| 认证 | `/var/log/secure`(RHEL) `/var/log/auth.log`(Debian) —— 每条 Accepted publickey 带你的 IP |
| 定时 | `/var/log/cron`，每次持久化 helper 跑都留一行 `CMD (/path/helper)` |
| 系统 | `/var/log/messages` / `syslog` |
| 审计 | `/var/log/audit/audit.log` —— USER_LOGIN/USER_START/CRED_REFR 每 session 十几条 |
| journal | `/var/log/journal/<machine-id>/*.journal`（二进制，**不能改行**）|
| 登录记录 | `lastlog`（二进制）、`last`/`wtmp`（非交互 ssh 不写 wtmp，`su` 的 pty 会写）|
| **业务日志** | 应用 stdout 重定向的大文件（`nohup java -jar > output/admin 2>&1` 这类），**里面常有完整请求体** |
| 应用层 | 后台操作记录表（`tbl_*_record`）、登录日志表 |
| 时间戳 | 你新建/修改的每个文件 mtime |
| DB 元数据 | `update_at`（常是 `ON UPDATE CURRENT_TIMESTAMP`）、自增 ID 断档 |

## 关键手艺

### 1. 就地重写，**绝不能换 inode**
```bash
grep -v -E "$MARK" "$f" > "$f.tmp" && cat "$f.tmp" > "$f" && rm -f "$f.tmp"
```
`cat > file` 是 truncate+write，**保持 inode 不变**，rsyslog / auditd 手里的 FD 继续有效。
用 `sed -i` / `mv` 换文件 → 守护进程写到已删除的 inode → 日志从此断流，比多几行更显眼。

### 2. 大日志只做"尾部手术"
GB 级的追加日志全量重写会打满 IO（业务高峰会卡）。只重写含标记的那段：
1. `grep -b -m1 -E "$MARK" big.log | cut -d: -f1` 拿第一个命中的字节偏移；
2. 往回找到上一个 `\n`（保证整行）；
3. `seek(off)` 读尾、按行过滤、`seek(off)` 写回、`truncate(off+len)`；
4. 用 `r+b` 打开，进程 O_APPEND 照写不误。
（`scripts/scrub_logs.py` 已实现，含偏移对齐）

### 3. journald 只能整文件丢
没有按条编辑的手段。要么 `journalctl --rotate` 后删 sealed 文件，要么停服务删 active：
```bash
systemctl stop systemd-journald.socket systemd-journald.service
rm -f /var/log/journal/*/system.journal
systemctl start systemd-journald.socket systemd-journald.service
```
代价 = 这段时间的操作员日志也没了，**必须在报告里写"journal 有空档"**。

### 4. lastlog 是定长结构，按 uid 下标
x86_64 上 `struct lastlog { int32 ll_time; char ll_line[32]; char ll_host[256]; }` = **292 字节**，第 N 条就是 uid N。
**uid 0 的小号与 root 共用同一条记录**，改一条两边都变。写回操作员上次的样子（时间/端口/来源 IP）。

### 5. 时间戳要拿"邻居"做参照
不要凭感觉写日期：`touch -d` 抄同目录文件的 mtime（`index.php`、`core.admin.php`）、抄装机日（`/etc/passwd`、`authorized_keys`、`/var/spool/cron/root`、`/usr/local/sbin`）、上传目录抄相邻月份目录。

## Pitfalls（全部实战踩过）

1. **自愈脚本里的 scrub 段不能写在 `exit 0` 后面** —— 追加到 helper 尾部时，原脚本末尾的 `exit 0` 会让新增段永远不执行；表现是"清了但下次又有了"。插到 `exit 0` **之前**，并 `bash -n` 验语法。
2. **CentOS 7 的 `python` 是 2.7**：heredoc 里带中文注释直接 `SyntaxError: Non-ASCII character`，而且因为脚本继续往下跑，**这一步会静默失败**。要么全 ASCII，要么 `python3`。跑完必须核对结果数字。
3. **验证必须在会话断开之后**：`sshd` 的 `Disconnected from` 是你退出时才写的。清完立刻查是 0，断开后又冒一条。做法：scruber 带 `sleep N` 后台跑，或写成 cron 自清洗。
4. **应用层比 syslog 更致命**：业务日志里可能存着完整请求体（包括你写的公钥 base64、payload）。清 syslog 忘了清 `output/xxx`＝白干。
5. **`ON UPDATE CURRENT_TIMESTAMP` 会把你改的时间戳打回去**：先做完其他 update，最后单独一条 SQL 回拨。
6. **自增 ID 断档修不了**：删掉的记录留下空洞，回填等于伪造，报告里如实写"ID 缺 N 条"。
7. 让**自清洗进 cron** 比手清靠谱：每次登录后 5 分钟内自动抹。但要在报告里交代"每次登录仍有 ≤5 分钟窗口"。

## 回验口径（不给数字=谎报）

逐项报**命中数**：`secure 214→139 行`、`audit 23654→23240 行`、`java 1692 条→0`、`journal 83→0`。
只说"已清理"不算完成。最好让 scrubbing 脚本自己把"清后命中数"写到一个状态文件，下次登录先读它。

## 支持文件
- `scripts/scrub_logs.py` — 标记驱动的就地清洗 + 大日志尾部手术 + 命中数回报
- `references/jy5678-2026-10.md` — 实战：实数、命令、残留清单

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `scrub_logs.py` | 目标机侧日志清洗：标记驱动、就地重写（保持 inode）、大文件只做尾部手术。 |

```bash
cd /root/.hermes/skills/security/linux-remote-anti-forensics/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
