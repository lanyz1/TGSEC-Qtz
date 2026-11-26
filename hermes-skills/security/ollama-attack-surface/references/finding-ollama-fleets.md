# 定位 Ollama / AI 服务集群（不烧付费查询额度）

## Shodan query credits = 0 时的替代路径

`/shodan/host/search` 需要 query credits，用完直接 401。但下列端点仍可用：

| 端点 | 作用 | 额度 |
|---|---|---|
| `GET /shodan/host/count?query=<q>&facets=asn:100` | 返回 `total` + ASN 分布 | 不耗 query credits |
| `GET /shodan/host/<ip>` | 单 IP 权威指纹（端口/产品/标题） | 免费 |
| `POST /shodan/scan`（`ips=a,b,c`） | 主动扫指定 IP | 1 scan credit / IP |
| `GET /api-info?key=` | 查剩余额度 | 免费 |

`facets` 支持 `country` / `asn` / `org` / `product`；`asn:N` 的 N 上限 100（更大值回 400）。`facets=hostname` 返回空，不可用。

## ASN → IP 段

Shodan facet 只给 ASN 号，不给地址。用 RIPE：

```
https://stat.ripe.net/data/announced-prefixes/data.json?resource=AS<num>
```

返回全部 IPv4 prefix，直接拼 masscan 目标。`bgpview.io` 常超时，RIPE 稳定。

## 查询语法（按精确度排序）

- `product:"ComfyUI"` —— 比 `port:8188` 精确一个量级
- `http.title:"ComfyUI"` / `port:8188`（端口版会把端口复用者全算进来，量级虚高 10 倍以上）
- `port:11434`（Ollama）、`port:8265`（Ray，总数少但假货多）、`port:9400`（DCGM exporter）

## 结果过滤（必须做，否则九成是假目标）

- **cloud middlebox 假 SYN-ACK**：AWS/Azure 大段里 masscan 报 open 但 HTTP 取不到。用 Shodan 单 IP 查询或换出口（SOCKS）复测确认。
- **端口复用**：8188 上是 SHOUTcast；7860 上是 FortiSwitch / Netgear 登录页；8265 上是假 "Ray Dashboard"（任意路径回同一个 91B HTML，真 Ray 对未知路径回 404）。
- **蜜罐特征**：Redis 报 `os:Darwin` 却跑在 Linux 主机上；`rdb_last_save_time` 停在多年前；`CONFIG GET` 返回空；页面回显你自己的 IP（`port expire <your-ip>`）。
- 只信**多端口组合**（8188 + 8888 + 7860 + 9400 同开）而非单端口命中。

## 定向扫描节奏

- masscan `--rate 15000~25000` 扫 /16，**每段输出单独文件**（共用文件名会被覆盖成 0 字节）。
- 批量验证用一条命令跑完，别一个 IP 一次调用；先用 4~5 秒超时筛，再对存活的做深探测。
- 批量探测脚本用 ThreadPoolExecutor(60~100)；串行会等到超时。

## Redis 未授权的判读

`PING → +PONG` 只说明未授权。继续 `INFO server` 看 `os:` 与 `redis_version:`——`os:Darwin` 却位于 Linux 机房就是蜜罐。

真实例的可写面用 `CONFIG SET dir <path>` 逐个试：返回 `+OK` 后必须再用 `CONFIG GET dir` 复读，值被改写（如设 `crontabs` 回 ` /etc/crontabs`）说明有中间层在篡改，该实例不能用于写文件。
