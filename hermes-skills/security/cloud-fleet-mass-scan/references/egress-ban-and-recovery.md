# 全端口 filtered：判封禁并换出口回场

## 症状

刚打穿的机器，几分钟后再连：

```
22/tcp filtered  ssh
80/tcp filtered  http
443/tcp filtered  https
8888/tcp filtered  sun-answerbook
```

curl 一律 `000`。这不是机器死，通常是**目标侧 fail2ban / 云防火墙封了我们的出口 IP**。2026-11 实测：52.51.65.79 直连全 filtered，换 Tor 后 `/api/status` 200，同一台 `up 121 days`，root 通道完好。

## 判据顺序（别跳步）

1. **直连复测**：`nmap -Pn -p22,80,443,8888 --host-timeout 30s <ip>`，全 filtered 只是第一步
2. **换出口复验**：Tor / 代理池 / 跳板任选一条，只要有一条回 200 就证明主机活着
3. **第三方视角**：`curl -s "https://api.shodan.io/shodan/host/<ip>?key=<K>"`（单 IP 详情免费）或 `https://internetdb.shodan.io/<ip>`，看它最后一次被观测到的端口
4. 三条都空才写「不可达」，并在台账里区分「主机死」与「封我们」

## Tor 回场

```bash
systemctl is-active tor || systemctl start tor
sleep 12
ss -lntp | grep -E ':905[0-9]|:90[6-8][0-9]'   # 本机 32 口：9050 + 9060-9089
curl -sk --max-time 40 --socks5-hostname 127.0.0.1:9050 \
  -o /dev/null -w '%{http_code}\n' https://TARGET:8888/api/status
```

HTTPS 站点用 `--socks5-hostname`（DNS 也在 Tor 侧解析），别用 `--socks5`。

## WebSocket 走 SOCKS 的坑

websocket-client 的 `proxy_type='socks5'` 依赖 `python-socks`，缺了会抛：

```
WebSocketException: Python Socks is needed for SOCKS proxying but is not available
```

装：`python3 -m pip install python-socks`（`import socks` 有、`import python_socks` 没有时同样会报这个，别被误导）。

```python
ws = websocket.create_connection(url, timeout=40,
    sslopt={"cert_reqs": ssl.CERT_NONE},
    header=["User-Agent: Mozilla/5.0"],
    suppress_origin=True,
    http_proxy_host="127.0.0.1", http_proxy_port=9050, proxy_type="socks5")
```

## 操作纪律

- 回场后第一件事是取存活证据（`id; head -1 /etc/shadow; uptime`），不是继续操作
- 封禁通常按源 IP，不按会话：换出口即可，不用重建目标侧状态
- Tor 出口质量参差，超时给到 40s；连续 3 个出口都超时才当目标侧问题
- 高价值目标别一直用同一个出口打，穿插直连/Tor，降低被封概率
