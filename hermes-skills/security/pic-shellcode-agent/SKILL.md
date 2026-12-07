---
name: pic-shellcode-agent
aliases: ["位置无关的马怎么写", "shellcode免杀怎么搞", "间接syscall绕edr", "sleepmask睡眠混淆"]
description: Use when 做 PIC shellcode C2/免杀：位置无关约束、FNV-1a 解析、间接 syscall、sleep mask、栈伪造(Draugr)、Crystal Palace。
---

# PIC Shellcode Agent 工程（Starburst 蒸馏）

Starburst 是 Mythic 的 PIC payload：单段 shellcode 跑完全部 C2 功能（86 命令），无 PE、无 IAT、无字符串。本卡抽的是**可迁移到任何 C2 实现**的工程约束与对抗细节。库内 `mythic-c2` 讲框架用法，本卡讲 payload 内部怎么活下来。

## 0. 三种落地形态怎么选

| 形态 | 内存特征 | 什么时候用 |
|---|---|---|
| PIC shellcode（裸） | `VirtualAlloc` RX，无模块背书 → **最容易被打** | 只做一次性执行（execute_pic/BOF） |
| PIC + Crystal Palace UDRL | 覆盖到合法 DLL 的 `.text`，模块背书正常 | **默认选这个**，生产部署 |
| 反射 DLL / EXE | 有 PE 头，可被内存扫描识别 | 需要完整 PE 功能且能落文件时 |
| Linux ELF BOF（blacksandbeacon 式） | 纯 C，无 Go/Rust runtime，beacon 把 PIC ELF 对象拉到内存执行 | Linux 目标；BOF 套件 `whoami/userenum/suid_enum/cat/is_sudo`，拉取式 C2 |

## 1. PIC 硬约束（写代码前先记住）

最终产物**只有 `.text`**，没有 `.data` / `.bss` / `.rodata`：

- 文件作用域 `static` 变量 → 全部禁止。可变状态只能放**栈上的 instance struct** 或堆。
- 字符串字面量 → 禁止。要么编译期 `symbol<'h','t','t','p'>()` 模板，要么逐字符比较。
- 函数指针 → 运行期解析，不能链接期绑定（没有重定位表）。
- 全局常量表 → 编译进 `.text` 当只读数据可以，但**不能有可写段**。
- Debug 构建 60–70KB、Release ~44KB；debug 版本带 `DbgPrint` 格式串，**等于把内部函数名和协议细节写在内存里**，只在隔离环境用。

## 2. 初始化链：PEB → EAT → FNV-1a

不用 `GetProcAddress`，不留 IAT：

```
PEB (gs:[0x60]) → Ldr → InMemoryOrderModuleList
  → 遍历模块，对 BaseDllName 做 FNV-1a 比对（ntdll/kernel32/kernelbase/advapi32...）
  → 命中模块后遍历其 Export Address Table
  → 对每个导出名做 FNV-1a，与编译期常量比对
  → 函数指针存进 instance struct 的模块子结构
```

**为什么这么做**：静态导入表是扫描第一站；`GetProcAddress` 字符串是第二站；哈希解析两样都没有。FNV-1a 32 位足够，碰撞在这些名字空间里可忽略，且编译期就能算出常量。

## 3. 间接 syscall（绕过用户态 hook）

```
运行时: 遍历 ntdll 导出表拿 SSN（syscall number，不硬编码，跨 Windows 版本安全）
执行:   在 ntdll .text 里找 `syscall; ret` gadget（trampoline）
        跳过去执行 → 返回地址落在 ntdll 内存里，不在 shellcode 区
```

效果：agent 内存里**没有 `syscall` 指令**，调用栈看起来从 ntdll 发起，SSN 不写死。

已知限制（必须知道，不然会踩）：
- 表只覆盖 16 项核心 `Nt*`；超出范围的调用退回普通 API。
- 只解析 `Nt` 前缀导出，跳过 ntdll 内部 helper。
- 如果 ntdll `.text` 被 EDR 全量 inline hook（每个 stub 都改），SSN 提取会失败 → 要有 fallback（HellsGate/HalosGate 从相邻 stub 推 SSN，或 FreshyCalls 排序法）。

## 4. Sleep mask（睡眠期藏数据）

每轮 sleep 前用 RC4（key 由 `BCryptGenRandom` 现生成）掩码：

| 模式 | 掩什么 | 代价 / 检测面 |
|---|---|---|
| `default` | AES 会话密钥 32B + Callback UUID 36B + Payload UUID 36B ≈ 104B | 最轻，挡不住全镜像 YARA |
| `full_image` | 整个 shellcode 镜像 XOR，`VirtualProtect` RW↔RX 翻转 | **每次 sleep 产生 VirtualProtect ETW 事件** |
| `heap` | `HeapWalk` 遍历所有 `PROCESS_HEAP_ENTRY_BUSY` 块 + 敏感字段 | `HeapWalk` 对多数进程是异常 API 模式；跳过 <16B 块 |
| `custom` | 自己写 `MASK_CUSTOM` | — |

坑：RC4 key 自己（16B）留在 instance struct 里不被掩；instance 元数据（sleep 间隔、jitter、模块句柄）不掩。Ekko/Zilean 那套 timer-queue ROP 掩码要改 beacon 主循环。

