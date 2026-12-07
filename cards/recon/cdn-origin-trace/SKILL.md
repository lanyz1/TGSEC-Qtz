---
name: cdn-origin-trace
aliases: ["想直连源站绕开WAF", "CDN上打不动找真实IP", "dig出来全是Anycast段"]
description: >-
  手上只有 CDN IP、在边缘上怎么打都是同一套 WAF 规则时的溯源工序。触发：响应头带 cf-ray /
  x-amz-cf-id / aliyungf / eo-cache、dig 全是 Anycast 段、要「直连源站绕 WAF」、CDN 上打不动。
  产出：候选源站 IP + 三件套判真证据（状态码 + body sha256 + TLS cert serial）+ 反封锁镜像链。
group: recon
chain_stage: ① 信息收集
absorbed:
  - cdn-origin-tracing（证书/历史解析/直连验证流水线）
  - anti-block-fleet-mapping（地址发布页、跳板页、CNAME 全链、镜像群）
  - cdn-edge-origin-triage（边缘静态壳与源站的区分）
  - egress-ban-vs-origin-outage（多节点对照与调度陷阱）
version: 1.0.0
---

# CDN 背后源站溯源

## 一、触发信号

- 响应头命中：`cf-ray`、`x-amz-cf-id`、`x-cache: Hit from cloudfront`、`ali-swift`、`eo-cache`、`x-nws-log-uuid`（网宿）、`server: tencent-cos`。
- DNS 侧：`dig +short <TARGET>` 回一组 Anycast 段（`104.16.x`、`13.x.x.x`、`172.6x.x.x`、`113.96.x`、`116.162.x`），且换地区解析结果在变。
- 行为侧：同一路径从不同出口拿到不同 `cf-ray` 但同一份 body；打了两轮全部是同一张拦截页，`waf-id-baseline` 已判定「不是我被封，是规则在拦」。
- 需求侧：用户说「找真 IP」「绕过 CDN」「源站在哪」；或 `cloud-asset-osint` 发现桶端点只在源站可达。
- 反面信号：`dig` 出 CNAME 到 `*.cfargotunnel.com`（Cloudflare Tunnel）——没有经典源站 A 记录，走配置泄露/Worker 路径，别在这条线上耗。

## 二、判据（三件套齐才算源站）

| 档位 | 门槛 | 记什么 |
|---|---|---|
| `origin-confirmed` | ① `--resolve` 到候选 IP 拿到 `200`（或与边缘一致的状态码）② body `sha256` 或页面 title 与边缘侧**一致** ③ TLS cert serial 与边缘侧一致 **且** 该 IP 不在任何 CDN 段内 ④ 目标应用端口（8080/8443/22/3306…）在该 IP 上真实开放 | IP + 端点 + sha256 + cert serial |
| `origin-unverified` | `--resolve` 回 200 且 title 一致，但没做 cert serial 比对、或没校验 CDN 段 | 只进台账 |
| `origin-hint` | CT/历史解析/SPF 给出候选 IP，未直连验证；或证书 SAN 里出现直连主机名 | 记来源与候选列表 |
| `origin-false-positive` | Host 回 200 但 body 与边缘不同（共享主机默认页 / 停靠页）；IP 落在 CDN 段；裸 IP 只回 `404 nginx` 网络节点页；海外出口对中国 CDN 全 `000`（调度不可达，不是源站） | 记排除原因 |

**硬门槛：`Host: <target>` 回 200 不等于源站。** 唯一决定性证据是 **body hash / title / cert serial 三者之一与边缘完全一致，同时该 IP 不属于 CDN 段**。

## 三、命令

### 3.1 先定 CDN 归属（决定后面查哪套历史库）

```bash
curl -skI "https://<TARGET>/" | grep -iE '^(server|via|x-cache|cf-ray|x-amz-cf-id|ali-swift|eo-cache|x-nws|x-sucuri|x-cdn|x-via|set-cookie)'
dig +short <TARGET>; dig +short <TARGET> @8.8.8.8; dig +short <TARGET> @223.5.5.5
```

```bash
# CDN 段校验（判真第四步要用）
curl -s https://www.cloudflare.com/ips-v4 -o /tmp/cf4.txt
python3 - <<'PY'
import ipaddress
nets=[ipaddress.ip_network(l.strip()) for l in open('/tmp/cf4.txt') if l.strip()]
for ip in "<IP1> <IP2>".split():
    print(ip, "IN-CF" if any(ipaddress.ip_address(ip) in n for n in nets) else "NOT-CF")
PY
```

