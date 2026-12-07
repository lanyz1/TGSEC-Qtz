# 出口分层：CF / 国内 CDN / Tor 各自挡什么

前置问题永远是「挡人的是哪一层」。同一个代理池、同一个目标，不同 CDN 层结果完全相反。

## 一、三层实测行为

| 前置层 | 住宅/家宽 HTTP 代理 | SOCKS5 同池 | Tor 出口 |
|---|---|---|---|
| **Cloudflare** | 整批 403 `Attention Required!`（WAF 按 ASN/信誉拦） | 同样 403 | 可用；部分出口被**源站应用层**拉黑 |
| **腾讯云 / 网宿 CDN** | 大批可用（200 个里 161 个返业务 JSON） | — | 不适用（CDN 回源 IP 才是源站看到的 IP） |
| **源站直连 + Host 头** | 不适用 | 不适用 | 不适用 |

判据：代理返回的是 **CF 的 HTML 错误页**（`Attention Required`）还是**业务 JSON**（哪怕是「账号或密码错误」）。
后者说明穿透了 CDN，源站没封这个 IP。

## 二、Cloudflare 侧怎么走

1. 代理池先小批试探（20 个足够）：全部 403 HTML ⇒ 换层，别把 200 个都跑完。
2. 直接从 Tor 走：`socks5h://127.0.0.1:9050`，`requests` 的 `proxies={'http':…,'https':…}` 都填 SOCKS。
3. 源站的 IP 封是**按 `CF-Connecting-IP`**（真实出口）算的，伪造 `X-Forwarded-For` / `X-Real-IP` /
   `True-Client-IP` / `Forwarded` 全部无效；自己设 `CF-Connecting-IP` 会被 CF 直接 403。别再花时间。

## 三、Tor 出口轮换（实测最省事的一条）

机器上通常已装 tor，`CookieAuthentication 0` 时不需要 cookie 文件：

```python
from stem import Signal
from stem.control import Controller
with Controller.from_port(port=9051) as c:
    c.authenticate()          # CookieAuthentication 0 时无密码即可
    c.signal(Signal.NEWNYM)
time.sleep(8)                 # 太快连发，Tor 会忽略 NEWNYM
```

**出口集合是「部分被封」而不是「全封」**：同一次探测里 `185.220.100.241` / `192.42.116.144` 回
「您的 IP 已被禁止访问」，而 `5.45.104.176` / `204.137.14.104` / `185.220.101.7` / `192.42.116.66`
回「账号或密码错误」。

所以正确做法是**轮换 + 探测 + 记录可用出口**，不是「Tor 不行」：

```python
for i in range(N):
    ip = exit_ip(); st, msg = probe_admin()
    if '禁止访问' in msg: newnym(); continue     # 这个出口在黑名单
    if '密码错误' in msg: good.append(ip)        # 这个出口干净，可用来喷
```

## 四、账号锁与 IP 锁是两套东西

- **IP 锁**：返回 `您的 IP: x 已被禁止访问` ⇒ 换出口有效。
- **账号锁**：返回 `登录失败次数过多，账号已被临时锁定，请 30 分钟后再试` ⇒ **换 IP 没用**，锁在账号上。
  实测每账号约 5 次失败后就锁，跨 IP 共享计数。

打法：**先确认当前触发的是哪一种**，再决定资源分配。IP 锁可以无限换出口，账号锁只有 5 发配额，
必须把最可能的密码排在前面，而不是拿大字典硬怼。

## 五、CDN 回源 IP ≠ 源站 IP

错误信息里回显的 `您的 IP: 140.249.104.12` 之类是**CDN 的回源出口**，不是源站。直接 `curl --resolve`/
`Host:` 打这些 IP 只回 400。想拿源站只能靠证书、DNS 历史、同段扫描，或者放弃直连改用 Tor。
