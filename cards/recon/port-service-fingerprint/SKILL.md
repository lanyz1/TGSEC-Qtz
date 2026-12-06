---
name: port-service-fingerprint
aliases: ["这个段哪些机器活着", "扫出来端口全是filtered", "端口连不上怎么回事", "看看banner是什么版本", "这台机器开了什么端口"]
description: >-
  手上已经有一个 IP 段（或一串 IP）时加载：判哪台真的活着、开哪些端口、跑的什么服务、banner 是什么。
  触发语：「有这个段」「扫一下端口」「这台机器开了什么」「全 filtered 是怎么回事」「为什么端口连不上」
  「fingerprint 一下」。产出：存活判定 + 全端口清单 + 服务指纹 + banner 原文，落库为
  （IP | 端口 | 协议 | 服务/版本 | banner | 判定依据 | 复验工具）。
group: recon
chain_stage: ① 资产与接口测绘·端口指纹
absorbed:
  - nmap 全端口扫描（-p- / --min-rate / --reason）
  - gogo（chainreactors 高速指纹）
  - host-liveness-os-fingerprint
  - host-reachability-verification
version: 1.0.0
---

# 端口与服务指纹

## 一、触发信号

- 上游给了 IP 段、C 段、ASN 扩出来的 IP 列表，但不知道哪台活着、开了什么。
- 「这个 IP 为什么 ssh 连不进来 / 端口连不上 / 是不是被封了」。
- ping 通但全端口 `filtered`，要判「死机 / 网关代答 / 活着但没服务」。
- 拿到一堆 `open` 但没有版本，选不了打法（RDP/SMB vs sshd/nginx）。
- 要写批量探测脚本，先要一张「值得打的端口清单」。

现场侧：

| 观测 | 取值 | 指向 |
|---|---|---|
| nmap `--reason` | `reset` | 主机活着铁证（死主机不可能回 RST） |
| nmap `--reason` | `no-response` | 被静默 DROP，不是「服务不存在」 |
| `ttl` | 64 / 128 / 254 | Linux / Windows / 网络设备（仅同网段可信） |
| banner | `SSH-2.0-OpenSSH_7.4` | 版本直接对 Nday |
| TLS 证书 SAN | 列出域名 | 反推 vhost 与同族资产 |

## 二、判据

| 档 | 门槛 |
|---|---|
| `svc-confirmed` | `open` + 至少一条可复现指纹（banner 原文 / 版本号 / TLS 证书 CN / HTTP title），且**第二个工具复验过**（nmap ↔ gogo 或 curl） |
| `svc-unverified` | 端口 `open` 但无 banner，或只有单一工具的结论，未复验 |
| `svc-hint` | 只有 `filtered`、只有 ICMP TTL、只有安全组规则推断、只有第三方平台的历史数据 |
| `false-positive` | 中间层/代理对任意端口都回「有响应」、蜜罐、`closed` 当 `open` 记、CDN 边缘当源站服务、平台历史数据当现况 |

硬门槛：**`filtered` 不许写成「服务已关闭」**。`closed`（回 RST）才能推「主机活着 + 该端口无监听」；`filtered`（零响应）只能推「包被丢」，可能没规则、可能白名单不含你。

## 三、命令

```bash
T="<TARGET>"; OUT="$HOME/eng/$(date -u +%Y%m%d)-$T/ports"; mkdir -p "$OUT"
CIDR="<CIDR>"
```

### 3.1 存活判定（防假阳性，三步走）

```bash
# ① 多探测方式一起上：ICMP + 常见口 SYN + ARP（同网段）+ ACK
nmap -sn -n -PE -PS22,80,443,445,3389 -PA80,443 -PR --reason "$CIDR" -oA "$OUT/live"
# ② 单机定性：RST 才算「活着且该口没服务」
nmap -sS -Pn -n -p 80,443,22,3389 --reason -T4 <IP>
# ③ 同网段 MAC 归属（多 IP 共用一个 MAC 是正常商业做法，不是代答）
nmap -sn -n "$CIDR" | awk '/Nmap scan report/{ip=$NF} /MAC Address/{print ip, $3}'
```

```bash
# 对照组：对不存在的端口发同样探针，回「有响应」说明中间层在撒谎
nping --tcp -p 9999 -c 4 --delay 500ms <IP>
curl -sk -o /dev/null -w '%{http_code}\n' "https://<TARGET>:9999/"
```

### 3.2 全端口

```bash
# 大段先做发现（只判 open，不做版本）
masscan -p1-65535 --rate=2000 --wait 3 -iL "$OUT/ips.txt" -oL "$OUT/masscan.lst"
awk '/open/{print $4}' "$OUT/masscan.lst" | sort -u > "$OUT/open_ports.txt"
# 单机全端口：SYN + reason，reject 掉 filtered 噪声
nmap -sS -Pn -n -p- --min-rate 3000 --max-retries 2 --reason <IP> -oA "$OUT/full_<IP>"
# 单机更快的一条（RustScan 做发现，nmap 接版本）
rustscan -a <IP> -r 1-65535 --ulimit 5000 -- -sV -sC --version-light -oN "$OUT/rs_<IP>.nmap"
```

### 3.3 服务指纹