### 3.2 证书与历史解析（被动源，双源互备）

```bash
# CT 双源：crt.sh 高负载会回空/非 JSON，此时打 certspotter（免 key）
curl -s "https://crt.sh/?q=%25.<DOMAIN>&output=json" | jq -r '.[].name_value' | tr ',' '\n' | sort -u | head -60
curl -s "https://api.certspotter.com/v1/issuances?domain=<DOMAIN>&include_subdomains=true&expand=dns_names" \
 | jq -r 'type as $t | if $t=="array" then .[].dns_names[] else empty end' | sort -u | head -60

# 只看非 CDN 签发者（Cloudflare Inc ECC / Google Trust Services 都出现时，看 SAN 差异更有用）
curl -s "https://crt.sh/?q=%25.<DOMAIN>&output=json" | jq -r '.[] | "\(.issuer_name)\t\(.name_value)"' | sort -u | head -40

# 证书空间测绘（cert = 主域、排除边缘头）
# FOFA:  cert="<DOMAIN>" && header!="cf-ray"
# Shodan: ssl.cert.subject.cn:"<DOMAIN>"
```

```bash
# 历史解析（免费源，逐个打）
curl -s "https://api.hackertarget.com/iphistory/?q=<DOMAIN>"
curl -s "https://site.ip138.com/<DOMAIN>/" | grep -oE '([0-9]{1,3}\.){3}[0-9]{1,3}' | sort -u | head -20
# 邮件侧：SPF include 与 MX 常常直连源站，是被忽略率最高的一路
dig +short MX <DOMAIN>; dig +short TXT <DOMAIN>; dig +short TXT _dmarc.<DOMAIN>
# 高命中子域（源站常在这些名字下裸奔）
for s in origin direct backend mail smtp cpanel ftp vpn admin api dev staging test old new; do
  printf '%-10s ' "$s"; dig +short "$s.<DOMAIN>" | head -2 | tr '\n' ' '; echo
done
```

### 3.3 源站直连验证（唯一判真的一步）

```bash
# 边缘侧基准先存一份，后面要对比
curl -sk "https://<TARGET>/<KNOWN-PATH>" -o /tmp/cdn.html -D /tmp/cdn.h -w 'edge %{http_code} %{size_download}\n'
sha256sum /tmp/cdn.html; grep -oiE '<title>[^<]*' /tmp/cdn.html

for ip in $(cat cand.txt); do
  echo "=== $ip"
  curl -sk --resolve "<TARGET>:443:$ip" -o /tmp/b.html -D /tmp/h.txt \
       -w 'origin %{http_code} %{size_download} %{time_total}\n' "https://<TARGET>/<KNOWN-PATH>"
  sha256sum /tmp/b.html; grep -oiE '<title>[^<]*' /tmp/b.html | head -1
  grep -iE '^(server|x-powered-by|set-cookie)' /tmp/h.txt
  echo | timeout 12 openssl s_client -connect "$ip:443" -servername <TARGET> 2>/dev/null \
    | openssl x509 -noout -serial -subject 2>/dev/null
done
```

```bash
# 应用端口：CDN 只代 80/443，源站其它端口经常裸奔（这才是真突破点）
nmap -Pn -n -sT --top-ports 200 -T4 <ORIGIN_IP>
for p in 8080 8443 8888 9000 9001 9200 5601 15672 2375 22 3306 6379 1433; do
  timeout 4 bash -c "echo >/dev/tcp/<ORIGIN_IP>/$p" 2>/dev/null && echo "OPEN $p"
done
# 直连端口上的 HTTP 仍要带 Host（很多源站按 Host 分发）
curl -sk --resolve "<TARGET>:8080:<ORIGIN_IP>" "https://<TARGET>:8080/" -o /dev/null -w '%{http_code}\n'
```

### 3.4 镜像与反封锁链（主域打不动时的第二入口）

