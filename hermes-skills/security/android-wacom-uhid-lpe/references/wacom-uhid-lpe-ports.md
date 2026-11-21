# wacom HID sibling UAF —— 双端口提炼（5.15 / 6.18）

两个仓同 surface、同 CVE 家族，各有独立 EXP。6.18 仓把 5.15 版作为 `upstream/` 子目录保留。

| 仓 | 端口 | 机型/KMI | 状态 |
|---|---|---|---|
| `woshigenm/CVE-2026-99491` | 5.15.178-android13 | Redmi K70 `vermeer`，`6f2f96be86b9` | EXP：临时 KernelSU root，`su -c id` → uid 0 / `u:r:ksu:s0` |
| `Yunnijian/CVE-2026-99491` | 6.18.21-android17 | OnePlus 16 `PYB110`，`g7fcbffcad3e1` | EXP：KernelSU LKM 从 shell 域加载，zygote 重启后 Wi-Fi/截图正常 |

本地路径：
- `/root/TGSEC-Qtzuu/domains/0day-exploits/gh-2026-batch/woshigenm__CVE-2026-99491`
- `/root/TGSEC-Qtzuu/domains/0day-exploits/gh-2026-batch/Yunnijian__CVE-2026-99491`

## 上游修复

- 修复 commit：`ef32877368a7`（6.12 backport `1178927ffa54`）
- 两版都确认补丁缺失

## 5.15 链路（docs/exp.md 原始记录）

1. KASLR：uhid 描述符伪造 ToolSerial 数组 → `wacom_wac_pen_serial_enforce` OOB 读（98499）→ `EV_MSC/MSC_SERIAL` 读出 `uhid_device_add_worker.cfi_jt`
2. cred 发现：`readtracefs` + 可写 `kmem/rss_stat/trigger`；cred `bytes_req=0xb0`，分配点低 21 位 `0x18a128`；SELinux blob `lsm_cred_alloc` req 24/32，site 低 21 位 `0xa4af8`
3. 写原语：释放 kmalloc-2k 的 sibling `input_dev`，skb spray 回收，`vals` 任意；开关词 + SYN 词两个固定 8 字节写
4. cred 修补：`cred+0x10` 写 euid=0 / sgid=`0x000e0005`；`R+0x36/+0x3a/+0x3e` 三次重叠写把 `CapEff/CapBnd` 钉到 `0x0005000e0005000e`（DAC_OVERRIDE, DAC_READ_SEARCH, FOWNER, SYS_MODULE, SYS_CHROOT, MAC_ADMIN, SYSLOG, WAKE_ALARM, bits 48/50）
5. permissive 窗口：SYN 词把 `fsuid/fsgid` 置 0 → 子进程按 owner 位打开 `0644` 的 selinuxfs `enforce`；被拒 write 分配 72 B `avc_node`（`kmem_cache_alloc` 返回低 21 位 `0xaca00`）；开关词写 `node+28` 置 `AVD_FLAGS_PERMISSIVE`
6. KernelSU：父进程按 boot slide 打补丁 `android13-5.15_kernelsu.ko`（230 处：vermagic + 229 个未定义符号；`track_throne` 的 `ksu_cred` 改 `init_cred`）→ 子进程窗口内 `finit_module` → 立即恢复 Enforcing → `ksud install` + `GRANT_ROOT`

验证输出：
```
[+] avc: shell setenforce granted
[ksu] finit_module=0 errno=0 enforce=1
[ksu] module live
[ksu] GRANT_ROOT ioctl: rc=0 errno=0
KSU_DONE rc=0
```
事后 `su -c id` → `uid=0(root) ... context=u:r:ksu:s0`；`getenforce` → Enforcing。

### 5.15 试过并弃用的路线（避免重走）

