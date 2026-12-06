---
name: shellcode-verify-and-multiarch
aliases: ["马生成完先跑一遍验证", "无坏字节的载荷怎么出", "ARM上跑不起来怎么办", "QEMU里不落地先试跑"]
description: Use when 载荷要先自证：多架构无坏字节生成(x86/ARM/MIPS)、模拟执行不落地验证、QEMU 仿真跑。
---

# 载荷工程：写 → 验 → 跑

拿到一个 shellcode，直接往目标上丢是最蠢的。三个必查项：**架构对不对、坏字节有没有、执行环境假设成不成立**。这卡给三段工具链，全离线、不执行真实载荷。

## 0. 三段流程

```
生成（多架构 + 无坏字节） → 模拟（逐指令，不真跑） → 仿真跑（QEMU 用户态，隔离）
        ↑ 字符集约束              ↑ 抓指令级错误           ↑ 抓系统调用/ABI 错误
```

## 1. 生成：多架构 + 坏字节规避

### x86/x64
```bash
# execve("/bin/sh") 无空字节，NASM 手写
nasm -f elf64 sh.nasm -o sh.o && ld -o sh sh.o
objcopy -O binary -j .text sh sh.bin
# 检查坏字节
xxd -p sh.bin | tr -d '\n' | grep -o '00' | wc -l    # 应为 0
```

### ARM / MIPS（嵌入式、路由器、IoT）
Julian-iot/shellcode-generator：支持 `mips little` / `mips big` / `arm little` / `arm big`（默认 BE8，`-be32` 切 BE32）。

```bash
python3 main.py mips -e little -c "echo 00000" -x -v          # 生成 + 验证
python3 main.py mips -e little -c "echo 111111" -short -v     # 短编码
python3 main.py mips -e little -c "echo 1111" -v -rp f32 -12 -20   # 指定寄存器偏移
```

关键点：**ARM/MIPS 的坏字节不是只有 `\x00`**。`strcpy` 截断 `\x00`，但协议解析还会过滤 `\x0a`/`\x0d`（换行）、`\x20`（空格）、`\x25`（%）、`\x26`（&）等。生成器要按**目标过滤字符集**重排指令/选等价编码，不是只去零字节。

坏字节规避的通用手法：
- 指令等价替换（`mov r0,#0` ↔ `eor r0,r0,r0`）
- 立即数分段构造（大常数用 `movw/movt` 或多次移位加）
- 编码空间探测（先确认目标真的过滤哪些字节，别猜）
- 用 `-v` 让生成器自检字符集

## 2. 模拟：不执行、逐指令验证（shellterpreter）

C++ Windows shellcode 解释器：把 raw shellcode 读进**单个 `PAGE_READWRITE` 分配**（镜像+栈同一块），逐条模拟指令，**永不改成 RX/RWX**。

强不变量（这是它的价值）：
- shellcode 内存**从不 executable**：一次 RW 分配，之后保护属性不改
- 进程启动后**不新增任何可执行页**：运行前后快照所有 committed executable regions，有任何差异就 fail
- 所有 OS 面服务（fake PEB/TEB、模块环境、WinAPI 替身、syscall/ROP 路径）都编译进二进制
- 未知指令 **fail closed**，返回保留诊断码

契约（写 shellcode 时就要满足）：
- 位置无关 raw binary，offset 0 开始执行
- 第一条指令执行时栈上有返回地址，模拟到 ret 回该地址结束
- 返回 RAX（x64）/EAX（x86）低 32 位 = 进程退出码
- 带 `MZ`/`PE` 头只用于架构识别；没有就显式 `--x86` / `--x64`

```bat
msbuild shellterpreter.sln /p:Configuration=Release /p:Platform=x64
Win_x64\shellterpreter.exe payload.bin
echo %ERRORLEVEL%        # 低 32 位返回值
```

**为什么用模拟而不是真跑**：真跑要背「万一这样本是勒索/外联」的锅；模拟能抓到「指令用错寄存器/栈不平衡/调了不存在的 API」这类问题，且不产生任何真实副作用。

## 3. 跑：QEMU 用户态仿真（ARM/MIPS）

```bash
sudo apt install qemu-user qemu-user-static
qemu-mips -L /usr/mips-linux-gnu/ ./payload_mips_be
qemu-arm  -L /usr/arm-linux-gnueabihf/ ./payload_arm
qemu-arm -cpu cortex-a15 ./payload_be8        # BE8 需要指定 CPU
```

坑：
- `-L` 指 sysroot，缺了会报 `Could not open '/lib/ld.so.1'`
- 大端 MIPS 要 `qemu-mips`（不是 `qemu-mipsel`），ARM BE8 与 BE32 指令序不同，跑错直接 illegal instruction
- 静态链接最省事；动态链接要整套 sysroot
- QEMU 用户态不模拟内核，`syscall` 只到宿主内核允许的那部分

## 4. 工具对照

| 工具 | 用途 | 平台 |
|---|---|---|
| nasm + objcopy | x86/x64 裸 shellcode | 全平台 |
| Julian-iot/shellcode-generator | ARM/MIPS 无坏字节，BE/LE、BE8/BE32 | Linux（下载 bootlin 工具链） |
| mon231/shellterpreter | Windows shellcode 逐指令模拟验证 | Windows（VS2022 构建） |
| QEMU user | ARM/MIPS 真实执行验证 | Linux |

## 5. 坑清单

- **指纹先于生成**：目标 CPU 架构、字节序、libc、可用指令集（ARMv7 有没有 thumb2）搞错，生成再漂亮也跑不起来。
- **坏字节要实测**：用目标同样的解析函数（`strcpy`/`sscanf`/URL decode）在本地跑一遍，别只看 `\x00`。
- **模拟器不是真机**：shellterpreter 只模拟 Windows 用户态；QEMU 用户态不模拟内核结构（`kallsyms`、`/proc` 内容不同）。
- **ROP 场景另算**：gadget 地址带坏字节时，靠运行时计算（`add`/`sub`/`xor` 从已知值推出目标地址），不是换 gadget 就行。
- **架构判错会浪费一天**：拿到样本先 `file`/`readelf -h`，别靠猜。

---
来源：mon231/shellterpreter、Julian-iot/shellcode-generator、SodaMtnDew/MsShellcodeDev、rogdooley/emitrion、DeveloperC286/nasm-x86-shellcode-generator（2026-10 频道）。
