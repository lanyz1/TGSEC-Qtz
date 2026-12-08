---
name: connectivity-exhaustion-proof
aliases: ["老说网络不通怎么证伪", "udp打过去没回包", "ping不通是不是真不通", "端口不通会不会是mtu", "sni连不上要排除啥"]
description: "Use when 要证明连通性已穷尽，或 UDP/IPv6/MTU/QUIC/SNI 测出「不通」要先证伪。"
version: 1.0.0
tags: [recon, exhaustion, spa-fallback, false-negative, origin-hunting, reporting, udp, quic, http3, ipv6, mtu, mss, sni, ech, alpn, icmp, conntrack, connectivity, inbound, outbound, oob, socks5, socks5h, egress]
---

# 连通性穷尽证明

**定位**：回答两件事 —— 「还有没有一条路能到这台机器 / 这个数据面」和「我这轮到底算不算穷尽」。
**不管**单端口死活的可信度（那是 `host-reachability-verification` 的地盘），本卡管：
（1）类目级覆盖是否齐全；（2）每一类的「否」有没有阴性对照支撑；（3）哪些「否」实际上是测不到的假否。

**触发**：「穷尽所有手段了吗」「还有没有别的路」「换出口/换协议/换端口/换 Host 都试过了？」
「能不能证明真的到不了」「缺少工具就下载工具」。

## 铁律

1. **没有阴性对照的「否」不算测过。** 对照组成本秒级，省掉它要用小时去返工。
2. **「探测无效」单列**，不得并进「否」；也不得把「中间层撒谎」当成目标拒绝。
3. **同状态码 + 同字节数 = catch-all**，该层所有路径级结论作废并重做。
4. **先写全类目再开打。** 打完 8 小时才想起 UDP / IPv6 / SNI 没试，是这类任务最常见的返工原因。
5. **一条路走死就换类目**，不要在同一类目里换 payload 硬磨 —— 同层 182 条 payload 全废是常态。
6. **归属先于投入。** 全部精力压在「源站到底在哪」之前，先过 `attribution-disproof-gate` §2.1；
   打错主体的代价是整轮，不是一条 payload。

## 一、18 类清单（先列全，再逐格填）

| # | 类目 | 最小动作 | 典型判读 |
|---|---|---|---|
| 1 | TCP 全端口 | `nmap -Pn -sS -p- --min-rate 2500` | `filtered` = 安全组没放行，不写「服务下线」 |
| 2 | 定向高端口细扫 | `nmap -Pn -sS -p 8000-9100,24500-25200` | 非常规端口常是面板/自签 TLS |
| 3 | UDP 原始扫描 | `nmap -sU -p 53,123,161,500,4500,1900,5353` | `open\|filtered` ≠ 有服务；**静默什么都推不出**，必须补第 16 类 |
| 4 | SNI / vhost 矩阵 | `curl --resolve 域:443:IP` × 全部候选域 + `Host:` 头 | 全部同字节数 = 单 vhost |
| 5 | `location` 前缀枚举 | 30–40 个常见前缀 | 先做 §二.1 对照，否则结果无效 |
| 6 | 路径穿越 | `../` 与编码变体 | 同上；回 SPA 即作废 |
| 7 | 反向 IP | `api.hackertarget.com/reverseiplookup/?q=<IP>` | 免费无 key，归属判定首选 |
| 8 | 证书 | `openssl s_client -servername <目标域>` | `CN` = 别家公司 ⇒ 非目标 |
| 9 | 子域 / CT | `subfinder -d`、`crt.sh/?q=%25.<域>&output=json` | 0 新增也要记录 |
| 10 | 被动 DNS | robtex pdns / circl.lu / viewdns / rapiddns | 多家全空才能写「无历史解析」 |
| 11 | SSH | banner + `sshpass` 小字典（4–5 用户） | `OpenSSH 9.x Ubuntu` 一般禁 root 口令，跑完就收 |
| 12 | 来源头绕过 | `X-Forwarded-For` / `X-Real-IP` / `True-Client-IP` / `Forwarded` | 全 403 ⇒ 白名单在防火墙层，换头是无效功 |
| 13 | 应用指纹找源站 | 全 `/24` × 该应用**独有未授权接口** | 0 命中 ⇒ 源站不在此段 |
| 14 | SSRF 回调 | 公网自签 https 监听 + 后台「测试/回调」字段 | 只入库不 fetch 是常态 |
| 15 | 上传落地 | 允许扩展名 + 双扩展 + PATH_INFO 四变体 | 可写 ≠ 可执行 |
| 16 | UDP 应用层真实包 | DNS A 查询 / NTP 48B / SNMP community；**不用空包** | 拿到回包=服务在；ICMP port unreachable=端口关；静默=未测 |
| 17 | IPv6 双栈 | `dig AAAA` + `curl -6` / `curl -4` 分别打 + `nmap -6` | happy-eyeballs 会掩盖 v6 死，必须分栈写结论 |
| 18 | MTU / MSS | `ping -M do -s {1472,1400,1300,1200}`；无 root 用大小包对比 | TCP 通 + 大包卡死 = PMTUD 黑洞，不是「服务不稳」 |

