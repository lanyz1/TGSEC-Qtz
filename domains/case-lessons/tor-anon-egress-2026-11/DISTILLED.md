# Tor 匿名出口自动化（2026-11）— 工程蒸馏

> 793 行实战方案。工程要点已进技能卡
> `tor-newnym-cookie-rotation/references/tor-guard-engineering.md`，此处留设计决策与踩坑。

## 一、为什么需要「工程化」而不是「会跑 tor」

单次 `tor + curl` 谁都会。真正的作业需要三件事同时成立：

1. **确定性**：每个请求都确实走 Tor，Tor 掉线时**宁可报错也不泄漏真实 IP**；
2. **可轮换**：多实例、独立 cookie、批量 NEWNYM，出口池可控；
3. **可预检**：开工前用三问自证，测量数据不带污染。

## 二、三层架构

| 层 | 文件 | 职责 |
|---|---|---|
| 实例管理 | `tor_guard.sh` | 起/停/查隔离实例、多实例端口分配、NEWNYM 触发 |
| 会话层 | `anon_session.py` | `AnonSession`：强制 `socks5h`、`refuse_bare=True`、可选每请求换出口 |
| 预检层 | `anon_check.py` | 出口 IP ≠ 直连 IP；DNS 走 Tor；NEWNYM 前后变化 |

## 三、三条不可妥协的决策

1. **`socks5h://` 不是 `socks5://`** —— `socks5` 本地解析 DNS，你访问的域名泄漏给本地网络/ISP；
   `socks5h` 把解析交给出口。`AnonSession` 自动纠正，防手误。
2. **`refuse_bare=True`** —— Tor 挂了就 `raise`，绝不静默走直连。
3. **torrc 关四个服务位** —— `ORPort 0` / `ExitRelay 0` / `BridgeRelay 0` / `SocksPolicy reject *`
   （只许 127.0.0.1）。不做出口节点既避免被当跳板，也避免信誉面。

## 四、多实例

```
实例 N: SocksPort 9050+N*10  ControlPort 9150+N*10  DataDirectory /tmp/torinstN
```

独立 DataDirectory ⇒ 独立 `control_auth_cookie` ⇒ 独立 NEWNYM。
轮换后**逐实例验证出口变化**（NEWNYM 前后 `api.ipify.org` 必须变），
不能假设「发了 NEWNYM 就换了」。

## 五、踩坑

- **`CookieAuthentication 1` 默认开**：裸 `AUTHENTICATE` 返回 514 → 必须读 `control_auth_cookie` 做 hex 认证；
- **扫描器不吃 SOCKS**：`nmap -sS` 是原始包，必须 `-sT` 全连接；proxychains 只代理 TCP connect；
- **`requests` 的 `proxies` 只写 `http`** 会漏 https 流量 → 两个 key 都要写；
- **共享出口池**：同一出口可能被别人打限流，命中率突降先查出口再怀疑字典；
- **Tor 出口打国内目标常被 CF/WAF 拦**，先小样本测通过率；
- 出口池轮换不等于**身份**轮换：带 cookie/token 的会话换 IP 反而触发风控，
  要区分「枚举阶段换出口」与「会话阶段绑出口」。

## 六、存量脚本升级

`grep -rl 'requests.Session()' tools/ --include='*.py'` → 逐个替换为
`try: from anon_session import AnonSession; sess = AnonSession() except ImportError: sess = requests.Session()`。
不要 sed 一把梭（多行赋值/缩进会坏）。
