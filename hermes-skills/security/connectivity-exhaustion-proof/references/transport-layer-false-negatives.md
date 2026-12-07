# 传输层 / 协议层假否矩阵（2026-11 补）

主卡 18 类清单管「有没有试过这个类目」；本文件管**这一类里最容易把「通」测成「不通」的十种机制**。
每条格式：症状 → 机制 → 判据命令 → 结论口径。

---

## 1. UDP 静默 ≠ 不通（最高频误判）

**症状**：`nmap -sU` 全 `open|filtered`，或自写探测发空包零回应，于是写「UDP 全关」。

**机制**（三种完全不同的原因，回显一样）：

| 回显 | 含义 | 能推出的结论 |
|---|---|---|
| 收到 UDP 响应 | 应用在跑 | 服务存在 |
| ICMP type3 code3（port unreachable） | 包到了主机，**没有监听** | 主机活、端口关 |
| 完全静默 | ①防火墙 DROP ②应用不响应非法包 ③ICMP 被限速 | **什么都不能推** |

**判据**：必须发**该协议的合法请求**，不是空包。

```bash
# DNS：真实查询（dig 默认就会重试，看 status 字段）
dig +time=2 +tries=1 @T example.com A
#   NOERROR + 有 ANSWER  = 服务在、且能出网
#   REFUSED              = 服务在、策略拒绝（递归关闭）
#   SERVFAIL             = 服务在、上游坏
#   超时                 = 静默，什么都没证明

# NTP：48 字节客户端包，看 LI/VN/Mode 回显
python3 -c "import socket;s=socket.socket(2,2);s.settimeout(2);s.sendto(b'\x1b'+47*b'\0',('T',123));print(s.recvfrom(48)[0][:4].hex())"

# SNMP：必须带 community，v3 要带 usm 参数；空包一定不回
snmpget -v2c -c public -t 2 -r 0 T 1.3.6.1.2.1.1.1.0
```

**结论口径**：`UDP 53 静默` 只能写「未见响应（可能被 DROP 或服务不回非法/受限请求）」，**不写「DNS 未开放」**。
只有拿到 ICMP port unreachable 才能写「端口关闭」。

---

## 2. QUIC / HTTP-3：443/UDP 静默是常态

**症状**：TCP 443 通、UDP 443 静默 → 写「无 HTTP/3」。

**机制**：QUIC 只对**格式正确的 Initial 包**回应；随机字节 / 空包 100% 被静默丢弃（RFC 9000 §5.2 要求）。
此外 QUIC 常见只对已缓存的 Retry token 或大 Initial（≥1200 字节）响应。

**判据**（唯一可信方式是跑真 QUIC 栈）：

```bash
curl -sS --http3-only -o /dev/null -w '%{http_version} %{http_code}\n' https://T/    # 期望 3 / 200
# curl 无 http3 支持时：
#   curl -V | grep -i http3      -> 空则本机 curl 不支持，结论写「未测」
#   ngtcp2 / quiche 客户端：examples/client T 443
# Python：aioquic
python3 -c "import aioquic" 2>/dev/null || echo "no aioquic -> UDP443 结论=未测"
```

**结论口径**：没有 QUIC 客户端 ⇒ 写「未测」，**绝不写「不支持 HTTP/3」**。
CDN 场景下 HTTP/3 常在边缘开、回源不开；UDP 443 通不通与源站无关。

---

## 3. IPv6 双栈不一致（happy eyeballs 掩盖）

**症状**：`curl https://T` 秒回 200，但 `nmap -6` 全 filtered；或 AAAA 有记录、v6 完全不通。

**机制**：glibc/curl 的 happy eyeballs 默认 200ms 后 v6 落后就切 v4，**用户看不到 v6 已死**。
反过来：只有 v6 可达（v4 被墙）时，v4 探测全 filtered，但站点实际活着。

**判据**：

```bash
dig +short AAAA T
curl -6 -sS -m 5 -o /dev/null -w 'v6 %{http_code} %{time_connect}\n' https://T/
curl -4 -sS -m 5 -o /dev/null -w 'v4 %{http_code} %{time_connect}\n' https://T/
nmap -6 -Pn -p 22,80,443 T
# 强制单栈 + 固定 IP，绕开 DNS 轮询：
curl -6 --resolve T:443:[2001:db8::1] https://T/
```

**结论口径**：必须**分栈写**。`v4 通 / v6 filtered` 是常见形态，不等于「目标不可达」；
只测一栈就下「不可达」结论 = 假否。

---

## 4. MTU / MSS 黑洞：握手成功、大包必死

