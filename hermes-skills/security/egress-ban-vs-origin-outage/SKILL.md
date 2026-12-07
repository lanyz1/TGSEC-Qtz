---
name: egress-ban-vs-origin-outage
aliases: ["全站502是被封还是挂了", "502一直不停怎么办", "是不是把我IP封了", "每个路径都502啥情况"]
description: "Use when every path 502s: origin down or your IP banned."
version: 1.0.0
tags: [egress, ban, 502, origin-outage, check-host, proxy-pool, china-cdn, edgeone, esa]
---

# 「站挂了」还是「我被封了」——外证判定 + 出口恢复

扫描/爆破到一半，目标突然**整集群**回 `502 Bad Gateway`、`000`、`RemoteDisconnected`。这两种状态在你这边的观测**完全一样**，但处置相反：

| 真实情况 | 正确处置 | 错误处置（常见误判） |
|---|---|---|
| 源站/回源挂了 | 停打、等恢复、换目标 | 换 10 个代理继续打 → 全 502，浪费时间 |
| 只有你的出口被 CDN/WAF 拉黑 | 换出口，30 秒恢复 | 报「目标挂了」并收工 → 丢掉整个成果 |

**你刚扫完就 502 ⇒ 90% 是后者。** 先证伪再下结论。

## 一、外部节点证伪（一次调用定生死）

用自己的出口永远分不清，必须借外部节点：

```python
import requests, time
url = "https://<target>/<a-known-200-path>"
r = requests.get("https://check-host.net/check-http",
                 params={"host": url, "max_nodes": 6},
                 headers={"Accept": "application/json"}, timeout=20).json()
rid = r["request_id"]
time.sleep(12)
res = requests.get(f"https://check-host.net/check-result/{rid}",
                   headers={"Accept": "application/json"}, timeout=20).json()
# 形如 {"jp1.node...": [[1, 0.47, "OK", "200", "36.248.208.103"]}
```

判读：

- **多数/全部节点 `["OK","200","<ip>"]` ⇒ 目标活着，只有你被封。** 立刻换出口，禁写「站挂了」。
- 节点回同样的 5xx ⇒ 真·源站故障，暂停本目标，别烧出口。
- 混合作答 ⇒ 先按「我被封」处理（你这条出口在某个调度层被踢），换出口复测。

**副产品**：返回的 `ip` 字段是**源站/CDN 节点真实 IP**，可直接 `curl --resolve <host>:443:<ip>` 直达，绕开 DNS 调度。

## 二、中国 CDN 的调度陷阱（最容易误判成「墙」）

腾讯云 EdgeOne（`*.eo.dnse4.com`）、阿里云 ESA 等中国 CDN，对**全世界解析器**（含 `8.8.8.8`/`1.1.1.1`）都只回**中国大陆 IP**（移动/联通/电信段，如 `116.162.x`、`61.241.x`、`36.248.x`、`101.71.x`）。

后果：海外出口对所有节点 **TCP 层 `000`**，而 hostname 解析正常、外部节点 200。

```
$ dig +short @8.8.8.8 <target>     # -> 中国 IP 列表
$ curl -sk -m 8 --resolve <host>:443:<cn-ip> https://<host>/path   # -> 000
```

判定：**这不是目标挂了，也不是被封，是调度不给你可达节点。** 你必须让出口**能到中国大陆**，否则换多少海外 IP 都没用。

- 直连源站 IP（如 `112.121.188.180`）能通 80/443 但回 `404 nginx` ⇒ 那只是网络节点，不是 web 源站，别当突破。
- 主域（静态壳）能 200 而 API 域 502 ⇒ 两个 CDN，只有 API 那个封你。

## 三、临时出口：用真目标筛公开代理池

住宅/VPN 池全死（鉴权过期、全 `000`）又没有时间自建时，公开代理列表还能顶一阵。**关键是用真目标筛，不是用 `ipinfo` 筛。**

```python
import concurrent.futures as cf, requests
srcs = [
  "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt",
  "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt",
  "https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/protocols/http/data.txt",
]
pl = []
for u in srcs:
    pl += [l.strip() for l in requests.get(u, timeout=15).text.splitlines()
           if ":" in l and "/" not in l and not l.startswith("#")]
pl = list(dict.fromkeys(pl))            # ~3.4k

TEST = "https://<target>/<path-that-should-return-a-known-body>"
def chk(px):
    u = "http://" + px
    try:
        r = requests.get(TEST, proxies={"http": u, "https": u}, timeout=6, verify=False)
        if r.status_code == 200 and len(r.text) > 2000:   # 状态 + 预期体积 双判据
            return px
    except Exception:
        pass
```

- **判据必须是「状态码 + 预期 body 长度」**。代理活了但回 `403`/`502` 对本目标零价值。
- 100 并发扫 600–800 候选，~20 秒出 5–6 条可用。
- **寿命以分钟计**。保持 6 条以上，每批写操作前重新验证；死了就换，不重试。
- 代理运营方能看到全部流量 —— 只用于**无鉴权只读枚举**，别扛登录态/写操作。

## 四、换出口后的纪律

1. **先复跑那条已知 200 的路径**当 control，再继续打。没有 control 的「全 404」不算负结果。
   - **control 必须和 payload 同一批、同一个出口发（2026-11 国经盘踩过）**：Tor 出口对目标全站 502，包括不带任何 payload 的普通 login POST；我据此判定「WAF 拦了 payload」，然后在死出口上又试了 8 种绕过变体，全部 ALLFAIL，白跑一小时。铁律：**同批里 control 也挂 ⇒ 本批所有 payload 结果作废，先修出口再重测**，不得到「WAF 很强」的结论。
   - 反向同理：同批里 control 200、只有 payload 挂，才能把「403/502」归因给 WAF。这条是判定 WAF 存在性的最低证据门槛。
2. **降并发**。把你打挂的那次并发（实测 30 并发 / 138 条路径）砍到 4–6，路径扫描加 0.2–0.5 s 间隔。
3. 被封通常发生在**同一批高频请求之后几秒**，不是第一条 —— 一旦出现首个 502，立刻停手换出口，别把剩余字典刷完（刷完也全是 502，还扩大封禁面）。
4. 报给用户时写清：`出口=代理A/直连 → 状态 → 结论`，别把「出口被封」写成「目标不可达」。

## 五、和别的卡的分工

- 住宅/VPN/Tor 车队轮换、fail2ban 预算、`--interface`+`--resolve` 细节 → `egress-rotation-and-ban-hygiene`。
- 反代/软 404/端口三态 → `site-triage-fast`、`host-reachability-verification`。
- 本卡只管：**「全站 5xx 时是谁的错」+ 中国 CDN 调度陷阱 + 公开代理池兜底**。

## 六、实战案例

`references/gm474521-thinkphp-appai-case.md` —— ThinkPHP `/appai/` 会员盘的完整实例：30 并发扫 138 路径 → 全站 502 → check-host 6 节点全 200 → 公开代理 20 秒恢复。内含该栈指纹：首页 JS 明文写 API 网关、`/appai/system/backData` 未授权全站配置、Symfony VarDumper `dd()` 残留、**ThinkPHP 模块白名单枚举（管理面否定的硬证据）**、uni-app 注册字段逆向（`certificate_no`）、WAF 专杀清单。
