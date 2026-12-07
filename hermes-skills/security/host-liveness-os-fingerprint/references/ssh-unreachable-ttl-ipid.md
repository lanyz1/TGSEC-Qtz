# 实战：`ssh 连不进来` —— 一台"活着但从没有 sshd"的 Windows

2026-10-25，目标 `198.51.100.166`（老板口中的「我另外的服务器」）。
症状：`ssh` 超时，但 `ping` 通。

## 现场：先别信「公网」这两个字

```
$ ip route get 198.51.100.166
198.51.100.166 dev ens17 src 203.0.113.155
```

本机是 `203.0.113.155/24`，目标**同 /24 二层直连**。
这直接决定了后面 TTL 可以当 OS 指纹用（不经路由衰减）。
`nmap` 也报了 `Host is up, received arp-response`。

## 对照实验（本卡的核心手法）

同一时刻、同一台机器、同一命令，打三组目标：

| IP | 身份 | ttl | IP ID 序列 | TCP 22 | 判决 |
|---|---|---|---|---|---|
| `.155` 本机 | 真 Linux | 64 | — | open | 基准 |
| `.31` / `.60` | 真 Linux worker | 64 | `64995,65016,65041` 跳跃 | SYN-ACK | 真机 |
| **`.166` 目标** | ? | **128** | **`57629→57633` 严格 +1** | **NO-REPLY** | **Windows 真机** |
| `.3` / `.4` / `.7` / `.9` | 同 MAC `…:2F` | 128 | `64889→64893` 严格 +1 | NO-REPLY | 一机绑 4 IP |

**结论：`ttl=128` + IP ID 全局单调 +1 = Windows TCP/IP 栈。**

### 全端口扫

```
All 65535 scanned ports on 198.51.100.166 are in ignored states.
Not shown: 65535 filtered tcp ports (no-response)
```

一个 RST 都没有 ⇒ **不是「sshd 没监听」（那会回 RST），是防火墙静默 DROP**。
UDP 打 33434 也不回 ICMP port unreachable，同样印证「全 DROP」。

### MAC 归属

```
198.51.100.166 24:BC:16:00:00:30    ← 全段只绑这一个 IP，独立 VM
198.51.100.3/4/7/9  24:BC:16:00:00:2F  ← 四个 IP 共用，一台机绑多 IP
```

`24:bc:16` 在标准 OUI 表里查不到；`nmap -sn` 全段共 **29 台 ttl=128**（占 254 的 11%）
⇒ 这是云商正常的 Windows 客户群，不是「一堆网关代答」。

## 我自己踩过的误判（写下来防复发）

第一轮我看到「多个 IP 共 MAC + 全端口静默」时，**脱口而出「这是云 SDN 网关在代答 ARP/ICMP，主机根本没上线」**。
错。两个证据把它顶翻了：

1. **`.166` 的 MAC 是独占的**，一号一 IP；共享 MAC 的只是 `.3/.4/.7/.9` 那一台（一机多 IP）。
2. **IP ID 是整个 /24 一致的 Windows 特征**，且 ping reply 的 payload 完整回显。

> 教训：**「多 IP 共 MAC」≠ 代答**。先想「一台机器买多个 IP」，再看 TTL/IP ID 是否同向。

## 定性它到底是什么角色：翻 auth.log

```bash
$ grep -a "198.51.100.166" /var/log/auth.log* | grep -aE 'Accepted|Failed'
2026-10-22T20:23:58 | Accepted root p29794
...
2026-10-23T00:27:37 | Accepted root p31075
# 总计 305 条，其中 77 条 Accepted password for root，62 个 command session
```

**它只作为客户端登录过本机，从来没被我们登录过。**
⇒ 这台机器**只装过 ssh 客户端，没跑过 sshd**。这就是「ssh 连不进来」的根因。
（Windows 10+ 自带 OpenSSH Client，拿来跑部署/巡检脚本完全合理。）

时间线：10-22 20:22 → 10-23 00:27 一直在登；之后彻底没动静（部署脚本停了 / 机器换主）。

## 最终回答

> 不是网络、不是路由、不是密钥、不是密码。
> **那台机器是 Windows，上面没有 SSH 服务端；Windows Defender 防火墙默认把所有未放行入站端口静默 DROP，只放行 ICMP echo。**
> 所以 `ssh` 必然 timeout，`nmap` 必然是 65535 全 filtered。

## 处置（只有控制台一条路）

Vapeline 面板 VNC 进去，然后按需放行（PowerShell）：

```powershell
# RDP
Set-ItemProperty -Path 'HKLM:\System\CurrentControlSet\Control\Terminal Server' -Name fDenyTSConnections -Value 0
Enable-NetFirewallRule -DisplayGroup "远程桌面"

# OpenSSH Server
Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0
Start-Service sshd; Set-Service -Name sshd -StartupType Automatic
New-NetFirewallRule -Name sshd -Enabled True -Direction Inbound -Protocol TCP -Action Allow -LocalPort 22
```

附带排查：这台机器曾经拿 `root` + 全机群通用口令登我们的机器，而现指纹是 Windows
⇒ 若老板没主动重装，要核云面板的创建时间/系统模板/是否换过 IP（小机商 IP 回收转售很勤），并轮换那个通用口令。

## 可复用命令速查

```bash
ip route get <IP>; ip neigh show | grep <IP>
for ip in <target> <ctrl-linux>; do printf "%-18s " $ip; ping -c2 -W1 $ip | grep -o "ttl=[0-9]*" | tail -1; done
nmap -Pn -n -p- --min-rate 5000 --reason <IP>
nmap -sn -n <cidr> | awk '/Nmap scan report/{ip=$NF} /MAC Address/{print ip" "$3}'   # IP→MAC 表
grep -a "<IP>" /var/log/auth.log* | grep -aE 'Accepted|Failed'                    # 它是客户端还是服务端
```
