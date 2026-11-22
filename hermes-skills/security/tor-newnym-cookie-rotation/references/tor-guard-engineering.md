# Tor 匿名出口工程化封装（三层）

> 从 2026-11 一份 793 行的实战方案蒸馏。本卡管 NEWNYM 与测量纪律，这里管**把 Tor 变成脚本可直接用的出口层**。

## 分三层，不要混在一起写

| 层 | 文件 | 职责 |
|---|---|---|
| 实例管理 | `tor_guard.sh` | 起/停/查隔离实例，多实例端口分配，预检 |
| 会话层 | `anon_session.py` | `AnonSession` 类：强制 `socks5h`、`refuse_bare`、可选每请求换出口 |
| 预检层 | `anon_check.py` | 开工前验：出口 IP ≠ 直连 IP；DNS 解析确实走 Tor；NEWNYM 生效 |

## 关键决策（三条，错一条就泄漏）

### 1. 必须 `socks5h://`，不是 `socks5://`

```
socks5://   → 本地解析 DNS → 你访问的域名裸露在本地网络/ISP → 泄漏
socks5h://  → 远端（Tor 出口）解析 DNS → 查询也走 Tor
```

`AnonSession` 在 `__init__` 里把所有 `socks5://` 自动纠正为 `socks5h://`，防手误。

### 2. `refuse_bare=True`（默认开）

```python
# True：Tor 挂了 → 直接报错，宁停不发 → 不会泄漏真实 IP
sess = AnonSession(refuse_bare=True)
# False：Tor 挂了 → 警告但继续发 → 真实 IP 暴露
```

唯一允许 `False` 的场景：查自己的出口 IP（`api.ipify.org`）。

### 3. torrc 必须关掉四个服务位

```
DNSPort 5353                # 本地 DNS 走 Tor
AutomapHostsOnResolve 1     # .onion 自动解析
SocksPolicy accept 127.0.0.1
SocksPolicy reject *        # 只许本机
ORPort 0                    # 不做中继
ExitRelay 0                 # 不做出口节点
BridgeRelay 0               # 不做桥接
```

不做出口节点这条同时避免被别人拿去当出口（法律与信誉面）。

## 多实例端口分配

```
实例 1: SocksPort 9050  ControlPort 9150  DataDirectory /tmp/torinst1
实例 2: SocksPort 9060  ControlPort 9160  DataDirectory /tmp/torinst2
实例 3: SocksPort 9070  ControlPort 9170  DataDirectory /tmp/torinst3
```

每个实例独立 DataDirectory → 独立 `control_auth_cookie` → 独立 NEWNYM。
并发轮换时**逐实例验证出口变化**（同一 socks 端口请求 `api.ipify.org`，NEWNYM 前后必须变）。

## 预检三问（开工前必跑）

1. 出口 IP ≠ 本机直连 IP？
2. `curl --socks5-hostname 127.0.0.1:9050 https://api.ipify.org` 能通？
3. NEWNYM 前后出口 IP 确实变了？

三问任一不成立 → 后面所有测量数据作废，别开跑。

## 批量升级已有脚本

存量脚本多是 `sess = requests.Session()`。一行模式替换（**先备份**）：

```python
try:
    from anon_session import AnonSession
    sess = AnonSession()          # socks5h + refuse_bare
except ImportError:
    sess = requests.Session()     # 无 Tor 环境回退
```

用 `grep -rl 'requests.Session()' tools/ --include='*.py'` 先列清单，再逐个改；不要 sed 一把梭（缩进/多行赋值会坏）。

## 与扫描器配合

```bash
# curl
curl --socks5-hostname 127.0.0.1:9050 https://target/

# proxychains（nmap/sqlmap 用 TCP 代理链）
# /etc/proxychains.conf: socks5 127.0.0.1 9050
proxychains4 -q nmap -sT -Pn -p 443 target

# sqlmap
sqlmap -u '<url>' --proxy=socks5://127.0.0.1:9050 --delay=1
```

注意：`nmap -sS`（原始包）不走 SOCKS，必须 `-sT` 全连接。

## 坑

- Tor 出口连国内目标常被 CF/WAF 挡；先小样本测通过率，别拿全量字典碰。
- 新建实例默认 `CookieAuthentication 1`，裸 `AUTHENTICATE` 会 514 → 见主卡。
- 出口 IP 池是共享的，同一出口可能被别人打到限流；命中率突降先查出口，不要先怀疑字典。
