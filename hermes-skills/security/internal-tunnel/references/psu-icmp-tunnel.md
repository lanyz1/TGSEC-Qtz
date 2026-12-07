# PSU — ICMP 隧道（pingSmugglerUpgraded）

来源 `J4ck3LSyN-Gen2/pingSmugglerUpgraded`，`PSU.py` 462 行，scapy + cryptography。
**没有 TCP 握手、没有重传、没有拥塞控制**——靠 ICMP echo 封装双向字节流。

## 协议规格（可直接照实现）

```
HEADER_FORMAT = "!HB"        # uint16 BE connID + uint8 flags
HEADER_SIZE   = 3

FLAG_SYN  = 0x01
FLAG_FIN  = 0x02
FLAG_DATA = 0x04
CONN_ID_MAX = 65535
```

**线上包结构**：

```
IP(dst=peer) / ICMP() / AES-128-CBC( IV(16B) || PKCS7-padded( header(3B) || payload ) )
```

IV 随机生成、**明文前置**在密文前 16 字节（`encPayload[:16]` 取 IV，`encPayload[16:]` 是密文），PKCS7 按 128 位块填充。

## 两端职责

**客户端（`connect` 模式）**
1. 本地开 TCP listener（相当于本地 SOCKS 入口）
2. 每来一条本地连接 → 分配 `connID`（0..65535）
3. 发 `SYN` 包（`struct.pack("!HB", connID, FLAG_SYN)` 加密后塞进 ICMP payload）
4. 本地读到数据 → `DATA` 包（header + data 一起加密）
5. 本地关闭 → `FIN` 包
6. 后台 `sniff(filter='icmp')` 收对端包 → 解密 → 按 `connID` 找到本地 socket → `sendall`

**服务端（`listen` 模式）**
1. `sniff(filter='icmp')` 抓所有 ICMP
2. 解密 payload，取 `connID` + `flags`
3. `SYN` 且 `connID` 不在 sessions → 新建 `socket.connect((rHost, rPort))`，存入 `sessions[connID]`
4. 连不上 → 回 `FIN`
5. `DATA` → 转发到远端 socket
6. `FIN` → `close()` + `del sessions[connID]`

对端地址取自包头 `packet[IP].src`，不信任 payload 内的地址。

## 关键约束

- **需要 root / `CAP_NET_RAW`**：scapy 裸构 ICMP
- **单包上限** = MTU − IP头(20) − ICMP头(8) − 协议头(3) − IV(16) − PKCS7填充(1..16)。以太网 MTU 1500 时有效载荷约 **1400 B 左右**
- **无重传**：丢一个 ICMP 就丢一段字节流，TCP over 这层会卡死。适合文件外带/短命令，不适合交互式 shell 大流量
- **connID 是 uint16 且无回收逻辑**：最多 65535 条并发/累计连接，长跑会耗尽
- ICMP 被防火墙全禁的环境直接失效；只能过「允许 ping」的网络

## 子命令

`send` / `recv` / `connect` / `listen` / `genkey`

## 什么时候用它

- 目标只放行 ICMP，TCP/UDP 全封（典型：只允许 ping 的隔离网段）
- 需要一条**不需要落地监听端口**的低带宽外带通道
- 注意：现代 EDR/NDR 对「ICMP 大包 + 高频 + payload 非标准」高度敏感；`ping -s 1400` 连续打就是明显特征

## 加固/检测侧

- 抓 ICMP payload 长度分布：正常 ping 是固定 32/56/64 字节，隧道是 1400 附近且长度随机
- 检测 ICMP payload 熵值（加密后接近均匀分布，正常 ping 是低熵填充）
- 统计单对 IP 的 ICMP 包速率与 connID 递增值