## 二、三类必做对照

### 1. SPA fallback 对照（最容易被忽略，代价最大）

```bash
# 三个必然不存在的路径，看状态码与字节数是否完全一致
for p in /nope-$$.php /../../etc/passwd /.git/config; do
  printf '%-24s ' "$p"
  curl -sk -o /dev/null -w '%{http_code} %{size_download}\n' "https://<IP>$p"
done
```

- 三条**同状态码 + 同字节数** ⇒ nginx `try_files $uri $uri/ /index.html` 命中：
  穿越 / 前缀枚举 / webshell 落点回读 / 备份文件探测 **全部作废并重做**；
  改用**应用层指纹**（某接口的 JSON 结构）或响应头差异去分辨后端。
- `.php` 也回那个 HTML 字节数 ⇒ 这台**没有 PHP handler**，别再投 webshell / PATH_INFO。
- 实测代价：一台 `try_files` 主机跑完 182 条穿越 + 40 个前缀 + 9 个落点，每条都回 9,880 字节 `index.html`，
  已写下的「已测且为否」全是假的。

### 2. 死端口对照（判中间层是否撒谎）

拿同一个出口去连一个**必然不存在**的端口（如 `9999`）。也「有数据」⇒ 该出口的结论全部作废。

### 3. 已知阳性对照（判探针本身是否工作）

每批探测里放一条**已知会命中**的目标（自己的监听 / 已知开放的 443），确认脚本链路没坏。
脚本返回 0 命中时，先看阳性对照活没活，再谈结论。

## 三、四种常见「假否」

1. **SPA 吞一切** —— 见 §二.1。路径级结论全部无效。
2. **前端 `href` 假 SSRF** —— 后台的「检测 / 健康检查」按钮常只是 `<a href>`；
   grep HTML 就能排除，不要先搭回调服务器。真 SSRF 判定只认**回调命中**，不认延迟差。
3. **允许扩展名上传 = 可写 ≠ 可执行** —— `x.php.apk` 能写进只收 `.apk` 的接口，只说明写成功；
   真正的闸是 `cgi.fix_pathinfo` + 该 `location` 是否接受 PATH_INFO（`/f.apk/shell.php`、`/f.apk/.php`）。
   四变体全 404 ⇒ 写「可写不可执行」，**不要写「上传失败」**。
4. **头绕过全 403 ≠ 应用层鉴权** —— 全 403/RST 说明白名单在防火墙，换编码/换 payload 永远无效；
   换线（白名单内主机 shell、SSRF 打回环）。

## 四、源站定位的唯一硬方法

CDN 后的源站，不要靠「页面像不像」，靠**应用独有的未授权接口指纹**横扫候选段：

```bash
# 用目标自己的公开接口（如 /api/v1/settings）当一个随机性足够的指纹
for ip in $(seq 1 254); do
  r=$(curl -s -m 3 -o /dev/null -w '%{http_code}' "http://X.Y.Z.$ip/api/v1/settings")
  [ "$r" = 200 ] && echo "HIT X.Y.Z.$ip"
done
```

- 0 命中 ⇒ 写「**源站不在此段**」，然后**停止**在该段逐台投字典
  （`attribution-disproof-gate` §5.1 的 15,000 条全零就是这种白烧）。
- 命中 1 台 ⇒ 立刻用它的 vhost / 证书 / 反向 IP 三件套确认，再定归属。

## 五、报告口径

