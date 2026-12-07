---
name: dirtyfrag-linux-lpe
aliases: ["linux本地提权到root", "pagecache覆写提权", "splice那个提权手法"]
description: "Use when 打 Linux 本地提权：splice 钉 page cache + 原地 AEAD 覆写。"
tags: [cache]
---

# Dirty Frag — Linux 通用本地提权（CVE-2026-43284 + CVE-2026-43500）

作者 Hyunwoo Kim (@v4bel)。同一 bug class：**`splice()` 把只读 page cache 页钉进 skb 的 frag，接收侧内核在 frag 上做原地 crypto**，于是攻击者对自己的只读文件（`/etc/passwd`、`/usr/bin/su`）的 RAM 副本被改写，之后所有读取都看到改过的版本。**确定性，无竞态窗口，失败不 panic。**

PoC 仓 `J4ck3LSyN-Gen2/dirtyfrag`，`exp.c` 1951 行（本机 `gcc -c` 实测通过，56040B .o），`assets/write-up.md` 32KB 全文。

## 变体 A：xfrm-ESP（CVE-2026-43284）— 4 字节任意 STORE

**根因**：`esp_input()` 在 `frag_list` 为空时跳过 `skb_cow_data()`，直接对 frag 跑 `crypto_authenc_esn_decrypt`。src==dst，原地解。

**控制点**：`XFRMA_REPLAY_ESN_VAL.seq_hi` 的 4 字节就是会被 STORE 进 page cache 的值。**AEAD 认证在 STORE 之后才校验**，所以 HMAC key / cipher key 随便填，验证失败也无所谓，写已经落地。

**利用（改 `/usr/bin/su`）**：
1. `userns + netns` 里注册 **48 个 xfrm SA**，SPI = `0xDEADBE10 + i`，模式 `XFRM_MODE_TRANSPORT + XFRM_STATE_ESN`，算法 `authencesn(hmac(sha256), cbc(aes))`，UDP-encap（sport=dport=4500），replay state `{bmp_len=1, seq=100, replay_window=32}`，src/daddr `127.0.0.1`。
2. 每个 chunk 建一对 socket：`sk_recv`（`bind 127.0.0.1:4500` + `setsockopt(SOL_UDP, UDP_ENCAP, UDP_ENCAP_ESPINUDP)`）、`sk_send`（`connect 127.0.0.1:4500`）。带 ESPINUDP 的 UDP 不进常规队列，走 `xfrm4_udp_encap_rcv → xfrm_input → esp_input`。
3. 构造**伪造 ESP wire header 24 字节**（SPI 4 + seq_no_lo 4 + IV 16，IV 填 `0xCC`）用 `vmsplice` 进管道；再用 `splice` 把 `/usr/bin/su` 偏移 `i*4` 的 16 字节塞进下一个 pipe slot；最后单次 `splice(pipe → sk_send)` 发送。
4. `splice_to_socket()` 自动置 `MSG_SPLICE_PAGES` → `/usr/bin/su` 的 page cache 页 P 原样进 `frag[0]`。
5. i 从 0 循环到 47，**192 字节静态 root-shell ELF** 完整拼到 page cache 上。
6. 父进程（init userns）带 PTY `execve("/usr/bin/su - ")`：setuid-root 位把 euid 提到 0，入口 `0x400078` 的 shellcode 跑 `setgid(0); setuid(0); setgroups(0,NULL); execve("/bin/sh", NULL, ["TERM=xterm", NULL])`，PAM 全流程绕过。

**前置**：有创建 user namespace 的权限（`kernel.unprivileged_userns_clone=1` 或 distro 默认允许）。

## 变体 B：RxRPC（CVE-2026-43500）— 8 字节受约束 STORE，**不需要 userns**

`rxkad_verify_packet_1()` 对 payload 前 8 字节原地 `pcbc(fcrypt)` 解密。IV=0 单块 ⇒ 等价于一次 `fcrypt_decrypt(C, K)`。

- K 来自 RxRPC v1 token 的 `session_key`：`add_key("rxrpc", desc, payload, ..., KEY_SPEC_PROCESS_KEYRING)`，**注册无需任何权限**。
- STORE 值 = `fcrypt_decrypt(C, K)`，不能直接选 → 在用户态暴力换 K 直到目标 8 字节明文出现。8 字节全约束是 `~2^56` 不可行，所以**选需要改的字节极少的靶子**，例如 `/etc/passwd` root 行的几个字节。
- 触发：先 `socket(AF_RXRPC, ...)` 自动加载 `rxrpc.ko`（`MODULE_ALIAS_NETPROTO(PF_RXRPC)`）；对每个位置用独立 desc（`evil0/evil1/evil2`）建 token；伪造 28 字节 DATA wire header + 从 `/etc/passwd` `splice` 出的 8 字节，同样 vmsplice + 2× splice。

## 补丁 / 检测

- 修法：IPv4/IPv6 datagram append 路径给 splice 来的 page frag 打 `SKBFL_SHARED_FRAG`，`esp_input`/`esp6_input` 的 skip_cow 分支检查该标志 → 强制走 `skb_cow_data`。
- 未打补丁内核：`/proc/sys/kernel/unprivileged_userns_clone`、`rxrpc.ko` 是否可加载。
- 被改的 page cache 在 `drop_caches` 或重启前一直存活（对取证/应急是重要判据）。

## 踩坑

- 覆盖 `/usr/bin/su` 会真改 RAM 里的可执行文件，跑完必须重启或 `drop_caches`，否则本机 su 永久坏。
- `PAYLOAD_LEN=192`、`ENTRY_OFFSET=0x78`、`PATCH_OFFSET=0` 是硬编码常量，换靶子要重算 ELF 布局。
- 192 字节 ELF 的 PT_LOAD 只覆盖 `0xb8` 字节，vaddr `0x400000` R+X，别加多余 section。
- 非 x86_64 目标这套 shellcode 不通用。

## 本地资产
`/root/j4ck_absorb/poc/dirtyfrag.c`（exp.c 1951 行）、`/root/j4ck_absorb/readme/dirtyfrag.md`、`/tmp/j4/df-wu.md`（32KB write-up 全文）。
