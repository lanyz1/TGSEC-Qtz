---
name: lpe-miss-pack-2026
aliases: ["想把自己提到root", "低权账号怎么提到管理员", "Linux上提权到root", "Windows本地提权怎么搞"]
description: "Use when 打本地提权（Windows/Linux）。"
version: 1.0.0
tags: [lpe-miss-pack, cve, poc, 2026, cve-2025-32463, cve-2025-45737, cve-2026-29923, cve-2026-32223, cve-2026-41651, cve-2026-42536, cve-2026-46331, cve-2026-5118, cve-2026-52806, cve-2026-58704, sudo, chroot, neacsafe64, byovd, local, privilege, escalation, windows, usb, print, packagekit, toctou, apache, http, server, linux, kernel, divi, form, builder, gogs, rce, argument, analysis, 打本, 地提]
---

# 本地提权补偿包

Windows/Linux/macOS 本地提权。共 **10** 条，最高 CVSS ?。

> 每条给出：CVE / 真产品 / 机制 / 触发点 / PoC 绝对路径。目录名是历史批次桶，**不可信**。

| CVE | 产品/标题 | CVSS | 机制 |
|---|---|---|---|
| `CVE-2025-32463` | sudo  chroot 本地提权 (chroot 容器隔离) | ? | LPE |
| `CVE-2025-45737` | NeacSafe64 驱动 BYOVD 提权 | ? | LPE |
| `CVE-2026-29923` | Local Privilege Escalation Attack via pstrip64.sys | ? | LPE |
| `CVE-2026-32223` | Windows USB Print Driver LPE | ? | LPE |
| `CVE-2026-41651` | 🔥    PackageKit TOCTOU Local Privilege Escalation (Pack | ? | LPE |
| `CVE-2026-42536` | apache http server | ? | LPE |
| `CVE-2026-46331` | linux kernel | ? | LPE |
| `CVE-2026-5118` | Divi Form Builder <= 5.1.2   Unauthenticated Privilege  | ? | LPE |
| `CVE-2026-52806` | Gogs RCE   Argument Injection in `git rebase` (CWE 88) | ? | LPE |
| `CVE-2026-58704` | analysis | ? | LPE |

## 逐条明细

### CVE-2025-32463 — sudo  chroot 本地提权 (chroot 容器隔离)

- CVSS: **?** ｜ 类型: `LPE` ｜ 落仓桶: `sudo`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/sudo/CVE-2025-32463`
- 机制: - 背景: 2025-06-30 Rich Mirch (@ Stratascale CRU) 披露; sudo 1.9.14–1.9.17 受影响, 1.9.17p1 修复(并弃用 --chroot/-R)。 - 根因: sudoers 插件 pivot.c 的 pivot_root()/unpivot_root() 实为普通 chroot(); 在二者之间进行命令匹配时触发 NSS 查询——此时进程根目录/工作目录已指向攻击者可控路径, 加载其中的 /etc/nsswitch.conf。 - 利用链: 自定义 nsswitch.conf → `passwd: /hacker` → glibc NSS 加载逻辑硬编码 `libnss_<source>
- 触发点: `//hub.docker.com/r/y4ney/cve-2025-32463-lab/tags?page=1&name=deb` , `//hub.docker.com/r/y4ney/cve-2025-32463-lab/tags?page=1&name=source`

```
2. 执行工作目录下的 PoC 脚本。该脚本可以追加任何命令，若不追加任何命令，则默认打开一个交互式的 `bash` ；
```

### CVE-2025-45737 — NeacSafe64 驱动 BYOVD 提权

- CVSS: **?** ｜ 类型: `LPE` ｜ 落仓桶: `windows-neacsafe64`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/windows-neacsafe64/CVE-2025-45737`
- 机制: - Driver: `NeacSafe64.sys` mini-filter (Class ActivityMonitor, altitude 370020, 依赖 FltMgr, SERVICE_DEMAND_START), INF DriverVer `12/17/2021,17.41.6.64`; `Start_NeacSafe64.bat` = `net start NeacSafe64` - PoC: VS2019 C++ 工程(Format 12.00 / VS16, x86+x64 配置), 连接 mini-filter 通讯端口 `\OWneacSafePort` - 握手: 48 字节 greeting = Tag `0x465543

### CVE-2026-29923 — Local Privilege Escalation Attack via pstrip64.sys

- CVSS: **?** ｜ 类型: `LPE` ｜ 落仓桶: `powerstrip`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/powerstrip/CVE-2026-29923`
- 机制: **Disclaimer:** This code is provided for educational and defensive research purposes only. It was written to further the understanding of kernel exploitation and help defenders protect against similar vulnerabilities. Any unauthorized, illegal, or malicious use of this project is strictly prohibited.

### CVE-2026-32223 — Windows USB Print Driver LPE

- CVSS: **?** ｜ 类型: `LPE` ｜ 落仓桶: `windows-usbprint`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/windows-usbprint/CVE-2026-32223`
- 机制: - Status: **POC_FUSED** (relocated off ghost-cms; XZ1r0 batch D had put USBPrint under the wrong product) - Product: `usbprint.sys` heap overflow, IOCTL `0x220064`, `Make1284IdStringFromUsbStrings` - Chain: USB gadget malformed MFG/MDL → NonPagedPoolNx overflow → named-pipe spray / ghost chunk → SYSTEM - Exploit: `usb-xpl.cpp` /

### CVE-2026-41651 — 🔥    PackageKit TOCTOU Local Privilege Escalation (Pack2TheRoot)

- CVSS: **?** ｜ 类型: `LPE` ｜ 落仓桶: `packagekit`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/packagekit/CVE-2026-41651`
- 机制: [![License](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE) [![CVE](https://img.shields.io/badge/CVE-2026--41651-red.svg)](https://cve.mitre.org/cgi-bin/cvename.cgi?name=CVE-2026-41651) [![Exploit](https://img.shields.io/badge/Exploit-LPE-success.svg)]()
- 触发点: `/pk-transaction.c`

```
---

# 🚀 Quick Start

## Prerequisites

Install required development libraries:
```

### CVE-2026-42536 — apache http server

- CVSS: **?** ｜ 类型: `LPE` ｜ 落仓桶: `apache-http-server`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/apache-http-server/CVE-2026-42536`
- 机制: - Source repo: `CVE-2026-42536-PoC` (ingested 2026-09-17) - Notes: mod_xml2enc heap overflow - Files copied: 3

```
The later character-set conversion therefore receives a capacity measured from the original allocation even though `ctx->buf` now points inside that allocation. The PoC makes this mismatch observable by combining:

- A 2,048-byte prefix skipped by `xml2StartParse html`.
- A `Content-Type` declaring `charset=windows-1252`.
- Repeated byte `0x80`, which expands from one CP1252 byte to the three-byte UTF-8 encoding of t
```

### CVE-2026-46331 — linux kernel

- CVSS: **?** ｜ 类型: `LPE` ｜ 落仓桶: `linux-kernel`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/linux-kernel/CVE-2026-46331`
- 机制: - Source repo: `CVE-2026-46331` (ingested 2026-09-17) - Notes: Linux kernel COW bug - Files copied: 2

```
---

# 🛠 Fix

The upstream kernel patch:

- Moves `skb_ensure_writable()` inside the per-key processing loop.
- Uses the actual runtime write offset.
- Adds integer overflow validation.
- Uses `skb_cow()` for negative offsets.
- Prevents invalid offset arithmetic (`INT_MIN`). :contentReference[oaicite:4]{index=4}

---

# 🛡 Mitigation

- ✅ Update to a patched Linux kernel.
- ✅ Restrict `CAP_NET_ADMIN`.
- ✅ Disable unn
```

### CVE-2026-5118 — Divi Form Builder <= 5.1.2   Unauthenticated Privilege Escalation via 

- CVSS: **?** ｜ 类型: `LPE` ｜ 落仓桶: `wordpress-divi-form-builder`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/wordpress-divi-form-builder/CVE-2026-5118`
- 机制: > **⚠️ WARNING: This tool is for authorized penetration testing and security research only.** > Unauthorized access to computer systems is illegal. Use only on systems you own or have explicit written permission to test. > More Disclaimer You can see the disclaimer on the cover of Jenderal92. You can check it [HERE !!!](https://
- 触发点: `//example.com/wp-admin/` , `//target.com/wp-admin/` , `//vulnerable-site.com/wp-admin/` , `/wp-admin/admin-ajax.php`

```
## Usage

### 1. Prepare target list

Create a text file with one domain or URL per line. You can omit `http://` / `https://` – the script will add `https://` by default.

**Example `targets.txt`:**
```

### CVE-2026-52806 — Gogs RCE   Argument Injection in `git rebase` (CWE 88)

- CVSS: **?** ｜ 类型: `LPE` ｜ 落仓桶: `cve`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/cve/CVE-2026-52806`
- 机制: Authenticated remote code execution against Gogs (<= 0.14.2 and 0.15.0+dev) via argument injection in the pull request merge flow.
- 触发点: `//github.com/rapid7/metasploit-framework/pull/21515` , `//www.rapid7.com/blog/post/ve-authenticated-rce-via-argument-injection-gogs-unfixed/`

```
Reports:
- `Registration: ENABLED (no captcha)` — can auto-register
- `Registration: ENABLED (CAPTCHA DETECTED)` — create an account manually on
  the target's signup page, then provide credentials with `-u` / `-pw`
- `Registration: DISABLED` — need existing credentials from an admin

### Run the exploit
```

### CVE-2026-58704 — analysis

- CVSS: **?** ｜ 类型: `LPE` ｜ 落仓桶: `google-pixel`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/google-pixel/CVE-2026-58704`
- 机制: In Cellular Modem, there is a possible permission bypass due to a logic error in the code. This could lead to remote (proximal/adjacent) escalation of privilege with no additional execution privileges needed. User interaction is not needed for exploitation.

## 用法

```bash
# 1) 确认目标产品与版本
# 2) 进对应 PoC 目录读 README/analysis 确认前置
# 3) 按上面的触发点/载荷打，先做单发验证再做批量
ls -la <上面对应的 PoC 目录>
```