每条结论一行，四要素齐全：`类目 / 载荷或端口数 / 回显特征（状态码+字节数）/ artifact 路径`。

- 「否」必须带对照结果；无对照的写「未测」。
- 「filtered」写「被防火墙静默丢弃（无 allow 规则 / 白名单不含我）」。
- 「源站未定位」是合法结论，但不能写成「目标不可达」。

## 六、协议层与传输层假否（2026-11 新增，十种：UDP 静默 / QUIC / IPv6 双栈 / MTU 黑洞 / SNI-ECH-ALPN / TCP 半开 / ICMP / 本地资源 / 端口敲击 / socks5h 语义）

类目都跑过，结论仍然可以是假的。这十种机制见 `references/transport-layer-false-negatives.md`：

1. **UDP 静默**三分不清（DROP / 应用不回非法包 / ICMP 限速）→ 必须发真实协议包（#16）。
2. **QUIC / HTTP-3**：443/UDP 乱字节静默是 RFC 规定的常态，没有 QUIC 客户端只能写「未测」。
3. **IPv6 双栈不一致**：happy eyeballs 让你看不见 v6 死 → 必须 `curl -4` / `curl -6` 分打（#17）。
4. **MTU / MSS 黑洞**：connect 成功 + 固定字节处卡死 = PMTUD 被丢，不是「服务不稳」（#18）。
5. **SNI / ECH / ALPN 三层**：证书不匹配只说明该 SNI 未配置；ECH 开启时证书不能用于归属判定。
6. **TCP 半开**：`connect 有 RTT + ttfb 超时` = 应用层不回，与 `filtered`（connect 就超时）是两个结论。
7. **ICMP 语义**：无回包不证明死活；`admin prohibited`（code 13）反而是「有设备在管」的正面证据。
8. **本机资源耗尽**：conntrack 满 / 端口耗尽 / EMFILE → 内核丢包，看着像目标 DROP。先洗本地再下结论。
9. **端口敲击**（knockd / fwknop）：全 filtered + 已知服务在建 → 写「疑似敲击保护」，不写「无服务」。
10. **`socks5` vs `socks5h`**：本地解析 vs 远端解析，同一目标两个结论；改 proxy 配置后必须重测。

## 七、采样纪律（所有类目通用）

- **单次探测不下结论**：3 次 × 3 个时间点，记 `min/median/max` 与成功率。
- 不稳定 ⇒ 归「**间歇可达**」，写窗口与频率，不写「通」也不写「不通」。
- 有条件就用 **2 个不同 ASN 的出口**各测一遍；两出口矛盾 ⇒ 至少一个被中间层污染，**全部降级，不可择优采信**。
- 任何「否」的落档必带三件：**死端口对照 + 已知阳性 + 本机 conntrack/句柄状态**。

## 八、一条命令跑完（本卡自带脚本）

```bash
python3 scripts/conn_matrix.py TARGET \
    --ports 22,80,443 --udp 53,123 --sni example.com \
    --samples 3 --timeout 3 --json out.json
```

- 覆盖：#1/#3/#16/#17/#18 + SNI 证书 + ALPN + 死端口对照 + 本地阳性 + UDP 死端口对照 + 本地 conntrack 体检。
- 输出**三分**：`OK` / `NEG` / `INVALID`（`INVALID` = 探测无效，禁止计入「否」）；另有 `INTERMITTENT`；汇总按 `target` / `control` 分组。
- UDP 按端口选真实包：53→DNS 查询、123→48B NTP、161→提示改用 snmpget、其它→裸包并标注「静默不可判」。

### 实测基线（2026-11-21，本机 154.219.127.155）

| 目标 | 命令要点 | 真实回显 |
|---|---|---|
| `1.1.1.1` | `--ports 443,80 --udp 53` | 9 项全 OK：TLSv1.3 + alpn=h2、DNS `NOERROR`、path MTU ≥1500 |
| `127.0.0.1` | `--ports 22,9` | `22 open` / `9 NEG closed(RST)` / `udp/53 INVALID 静默` |
| `10.255.255.1` | `--ports 80` | `NEG filtered` + `control/dead_port 静默`（对照成立） |
| `ntp.aliyun.com` | `--udp 123` | `OK 48B from=203.107.6.88`（NTP 分支验证） |
| `1.1.1.1:123` | `--udp 123` | `INVALID 静默` —— CF 不开 NTP，**选错目标别当成「NTP 关」** |
| `1.1.1.1` | `quic_probe.py --sni cloudflare.com` | `OK QUIC 握手完成 alpn=h3 cid=9bb3bb4b…`（真握手，不是 UDP 乱包） |

