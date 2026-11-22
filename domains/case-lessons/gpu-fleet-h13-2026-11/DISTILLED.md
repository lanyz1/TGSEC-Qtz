# GPU fleet h13 套件（XDP + LKM rootkit）— 逆向蒸馏

> 2026-11-03，某 GPU 集群 4 节点 2 分钟内被批量投放。从真实入侵样本逆向出的对抗套件。
> 判据与处置在技能卡 `gpu-hunter`（节「内核级 rootkit 识别与处置」），此处留逆向结构。

## 一、套件结构（h13.tgz）

| 组件 | 类型 | 作用 |
|---|---|---|
| `hwmon-helper` | 用户态 | XDP loader + 常驻器 |
| `hwmon-poll` | 用户态 | 控制端 beacon，读写 BPF map |
| `libh-modprobe` | 用户态 | 自实现 ELF 模块加载器（无 kmod 环境用） |
| `hide-drv.ko` | LKM | 对象隐藏 + taint 洗白（5 个 `prefix` 参数匹配文件名/PID） |
| `hwmon-drv.ko` | LKM | XDP **摘链** + 内核只读内存改写（`set_memory_rw` → 改 → `set_memory_ro`） |
| `boot-helper.sh` | 编排 | 安装/恢复全部组件 |

伪装路径 `/usr/lib/nvidia/hwmon/`，进程名 `hwmon*`（借 NVIDIA 驱动目录掩护）。

## 二、摘链原理（本套件最核心）

内核把所有 BPF 程序登记在 `prog_idr`（`DEFINE_XARRAY_ALLOC`，`kernel/bpf/syscall.c`）。
**所有用户态枚举路径都依赖这个索引**：

| 接口 | 实现路径 |
|---|---|
| `bpftool prog list` | netlink `BPF_PROG_GET_NEXT_ID` → 遍历 `prog_idr` |
| `ip link show <if>` 的 `prog/xdp id N` | `bpf_prog_get()` → `bpf_prog_by_id()` → 查 `prog_idr` |
| `bpftool net` | 同上 |

把目标 id 从 `prog_idr` 移除后：

```
✗ bpftool prog list          看不到
✗ ip link show bond0         看不到 prog/xdp
✗ ip link set xdp off        返回成功但空操作（找不到目标）
✗ bpftool net                看不到
✓ 程序仍在网卡上运行          数据包路径不查 idr
```

**这就是「`ip link set dev bond0 xdp off` 返回成功、`prog/xdp` 却依然显示」的根本原因** ——
不是缓存，是索引里查不到条目，命令被当成了 no-op。

`set_memory_rw` / `set_memory_ro` 从 `/proc/kallsyms` 取函数地址转函数指针调用 ——
它是**通用内核内存改写助手**，不限于摘链用途。

## 三、检测四条（按可靠性）

```bash
# ① 摘链矛盾（最强，几乎无法伪造）
ls /sys/fs/bpf/ | grep xdplink        # 有 pin
ip link | grep -c 'prog/xdp'          # 但为 0  → 摘链但 pin 还在

# ② taint 矛盾
cat /proc/sys/kernel/tainted          # 加载外部模块却 = 0 → 被洗白

# ③ 模块名直查
lsmod | grep -E 'hide_drv|hwmon_drv'

# ④ BPF 计数不匹配
cat /proc/vmallocinfo | grep -c bpf; bpftool prog list | wc -l
ls -la /sys/fs/bpf/                   # h13_cmd / h13_events / h13_tb
```

辅助（不可靠）：`ps -eo comm | grep hwmon`（被 hide_drv 隐藏，看不到不代表没有）、
`/sys/kernel/debug/kprobes/list`（需 debugfs）。

## 四、处置

**唯一可靠方式 = 硬重启节点。** 摘链 + 隐藏组合让用户态清理（`ip link set xdp off`、`rmmod`、`rm pin`）都可能失效。
**不要相信「rmmod 成功」的输出** —— 那正是它想让你看到的。

正确顺序：取证（`/sys/fs/bpf/` 列表、`lsmod`、`tainted`、进程树）→ 隔离 → 硬重启 →
重启后比对 `tainted` 与 `lsmod` 基线 → 重装 GPU 驱动前先查 `/usr/lib/nvidia/` 是否有非驱动文件。

## 五、与算力任务的四层持久化对照

| 层 | 算力任务（用户态） | h13（内核态） |
|---|---|---|
| 复活 | systemd timer 45s + cron + crontab 三互备 | boot-helper 编排 + libh-modprobe |
| 隐藏 | 进程改名 / 覆写对手文件 | LKM 隐藏对象 + taint 洗白 |
| 网络 | 矿池长连接 | XDP beacon（数据包路径，不查 idr） |
| 清除 | stop/disable/删 unit/多轮 kill/静置 ≥60s | 只能重启 |

⇒ 判「清干净了」的标准：**静置 ≥60s 后复检** + `nvidia-smi` 利用率求和归零，
不是 `ps` 里看不到进程。
