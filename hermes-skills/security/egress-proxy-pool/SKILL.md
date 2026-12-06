---
name: egress-proxy-pool
aliases: ["本机IP被封了怎么换出口", "想换个出口IP再接着打", "CF报1015是啥意思", "住宅代理节点在哪配", "作业机IP被拉黑了"]
description: >-
 本机/作业机 IP 被封、403 本国、CF 1015、要换出口、住宅代理、
 proxy-nodes、不要 SSH 用户主机当跳板时使用。
 立刻读 `docs/playbooks/本机IP被封换出口代理.md`，从 `config/proxy-nodes.txt` 取节点。
---

# 换出口：只用仓库代理池

停。先读 **`docs/playbooks/本机IP被封换出口代理.md`**。

- 节点真源：`config/proxy-nodes.txt`（约 493 条）+ `config/proxy.yaml`
- 列：`python3 main.py proxy list`
- 取一条（测通 HTTP）：`python3 main.py proxy pick --http --probe --url-only`
- 引擎：`python3 main.py --stealth --proxy …`
- 极验：`captcha_auto.py … --proxy pool`
- 分类：`python3 tools/ops/proxy_classifier.py --proxy-file config/proxy-nodes.txt`

**禁止** SSH / 反代 / clash 去链用户自己的主机当出口（主机公网 IP 会进目标日志）。 
内网隧道不是本卡：`内网隧道与代理链.md`。

---

## 一、被封症状与判断

| 症状 | 原因 | 处理 |
|------|------|------|
| HTTP 403 / 本国 IP 限制 | 目标地域封锁 | 换海外代理节点 |
| CF 1015 错误 | Cloudflare 封 IP/ASN | 换住宅代理或 WARP |
| 连接超时 / RST | 防火墙 IP 黑名单 | 换代理或等待冷却 |
| 响应 200 但内容异常 | 蜜罐/监控 IP | 换代理+改 UA |
| 429 Too Many Requests | 限速，未封 | 降并发+等待，不一定换 IP |

---

## 二、代理池操作命令

### 2.1 查看可用节点

```bash
# 列出所有代理节点（含类型、地区）
python3 main.py proxy list

# 过滤可用海外节点
python3 main.py proxy list --filter-country US,SG,JP,HK,DE

# 按类型过滤（http/socks5/住宅）
python3 tools/ops/proxy_classifier.py \
 --proxy-file config/proxy-nodes.txt \
 --type residential
```

### 2.2 选取并测速

```bash
# 自动选取一条可用 HTTP 代理（测通后返回）
PROXY=$(python3 main.py proxy pick --http --probe --url-only)
echo "Using proxy: $PROXY"

# 测试代理是否通目标
curl -x "$PROXY" -sk https://<目标站> -o /dev/null -w "%{http_code}" --max-time 15

# 批量测速（选最快5条）
python3 main.py proxy pick --http --probe --top 5 --target https://<目标站>
```

### 2.3 curl 带代理请求

```bash
# HTTP 代理
curl -x http://<代理IP>:<端口> -sk https://<目标站>/api/login \
 -H 'User-Agent: Mozilla/5.0' --max-time 30

# SOCKS5 代理
curl --socks5 <代理IP>:<端口> -sk https://<目标站>/admin \
 -H 'User-Agent: Mozilla/5.0' --max-time 30

# 使用代理池（随机选取）
curl -x "$(python3 main.py proxy pick --http --probe --url-only)" \
 -sk https://<目标站>/api/ | python3 -m json.tool
```

### 2.4 Python requests 带代理

```python
import requests

# 单个代理
proxies = {
 'http': 'http://<代理IP>:<端口>',
 'https': 'http://<代理IP>:<端口>',
}
resp = requests.get('https://<目标站>', proxies=proxies, timeout=15, verify=False)
print(resp.status_code, resp.text[:200])

# 从代理池随机轮换
import subprocess, random

def get_proxy():
 result = subprocess.run(
 ['python3', 'main.py', 'proxy', 'pick', '--http', '--probe', '--url-only'],
 capture_output=True, text=True, cwd='/Users/sancai/Desktop/测绘引擎'
 )
 proxy_url = result.stdout.strip()
 return {'http': proxy_url, 'https': proxy_url}

# 请求时轮换
for attempt in range(5):
 try:
 proxies = get_proxy()
 resp = requests.post('https://<目标站>/api/login', 
 json={'username':'admin','password':'test'},
 proxies=proxies, timeout=20, verify=False)
 print(attempt, resp.status_code)
 break
 except Exception as e:
 print(f'Attempt {attempt} failed: {e}')
```

### 2.5 引擎全局代理模式

```bash
# 测绘引擎内置代理（自动从池取节点）
python3 main.py --stealth --proxy pool \
 --task scan --target https://<授权站> --case <案卷>

# 指定代理节点
python3 main.py --proxy http://<代理IP>:<端口> \
 --task probe --target https://<授权站>
```

---

## 三、Cloudflare 绕过（CF 1015/封 ASN）

```bash
# 方案1：使用住宅代理（residential）
RESI_PROXY=$(python3 tools/ops/proxy_classifier.py \
 --proxy-file config/proxy-nodes.txt --type residential --pick-one)
curl -x "$RESI_PROXY" -sk https://<目标>/

# 方案2：WARP 代理（if available）
# 先确认 WARP 已配置
python3 main.py proxy list --filter-type warp

# 方案3：session_pipeline（CF 站专用，含浏览器指纹）
python3 tools/ops/session_pipeline.py \
 --domain <目标站> --case <案卷> \
 --require-cf --proxy pool
```

