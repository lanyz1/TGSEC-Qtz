# 免费 CN 出口代理：获取、验真、按端口选协议

## 1. 拉 CN 专表
```bash
curl -sS -m 20 'https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/countries/CN/data.txt' -o cn_raw.txt
wc -l cn_raw.txt   # 常见 600+ 条
```
条目带协议前缀：`http://`、`socks5://`、`socks4://`。

## 2. 批量验真（关键：判定标准必须是目标特有响应）
大部分免费代理是「李鬼」：连得上、返回 200，但 body 是它自己的摄像头/路由器/安装向导页面。**不能用状态码判定。**

```python
import requests, concurrent.futures as cf
requests.packages.urllib3.disable_warnings()

def to_proxy(line):
    scheme, rest = line.split('://', 1)
    if scheme == 'socks5': return 'socks5h://' + rest
    if scheme == 'socks4': return 'socks4://' + rest
    return 'http://' + rest

def test(line):
    p = to_proxy(line); px = {'http': p, 'https': p}
    try:
        r = requests.get(TARGET_PING, proxies=px, timeout=7, verify=False)
        if r.status_code == 200 and 'PONG' in r.text:   # 目标特有指纹
            return line
    except Exception:
        pass

with cf.ThreadPoolExecutor(40) as ex:
    for hit in ex.map(test, lines):
        if hit: print(hit)
```

实测 661 条里只有 3 条真正到达目标 —— 命中率 0.5% 是正常的，不要在“110 个 200”上高兴。

## 3. 按目标端口选协议
- **HTTPS/443/8088（TLS）**：`http://proxy` 的 CONNECT 就够，且通常免认证。
- **明文 HTTP + 非标端口（如 :1998、:8081）**：同一批 HTTP 代理会对这些目标回 `407 Proxy Authentication Required`。改用 `socks5h://proxy`，SOCKS5 能隧道任意端口。
  - `curl --socks5-hostname HOST:PORT http://IP:1998/...`
  - 或 `requests` 里 `proxies={'http':'socks5h://HOST:PORT','https':'socks5h://HOST:PORT'}`（需 `pysocks`）。
- `curl --proxytunnel -x http://proxy http://IP:1998` 对多数免费代理会 `CONNECT tunnel failed, response 502`，不要指望。

## 4. 稳定性处理
- 单条免费代理随时挂：先用 `GET /api/index/ping` 探活，失败就换下一条，不要重试同一台十次。
- 目标返回 `RemoteDisconnected` / `Empty reply` 时，先判断是代理问题还是目标端口真的关闭：换直连或换另一台已验真代理复测。

## 5. 复用现有本地池
先查历史案卷里的池子再上网拉新：`find /root/cases -iname '*prox*' -type f`，`proxy_alive.json` 里可用 `exit_ip` 做 GeoIP 批量筛 CN（`http://ip-api.com/batch`，100 条/请求）。