**本机能力边界（结论必须按这个写，2026-11-21 实检）**：

- **无 IPv6 全局地址、无 v6 默认路由** ⇒ 所有 `-6` 探测只能写「未测」，需换带 v6 的节点。这是本机唯一硬缺口。
- **QUIC 可测**：`aioquic 1.8.0` 装在系统 python（`/usr/bin/python3`），用 `scripts/quic_probe.py`。
  注意 Hermes 的 `python3` 是 venv（`/usr/local/lib/hermes-agent/venv`），里面**没有** aioquic —— 别拿它跑 QUIC。
- **SNMP 可测**：`snmpget` 已装（net-snmp 5.9.4）；`conn_matrix.py --udp 161` 会提示改用 `snmpget -v2c -c public`。
- 对 Cloudflare 类边缘，`control/udp_dead_port` 常为 INVALID（边缘不回 ICMP unreachable）⇒ 该目标 UDP 静默类结论统一写「未测」。

## 九、方向维度：进站 vs 出站（别只测一个方向）

前面 18 类全是**进站**（我 → 目标）。目标 → 我 是另一张表，结论完全不同：

| 出站通道 | 最小验证 | 命中含义 |
|---|---|---|
| DNS | 让它解析 `<rand>.<你的域>`，看权威服日志 | 出站 UDP/TCP 53 通（**最可靠，几乎不过滤**） |
| HTTP(S) | 回调 URL 打 `<你的域名>/<rand>`，看 access log | 出站 80/443 通；带 Host 可判是否过代理 |
| TCP 反连 | `nc -lvnp 4444` + payload 反连 | 出站任意端口通（少见，多数只放 80/443/53） |
| ICMP | `tcpdump -ni any icmp` 等 echo request | 出站 ICMP 通（很多云默认禁） |

**判读**：进站全 `filtered` + 出站 DNS 命中 ⇒ 结论写「**仅出站可达，攻击面在 SSRF / 反连 / 数据外带侧**」，
**不写「目标不可达」**。反之出站也全静默 ⇒ 才接近「双向隔离」（仍要区分「被丢」与「未测」）。

**易错**：盲 SSRF 判定只认**回调命中**，不认延迟差（主卡 §三.2）；DNS 外带要用唯一随机子域，
否则缓存/泛解析会给你假阳性。

## 参考

- `references/transport-layer-false-negatives.md` —— 十种传输/协议层假否的机制、命令与结论口径（UDP 三分、QUIC、双栈、MTU、SNI/ECH/ALPN、半开、ICMP、本地资源、敲击、socks5/socks5h）。**跑完 18 类必读**。
- `scripts/conn_matrix.py` —— 六层矩阵一条命令（TCP4/v6 + UDP 真实包 + TLS/SNI/ALPN + 死端口对照 + UDP 死端口对照 + MTU），结果三分不混用；汇总按 target/control 分组。
- `scripts/quic_probe.py` —— 真 QUIC 握手（aioquic，ALPN=h3）。**必须用 `/usr/bin/python3`**（Hermes venv 里没 aioquic）。UDP/443 乱包静默不算证据，这个脚本才算。
- `references/connectivity-exhaustion-matrix.md` —— 单案例 15 类实测记录（历史版本，主线已扩到 18 类；命令 + 回显 + 结果），
  当模板拄；里面的「否」是**该案例当时**的结论，换目标必须重测。
- `host-reachability-verification` —— 单次探测可信度的上游卡（中间层撒谎、假阳性、防抖）。
- `attribution-disproof-gate` §2.1 —— 证书 + 反向 IP 的归属裁决闸，投入前先过。

---

## 脚本清单

本卡自带 2 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `conn_matrix.py` | conn_matrix.py — 连通性六层矩阵探针（stdlib only） |
| `quic_probe.py` | quic_probe.py — 真 QUIC 握手探测（HTTP/3 可用性） |

```bash
cd /root/.hermes/skills/security/connectivity-exhaustion-proof/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