| 路线 | 弃用原因 |
|---|---|
| anchor + 24 字节记录链 | 只能从 anchor 向上寻址，需额外布局/回收配合；直接 vals 写已足够 |
| `selinux_state-6` pad 写开 permissive | 8 字节词破坏 `sel_netport_hash[255].list.prev`，port-255 bind / `sel_netport_flush` panic（#344–#346 实证） |
| blob SID 改 init + 合法 module_load | stock 策略无任何域拥有 `setenforce`/`module_load` 路径，`ksu_file` 类型在加载前不存在 |
| selfperm（子进程自己开窗） | 仍依赖 `selinux_state-6`，同样破坏 netport |
| `CAP_DAC_OVERRIDE` 打开 enforce | capability class 检查对 shell 拒绝，改走 fsuid 0 owner DAC 位 |
| reexec / forkexec 布局 | 本机 real_cred 布局下 inline 已验证，其它分支未验证，徒增代码面 |
| `su_compat`/`shell_su_adb_only` feature | `allow_shell=1` + `GRANT_ROOT` 已够，exec'd ksud 只继承 cap_bset，kset EPERM |
| permhold 120s 对照 | 已证明无 ROM permissive 看门狗，重启来自 netport 损坏 |

### 5.15 失败处理与资产

- KASLR 泄漏 4 次重试；trace 窗口要求 ≥2 对 cred/blob，否则换子进程（最多 96 个）；euid oracle 首个候选 4 次、其余 2 次
- panic 后 `adb push` 可能留下全零文件 → 重推后必须 `md5sum` 与宿主一致再跑
- 子进程 proof 文件：`/data/local/tmp/cve99491.out`，记录 `ctx=u:r:ksu:s0`、`CapEff=0x0005000e0005000e`

## 6.18 链路（README 原始记录）

关键差异：6.18 布局整体漂移 8 字节，且走 `selinux_state` 直接写 + 策略 reload。

```
[p] patch total 171ms uid=0 euid=0 fsuid=1 cap=1
[f] permissive=1366ms mls=1
[f] guard_left2=0 1429ms
[f] reloadpolicy=1 1431ms
[f] module_live=1 enforce=1 total=1733ms
150	color_screenshot: [com.oplus.screenshot.IOplusScreenshotManager]
[f] root_post done 1998ms guard_left=0
[f] fast rc=0
```

6.18 关键点：

- `selinux_state`：`enforcing@0`、`initialized@1`、`policycap@2..0xa`，policy 指针 `+0x40`；SYN 词清 enforcing+initialized+policycap 前 8 字节，switch 词恢复 `initialized`
- 策略 reload：从 `/sys/fs/selinux/policy` 读 2.3 MB 运行策略，写回 `/sys/fs/selinux/load`，重建 policycap，zygote 后续重启继续可用
- 窗口内卸 `oplus_secure_guard_new`（唯一 root_check/spolicy_reload kevent 生产者，且会自动重载）
- KO 加载：235 个未定义符号全部命中；`finit_module` 经 memfd 传（`allow_shell=1`）；KO 内 init 自己 crown manager（`track_throne` 验 manager APK）
- 收尾：`persist.sys.oost.system_root_detection_blocked=1`，验证 `color_screenshot` 服务仍注册
- 软重启只验证 `ctl.restart zygote`；`ksud soft-reboot` 也重启 audio HAL，依赖 audio 规则修复

## 为什么值得独立卡

1. 完整可从 `shell` 域打到 `uid=0` 的链路，且不依赖预置 root / 分区写 / 已加载模块
2. 两套内核版本的**具体偏移与 index** 全在仓里，换机型有明确的「怎么重算」路径（kallsyms dump + uhid 反汇编 + 符号表）
3. 包含一整套「试过但弃用」的路线，省掉重复试错（尤其 `selinux_state-6` 的 netport panic 是反直觉坑）
4. 写原语是 CFI 免疫的固定 8 字节 store —— 这个模式可迁移到其它 `input_dev`/HID 类 UAF
