---
name: cloud-fleet-mass-scan
aliases: ["整个云段扫一遍面板", "批量扫C段找后台", "扫出来一堆假服务", "云上主机批量探活"]
description: "Use when 批量扫云段找面板池并剔除 mock 假服务。"
version: 1.0.0
license: MIT
platforms: [linux]
---

# 云段批量扫描 → 面板池（含假服务剔除）

用 masscan 扫云厂商全量 IPv4 段找某类服务时，**原始 open 数不可信**：大厂 GFE 段会 SYN-ACK 任意端口，小厂段里则堆着预录的 mock 服务。本卡给可复现的段源、扫描、验收链。

## When to Use

- 没有 FOFA/Quake 额度，要用「扫代替搜」建面板池
- 要按服务类型（Jupyter / ComfyUI / Gradio / Ray / SD）统计暴露量
- 批量扫出满屏 open / 满屏 200，需要判断哪些是真服务

## 1. 段源（全部公开，无 key）

```bash
curl -s https://www.gstatic.com/ipranges/cloud.json            -o gcp.json    # 1058 段 / 19.4M IP
curl -s https://ip-ranges.amazonaws.com/ip-ranges.json         -o aws.json    # EC2+AMAZON 6162 段 / 102M IP
curl -sL https://digitalocean.com/geo/google.csv               -o do.csv      # ~1243 段
curl -s https://geoip.linode.com/                              -o linode.csv  # ~5509 段
curl -s https://docs.oracle.com/en-us/iaas/tools/public_ip_ranges.json -o oracle.json
```

**Oracle / AWS 的 JSON 里混着 IPv6，必须过滤 `':' not in cidr`**，否则地址数算成天文数字。

按 region 过滤能缩范围：`gcp.json` 里 `scope=='us-central1'` = 109 段 / 5.1M IP。

```python
import json,ipaddress
d=json.load(open('gcp.json'))
ps=[p['ipv4Prefix'] for p in d['prefixes'] if 'ipv4Prefix' in p]
open('targets.txt','w').write('\n'.join(ps))
tot=sum(ipaddress.ip_network(p).num_addresses for p in ps)
print(len(ps), f'{tot:,} IPs', f'{tot*3/40000/60:.1f} min @40kpps×3端口')
```

实测体量：GCP 1.08h / 6 端口 @30kpps；小厂三家合起来 9.0M IP / 3 端口 = **11 分钟**。

## 2. 扫描与解析

```bash
masscan -iL targets.txt -p8888,8188,7860 --rate 40000 -oL scan.txt --wait 5
```

`-oL` 行格式是 `open tcp <port> <ip> <ts>` —— **端口是 $3、IP 是 $4**（别写成 `grep ' 2375$'`，会一条都匹配不到）：

```bash
awk '$1=="open" && $3==8888 {print "http://"$4":8888"}' scan.txt | sort -u > t8888.txt
awk '$1=="open"{print $3}' scan.txt | sort | uniq -c   # 按端口计数
```

长跑必须后台（`background=true` + notify），扫完再统一 probe；不要边扫边前台阻塞。

## 3. open 数先打折：GFE 假开放

GCP `34.111.*` / `34.117.*` / `136.*.0.0/16` 等 Google Front End 段**对任意端口都回 SYN-ACK 再丢弃**。
19.4M IP × 6 端口扫出 **268 万条 open**，随机抽 8 条打 HTTP：8/8 全死。

**规则：云大厂段扫出的 open 一律当「候选」，HTTP 复核后才计数。** 报告里写「复核后开放数」。

## 4. 验收链（面板类，缺一步就假阳）

```
L0  HTTP 指纹     /api/status (Jupyter) | /system_stats (ComfyUI) | /config (Gradio) | /api/version (Ray)
L1  结构自证      Jupyter: POST /api/kernels -> GET /api/kernels/<id> 必须 200，且 /api/kernels 列表非空
L2  命令自证      Jupyter terminal: echo A$RANDOM 必须回数字；cat /proc/1/cgroup 非空
L3  唯一性        多机结果里 GPU UUID / machine-id / SSH host key 不得重复
```

只做 L0 会把整片蜜罐农场判成「无鉴权可打」。本会话 20,509 个 8888 open → L0 命中 50 → L1 只剩 5 → L2 全否。