## 5. 栈伪造（Draugr）—— sleep 时最容易被抓的点

`NtDelayExecution` 睡眠时，线程栈上如果返回地址指向无背书内存 → 直接判定。Draugr 在 sleep 前造一条假栈：

| Profile | 伪造链 | 适用 |
|---|---|---|
| `thread` | `BaseThreadInitThunk` → `RtlUserThreadStart` | 普通线程 |
| `worker` | `TppWorkerThread` → `RtlUserThreadStart` | 线程池（更常见） |
| `custom` | 自己定义最多 10 帧 | 匹配被覆盖 DLL 的线程形态 |

实现要点：
- 解析 `RUNTIME_FUNCTION` + `UNWIND_INFO` 算每帧精确栈大小（不猜）。
- 初始化时预计算所有帧的返回地址与栈大小（比每次调用现算快）。
- 扫 `KernelBase.dll` `.text` 找 `JMP [RBX]` gadget 当 ROP trampoline。
- ASM stub 循环建帧，无硬编码帧数上限。

算偏移工具（作者自带）：
```bash
getFunctionOffset.exe ntdll.dll TpReleasePool 0x402
getFunctionOffset.exe kernel32.dll BaseThreadInitThunk 0x14
getFunctionOffset.exe ntdll.dll RtlUserThreadStart 0x21
```
限制：只在 sleep（`NtDelayExecution`）期间生效，活跃执行期的 API 调用不伪造；profile 编译期选定，运行期改不了；用 `UWOP_SET_FPREG` 的帧，RBP 链还没完全伪造。

## 6. Arsenal Kit：三个可换模块

| 模块 | 选项 | 干什么 |
|---|---|---|
| `injection_technique` | `crt` / `apc` / `section` / `custom` | 控制 `shinject`/`migrate` 怎么送 shellcode |
| `sleep_mask` | `default` / `full_image` / `heap` / `custom` | 见上 |
| `spoof_profile` | `thread` / `worker` / `custom` | 见上 |

选型对照（来自作者 detection_surface）：
- 想消 `VirtualAllocEx`/`WriteProcessMemory` 遥测 → 换 `section`（`NtMapViewOfSection` + `CreateRemoteThread`）。
- 想消 `CreateRemoteThread` 事件 → 换 `apc`（Early Bird：挂起线程 + `QueueUserAPC`，但跨进程 APC 有 EDR 盯）。
- 生产部署 → Crystal Palace 覆盖合法模块 + 自定义 spoof profile 匹配该模块的线程样貌（参考机上用 Process Hacker 看真栈）。

## 7. 检测面反查表（选战术时先看这张）

| 触发源 | 事件 | 谁触发 | 对策 |
|---|---|---|---|
| Sysmon 1 / 4688 | 进程创建 | `shell`、`execute_assembly` | 尽量 in-process（BOF/PIC），少 spawn |
| Sysmon 8 | CreateRemoteThread | `shinject`/`migrate`（crt/section） | 换 apc 或 in-process |
| Sysmon 10 | Process access | 所有注入（OpenProcess） | 降权限/换 target |
| Sysmon 3 | 网络连接 | `rpfwd` 监听、socks 外连 | 别在敏感段开 |
| Sysmon 17/18 | 命名管道 | `link`（SMB），DACL 是 Everyone 全权 | 改 DACL 或用别的 pivot |
| 7045 / 7040 | 服务安装/改配置 | `jump_psexec` / `jump_scshell` | 换 wmiexec |
| WMI Activity | WMI 操作 | `jump_wmiexec` | — |
| AMSI | 程序集扫描 | `execute_assembly`（加载 CLR） | 本 payload **无内置 AMSI bypass**，要自己先打 |
| ETW | VirtualProtect | `full_image` sleep mask | 换 default/heap |
| 行为 | sleep 归零 + 连续 HTTP | `socks` 代理期 | 代理期单独算 OPSEC |
| 行为 | `GetAsyncKeyState` 紧循环阻塞 beacon | `keylog` | 限时抓 |

## 8. 传输与命令面

6 种传输：HTTP / HTTPX（Malleable profile + transform：netbios、xor、prepend/append）/ GitHub Issues / MS Teams / SMB / TCP。
86 个命令里，对「拿到就干活」最有用的：
`execute_pic`（内存跑 PIC）、`execute_coff` / `execute_bofpe`（BOF，含 PE 版）、`execute_assembly`（.NET）、`shinject`、`migrate`、`spawnto`（指定父进程）、`ppid_spoof`、`steal_token` / `make_token` / `token_store`、`hashdump` / `lsass_dump`、`persist_run` / `persist_schtask` / `persist_service`、`jump_psexec` / `jump_wmiexec` / `jump_dcomexec` / `jump_scshell`、`socks` / `rpfwd` / `ssh` / `browserpivot`、`keylog`、`timestomp`、`rev2self`。

## 9. 一句话链

`Crystal Palace 覆盖合法 DLL → FNV-1a 全动态解析 → 间接 syscall 走 ntdll trampoline → sleep mask(heap) + Draugr(worker) → HTTPX + 40% jitter → 命令尽量 in-process`

---
来源：Whispergate/Starburst 2026-10（opsec/evasion.md 158 行 + detection_surface.md 80 行 + agent_code 80K 行）。
