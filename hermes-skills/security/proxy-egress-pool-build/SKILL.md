---
name: proxy-egress-pool-build
aliases: ["攒一批能用的代理出口", "代理池怎么验证存活", "自建出口IP池"]
description: "Use when building a validated proxy egress pool."
tags: [代理池, proxy pool, 出口池, 换出口, egress, 公共代理, 免费代理, 吞吐, MITM, TLS, 并发采集]
---

# 公共代理出口池:采集 → 验证 → 吞吐定档

**定位**:需要一个**大量轮换出口**去压单 IP 限速的目标时(批量采集/枚举/探测),本卡管「**池子怎么建、怎么证明它是真的能用**」。
换出口解封、跳板隧道、目标侧风控对抗见 `ip-ban-bypass`;按需轮换与封禁卫生见 `egress-proxy-pool`。

**本卡的第一性原理**:连通性测试会骗人。只有拿**目标真实响应当 oracle** 的探测 + 压测才算数,
再加一道 **TLS 证书闸门** —— 否则你手里最快的那批代理可能正在解密并改写你要采的数据。

## 铁律(全卡浓缩)

1. **一次探测 = 一次真实目标请求**;TCP 通、HTTP 200、「能过 ipify」都不算活。
2. **成功判据必须绑定目标语义**(JSON 字段 + 服务端时间新鲜),见 §2。
3. **`verify=True` 是硬闸**:免费池里 30–40% 的「快代理」会终结 TLS 重签证书,它们能决定你看到什么结果。
4. **每次探测都落 ledger**,只记活的等于没断点续跑。
5. **公共代理是消耗品**,半衰期 ~30 分钟,跑长任务前必须复测。
6. **先交部分产物**:全量还在跑就先导出「已测可用的那批」,别拿 ETA 当交付(用户会连发「？」)。

## 1. 采集漏斗(2026-11 实测基线)

| 级 | 数量 | 判据 |
|----|------|------|
| 源接口 | 38 个 | proxifly / monosans / TheSpeedX / proxyscrape / proxy-list.download / hideip.me / proxyspace / prxchk / roosterkid / mmpx12 / 89ip.cn |
| raw 行 | 261,907 | 落 `raw/*.txt`,可重跑 |
| 去重 | 176,076 | http + socks5(socks4 单列,通常只剩几百条) |
| **真活** | **2,123(1.21%)** | 三重判据,见 §2 |
| **可用** | **266(12.5% of alive)** | ≥3 req/s 且失败 ≤25% |

基线:176,076 条全量探测 **2,655 s @65.5 probes/s**(260 线程 / 4 s 超时);
失败构成 `err 172,050 / http_bad 78 / nonjson 101` —— 后两类就是拦截页和伪造页。
**存活率按全量口径报(1.2%),不要拿小样本的 5% 外推**,否则容量估算差 4 倍。

## 2. 成功判据三重(缺一不可)

1. `HTTP 200`
2. body 按 **`utf-8-sig`** 解码后可解析 JSON 且含预期字段(`code`)
3. 响应里的服务端时间戳与本地时间差 **<600 s**(挡缓存回包、重放、伪造)

**BOM 坑必踩**:不少国产/博彩 API 响应体带 UTF-8 BOM,`r.json()` 直接抛 `JSONDecodeError`,
`r.text` 还会带 `\ufeff`。统一 `json.loads(r.content.decode('utf-8-sig', errors='replace'))`。

命中语义要**在代理链路上复验**:已知必然命中的样本(已注册号)走代理、`verify=True` 打出预期 `code/msg`,
与本地脚本判据对齐后再批量跑 —— 否则批量结果全是「池子换了 oracle」的假命中。

## 3. TLS 中间人闸门(最值钱的一节)

```
每条代理 6 次 verify=True POST 到目标真实证书:
  ok >= 4         -> ok_now     可用,回包可采信
  ssl_err >= N-2  -> cert_mitm  禁止入池
  其余             -> conn_fail  死
```

- 本次 30 条压测合格代理里 **11 条(37%)证书校验 100% 失败**,而它们 rps 都在 6–15 ——
  「最快的那批」恰恰是最可能劫持你数据的那批。
- 目标用公信 CA 证书且链验证通过时 **没有任何理由 `verify=False`**;客户端固定 `verify=True` + `allow_redirects=False`。
- 段位经验:美国住宅 `:4145` / `:1081`(Cox / Performive / PacketExchange)既最快也最易 MITM,越快要越先验。
- 脚本:`scripts/proxy_tls_gate.py`。

## 4. 吞吐定档

- 压测 = 每代理 **N 次真实请求 + C 并发**,统计 `rps / fail_rate / p50 / p90`;N≥30 才有分档意义。
- 分档:`primary`(rps≥5 且 fail≤20% 且 TLS 干净)/ `backup`(rps≥3 且 fail≤35%)/ `slow` /
  `unverified` / `mitm`(禁用,单列) / `dead`(保留可见性)。
- **单代理并发 8** 足够:目标单 IP 上限 ~55 req/s 时,p50 300–800 ms 的 8 并发远低于阈值;
  总 worker ≈ 8 × 在线代理数。