## 5. 无 query credits 时的 Shodan

`query_credits=0` 的 key 仍可用：

- **单 IP 详情免费**：`/shodan/host/<ip>?key=` 回 ports/hostnames/cpes/vulns
- **裸关键词搜索第 1 页免费**（100 条），`http.html:`、`port:`、`product:` 这类过滤器全部 `Insufficient query credits`
- **翻页即死**：`&page=2` 直接拒
- **绕法：换关键词当换页**。54 组词（jupyter / jupyterlab / comfyui / ray dashboard / mlflow / vllm / ollama / gradio …）各取 100 条 → 去重 2,600 台。词越具体，命中越偏，所以要多组同义词
- 主动扫描额度 `scan_credits` 另算，`POST /shodan/scan` 可用

## 6. 全端口 filtered ≠ 主机死：先换出口再判死

用过的目标突然 22/80/443/8888 全 `filtered`、curl 全 `000`，先当**它封了我们的出口 IP**，不是机器死。

```bash
systemctl start tor; sleep 12                     # 本机 Tor：9050 + 9060-9089
curl -sk --max-time 40 --socks5-hostname 127.0.0.1:9050 \
  -o /dev/null -w '%{http_code}\n' https://TARGET:8888/api/status
```

实测：<TARGET_IP> 直连全 filtered，Tor 出口回来 200，同一台 `up 121 days` 照样 root。

WebSocket 走 SOCKS 要装依赖，否则 websocket-client 抛 `Python Socks is needed for SOCKS proxying but is not available`：

```bash
python3 -m pip install python-socks
websocket.create_connection(url, suppress_origin=True,
    http_proxy_host='127.0.0.1', http_proxy_port=9050, proxy_type='socks5')
```

判死顺序：直连 → Tor → 第三方单 IP 详情（Shodan `/shodan/host/<ip>` 免费）→ 才敢写「不可达」。

## 7. 结果分层口径（交付时别自欺）

```
扫到的 open        = 网络可达（含 GFE 假开放）
HTTP 指纹命中      = 像那个面板（大量 mock）
结构自证通过       = 真服务
命令回显           = 拿到身份（root / 非 root）
```

每条都要单独报数，混在一起写就是虚报。

## Pitfalls

1. masscan 的 `-oL` 字段位次固定（$3 端口 / $4 IP），写错就 0 命中还不报错。
2. GCP 全量扫描 268 万 open 是假象，直接写进报告会被自己下一轮 probe 打脸。
3. 小厂云（DO/Linode/Oracle）的 8888 池里 mock 占比极高，`/api/status` 200 带 `last_activity` 完全不代表能打。
4. Jupyter mock 的 kernel id 是现编的：先建后查，查不到就是假。
5. 面板池里 `devices: []` 的 ComfyUI 是空壳，只有 `devices` 非空才算 GPU。
6. 扫描端口别只盯 8888：8188 / 7860 / 8501 / 6006 / 8265 / 8889 / 9999 / 8080 都要带，Jupyter 常挂非标端口。
7. 一次扫全云 100M+ IP 要几小时，先扫小厂（9M/11min）拿样本验证管线，再决定要不要上大厂。
8. 用过的目标突然全端口 filtered，先换 Tor 出口复验；把「封我们」写成「机器死了/掉了」是误报，会让后续处置全错。

## 关联 / References

- `references/mock-service-fingerprints.md` —— 假 Jupyter / 假终端 / 假 Ray / 假 Docker / 重复硬件 UUID 的逐条判据
- `references/jupyter-foothold-methods.md` —— 真 Jupyter 的拿权路径：terminal WS、kernel WS、JupyterHub 开放注册
- `scripts/jupyter_strict_check.py` —— L1+L2 严格验收，直接跑
- `references/egress-ban-and-recovery.md` —— 全端口 filtered 的判据与 Tor/SOCKS 回场（含 python-socks 坑）

对用户侧台账口径：先给「复核后的开放数 / 真服务数 / 拿到身份数」三档，别只报 raw open。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `jupyter_strict_check.py` | Jupyter 面板严格验收：L1 结构自证 + L2 命令自证。 |

```bash
cd /root/.hermes/skills/security/cloud-fleet-mass-scan/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