```bash
# 从任何可达页面（首页/404/错误页/footer）抓域名
curl -sk "https://<TARGET>/" "https://<TARGET>/<NOT-EXIST>" -o /tmp/m.html
grep -oE 'https?://[a-z0-9.-]+\.[a-z]{2,12}' /tmp/m.html | sort -u | head -40

# 地址发布页的 hub JS：混淆后域名仍是明文，直接 grep 字符串数组
curl -sk "https://<HUB>/dizhi/publish.js" | grep -oE '"[a-z0-9][a-z0-9.-]{4,40}\.[a-z]{2,12}"' | sort -u

# CNAME 全链走到裸 IP（中间可能两跳）
dig +short CNAME <MIRROR_HOST>; dig +short <MIRROR_HOST>
# 只解析不算证：用真实字节复放验真
curl -sk --resolve "<MIRROR_HOST>:443:<IP>" "https://<MIRROR_HOST>/<KNOWN-ASSET>" \
     -o /tmp/a.bin -w '%{http_code} %{size_download}\n'

# 同后端判定：title / build hash / 健康接口是否字节相同
for h in $(cat mirrors.txt); do
  printf '%-30s ' "$h"; curl -sk -m 12 "https://$h/" | sha256sum | cut -c1-16
  curl -sk -m 12 "https://$h/api/health" | head -c 120; echo
done
```

## 四、升级路径

| 拿到什么 | 下一步 | 交给谁 |
|---|---|---|
| 源站直连可用（同 body hash） | 绕边缘直扫，规则全失效 | `waf-id-baseline` → `nuclei-scan` |
| 源站 8080/8443 上有管理台 | 未授权/弱口令 | `unauth-exploit` / `credential-attack` |
| 源站 22/3306/6379 暴露 | 直取（先只读验证） | `unauth-exploit` |
| 镜像链浮出 5+ 域名 | 资产扩张与归属并案 | `asset-takeover` / `recon-pipeline` |
| 镜像页里出现内部后台 host | 后台接口面 | `api-docs-delta` |
| 只拿到 IP 但全端口封（回源 IP 白名单） | 回边缘找 SSRF / 回源头 | `api-docs-delta` 的未授权接口 |
| 桶端点只在源站可达 | 交给桶工序 | `cloud-asset-osint` |

## 五、常见假阴性

1. **`Host` 回 200 就写「源站已确认」** → 共享 IP 默认页、停靠页、别的租户 vhost 都会回 200。必须比 body hash / title / cert serial。
2. **Cloudflare Tunnel（`*.cfargotunnel.com`）** → 没有经典 A 记录，DNS 侧永远是 CF 段。改走配置泄露、Pages、Worker 环境变量、兄弟域。
3. **境外出口对中国 CDN 全 `000`** → 腾讯 EdgeOne（`*.eo.dnse4.com`）、阿里 ESA 对全世界解析器都只回中国大陆 IP，`000` 是调度不给你可达节点，既不是被封也不是源站不存在。要让出口能到大陆。
4. **裸 IP 回 `404 nginx` 当突破** → 那只是网络层节点，不是 web 源站。
5. **apex 无 A 记录（纯 DNS 区）** → `curl` 一律 `000`。白牌 CDN 接入域（`initba.com`、`gccdn.net`）本来就没 web 服务，别当被封。
6. **crt.sh 回空就当「没有证书」** → 高负载常态，换 certspotter。
7. **只查 CNAME 不查全链** → `<hash>.vcloud6.xyz → img.<brand>.in → fdc100g2b.<brand2>.cloud → <REAL-IP>`，`dig +short` 不取 `tail -1` 会漏最后一跳。
8. **同域名不同服务走不同 CDN** → 主域（静态壳）200 而 API 域 502 是两个边缘，只有一个封你。

## 六、清理与留痕

- 全程只读 GET，`--resolve` 走单次请求，**不改 `/etc/hosts`、不改本机 DNS、不装系统代理**（代理只用 `curl -x` 命令级参数）。
- 每个候选 IP 的判真三件套落 `runs/origin-<target>/<ip>.txt`：状态码 + `sha256` + `cert serial` + 端口清单。
- 边缘侧基准也存一份（`runs/origin-<target>/edge.html`），报告里要能并排对比。
- 镜像域名单落 `runs/origin-<target>/mirrors.txt`，注明每个成员的判定（同一后端 / 独立租户 / 停放页 / 000）。
- 溯源结论写清「哪一步是实测、哪一步只是历史解析」，`origin-hint` 不许写成「源站已定位」。

## 七、与相邻卡的分工

- `waf-id-baseline`：先判「到底是规则在拦还是我被封」，判完才值得来溯源——本卡的上游。
- `cloud-asset-osint`：管桶端点与桶内容，不管边缘背后的 IP。
- `asset-takeover`：管悬空 CNAME 能不能抢注；本卡只管活着的源站。
- `recon-pipeline`：拿到源站 IP 后做端口/服务铺开，本卡不做全量扫描。
- `anti-block-fleet-mapping`：镜像群的深度解析（跳板页 DES 解密、loader 配置链）由它承接。
