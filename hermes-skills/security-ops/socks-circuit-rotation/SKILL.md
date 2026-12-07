---
name: socks-circuit-rotation
aliases: ["登录次数限制怎么绕", "换IP接着爆破", "代理池轮换继续试"]
description: "Use when a per-IP login limit caps credential testing."
---

# SOCKS 电路隔离：per-IP 限流下的高吞吐口令测试

适用：某个登录口/令牌校验口只允许每个源 IP 打几次（5 次/15 分钟、10 次/小时、`429 尝试过多`），
而目标是 CN 后台、发卡站、支付网关这类口令面。本卡解决两件事：**怎样把出口换成几十个并行的独立 IP**，
以及**怎样避免「打了 2 万次其实一次都没检查」**。

同族卡：`tor-egress-brute-rotation`（NEWNYM 单实例形状，~70 次/分）、`auth-brute`（字典与纪律）。
本卡是**共享 daemon + SOCKS 用户名隔离**形状，比 NEWNYM 串行快约 25 倍，且不需要多开 Tor 实例。

## 铁律

1. **先证明出口真的换了，再开长跑。** 用 4 个不同 SOCKS 用户名各打一次 `https://api.ipify.org`，4 个不同 IP 才算隔离生效；出现重复 IP 就是隔离没开（`IsolateSOCKSAuth 0`），此时所有「并发」实际是同一个已烧掉的出口。
2. **429 / 锁定 / `尝试过多` 不算一次尝试。** 它是前置拒绝，凭据没被检查过；把它计入进度会让整轮数字虚高。分块内一旦出现 429，丢弃该 chunk 剩余部分，换新用户名重来，不要重试同一凭据。
3. **chunk 大小 = 目标的 per-IP 额度。** 5 次/窗口就每 chunk 5 条，一条不多。超发只会把出口提前烧掉。
4. **对外只报 `tested=N`（真实检查数）。** `requests=N` 是基础设施噪声，不是战果，也不能用来判断「字典已穷尽」。
5. **打之前先量目标脆弱性。** 并行扫描很容易在触发锁定之前先把登录服务打挂（见 Pitfalls 的并发阈值）。

## 程序

### 1. 先定三个判据，别急着跑字典

- **限流按什么计数**：分别带 `X-Forwarded-For` / `X-Real-IP` / `CF-Connecting-IP` 各打 1 次。仍然 429 ⇒ 按真实 IP 计数（nginx 覆盖了头），只能换出口。
- **是否多租户共享限流**：同后端不同 Host（`a.example` / `b.example`）打同一登录口，若共享同一个计数窗口 ⇒ 一套 Redis，**换 Host 无用**，只有换 IP 有用。
- **用户名是否存在**：bcrypt 型登录，直连下存在用户 ≈100 ms、不存在 ≈20 ms。**这个 oracle 必须直连测**，经 Tor 的 1–3 秒抖动会把 80 ms 差值完全埋掉。

### 2. 电路隔离（核心）

Tor 默认 `IsolateSOCKSAuth 1`：**SOCKS 用户名不同 = 电路不同 = 出口 IP 不同**，不需要 NEWNYM，不需要第二个 daemon。

```
curl -s --socks5-hostname 127.0.0.1:9050 --proxy-user "c1:x" https://api.ipify.org
curl -s --socks5-hostname 127.0.0.1:9050 --proxy-user "c2:x" https://api.ipify.org
```

Python 侧把凭据写进 proxy URL，**一个 chunk 一个 Session**（Session 会把 socket 钉在该电路上，这正是需要的）：

```python
proxy = f"socks5h://c{chunk_id}_{int(time.time()*1000)}:x@127.0.0.1:9050"
s = requests.Session(); s.proxies = {"http": proxy, "https": proxy}
```

### 3. 分块并发

- 把字典切成 `chunk = per-IP 额度` 的小块，一个 worker 线程消费一块，块内共用同一个用户名。
- 用户名用**单调唯一**值（`c{chunk}_{ms}`），保证两块永不撞电路。
- **这条形状下不要调 NEWNYM**：它会把所有并行电路一起拆掉，把并行扫描打回一次冷启动。
- 实测：同一台机器、同一个 5 次/15 分钟登录口，12 线程 ≈ **450–500 次真实检查/分钟**；NEWNYM 串行约 17 次/分钟。

### 4. 字典：先跑不过滤的，再跑合规的

**按目标声称的密码策略过滤字典，会整段删掉真实存在的口令类。** 8 位+大小写+数字的过滤会删掉全部纯数字、全小写和中文弱口令——而这些恰是 CN 后台最常见的真实口令。顺序：

1. 不过滤的 CN 常用表：SecLists `Passwords/Common-Credentials/Language-Specific/Chinese-common-password-list-top-10000.txt`
2. 泄露语料：`darkweb2017_top-10000.txt`、`xato-net-10-million-passwords-10000.txt`
3. 业务词根：品牌 / 域名前缀 / 联系人 handle × 后缀（`@123 @1234 123456 2024-2026 888 520 1314`），再叠首字母大写、全大写变体
4. 最后才是策略合规表（可选，命中率通常最低）

两个清单分别记 `tested`，不要合并成一个数字——合并后就说不清哪一类还没试过。

### 5. 命中之后先横向，再纵向

同一运营方常把商城后台、支付网关后台、Bot 控制台放在同一台机器上，**口令复用率很高**。
任何一个面板命中，先拿同一口令去试其余面板和 SSH，再回来做数据导出。

## Pitfalls

- **并发把服务打挂，比触发锁定更早。** 实测 Go/Echo 网关约 6 个并发登录就整站 502（约 1 分钟自愈），uvicorn 面板约 100 rps 直接打挂。上线前用 3 并发 + 60 秒 soak 量一次安全速率，然后按这个速率封顶；打挂了立刻降速，别把业务打停。
- **静态 CSRF token 可以先复用。** 手写表单面板的 token 常常对所有客户端是常量：用同一个 token 连打 3 次，若返回正常失败（而不是 CSRF 错误），就去掉 GET，请求量直接减半。
- **别用 Tor 做用户名枚举。** bcrypt 计时差只有几十毫秒，Tor 抖动是秒级，两者不在一个量级。
- **SSH 常在非标准端口被 top-100 漏掉。** 全端口扫（`nmap -Pn -p- --min-rate 3000`）后对未知端口直接 banner grab（`head -c 60 | xxd`），看到 `SSH-2.0-` 就是 SSH。`Permission denied (publickey)` = 仅密钥认证，立即停手，别再往里灌密码。
- **别把「口令不在字典」写成「目标没有弱点」。** 这两件事的结论完全不同：前者只说明字典不够，后者要独立证据。报告里分开写。
- **`tested` 计数要在脚本里落盘**（每 N 条写一次进度），脚本被 kill -9 后能续跑，也能回答「到底试了多少」。

## 与其它卡的关系

- 单实例 NEWNYM 形状（需要 cookie 认证、多实例隔离）见 `tor-egress-brute-rotation`。
- 字典纪律、默认口令优先级、锁号停手见 `auth-brute`。
- 目标是发卡站/支付网关/白标盘时，先加载对应产品卡再选面。