- 聚合实测:18 条池 700 请求 12.4 s = **56.2 req/s**(同目标直连 5.25 req/s);
  1,107 条压测后 266 条可用聚合 **1,708.9 req/s**。
- **探测与压测绝不并行**:TLS 握手把带宽吃满会让 rps 低估 40%+(实测 56 → 17),复测才恢复。

## 5. 断点续跑:tested-ledger

**只记录「活」的续跑等于没有续跑** —— 重启后 95% 的死代理全部重测。
做法:每次探测结果(ok/http_bad/nonjson/err)**全部 append 进 `tested.jsonl`**;
启动时 `seen = ledger ∪ alive`,只跑差集;`alive.jsonl` 单独给下游压测用。
脚本:`scripts/proxy_probe_ledger.py`。

## 6. 共享机礼貌

机器上有别人的 oracle / hashcat 在跑时,线程取任务前查 `os.getloadavg()[0]`,超阈值(8 核机取 14)即 `sleep 2`。
实测 load 1→13 波动里连跑 44 分钟,不影响邻居任务 —— 用户明确「不要动本机已有任务」时这是硬要求。

## 7. 消耗品纪律(必须写进交付)

- 同一批主用:00:08 有 13 条 ≥5 req/s → 00:35 只剩 8 条;聚合 56.2 → 17.1 req/s。**半衰期 ~30 min。**
- 长任务开跑前 `verify_pool.py` 复测(15 次/条);掉到 5 条以下补新血(全流程 ~45 min)。
- **瞬时抖动不是死**:8 次/并发 4 判死的一条,60 s 后单测恢复 4/5。单次失败别急着移除。
- 别复用案卷里别人的旧池文件(本次相邻 `alive_proxies.json` 106 条抽测 12/12 全死)。

## 8. 脚本

| 脚本 | 作用 | 关键 env |
|------|------|----------|
| `scripts/proxy_probe_ledger.py` | 全量探测 + ledger + LOADCAP | `CAND` `WORKERS` `TIMEOUT` `LOADCAP` `TARGET` `BODY` `FIELD` |
| `scripts/proxy_tls_gate.py` | TLS MITM 闸门 | `IN` `N` `PAR` `MIN_RPS` `TARGET` |
| `scripts/proxy_pool_build.py` | 多轮 bench → 分档池 JSON + 表 | `BENCH` `TLS` `MIN_PRIMARY` `MIN_BACKUP` |

典型串法(全程后台,别在前台等):

```bash
CAND=candidates.txt TARGET=$U WORKERS=260 TIMEOUT=4 LOADCAP=14 \
  python3 scripts/proxy_probe_ledger.py
IN=alive.jsonl TARGET=$U N=6 PAR=12 python3 scripts/proxy_tls_gate.py
BENCH=bench.jsonl TLS=tls_gate.json python3 scripts/proxy_pool_build.py
```

## 9. 坑位

- **`pkill -f <name>` 会杀自己**:包装 shell 的命令行含该字符串 → 匹配自身 → SIGTERM 自杀(实测)。
  杀自己的后台任务用 `kill <pid>`;必须 pkill 时先 `pgrep` 取 pid 再加 `-o`。
- **`(x or 0)` 零值陷阱**:`(p['fail_now'] or 1) <= 0.2` 在 fail=0.0 时把 0.0 换成 1 → 100% 失败误判。
  零是合法值,一律 `x is not None and x >= ...`。
- **`terminal(background=true)` 里再套 `setsid nohup ... &`** 会撞 shell 语法错误;直接把 `bash script.sh` 交给 background=true。
- **小 N 误杀**:N=5 判不出 ≥5 req/s,复验脚本的存活判据要改成「成功率 ≥70% 且 p50 ≤4 s」。
- 等待脚本用 `pgrep -f <脚本名>` 判断前置任务结束,改名/重启的空窗会让下游误判 —— 用 pid 或 lockfile。

## 10. 交付形状

```
proxy_pool.json      # 机器可读:url/rps/fail_rate/p50/tls_verdict/tier + recommended_urls
usable_now.csv/.txt  # 中间产物:已测可用清单,纯 URL 列表可直接喂 curl/sqlmap/ffuf
PROXY_POOL.md        # 口径(样本数/判据/时间点)+ 完整表 + 复测方法 + 局限
```

**中间产物必须带口径**(样本N/判据/时间点),否则下一轮会和全量结果混用、被当成终版。

详规与实测数字:`references/public-proxy-pool-build-and-validation.md`。

---

## 脚本清单

本卡自带 3 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `proxy_pool_build.py` | Build a tiered pool JSON + markdown table from bench rounds + TLS verdicts. |
| `proxy_probe_ledger.py` | Probe candidates against the REAL target API with a tested-ledger (resumable). |
| `proxy_tls_gate.py` | TLS MITM gate: is this proxy intercepting TLS, or reaching the real certificate? |

```bash
cd /root/.hermes/skills/security/proxy-egress-pool-build/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
