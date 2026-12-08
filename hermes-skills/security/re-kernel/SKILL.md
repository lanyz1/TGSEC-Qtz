---
name: re-kernel
aliases: ["驱动的sys文件怎么分析", "内核模块怎么逆", "rootkit藏在核心里怎么找", "内核驱动怎么调试"]
description: >
  内核逆向（跨平台）：Windows 驱动（.sys/IRP/SSDT）、Linux 内核模块（.ko/ET_REL/LKM/rootkit）、
  macOS KEXT 与 System Extension/DriverKit、Android GKI/vendor module、seL4（capability 系统）、
  Fuchsia/Zircon（handle 模型 + DFv2 用户态驱动框架）、FreeBSD（linker sets/SYSINIT/KLD）、
  illumos/Solaris（DDI/DKI、dev_ops/cb_ops）、OpenBSD（KARL/autoconf/pledge）、NetBSD（模块按需自动加载）、
  Genode（组件树/session/quota）、MINIX 3（RS 自愈/grants/live update）、Plan 9（命名空间/9P）、
  HelenOS（fibril/DDF）、Redox（scheme）、Haiku（device_node/按需发现）、
  z/OS（TCB·SRB/cross-memory）、IBM i（单一存储层）、OpenVMS（AST）、Unikraft·MirageOS（unikernel）、
  HIC（同特权级 MMU 隔离的驱动模型 / capability / 物理沙箱 / 自描述模块 / 入口页 IPC）。
  触发词：内核、驱动、.sys、.ko、LKM、kext、dext、rootkit、内核模块、IRP、GKI、内核扩展、
  seL4、capability、CSpace、CNode、capDL、CAmkES、MCS、Fuchsia、Zircon、handle、DFv2、driver host、FIDL、
  FreeBSD、KLD、SYSINIT、linker set、illumos、Solaris、DDI、dev_ops、cb_ops、
  OpenBSD、KARL、autoconf、pledge、unveil、NetBSD、kmod、GENODE、session、quota、MINIX、RS、grant、9P、Plan 9、namespace、
  HelenOS、fibril、DDF、Redox、scheme、Haiku、device_node、z/OS、TCB、SRB、cross-memory、IBM i、single-level storage、OpenVMS、AST、$QIO、unikernel、Unikraft、MirageOS。
  English triggers: kernel module, driver reversing, LKM, kext, rootkit, GKI, seL4, capability system, capDL, Fuchsia, Zircon, handle, driver framework, FIDL, FreeBSD, KLD, SYSINIT, linker set, illumos, Solaris, DDI, dev_ops, cb_ops, OpenBSD, KARL, autoconf, pledge, NetBSD, kmod, Genode, session, quota, MINIX, reincarnation server, grant, 9P, Plan 9, namespace, HelenOS, fibril, DDF, Redox, scheme, Haiku, device node, z/OS, TCB, SRB, cross-memory, IBM i, single-level storage, OpenVMS, AST, QIO, unikernel, Unikraft, MirageOS.
capabilities: [kernel-analysis]
tags: [跨平, 内核]
---

# 内核逆向（跨平台）

<CORE RULE>
**内核态分析的难点不是"用什么工具反编译"，而是"观察与预期冲突时先怀疑什么"。**
各平台形态不同（PE / ET_REL / Mach-O / 模块集合），但共性是：**构建与加载模型决定你能看到什么**——版本、符号解析方式、结构随机化、签名、加载阶段、缓存集合，都会让"看起来一样"的两份东西实际不同。
所以顺序永远是：**先确认"我在看的这份是不是正在运行/被加载的那份"，再谈逻辑。**
</CORE RULE>

<!-- split-index -->

## 参考文件

本卡内容在 `references/`，共 31 件，前 20 件：

- `references/android-kernel.md`（3.6K）— Android 内核模块分支（GKI / vendor module）
- `references/freebsd-kernel.md`（5.8K）— FreeBSD 内核：linker sets / SYSINIT / KLD
- `references/genode.md`（6.7K）— Genode：组件树 / session / quota 捐赠 / 局部命名
- `references/haiku.md`（8.0K）— Haiku：devicenode 树 / 内核对象模型 / KDL / BeOS 兼容边界
- `references/helenos.md`（4.7K）— HelenOS：fibril / 用户态 DDF 驱动 / devman
- `references/hic.md`（11.0K）— HIC：capability + 物理沙箱 + 多版本驱动系统
- `references/ibmi.md`（11.8K）— IBM i：单一存储层 / MI 层次 / 程序模型 / 指针与 activation group
- `references/illumos-kernel.md`（7.9K）— illumos / Solaris：DDI/DKI 驱动骨架 / devops / cbops
- `references/linux-kernel.md`（18.5K）— Linux 内核模块分支（.ko / LKM / 运行态内核）
- `references/macos-kernel.md`（18.3K）— macOS 低层分支：KEXT / DriverKit(DEXT) / System Extension / 内核集合
- `references/minix3.md`（6.6K）— MINIX 3：RS 自愈 / endpoint 身份 / grants / live update
- `references/netbsd-kernel.md`（5.8K）— NetBSD：按需自动加载模块 / 兼容性约束 / 模块路径布局
- `references/openbsd-kernel.md`（6.2K）— OpenBSD：KARL 重链接 / autoconf / pledge·unveil
- `references/openvms.md`（10.8K）— OpenVMS：AST / $QIO / 条件处理 / 镜像激活与共享镜像
- `references/plan9.md`（6.4K）— Plan 9 / 9front：进程私有命名空间 / /srv / 9P
- `references/redox.md`（9.5K）— Redox OS：scheme / 启动链 / relibc / 驱动即用户态 daemon
- `references/sel4-kernel.md`（13.9K）— seL4 分析分支：capability 系统的逆向
- `references/split-01-section.md`（5.3K）— 平台差异（不是同义替换）
- `references/split-02-section.md`（9.4K）— 失败模式决策表（本技能的主入口）
- `references/split-03-section.md`（834B）— 操作步骤（跨平台通用主线）

其余 11 件分布在 `references`，`ls references/` 看全量。

## Section index

- [平台差异（不是同义替换）](references/split-01-section.md)
- [失败模式决策表（本技能的主入口）](references/split-02-section.md)
- [操作步骤（跨平台通用主线）](references/split-03-section.md)
- [平台分支（references）](references/split-04-references.md)
- [何时使用 / 何时不用](references/split-05-section.md)
- [工具准备（按平台，细节见各分支）](references/split-06-section.md)
- [跨域联合](references/split-07-section.md)
- [常见坑与陷阱（跨平台共性）](references/split-08-section.md)
