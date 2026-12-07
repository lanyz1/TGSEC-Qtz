---
name: anti-block-fleet-mapping
aliases: ["那批防封镜像有多少个", "防封镜像站一共几个", "镜像站资产怎么测绘", "这批防封站怎么数清"]
description: Use when mapping CN anti-block mirror fleets. 口语：那批用来防封的镜像站一共有多少
version: 1.0.0
tags: [recon, mirrors, anti-block, cn-web, infrastructure, origin]
related_skills: [cdn-origin-tracing, jingfaka-platform-pentest, pentest-execution]
---

# Anti-block mirror fleets & disguised infra (CN blocked ecosystems)

When the main domain is CF-locked / block-paged and the operator runs "anti-block" (反封锁) machinery:
mirror fleets, address-publisher pages, disguised storage. **The fleet leaks more than the main domain
ever will** — pivot to it early instead of hammering the one CF'd host.

## When to use

- The front domain is all-CF with challenges; footers / 404s / Telegram point at 地址发布页,
  screenshot-to-save widgets, or rotating mirror domains.
- Asset hosts resolve to "cloud-like" names (vcloudNN / qiniuyunNN / ucloudNN shapes) that don't belong
  to the real clouds, or to bare IPs answering on 443 only.

## Procedure

1. **Harvest domains** from every reachable property: main site, API pages, ERROR pages, footers.
   `grep -oE 'https?://[a-z0-9.-]+\.[a-z]{2,12}'` over saved HTML. Styled 404/error pages leak the most.
2. **Publisher pages** (地址发布页) list the mirror families; they usually load shared JS from a release
   hub (`lib.<hub>/dizhi/publish.js`). Fetch the hub JS — obfuscator.io output keeps domain literals in
   PLAINTEXT inside the `_0x` string array; grep quoted strings from the raw file (no full
   de-obfuscation needed). One array = a 50-domain sequential fleet.