```bash
# gogo：指纹覆盖强，输出 json 便于落库
gogo -i "$CIDR" -p top1000 -t 500 --filter -o "$OUT/gogo.json" -f json
# nmap 精扫：脚本一起上，banner/证书/title 一次拿全
nmap -sV -sC -p "$(paste -sd, "$OUT/open_ports.txt")" --version-all \
  --script=banner,http-title,http-headers,ssl-cert,ssh-hostkey -oA "$OUT/svc_<IP>" <IP>
# TLS 证书单独取（拿到 CN/SAN 反推 vhost）
openssl s_client -connect <IP>:443 -servername <HOST> </dev/null 2>/dev/null \
  | openssl x509 -noout -subject -issuer -dates -ext subjectAltName
```

### 3.4 banner 落库

```bash
# gogo json → tsv
jq -r '.[]?|[.ip,.port,(.protocol//"tcp"),((.frameworks//[])|join(",")),(.title//""),(.uri//"")]|@tsv' \
  "$OUT/gogo.json" > "$OUT/gogo.tsv"
# nmap XML → tsv（服务名/版本/产品/脚本输出）
python3 - "$OUT/svc_<IP>.xml" <<'PY'
import sys, xml.etree.ElementTree as ET
for h in ET.parse(sys.argv[1]).getroot().iter('host'):
    ip = h.findtext('address[@addrtype="ipv4"]/@addr') or ''
    for p in h.iter('port'):
        st = p.find('state').get('state')
        sv = p.find('service') or ET.Element('service')
        bn = next((s.get('output','') for s in p.iter('script')), '')
        print('\t'.join([ip, p.get('portid'), p.get('protocol'), st,
                         sv.get('name',''), sv.get('product',''), sv.get('version',''),
                         ' '.join(bn.split())[:200]]))
PY
# 结果按「高危口」排一遍：3389/445/5985/6379/9200/2375/11211/27017 先看
```

### 3.5 filtered 的定性（别急着写「下线」）

```bash
# 换个源口、换 TCP/UDP、换 ACK 扫描，三样都零响应才是真 DROP
nmap -sS -Pn -n -p <PORT> --source-port 53 --reason <IP>
nmap -sA -Pn -n -p <PORT> --reason <IP>          # ACK 扫：unfiltered 说明包能到主机
nmap -sU -Pn -n -p <PORT> --reason <IP>
```

## 四、升级路径

| 拿到什么 | 下一步 | 交给谁 |
|---|---|---|
| 一套 80/443/8080/8443 的 web | 目录与备份面 | `content-discovery` |
| web 但白屏、一堆 JS | 前端契约 | `js-spa-api-contract` |
| 具体版本号（Tomcat/Shiro/Fastjson/Weblogic…） | 对 Nday、查现成 POC | `phase-gate` → `nuclei-scan` / `product-cve-packs` |
| 6379/9200/27017/2375 直连无认证 | 未授权直取 | `object-storage-unauth` / `command-injection` |
| 3306/1433/5432 握手成功 | 弱口令与凭据 | `credential-attack` |
| 445/5985/3389 开放 | 凭据与横向 | `host-credential-harvest` / `lateral-movement` |
| 443 上是 VPN/边界设备 | 边界设备打法 | `vpn-edge-appliance` / `network-security-device` |
| 6443/10250/2379 | 云与容器面 | `k8s-container-escape` |
| 存活但全 filtered | 出口/源站问题 | `cdn-origin-trace` 或换出口复测 |

## 五、常见假阴性

1. **`filtered` 判成「服务关闭」**：云安全组默认 DENY，某端口 `filtered` 通常是「没有 allow 规则」或「白名单不含你」，服务可能好好地在那。报告里只能写「当前出口不可达」。
2. **只 ping 判死活**：ICMP 被策略性丢弃是常态。判死活扫一个大概率无服务的口（80/443）拿 RST 更可靠。
3. **中间层替目标作答**：经代理/中间层探测时，对所有端口（含不存在的 9999）都回数据，`Server: squid`、`REMOTE_ADDR` 恒等于中间层 IP。此时它给出的一切结论作废，必须直连复测。
4. **单看 IP ID 判 OS**：云平台 SDN 网关代答的设备同样严格 +1。TTL/IP ID/MAC/换机交叉四条同向才落槌。
5. **`masscan` 单独定结论**：丢包时会漏 open，必须用 nmap 或 rustscan 对同一 IP 复验；`--rate` 过高还会被上游限速，表现为"这个段什么都没有"。
6. **版本号靠 banner 猜**：nginx 会把版本抹掉，`Server: nginx` 不带版本不代表没版本；用 `-sV --version-all` + 报错页/静态文件 hash 一起判。

## 六、清理与留痕

- 每台机器落四份：`full_<IP>.nmap`（状态+reason）、`svc_<IP>.xml`（版本+脚本）、`svc_<IP>.tsv`（落库用）、TLS 证书 PEM（有 443 时）。
- banner 一律存**原文**，不要只存你抽出来的版本号；报告里的"Nday 命中依据"就是这段原文。
- `--rate`、`--min-rate`、扫描起止时间写进 `scan.log`，方便解释「为什么这段漏了三台」。
- 扫描器走代理/跳板时记录出口（`socks5h://127.0.0.1:<PORT>`），被封时换出口并注明，不要把「被封」写成「无服务」。
- 收工删掉 masscan 的中间二分片与 `.nmap` 里的注释行，只留 tsv + xml。

## 七、与相邻卡的分工

- `asset-family-expansion`：上游，负责把域名/IP 找全；本卡接手「已有 IP 段」之后的事。
- `content-discovery`：本卡只判「哪个口是 web」，找目录归它。
- `cdn-origin-trace`：存活但只有 CDN 边缘时转它。
- `host-credential-harvest`：拿到主机权限之后的凭据归它，本卡不做登录。
- `priority-triage`：本卡出端口与服务表，先打谁归它排。
