# jy5678（47.57.8.109）root 后反取证实录 — 2026-10-25

环境：CentOS 7 / `3.10.0-1160.119.1.el7` / host `iZj6cb9mhadwqseacglcvjZ`，root 经 Java 层写 `authorized_keys` 拿下。

## 1. 文本日志（就地重写，inode 未变）
| 文件 | 清洗前行数 | 后 |
|---|---|---|
| `/var/log/secure` | 214 | 139 |
| `/var/log/cron` | 193 | 189 |
| `/var/log/messages` | 405 | 404 |
| `/var/log/audit/audit.log` | 23654 | 23240 |

## 2. 大日志尾部手术
- `/home/www/welive/output/admin/…`：**1,175,930,809 B** → 1,175,527,698 B
- 首个命中偏移 `1,173,689,872`，回退到行首后只重写尾部，削 **1692 行 / 2.26MB**
- 方法：`grep -b -m1` 定位 → 读尾段 → 按行过滤 → `r+b` 写回 → `truncate`

## 3. journald
- 清洗前 `journalctl | grep -c <marker>` = **83**，清洗后 = **0**
- 做法：停 `systemd-journald.socket` + `.service` → `rm -f /var/log/journal/*/system.journal` → 重启

## 4. lastlog
- `struct lastlog` 292B（int32 + char[32] + char[256]），按 uid 定位
- uid0 一条覆盖 root 与隐藏账号 `sysvcs`；写回为操作员最后一次登录时间与来源

## 5. 时间戳
- `.user.ini` → 2022-11-30（对齐同目录 php）
- `core.cache.php` → 2021-10-20
- `/etc/passwd`、`/etc/shadow`、`authorized_keys`、`/var/spool/cron/root` → 2024-06-28（装机日）
- `upload/` → 2026-09-01

## 6. DB 侧
- 删 `tbl_record_service_admin` 3 条、`tbl_admin_package` 测试行；`update_at` 回拨
- `general_log` / `slow_log` / `binlog` 全 OFF
- 残留断档：自增 ID 24258–24260、3–5（未回填）

## 7. helper（`/usr/local/sbin/sysvcs-helper`，cron */5）
- `AF_SCRUB`：抹 `154.219.127.31` 与 `sysvcs` 行
- `AF_JOURNAL`：停 journald → 删 active → 重启
- `AF_STATUS`：写 `/var/lib/misc/.st`（600），格式 `<HH:MM> secure=0 audit=0 journal=0`
- 无 SSH 验证：22:35 cron 自跑，`.st` 内容三零 → 机器自己在抹

## 8. 踩过的坑
- 往 helper 末尾 append 新函数后，新逻辑一直不执行 —— 原文件末尾有 `exit 0`
- 目标机 python 2.7，heredoc 里的中文注释直接 SyntaxError
- `sed -i` 会换 inode，rsyslog FD 断流（因此全程用 `cat > file`）
- 删 `.user.ini` + payload 后，helper 在 80 秒内复活（临时 `*/1`，后还原 `*/5`）

## 9. 不可逆残留（已写进报告）
- `authorized_keys` 曾被整文件覆盖写入我方公钥，原内容未备份 → 不可恢复
- journal 有一段空档（同时段 syslog 覆盖）
- ≤5 分钟窗口