---

## 三点五、公共代理池实战结论（2026-10，drfmud7h5b2n 案）

- **公开列表命中率≈0**：speedx/mono/proxifly 全量 ~11k 条（含 proxifly CN 493 条）对「机房级全封」目标实测 **0 条穿透**——公共列表 99% 是云主机段，遇封机房的 WAF 全灭。住宅/移动出口只能靠付费池或既有节点。
- **李鬼识别（关键坑）**：大量返回 200 的"代理"实为设备自答页（`Server: cl-http` / `<title>AC集中管理平台` / SmartSTB / fnOS / JumpServer / ESXi / RD Web / GlobalProtect 等），对 CONNECT 直接回自己网页。**判据 = 响应体前 600 字符**，不是状态码。分类器：code∈(000,ERR) 丢弃 → body 含 blocked/Attention Required=真代理但被目标封 → 含设备指纹=李鬼 → 200 且 body 干净才算候选。
- **方法论**：开测前先明确"目标封的是什么"（机房 ASN / 地域 / 住宅 allowlist）；盲目跑大池子性价比极低。

## 四、极验/图形验证码 + 代理

```bash
# captcha_auto.py 带代理池
python3 tools/ops/captcha_auto.py solve \
 --url https://<目标>/captcha \
 --type geetest \
 --proxy pool \
 --case <案卷>
```

---

## 五、代理轮换纪律

| 规则 | 说明 |
|------|------|
| 每次请求换节点 | 防止单节点被封 |
| 检测 403/1015 即换 | 不要在已封节点重试 |
| 记录使用过的节点 | 避免重复（代理轮换日志） |
| 不用用户主机 | 绝对禁止，防 IP 泄露 |
| 内网隧道不走本卡 | 走 `内网隧道与代理链.md` |

---

## 六、紧急换出口流程

```bash
# 1. 确认当前本机 IP
curl -s https://api.ipify.org; echo

# 2. 检测被封还是目标下线
curl -sk https://<目标站> -o /dev/null -w "%{http_code}"
# 403/1015 = 被封；超时 = 目标下线或网络问题

# 3. 取代理并验证
PROXY=$(python3 main.py proxy pick --http --probe --url-only)
echo "Trying proxy: $PROXY"
curl -x "$PROXY" -sk https://<目标站> -o /dev/null -w "%{http_code}"

# 4. 通过代理继续作业
python3 main.py --proxy "$PROXY" --task <your-task> --case <案卷>
```

## 3. Tor 电路隔离：按配额维度绕限流

**适用场景**：目标按 **TCP 源 IP** 计配额（注册次数、验证码次数、试错次数），
且 `X-Forwarded-For` / `X-Real-IP` / `Client-IP` / `Forwarded` 四种头全都不生效。

### 3.1 关键机制：SOCKS5 认证凭据 = 一条独立电路

Tor 的 `IsolateSOCKSAuth`（默认开）让**每对 SOCKS5 用户名/密码**走一条独立电路，
各自一个出口 IP。所以不需要重启 Tor、不需要等新 circuit：

```python
import socks, socket
socks.set_default_proxy(socks.SOCKS5, "127.0.0.1", 9050,
                        username=f"u{random.randrange(1<<30)}",
                        password="x")     # ← 凭据唯一 = 电路唯一 = 出口唯一
socket.socket = socks.socksocket
```

每次失败就换一组凭据，配额就绕过了。

### 3.2 torrc 加固（防泄露 + 防自伤）

```
SocksPolicy accept 127.0.0.1
SocksPolicy reject *

# ★ DNS 全走 Tor（防 DNS 泄露，最容易翻车的一环）
DNSPort 5353
AutomapHostsOnResolve 1

CircuitBuildTimeout 30
NumEntryGuards 6
KeepalivePeriod 60

# 只当客户端，不做中继
ORPort 0
ExitRelay 0
BridgeRelay 0
```

**DNS 泄露是这套方案唯一的硬伤**：如果 system resolver 还走本地 DNS，目标站的
权威 DNS 能看到你的真实解析来源。必须把 `resolv.conf` 指到 `127.0.0.1:5353` 或在代码里
强制 `socks5h://`（`h` = 让代理解析域名）。

### 3.3 混合架构：把 Tor 往返压到 1 次

Tor 慢，全走 Tor 会自伤。按"是否计入配额"分流：

```
直连  GET  /v1/captcha     → 解码（ddddocr）
Tor   POST /v1/register    → token（失败即换电路重试）
直连  GET  /v1/user        → 取档案
```

只把**计配额的那一步**放 Tor，其余直连。实测吞吐（单机）：

| 并发 | 速率 | load | 封禁 |
|---|---|---|---|
| 10 | 4.9/s | 18 | 0 |
| 20 | 9.2–10/s | 18–30 | 0 |
| 40 | 2.8/s（自伤） | 447 | `CAPTCHA_ERROR` 泛滥 |

**并发上限 20**。40 并发时 Tor 电路构建排队，验证码取回超时，反而更慢。

### 3.4 判据：先确认配额维度

```bash
# 依次换头，看限流是否解除 —— 全无效才说明按 TCP 源 IP
for h in X-Forwarded-For X-Real-IP Client-IP Forwarded; do
  curl -s -o /dev/null -w "$h %{http_code}\n" "https://<target>/v1/register" -H "$h: 1.2.3.4"
done
```
四种头全无效 → 上 Tor 电路。有一种生效 → 直接伪造头，别折腾 Tor。