**症状**：TCP connect 成功（有 RTT），小请求（HEAD / 短 GET）正常，**稍大的请求或响应卡死超时**；
或 TLS 握手在 ClientHello（>1.4KB，带 SNI+ALPN+key_share 时常见）就挂住。

**机制**：路径 MTU 小于本机 MSS，中间设备丢 ICMP `fragmentation needed`（PMTUD 黑洞），
大包被静默丢弃。PPPoE（1492）、IPsec/VXLAN（1400 上下）、部分云 SLB 常见。

**判据**（二分法，root 才有 DF 权限）：

```bash
# Linux：-M do = 禁止分片，1472+28=1500
for s in 1472 1400 1380 1300 1200; do
  ping -M do -s $s -c 2 -W 2 T >/dev/null 2>&1 && { echo "MTU>= $((s+28))"; break; } || echo "fail $s"
done
# 无 root / ICMP 被禁时的应用层判据：同一 URL 小 body vs 大 body
curl -sS -o /dev/null -w 'GET  %{http_code} %{size_download} %{time_total}\n' https://T/
curl -sS -o /dev/null -w 'POST %{http_code} %{size_download} %{time_total}\n' -X POST --data-binary @/dev/zero --max-filesize 0 https://T/ 2>/dev/null
# 或直接下大文件，看是否在固定字节数处卡住（典型 1400 附近）
curl -sS -o /dev/null -w '%{size_download} %{time_total}\n' --max-time 20 https://T/big.bin
```

**结论口径**：`connect 成功 + 固定字节处卡死` = 写「疑似 MTU 黑洞（PMTUD 被丢）」，
并用 `--tlsv1.2 --no-alpn`（缩小 ClientHello）复测确认。

---

## 5. SNI / ECH / ALPN 三层错位

**症状**：`curl https://IP` 拿到证书，但域名不对；或域名正确 SNI 却回 421 / 握手失败。

**机制**：

- 同一 IP 多 vhost：无 SNI 或 SNI 不在表里 → 回**默认 vhost** 的证书（不是目标站）。
- **ECH 开启**：外层 SNI 是 `public_name`（如 `cloudflare-ech.com`），真实名加密在 inner ClientHello。
  `openssl s_client -servername 真名` 看到的是外层，**无法用证书反证归属**。
- **ALPN 不匹配**：只支持 h2 的边缘对 `http/1.1` 回 421 Misdirected Request；对空 ALPN 直接断。

**判据**：

```bash
# 逐层拆：证书 / ALPN / 协商版本
openssl s_client -connect T:443 -servername <域名> -alpn h2,http/1.1 </dev/null 2>/dev/null \
  | grep -E 'subject=|issuer=|ALPN|Protocol *:'
# ECH 探测：DNS 里 type 65 (HTTPS) 记录带 ech= 参数即为开启
dig +short HTTPS T
```

**结论口径**：证书 CN ≠ 目标域 ⇒ 写「该 SNI 未在此 IP 上配置（回默认 vhost）」，**不写「目标不在此 IP」**；
ECH 开启时**放弃证书归属判定**，改用应用层独有接口指纹。

---

## 6. TCP 半开：connect 成功但应用零响应

**症状**：connect 有明确 RTT 返回，之后不读不写就超时（或读到 0 字节立即 close）。

**机制**（三种）：

1. SYN queue / accept queue 满（`somaxconn` 打满）→ 内核完成握手但应用不 accept。
2. 中间设备（SLB/F5）**代替后端回 SYN-ACK**（半代理），后端挂了它照样握手。
3. 应用 accept 后 hang 在初始化（DB 连接池耗尽等）。

**判据**：

```bash
# 计时 + 读字节：区分「网络层慢」与「应用层挂了」
curl -sS -o /dev/null -w 'code=%{http_code} conn=%{time_connect} ttfb=%{time_starttransfer} total=%{time_total}\n' --max-time 8 https://T/
# conn 很小 + ttfb 超时  => 网络通、应用不回
# conn 就很大            => 网络层问题（路由/拥塞/MTU）
```

**结论口径**：`connect 成功 + ttfb 超时` 写「TCP 可达、应用层无响应（疑似后端不可用或半代理）」；
这与 `filtered`（connect 就超时）是**两个不同结论**，不得混写。

---

## 7. ICMP 语义细分（禁 ping ≠ 死）

| 回显 | 含义 |
|---|---|
| Echo Reply | 通 |
| 无 | **不证明死活**（大量主机/云默认丢 ICMP） |
| Destination Unreachable, code 3 (port) | 主机活，UDP 端口无监听 |
| Dest Unreachable, code 13 (admin prohibited) | 有防火墙策略显式拒绝（**比静默有价值**：说明有设备在管） |
| Dest Unreachable, code 1 (host) | 路由/ARP 层不通（可能是本地问题） |
| TTL exceeded | 路由环路（traceroute 有用） |

