<#
.SYNOPSIS
    verify.ps1 - Windows 持久化自检（只读）：找出"不属于基线"的自启动项

.DESCRIPTION
    verify.sh 的 Windows 对应版。只读，不改任何东西。

    检查落点（对应 PERSISTENCE-WIN-LINUX.md / -WIN-KERNEL.md 的检测点）：
      Run/RunOnce 6 个位置          -> HKCU|HKLM\Software\Microsoft\Windows\CurrentVersion\Run(Once) + WOW6432Node
      Startup 文件夹                -> %APPDATA% / %ProgramData 两个 Startup
      Winlogon                     -> Shell / Userinit（默认 explorer.exe / C:\Windows\system32\userinit.exe,）
      IFEO                         -> Image File Execution Options\*\Debugger（辅助程序出现任何值即高危）
      SilentProcessExit            -> *\MonitorProcess
      计划任务                      -> 动作路径落在用户可写目录 / Hidden 且不在 Windows|Program Files 下 / 隐藏执行特征
      服务                          -> ImagePath 落在用户可写目录 / exe 路径含空格未加引号 / ServiceDll 在 System32 外
      WMI 事件订阅                  -> root\subscription 的 3 类对象（CommandLineEventConsumer 一律列出核对）

    判定四类：新增（不在基线）/ 被改 / 路径可疑（用户可写目录）/ 隐藏执行特征
    退出码：0 = 未命中；3 = 有需要人工核对的项（可接 CI）

.PARAMETER Days
    "最近修改"窗口（对 Startup 文件有效），默认 7 天

.PARAMETER All
    全量列出（不只列可疑项）

.PARAMETER SaveBaseline
    把当前落点清单存成 JSON 基线

.PARAMETER Baseline
    与基线 JSON 比对，只报"不在基线里"的项

.EXAMPLE
    .\verify.ps1
    .\verify.ps1 -All
    .\verify.ps1 -SaveBaseline baseline.json
    .\verify.ps1 -Baseline baseline.json
#>

[CmdletBinding()]
param(
    [int]$Days = 7,
    [switch]$All,
    [string]$SaveBaseline,
    [string]$Baseline,
    [Alias('h')]
    [switch]$Help,

    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$Rest
)

$ErrorActionPreference = 'Continue'

try { if ([Console]::IsOutputRedirected) { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false } } catch { }

function Write-Step { param([string]$m) Write-Host "[*] $m" -ForegroundColor Cyan }
function Write-Hit  { param([string]$m) Write-Host "  [HIT] $m" -ForegroundColor Red }
function Write-Info { param([string]$m) Write-Host "  $m" }
function Write-Ok   { param([string]$m) Write-Host "  [OK ] $m" -ForegroundColor Green }
function Write-Warn { param([string]$m) Write-Host "  [!!] $m" -ForegroundColor Yellow }

function Show-Help {
    Write-Host @'
verify.ps1 — Windows 持久化自检（只读）

用法:
  .\verify.ps1 [-Days 7] [-All] [-SaveBaseline baseline.json] [-Baseline baseline.json] [-h|--help]

  -Days N               "最近修改"窗口，默认 7 天
  -All                  全量列出
  -SaveBaseline <file>  存基线 JSON
  -Baseline <file>      与基线比对，只报不在基线里的项

退出码: 0 = 未命中；3 = 有需要人工核对的项

检查: Run(6 位置) / Startup 文件夹 / Winlogon / IFEO / SilentProcessExit /
      计划任务 / 服务 ImagePath+ServiceDll / WMI 事件订阅
'@
}

if ($Help -or ($Rest -contains '--help') -or ($Rest -contains '/?')) { Show-Help; return }

$script:Findings = New-Object System.Collections.ArrayList
$script:Items    = New-Object System.Collections.ArrayList
$script:IsAdmin  = $false
try {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    $pr = New-Object Security.Principal.WindowsPrincipal($id)
    $script:IsAdmin = $pr.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
} catch { }

function Add-Item {
    param(
        [string]$Source,
        [string]$Key,
        [string]$Value,
        [string]$Note = '',
        [switch]$Suspicious
    )
    $null = $script:Items.Add([pscustomobject]@{ Source = $Source; Key = $Key; Value = $Value; Note = $Note })
    if ($Suspicious) {
        $line = '[' + $Source + '] ' + $Key + ' = ' + $Value
        if ($Note) { $line += '  <- ' + $Note }
        $null = $script:Findings.Add($line)
        Write-Hit $line
    } elseif ($All) {
        Write-Info ($Source + '  ' + $Key + ' = ' + $Value)
    }
}

