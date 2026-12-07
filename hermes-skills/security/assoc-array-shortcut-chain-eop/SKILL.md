---
name: assoc-array-shortcut-chain-eop
aliases: ["Linux本地提权怎么搞", "keyring那个提权洞", "从普通用户提到root", "这台机器能不能自己提权"]
description: 'Use when Linux 本地提权: keyring assoc_array 短路链到 CAP.'
tags: [linux, kernel, lpe, keyring, assoc_array, capability, no-cve]
---

# assoc_array 短路链 EoP — 非特权本地用户 → root（无 CVE，补丁未进 mainline）

`lib/assoc_array.c` 的 `assoc_array_insert_into_terminal_node()`。**公开补丁存在但截至 2026-11-15 仍未进 mainline**（`torvalds/linux` master 还是 `excised_meta[1]`，补丁改成 `[2]`）。

| | |
|---|---|
| CVE | **无** |
| 引入 | `3cb989501c26`（assoc_array 原始实现，2013） |
| 补丁 | `48691075b0ad`（Linus 写的，Nils Ollrogge 报告，David Howells review） |
| 触发 | **18 次插入 + 1 次删除 + 再 1 次 `add_key(2)`** |
| 权限 | 本地非特权。无 cap、无 namespace |
| 实测目标 | kernelCTF hardened 7.2-rc5，bzImage `f8aeaf6e…` |
| 使用方 | 几乎只有 keyrings（`security/keys/`） |

## 结构前提

`assoc_array` 是内核的 RCU-safe radix tree。两种节点：

- **node**：16 槽 fan-out 层级
- **shortcut**：把单占用子树压成一跳，跳过的 index bits 内联存在里面

**不变式：shortcut 的父永远是 node，绝不是另一个 shortcut** —— 否则第一个 shortcut 会把第二个的 bits 吸收掉。

## Bug

删除步骤能把一个普通 node 留在 shortcut 下方。之后插入时，如果该 node 的叶子和新 key 在它的段上全部一致、且没东西可切分，插入就会把该 node **替换成 shortcut**。如果那个 node 本来就是某个 shortcut 的 target，新 shortcut 就被装成旧 shortcut 的 next node —— 违反不变式。

修复 commit 直接给了配方：**十六个在 bit 0-11 上一致的 key，一个在 bit 8 就离开的 key（删掉它），再加一个与那十六个一致的 key。**

## 两件事同时发生（利用两件都要）

1. `assoc_array_walk()` 把第二个 shortcut **当节点来索引** → 误解析跳过的 bits → **从错误层级取指针**，指向攻击者控制的对象
2. `assoc_array_apply_edit()` 在同一插入上命中 `BUG_ON()`：

```
kernel BUG at lib/assoc_array.c:1387!
assoc_array_apply_edit+0x221/0x230
 __key_link+0x51/0x80
 __key_instantiate_and_link+0xc0/0x140
 __key_create_or_update+0x51a/0x580
 key_create_or_update+0x14/0x30
 __se_sys_add_key+0x1d0/0x240
```

oops **只杀插入线程**。链条安排一个读者恰好在那一刻停在 `key_link` 里，它活下来。

## Gadget：内核自己的配额记账当写原语

读者把攻击者控制的分配当成 `struct key`。链条把它摆在让 **fake key 的 `user` 指针落在真 `struct cred` 下方 8 字节**的位置：

```
CRED_CAPTURE_PASS   cred=0xfffffe968c0436c0
PREP_PRIMARY_RETURN user=0xfffffe968c0436b8  CapEff=00000000ffffffff
```

`0xfffffe968c0436c0 - 8 == 0xfffffe968c0436b8`。

`struct key_user` 持有 per-UID 配额计数，每次 key 实例化都通过 `key->user` 调整它们。别名进 credential 后，这些调整就落在 **capability 字**上。**整条写原语 = 内核自己的记账 + 8 字节偏移**，没有伪造函数指针。

结果是 **capability 提权，不是 uid 提权**：`uid` 仍是 1000，`CapEff` 从 `0000000000000000` → `00000000ffffffff`（低 32 位，别名计数器的宽度）。里面有 `CAP_DAC_OVERRIDE`，root-only 文件立刻可读。

拿 shell 是第二步：持 `CAP_SETUID` → `setresuid(0,0,0)` + `execve`。内核看到 euid 0 的 execve，合法地把全套 cap 给它 —— 录像里 gadget 后是 `00000000ffffffff`，shell 里是 `000001ffffffffff`。**前者是 bug，后者只是内核给任何 euid 0 进程的常规待遇。**

## 可靠性（实测，2 vCPU hardened image）

| build | boots | success |
|---|---|---|
| flag read + panic | 20 | **14（70%）** |
| root shell | 8 | **7（88%）** |

根 shell 版必须 `K2_AFALG_TIMEOUT_USEC=2000000`。编译进的 500 ms 只有 **2/8** —— 因为 cred-capture 阶段做 1800 次 `open`/`close` 加 20 ms sleep，而 per-sample 预算按 448 次 `keyctl` + 1 ms sleep 的 stage 配的。

剩余失败是竞态本身：目标 key 的分配 rank 必须落在 640 个 prepared worker 的 352 名之上，低了本轮直接死。

## 关键依赖：AF_ALG 提供堆 oracle

链条靠**非特权 `AF_ALG`**（`socket(AF_ALG, ...)`）拿堆布局 oracle。**限制非特权 `AF_ALG` 就抽掉这个 oracle** —— 这是最有效的单条缓解。

## 用法

```bash
cd exploit && make
./exploit --selftest                    # 自检
/exploit                                # capability write + flag read
/exploit --vuln-trigger lts-6.12.114    # 确定性崩溃（LTS），用来验版本
```

预编译二进制是测过的那份。跑全链需要匹配的 hardened image + kernelCTF 风格 initramfs，仓里没有。

## 判据

- 内核没有 `48691075b0ad` → 看 `assoc_array_insert_into_terminal_node()` 里 `excised_meta[]` 是 `[1]` 还是 `[2]`
- dmesg 出现 `kernel BUG at lib/assoc_array.c:1387` 且**系统没死**（只挂了一个线程）→ 有人正在打，或者已经打中
- 非特权进程频繁 `socket(AF_ALG)` + 大量 `add_key`/`keyctl` → 堆 groom + 配额写

## 坑

- 别把 `CapEff` 有值当成 uid 0。这个链**不改 uid**，只看 `CapEff` 会误判成"提权成功但没 shell"。
- 触发是**破坏性的**：`BUG_ON` 会 oops 一个线程。目标机开了 `panic_on_oops` 就直接重启 —— 打之前先确认 `cat /proc/sys/kernel/panic_on_oops`。
- 补丁未进 mainline 意味着**任何发行版都可能没背这个补丁**，包括已打最新 stable 的。别用"我打过补丁了"当排除理由，要去 grep `excised_meta`。
- 这个函数已经三次出洞：`CVE-2016-7914`、`CVE-2017-12193`，这是第三次。历史上两次都是同类型（insert 路径的状态假设）。
- 1:47 的 demo 是两次取最顺的一次，别当平均耗时。

## 参考

- 补丁：`48691075b0adc590a6831390723e3603dfca76fc`
- 引入：`3cb989501c26`
- PoC：`Rat5ak/ASSOC_ARRAY_SHORTCUT-CHAIN-EoP`（27★，含 exploit.c + integrated_chain.inc + runtime_support.c）
- 前两次同函数：CVE-2016-7914 / CVE-2017-12193