**铁律**：判 IP 死活用 TCP `closed`（RST）而不是 ping。`nmap -Pn` 永远带 `-Pn`。

---

## 8. 本机资源耗尽 → 假 filtered

**症状**：同一目标并发扫到中途开始大面积超时/拒绝，换机器立刻正常。

**机制**：

- NAT conntrack 表满（`nf_conntrack: table full, dropping packet`）→ 新连接被**本地内核**丢掉，看着像目标 DROP。
- 临时端口耗尽（`Cannot assign requested address`）→ `TIME_WAIT` 堆积。
- 文件句柄耗尽（`Too many open files`）。

**判据**：

```bash
cat /proc/sys/net/netfilter/nf_conntrack_count /proc/sys/net/netfilter/nf_conntrack_max 2>/dev/null
ss -s | head -5                     # timewait / estab 数量
ulimit -n; cat /proc/sys/net/ipv4/ip_local_port_range
dmesg | tail -20 | grep -iE 'conntrack|drop|nf_'    # 内核侧证据
```

**处置**：降并发（`--min-rate` 降到 500 以下）、拆批次、扩 `ip_local_port_range`、
或换出口。**先把本地洗干净再谈目标结论**，否则整批扫描结果作废。

---

## 9. 端口敲击（knockd / fwknop / SPA）

**症状**：全端口 `filtered`，无任何 banner；但同一 IP 的 HTTP 首页显示服务在跑（或他人能连）。

**机制**：默认 DROP 全部，收到**特定序列**（如 7000→8000→9000 的 TCP SYN）
或**加密单包（fwknop SPA，UDP 62201）**后才临时放行源 IP（常见 30–300s）。

**判据**：无法盲猜序列（空间过大）。可做的三件事：

1. 抓被动流量看是否有固定端口被反复短连（同网段其他攻击者的敲击痕迹）。
2. 若拿到主机 shell：`ps aux | grep -E 'knockd|fwknopd'`、`cat /etc/knockd.conf`。
3. 结论写「疑似端口敲击保护（默认 DROP + 无 banner + 已知服务在建）」，**不写「无服务」**。

**注意**：敲击窗口内探测必须**同一源 IP**，换出口等于白敲。

---

## 10. 代理语义：`socks5` 与 `socks5h` 结论不同

**症状**：同一目标，本机 curl 通、经代理 curl 不通（或反之），且代理侧日志看不到目标域名。

**机制**：

- `socks5://` → **本地**做 DNS 解析，把 IP 交给代理。若本地解析被污染/失败，代理连的是错 IP；
  目标若是内网名/只有代理侧能解析的名字，必然失败。
- `socks5h://` → **远端**（代理侧）解析域名。跨境/内网/被污染场景必须用这个。

**判据**：

```bash
curl -sS --socks5-hostname 127.0.0.1:1080 -o /dev/null -w 'h %{http_code}\n' https://T/   # 远端解析
curl -sS --socks5        127.0.0.1:1080 -o /dev/null -w 'l %{http_code}\n' https://T/   # 本地解析
# 两者结论不同 ⇒ 差异来自 DNS 位置，不是目标状态
```

**结论口径**：`h 通 / l 不通` 写「本地 DNS 解析错误或被污染」，**不写「目标不可达」**。
Hermes 的 `proxy` 配置项同理（`socks5` vs `socks5h`），改配置后必须重测而不是沿用旧结论。

---

## 采样纪律（所有类目通用）

单次探测**不下结论**。最低配：

- **3 次 × 3 个时间点**（间隔 ≥30s），记录 `min/median/max` RTT 与成功率。
- 结果不稳定 ⇒ 归类「**间歇可达**」，写清窗口与频率，不写「通」也不写「不通」。
- 有条件的：**2 个不同出口（不同 ASN）各测一遍**。两出口结论矛盾 ⇒ 其中之一被中间层污染，全部降级。
- 任何「否」必须附：对照组结果（死端口 / 已知阳性）+ 本机资源状态（§8）。

---

## 与主卡的关系

- 本文件 = 「这一类里怎么测才不算假否」。
- 主卡 = 「15（现 18）类是否都覆盖 + 四要素报告口径」。
- `host-reachability-verification` = 「单次探测本身可不可信（中间层撒谎、失败码）」。

三层叠加才构成一条能进报告的连通性结论。