# 用户可写/不常见落地目录。$Mode: user(默认, Run/Startup) | service | task
function Test-SuspectPath {
    param([string]$p, [string]$Mode = 'user')
    if ([string]::IsNullOrWhiteSpace($p)) { return $false }
    $low = $p.ToLower()
    $common = @('\temp\', '\downloads\', '\users\public\', '\perflogs\', '\windows\tasks\', '\$recycle.bin', '\windows\debug\')
    foreach ($b in $common) { if ($low.Contains($b)) { return $true } }
    if ($low -match '^[a-z]:\\.*\\users\\[^\\]+\\appdata\\') {
        # AppData 下的自启动：用户级 Run 属正常位置，服务/任务则不正常
        if ($Mode -ne 'user') { return $true }
        if ($low.Contains('\appdata\local\temp\')) { return $true }
    }
    if ($low.Contains('\programdata\')) {
        # 服务/任务里 ProgramData 也可能是 Defender 之类正常组件，交由调用方结合 Hidden/签名判断
        if ($Mode -eq 'user') { return $true }
        return $false
    }
    return $false
}

# 隐藏执行特征：命中即高置信（正常软件极少出现这些串）
function Test-HiddenExec {
    param([string]$v)
    if ([string]::IsNullOrWhiteSpace($v)) { return $false }
    $low = $v.ToLower()
    $pat = @(
        'powershell -w hidden','powershell -windowstyle hidden','-nop -w hidden','-nop -windowstyle hidden',
        'iex(','iex (','invoke-expression','downloadstring','downloadfile','frombase64string','-encodedcommand','-enc ',
        'certutil -urlcache','certutil -decode','bitsadmin /transfer','mshta http','mshta vbscript',
        'regsvr32 /s /u /i:http','wmic process call create','/dev/tcp/','bash -i >&'
    )
    foreach ($x in $pat) { if ($low.Contains($x)) { return $true } }
    if ($low -match 'https?://') { return $true }
    if ($low -match '\\appdata\\roaming\\[^\\]+\.(ps1|vbs|js|hta|bat|cmd)$') { return $true }
    return $false
}

# 解释器代理（只在 Run/Startup/Winlogon 语境算可疑；任务/服务里 rundll32 是常态）
function Test-InterpreterProxy {
    param([string]$v)
    if ([string]::IsNullOrWhiteSpace($v)) { return $false }
    $low = $v.ToLower()
    foreach ($x in @('mshta','rundll32','regsvr32','certutil','bitsadmin','wscript','cscript')) {
        if ($low.Contains($x)) { return $true }
    }
    return $false
}

# 未加引号的服务路径：只看 exe 部分是否含空格（svchost -k xxx 是正常写法）
function Test-UnquotedExePath {
    param([string]$p)
    if ([string]::IsNullOrWhiteSpace($p)) { return $false }
    if ($p.StartsWith('"')) { return $false }
    $exe = $p
    if ($p -match '^(.+?\.exe)(\s|$)') { $exe = $matches[1] }
    return ($exe -match '\s')
}

Write-Host ('== verify.ps1 ==  days=' + $Days + '  admin=' + $script:IsAdmin + '  ' + $(if ($Baseline) { 'mode=baseline:' + $Baseline } else { 'mode=自检' })) -ForegroundColor Cyan

# ---------------------------------------------------------------- Run / RunOnce
Write-Step 'Run / RunOnce（6 个位置）'
$runKeys = @(
    'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run',
    'HKCU:\Software\Microsoft\Windows\CurrentVersion\RunOnce',
    'HKLM:\Software\Microsoft\Windows\CurrentVersion\Run',
    'HKLM:\Software\Microsoft\Windows\CurrentVersion\RunOnce',
    'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run',
    'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\RunOnce'
)
$nRun = 0
foreach ($k in $runKeys) {
    try {
        $p = Get-ItemProperty -Path $k -ErrorAction Stop
        foreach ($prop in $p.PSObject.Properties) {
            if ($prop.Name -like 'PS*') { continue }
            $nRun++
            $v = [string]$prop.Value
            $note = ''
            $bad = $false
            if (Test-HiddenExec $v)             { $bad = $true; $note = '隐藏执行特征（编码/下载/隐藏窗口）' }
            elseif (Test-SuspectPath $v 'user') { $bad = $true; $note = '用户可写目录（Temp/Public/ProgramData）' }
            elseif (Test-InterpreterProxy $v)   { $bad = $true; $note = '经解释器代理（rundll32/mshta/regsvr32 等）' }
            Add-Item 'Run' ($k + ' :: ' + $prop.Name) $v $note -Suspicious:$bad
        }
    } catch { Write-Warn ($k + ' 不可读') }
}
if ($nRun -eq 0) { Write-Ok 'Run 系全空' } else { Write-Info ('共 ' + $nRun + ' 项（只列可疑，-All 看全量）') }

# ---------------------------------------------------------------- Startup 文件夹
Write-Step 'Startup 文件夹'
$startups = @(
    (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Startup'),
    (Join-Path $env:ProgramData 'Microsoft\Windows\Start Menu\Programs\Startup')
)
$nSt = 0
foreach ($d in $startups) {
    if (-not (Test-Path $d)) { continue }
    foreach ($f in (Get-ChildItem -Path $d -Force -ErrorAction SilentlyContinue)) {
        if ($f.Name -eq 'desktop.ini') { continue }
        $nSt++
        $bad  = $false
        $note = 'mtime=' + $f.LastWriteTime.ToString('s')
        if ($f.Extension -notin @('.lnk','.url')) { $bad = $true; $note += '  非 lnk/url（直接丢可执行）' }
        if (((Get-Date) - $f.LastWriteTime).TotalDays -le $Days) { $bad = $true; $note += '  最近被投放' }
        Add-Item 'Startup' $f.Name $f.FullName $note -Suspicious:$bad
        if ($f.Extension -eq '.lnk') {
            try {
                $sh  = New-Object -ComObject WScript.Shell
                $lnk = $sh.CreateShortcut($f.FullName)
                $t   = [string]$lnk.TargetPath
                $arg = [string]$lnk.Arguments
                if ($t -match '(?i)cmd\.exe|powershell\.exe|rundll32\.exe|mshta\.exe|wscript\.exe' -and $arg) {
                    Add-Item 'Startup.lnk' $f.Name ($t + ' ' + $arg) 'lnk 指向解释器且带参数' -Suspicious:$true
                } elseif ((Test-SuspectPath $t 'user') -or (Test-HiddenExec ($t + ' ' + $arg))) {
                    Add-Item 'Startup.lnk' $f.Name ($t + ' ' + $arg) '目标路径/参数可疑' -Suspicious:$true
                }
            } catch { }
        }
        if ($f.Extension -eq '.url') {
            try {
                $txt = Get-Content -Path $f.FullName -Raw -ErrorAction Stop
                if ($txt -match '(?i)URL=' -and $txt -notmatch '(?i)URL=file:') {
                    Add-Item 'Startup.url' $f.Name (($txt -replace '\s+',' ')) 'url 指向远程地址' -Suspicious:$true
                }
            } catch { }
        }
    }
}
if ($nSt -eq 0) { Write-Ok '两个 Startup 目录都是空的' }

# ---------------------------------------------------------------- Winlogon
Write-Step 'Winlogon（Shell / Userinit）'
$wl = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon'
foreach ($vn in @('Shell','Userinit')) {
    try {
        $v = [string](Get-ItemProperty -Path $wl -Name $vn -ErrorAction Stop).$vn
        $def = 'explorer.exe'
        if ($vn -eq 'Userinit') { $def = 'C:\Windows\system32\userinit.exe,' }
        $bad = ($v -ne $def) -and ($v -ne '')
        Add-Item 'Winlogon' $vn $v $(if ($bad) { '与默认值不同（默认 ' + $def + '）' } else { '' }) -Suspicious:$bad
    } catch { Write-Warn ($vn + ' 不可读（需管理员）') }
}

# ---------------------------------------------------------------- IFEO / SilentProcessExit
Write-Step 'IFEO / SilentProcessExit'
$ifeoRoot = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options'
$speRoot  = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\SilentProcessExit'
$helpers  = @('sethc.exe','utilman.exe','osk.exe','Magnify.exe','Narrator.exe','AtBroker.exe','DisplaySwitch.exe')
$nIfeo = 0
if (Test-Path $ifeoRoot) {
    foreach ($sub in (Get-ChildItem -Path $ifeoRoot -ErrorAction SilentlyContinue)) {
        $d = $null
        try { $d = (Get-ItemProperty -Path $sub.PSPath -Name Debugger -ErrorAction Stop).Debugger } catch { }
        if ($d) {
            $nIfeo++
            $isHelper = ($helpers -contains $sub.PSChildName)
            Add-Item 'IFEO' $sub.PSChildName ([string]$d) $(if ($isHelper) { '系统辅助程序不该有 Debugger —— 登录界面后门' } else { 'Debugger 劫持' }) -Suspicious:$true
        }
        $g = $null
        try { $g = (Get-ItemProperty -Path $sub.PSPath -Name GlobalFlag -ErrorAction Stop).GlobalFlag } catch { }
        if ($null -ne $g) { Add-Item 'IFEO.GlobalFlag' $sub.PSChildName ([string]$g) '静默退出/隐藏 EDR 用' -Suspicious:$true }
    }
}
if ($nIfeo -eq 0) { Write-Ok 'IFEO 下无 Debugger 值' }
if (Test-Path $speRoot) {
    foreach ($sub in (Get-ChildItem -Path $speRoot -ErrorAction SilentlyContinue)) {
        $m = $null
        try { $m = (Get-ItemProperty -Path $sub.PSPath -Name MonitorProcess -ErrorAction Stop).MonitorProcess } catch { }
        if ($m) { Add-Item 'SilentProcessExit' $sub.PSChildName ([string]$m) '进程退出即拉起 MonitorProcess' -Suspicious:$true }
    }
}

# ---------------------------------------------------------------- 计划任务
Write-Step '计划任务'
try {
    $tasks = & schtasks.exe /query /fo csv /nh 2>$null
    $nT = @($tasks | Where-Object { $_ -match '\S' }).Count
    Write-Info ('任务条目 ' + $nT + ' 行')
} catch { Write-Warn 'schtasks 不可用' }
try {
    $st = Get-ScheduledTask -ErrorAction Stop
    foreach ($t in $st) {
        $acts = @($t.Actions | Where-Object { $_.Execute })
        $isMs = ($t.TaskPath -like '\Microsoft\Windows\*')
        foreach ($a in $acts) {
            $x    = [string]$a.Execute
            $full = ($x + ' ' + [string]$a.Arguments).Trim()
            $bad  = $false
            $note = ''
            if (Test-HiddenExec $full)          { $bad = $true; $note = '隐藏执行特征' }
            elseif (Test-SuspectPath $x 'task') { $bad = $true; $note = '动作落在用户可写目录' }
            elseif ($t.Settings.Hidden -and -not $isMs -and (($x.Trim('"')) -notmatch '(?i)^[a-z]:\\(windows|program files)')) {
                $bad = $true; $note = 'Hidden 且不在 Windows/Program Files 下'
            }
            Add-Item 'Task' ($t.TaskPath + $t.TaskName) $full $note -Suspicious:$bad
        }
        if ($acts.Count -eq 0 -and -not $isMs) {
            $kinds = ($t.Actions | ForEach-Object { $_.CimClass.CimClassName }) -join ','
            if ($kinds -match 'ComHandler') {
                Add-Item 'Task.COM' ($t.TaskPath + $t.TaskName) $kinds 'ComHandler 动作（任务里没有命令行可看，非 Microsoft 命名空间）' -Suspicious:$true
            }
        }
    }
} catch { Write-Warn 'Get-ScheduledTask 不可用（Server 2008/2012 需外部工具）' }

# ---------------------------------------------------------------- 服务
Write-Step '服务（ImagePath / ServiceDll）'
try {
    $svcs = Get-CimInstance Win32_Service -ErrorAction Stop
    $nSvc = 0
    foreach ($s in $svcs) {
        $ip = [string]$s.PathName
        if ([string]::IsNullOrWhiteSpace($ip)) { continue }
        $nSvc++
        $note = ''
        $bad  = $false
        if (Test-UnquotedExePath $ip)       { $bad = $true; $note = 'exe 路径含空格但未加引号（unquoted service path）' }
        if (Test-HiddenExec $ip)            { $bad = $true; $note += ' 隐藏执行特征' }
        if (Test-SuspectPath $ip 'service') { $bad = $true; $note += ' 用户可写目录' }
        Add-Item 'Service' ($s.Name + ' (' + $s.StartMode + ')') $ip ($note.Trim()) -Suspicious:$bad
    }
    Write-Info ('共 ' + $nSvc + ' 个服务（只列可疑，-All 看全量）')
} catch { Write-Warn 'Win32_Service 不可用' }
try {
    $svcRoot = 'HKLM:\SYSTEM\CurrentControlSet\Services'
    foreach ($k in (Get-ChildItem -Path $svcRoot -ErrorAction SilentlyContinue)) {
        $dll = $null
        try { $dll = (Get-ItemProperty -Path (Join-Path $k.PSPath 'Parameters') -Name ServiceDll -ErrorAction Stop).ServiceDll } catch { }
        if ($dll -and ($dll -notmatch '(?i)\\System32\\')) {
            Add-Item 'ServiceDll' $k.PSChildName ([string]$dll) 'ServiceDll 在 System32 外 —— svchost 寄生' -Suspicious:$true
        }
    }
} catch { Write-Warn 'ServiceDll 枚举失败（需管理员）' }

# ---------------------------------------------------------------- WMI 事件订阅
Write-Step 'WMI 事件订阅（root/subscription）'
foreach ($cls in @('__EventFilter','CommandLineEventConsumer','ActiveScriptEventConsumer','__FilterToConsumerBinding')) {
    try {
        $objs = @(Get-WmiObject -Namespace 'root/subscription' -Class $cls -ErrorAction Stop)
        if ($objs.Count -eq 0 -and $All) { Write-Info ($cls + ' 空') }
        foreach ($o in $objs) {
            $name = [string]$o.Name
            $val  = ''
            if ($cls -eq 'CommandLineEventConsumer')      { $val = [string]$o.CommandLineTemplate }
            elseif ($cls -eq '__EventFilter')             { $val = [string]$o.Query }
            elseif ($cls -eq '__FilterToConsumerBinding') { $val = ([string]$o.Filter + ' -> ' + [string]$o.Consumer) }
            $bad = ($cls -eq 'CommandLineEventConsumer')
            Add-Item ('WMI.' + $cls) $name $val $(if ($bad) { '任意 CommandLineEventConsumer 都要人工核对' } else { '' }) -Suspicious:$bad
        }
    } catch { Write-Warn ($cls + ' 不可读（需管理员）') }
}

# ---------------------------------------------------------------- 基线比对
Write-Step '基线'
if ($SaveBaseline) {
    $script:Items | ConvertTo-Json -Depth 4 | Set-Content -Path $SaveBaseline -Encoding UTF8
    Write-Ok ('已写入基线 ' + $SaveBaseline + '（' + $script:Items.Count + ' 条）')
} elseif ($Baseline) {
    if (Test-Path $Baseline) {
        $baseItems = Get-Content -Path $Baseline -Raw | ConvertFrom-Json
        $baseKeys = @{}
        foreach ($b in @($baseItems)) { $baseKeys[($b.Source + '|' + $b.Key + '|' + $b.Value)] = $true }
        $add = @()
        foreach ($i in $script:Items) {
            $kk = $i.Source + '|' + $i.Key + '|' + $i.Value
            if (-not $baseKeys.ContainsKey($kk)) { $add += $kk }
        }
        if ($add.Count -eq 0) { Write-Ok '无非基线新增项' }
        else { foreach ($a in $add) { Write-Hit ('不在基线：' + $a); $null = $script:Findings.Add('[baseline] ' + $a) } }
    } else {
        Write-Warn ('基线文件不存在：' + $Baseline + '（先跑 -SaveBaseline）')
    }
} else {
    Write-Info '未指定 -SaveBaseline / -Baseline：本次只做启发式判断（路径可疑 / 隐藏执行特征 / IFEO / WMI）'
}

Write-Host '== 汇总 ==' -ForegroundColor Cyan
Write-Host ('  findings=' + $script:Findings.Count)
if ($script:Findings.Count -gt 0) {
    Write-Host ('  结论：' + $script:Findings.Count + ' 处需要人工核对') -ForegroundColor Yellow
    Write-Host '  交叉验证：Get-AuthenticodeSignature <ImagePath>；4688/Sysmon 1 看 services.exe / explorer.exe 父子链；Sysmon 12/13 翻历史 TargetObject。'
    exit 3
}
Write-Host '  结论：未命中启发式规则。RunOnce 跑完自删、WMI 订阅在常规视图不可见、IFEO 按需触发无常驻进程 —— 基线比对 + 事件日志回溯两条腿都要走。'
exit 0