2b. **Line-check (线路检测) pages are matrix dumps.** A single 地址检测/line-check page's inline JS often
   carries the full mirror list as a `<brand>1 / <brand>2` prefix pair crossed with every root domain
   (7 roots × 2 prefixes = 14 entries in one file). Grep the saved page for quoted hostnames and the
   prefix pair; the fleet shape (prefix × root) tells you the rotation plan without resolving guesses.
   Fetch each root and compare title + asset hash: same title/build = one backend, different = separate
   tenant. Also diff `/api/health` JSON and `X-Powered-By` across members: byte-identical payload = one
   shared backend (the whole fleet is a single target, don't multiply it); a differing `service`/`db`
   field = split tenants worth separate work. Members returning `000`/blocked from your egress are
   IP-WAF'd, not dead — recheck with `curl --http1.1` or another source IP before writing them off.

2c. **CT 双源 + NS 归因（两个循环顶掉半天 OSINT）**: crt.sh 高负载时回空/非 JSON，改打 certspotter 免 key 接口
   `https://api.certspotter.com/v1/issuances?domain=<root>&include_subdomains=true&expand=dns_names`
   （无结果回 `[]` 或纯字符串，先判类型再解析）。它保留**已删主机的历史证书**，正好挖出轮换前的域名；
   但条目的 NXDOMAIN 只是历史，不等于活主机。归因用 NS：对全部根域跑 `dig +short NS`，同一对 Cloudflare NS
   （如 `sergi/sunny`）命中 ≥3 个根域 = 同一个 CF 账户、同一运营方；比逐域 WHOIS/RDAP 快且硬。

2d. **「战斗机/zhandouji」跳板页 = 可离线解密，别当 WAF 挑战绕**. 特征是 20KB 量级、正文只有「安全运行环境检测 /
   正在进入最优线路」、内联 ~19KB jsjiami 混淆 JS 再引 `/tripledes.js`。真实落地列表在全局 `page_data` 里，用
   DES-CBC 解。跑 `scripts/cloak_decrypt.js`（一次性 `mkdir /tmp/jsd && cd /tmp/jsd && npm i jsdom crypto-js`）：
   把页面喂给 jsdom、注入 `window.CryptoJS`、stub `location` 与 `test()` 阻止真跳转，800ms 后读全局
   `en_key`/`en_iv` 并调 `JieMi(page_data,en_key,en_iv)`，直接吐出 `{"host":...,"url":[...],"id":...,"tmp_id":...,"time":...}`
   —— 一次拿到 8 个随机子域 + 裸 IP 的真实池。**记下 key/iv：同一批跳板共用同一对**，后续页面直接离线解。
   落地点按 Host 头供货：只有 `Host: <跳板域名>` 才回跳板页，其它 Host 一律 404/默认页，所以逐个 URL 探端口没意义。
2e. **跳板页下一层是 loader 配置**：`/zhandouji/<kit>_cdn_domain.js` 给出 `o_k`、`img_data_domain`、`kf_url`、
   iOS 企业签、安卓包地址。`img_data_domain` 是**运行时拼接**的 `https://<random15>.<root>/oss/<kit>` ——
   wildcard DNS，随手换任意 15 位随机子域都能取同一桶（目录 403、单文件可读）。页面配置在
   `<kit>/page<N>-new/conf/page<NNNN>.js`，`seo_title` 是 base64，换 page 号即换租户落地页；见
   `references/cloak-loader-chains.md`。
2f. **实名反查域名农场（.cn WHOIS 是硬线索）**：国际域被 GDPR/代理遮蔽时，`.cn` 的 WHOIS 仍常回注册人姓名/单位/邮箱。
   拿该邮箱批量 `whois` + `grep -iE 'Registrant'` 反查同注册人域名，常一次浮出 5–10 个同批注册的「防红域名农场」；
   再对这些域跑 `dig +short CNAME`，指向 `*.buyusdt.me` 这类域名前置 CDN 的即同一套跳板。
   农场子域常是 `<12位随机>.<root>`，用 urlscan `domain:<root>` 反查已抓样本；注册人同时持有落地页域名与跳板域名时，把两层并成一个运营方。

3. **Resolve the fleet in one pass**, split CF vs non-CF:
   - one redirector box serving N domains (all `301 →` the CF'd current domain) = skip;
   - parked members (registrar / ParkLogic pages) = skip;
   - real app/storage boxes = scan those.
4. **Disguised storage chains**: resolve the FULL CNAME chain (intermediate CNAMEs, then the final A —
   `dig +short`). Chains like `<hash>.vcloud6.xyz → img.<brand>.in → fdc100g2b.<brand2>.cloud →
   <REAL-IP>` walk to a bare box, often NOT behind CF. Verify by replaying a known asset path at the
   origin: `curl -sk --resolve <host>:443:<IP> https://<host>/<known-path>` → 200 + real bytes =
   confirmed. DNS resolution alone is not proof — the vhost must serve.
5. **Scan and classify**: `nmap -Pn -p-` each confirmed box. Expect single-service hosts (443 static
   file server; decoy plain-nginx 8888 answering 404 to everything). Static-only = content host, not a
   shell target — record it and move on instead of forcing it.
6. **Bundles & orgs**: site JS via jsDelivr from GitHub orgs survives org deletion —
   `https://data.jsdelivr.com/v1/packages/gh/<org>/<repo>` enumerates cached versions and files even
   when github.com 404s. Grep big bundles for endpoints/domains, but check whether a bundle is a
   vendored third-party library (player/chart) before mining it.

## Pitfalls

- Wildcard `*.domain` in CT ≠ wildcard DNS; guessed sibling nodes (`fdc100g1b`…) usually NXDOMAIN —
  naming counters do not imply a reachable family.
- Multiple fake-cloud brands (vcloud / qiniuyun / ucloud + numeric suffixes) frequently all mirror ONE
  box — resolve before multiplying targets.
- The redirector box and parked domains are noise; the value is the small set of real boxes behind the
  aliases.
- **静态路径 301 到 NXDOMAIN 主机 = 基础设施轮换线索，不是噪声**: `GET /uploads` → `301 Location:
  http://<host>/uploads/` 会点名一台已经不解析的存储主机。先按 CF/Google/AliDNS/Tencent + DoH 全查一遍
  再判死；再拿该 Host 回打已知源站 IP 看是否同机 vhost。上传全 500 + 存储域消失通常意味着这个实例正在
  收尾/迁移，后续该盯新证书而不是死磕上传面。
- **别按品牌编号顺推成员**: 线路页列出 `brand1/brand2` 不代表 `brand3/brand4/brand5` 存在；从页面解析
  清单，别递增计数器。
- **`document.write(deC("97 71 70 …"))` 是编码壳不是防线**：`''.join(chr(int(x)) for x in s.split())` 即得 ASCII 码 HTML；
  同款手法在 `/adapt.js` 里包 base64 下发 API 端点（如 `haha/huge.<root>`）。见到 `deC(` / 一长串空格分隔数字先解，再谈「被挡住」。
- **843B 的「跳板页的跳板页」不是终点**：主机根路径只回一个 843B 空壳（引 `/zhandouji/...js` + 51.la 统计）时，
  继续抓它引的 loader，真实页面配置在 OSS 桶里；把 843B 当「站点已死」会漏掉整层。
- **裸 IP 直连的主机先看证书 SAN**: 证书只有 `IP Address:` 条目、服务按 IP 供货 ⇒ 没有 vhost，
  Host 头枚举（含 XFF/X-Real-IP 伪装）全是白打；把预算转去端口、证书与 bundle。
