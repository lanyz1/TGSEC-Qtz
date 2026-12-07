# SOCKS 认证隔离轮换出口（单端口 / 免 NEWNYM）

Tor 默认开 `IsolateSOCKSAuth`：**同一个 SocksPort 上，SOCKS 用户名不同 = 不同电路 = 不同出口 IP**。不需要控制端口、不需要 cookie、不需要多实例。

## 用法

```python
def proxies(tag):
    u = 'socks5h://%s:x@127.0.0.1:9050' % tag   # 密码字段被忽略，随便填
    return {'http': u, 'https': u}
```

`requests` / `urllib` / `curl` 都可以：

```bash
curl --socks5-hostname tagA:x@127.0.0.1:9050 https://api.ipify.org
curl --socks5-hostname tagB:x@127.0.0.1:9050 https://api.ipify.org
```

## 先自证隔离生效

```python
for tag in ['s1','s2','s3','s4']:
    print(tag, requests.get('https://api.ipify.org', proxies=proxies(tag), timeout=40).text)
```

四个不同 IP = 隔离生效；全一样 = 该 SocksPort 关了 `IsolateSOCKSAuth`，退回 NEWNYM 路线。

## 按封禁阈值分批

目标按「每 IP N 次失败封禁」计时，就按 N 给每个 tag 分配配额：

```
一个 tag = N 个凭据 → 换下一个 tag，上一批试到哪要落盘续跑
```

实测：8 个 tag、单次往返 2–4s，**约 6.7 次真实校验/秒**持续跑，不触发单 IP 阈值。

## 纪律

- **出口变了不等于账号解锁**：如果响应变成「失败次数过多已被锁定」，锁定是按账号计时的，换 IP 无效，只能等窗口或换账号。
- 硬封禁（`您的 IP ... 已被禁止访问`）命中的 tag 直接划掉，别复用——目标会把整段 Tor 出口拉黑。
- 高命中率面用低配额快轮换；低命中率面别在出口上烧时间，先回去做账号名册。
- 并发 worker 共用「同一 tag」= 共用同一条出口，等于单 IP 预算配 N 倍噪声；要并发就给每个 worker 独立 tag。
