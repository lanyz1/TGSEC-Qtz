---
name: asset-family-expansion
description: >-
  手里只有一个域名或一个 IP 时加载：把它扩成一张按归属去过重的资产清单。触发语：「只有一个域名」
  「只给了一个 IP」「这站打不动了」「还有没有别的站」「同一台机器上还挂着什么」「旁站」「C 段」
  「ASN」「同一主体还有哪些资产」。产出：资产表（IP | 域名 | 端口 | 服务/标题 | 归属证据 | 优先级），
  每条都带"凭什么是这家单位"的那一条证据。
group: recon
chain_stage: ① 资产与接口测绘·扩面
absorbed:
  - asset-family-expansion-and-triage
  - asn-infrastructure-mapping
  - asset-platform-sync
version: 1.0.0
---

# 同族资产扩面

## 一、触发信号

输入侧：

- 只有一个域名（`example.com`）或只有一个 `IP:PORT`，没有任何子域、没有 C 段。
- 主站加固（WAF + 登录闸），需要找同族里配置更松的一台。
- 已经打下一台，想知道同一段/同一主体还挂着什么。
- 用户说「旁站」「同段」「C 段」「ASN」「站群」「还有没有别的」。

现场侧：

| 观测 | 取值 | 指向 |
|---|---|---|
| `dig +short` 随机标签 | 有稳定 A 记录 | 泛解析，爆破结果全部作废，先记基线 |
| 同 IP 反查命中多域名 | 3 个以上不同 title | 站群或共享托管，先归属再动手 |
| `Server` 头 | `cloudflare` / `openresty` / `nginx` | CDN 前置，同 IP 反查拿到的是边缘 |
| 证书 SAN | 列出别的域 | 证书透明是最便宜的一路 |
| WHOIS 主体 / ICP | 与已知主体一致 | 唯一能落槌的归属证据之一 |

## 二、判据

| 档 | 门槛 |
|---|---|
| `family-confirmed` | 三条同时满足：① 归属证据（证书 SAN 含主域 / WHOIS 同主体 / ICP 同主体 / favicon mmh3 相同，四取一）② 内容指纹（同 title 族 / 同登录模板 / 同 JS 构建 hash）③ 独立可访问（不是泛解析 403 页，`--resolve` 打到自己的 IP 有独立响应） |
| `family-unverified` | 只有一条归属证据（例如仅同 C 段、仅同 favicon），页面打不开或还在 WAF 后面 |
| `family-hint` | 只有命名相似（`admin-api`、`test-`、`xx01`~`xx99`）或 CT 里有名字但解析不到，或全部解析到泛解析地址 |
| `false-positive` | 泛解析地址本身、CDN 共享边缘的邻居、域名停放/出售页、第三方 SaaS 域、注册商 parking、`api.bspapp.com` 这类框架默认域 |

硬门槛：**泛解析基线没跑过，本卡的所有"新资产"一律按 `family-hint` 记**。同 C 段不构成归属（云厂商整段零售给不同客户），必须过证书/WHOIS 二次过滤才准升档。

## 三、命令

```bash
T="<TARGET>"; OUT="$HOME/eng/$(date -u +%Y%m%d)-$T/recon"; mkdir -p "$OUT"
BASE_IP=$(dig +short "$T" A | head -1); echo "apex=$BASE_IP"
```

### 3.1 泛解析基线（第一件事，不做后面全白干）

```bash
for i in 1 2 3 4 5; do dig +short "zz$(openssl rand -hex 4).$T" A | head -1; done \
  | sort -u | tee "$OUT/wildcard.txt"
# 有输出 = 泛解析。这个 IP 之后要参与比对：解析到它的子域全部降级为 family-hint
```

### 3.2 证书透明（最便宜的一路，零接触目标）

```bash
curl -s "https://crt.sh/?q=%25.$T&output=json" \
  | jq -r '.[].name_value' | tr ',' '\n' | sed 's/\*\.//' | tr 'A-Z' 'a-z' \
  | sed "s/[[:space:]]*$//" | sort -u | tee "$OUT/ct.txt"
# 备用入口（更省流）
curl -s "https://crt.sh/?Identity=%25.$T&output=json" | jq -r '.[].common_name' | sort -u >> "$OUT/ct.txt"
sort -u "$OUT/ct.txt" -o "$OUT/ct.txt"; wc -l "$OUT/ct.txt"
```

### 3.3 子域收集与爆破

```bash
subfinder -d "$T" -all -recursive -silent > "$OUT/subs.txt"
# 数字后缀族（白标站群常是 xx01~xx99，普通字典覆盖不到）
for n in $(seq -w 1 99); do for p in "" "admin" "agent" "api" "m" "test"; do echo "${p}${n}.$T"; done; done >> "$OUT/subs.txt"
sort -u "$OUT/subs.txt" "$OUT/ct.txt" -o "$OUT/subs.all"
dnsx -l "$OUT/subs.all" -a -resp -silent > "$OUT/resolved.txt"
# 和泛解析比：把落在 wildcard IP 上的单独挑出来
grep -Ff "$OUT/wildcard.txt" "$OUT/resolved.txt" > "$OUT/on_wildcard.txt" || true
httpx -l "$OUT/resolved.txt" -silent -status-code -title -tech-detect -favicon -ip -o "$OUT/httpx.txt"
```

### 3.4 旁站与同段反查（第三方数据，不碰目标）

```bash
# 按 IP 反查：这台机器上还挂着哪些域名
Q=$(printf 'ip="%s"' "$BASE_IP" | base64 -w0)
curl -s "https://fofa.info/api/v1/search/all?key=$FOFA_KEY&size=1000&fields=host,ip,port,title,server&qbase64=$Q" \
  | jq -r '.results[]|[.[1],.[0],.[2],.[3],.[4]]|@tsv' | tee "$OUT/reverse_ip.tsv"
# 同段（先把 /24 算出来，别一上来扫 /16）
C24=$(echo "$BASE_IP" | awk -F. '{print $1"."$2"."$3".0/24"}')
Q=$(printf 'ip="%s"' "$C24" | base64 -w0)
curl -s "https://fofa.info/api/v1/search/all?key=$FOFA_KEY&size=2000&fields=host,ip,port,title&qbase64=$Q" \
  | jq -r '.results[]|[.[1],.[0],.[2],.[3]]|@tsv' > "$OUT/c24.tsv"
# 按证书 SAN 反查同证书多站（真 vhost 常与主站共用一张证书）
awk -F'\t' '{print $1}' "$OUT/httpx.txt" | sort -u
```

### 3.5 ASN 扩段

```bash
ASN=$(whois "$BASE_IP" | grep -ioE 'origin(as)?:[[:space:]]*AS[0-9]+' | grep -oE 'AS[0-9]+' | head -1)
echo "asn=$ASN"
whois -h whois.radb.net -- "-i origin $ASN" | grep -Eo '([0-9]{1,3}\.){3}[0-9]{1,3}/[0-9]+' | sort -u > "$OUT/cidr.txt"
asnmap -d "$T" -silent >> "$OUT/cidr.txt"            # 域名→ASN→CIDR（含兄弟域）
asnmap -a "$ASN" -silent >> "$OUT/cidr.txt"
sort -u "$OUT/cidr.txt" -o "$OUT/cidr.txt"; wc -l "$OUT/cidr.txt"
# 只取 web 常用口，禁止一上来全端口把别人家的段打爆
mapcidr -cl "$OUT/cidr.txt" -silent > "$OUT/ips.txt"
naabu -l "$OUT/ips.txt" -top-ports 200 -rate 3000 -silent \
  | httpx -silent -status-code -title -tech-detect -ip -o "$OUT/asn_web.txt"
```

### 3.6 归属去重

```bash
# 一张总表：来源 | IP | 域名 | 端口 | 标题
awk 'BEGIN{OFS="\t"}{print "ct","","",0,$0}' "$OUT/subs.all" > "$OUT/ledger.tsv"
awk 'BEGIN{OFS="\t"}{print "rf","","",0,$0}' "$OUT/resolved.txt" >> "$OUT/ledger.tsv"
awk 'BEGIN{OFS="\t"}{print "revip",$1,$2,$3,$4}' "$OUT/reverse_ip.tsv" >> "$OUT/ledger.tsv"
awk 'BEGIN{OFS="\t"}{print "c24",$1,$2,$3,$4}' "$OUT/c24.tsv" >> "$OUT/ledger.tsv"
sort -u -t$'\t' -k2,2 -k3,3 "$OUT/ledger.tsv" > "$OUT/ledger.uniq.tsv"; wc -l "$OUT/ledger.uniq.tsv"
# favicon 归族：同一套代码的站群共用图标
awk '{print $1}' "$OUT/httpx.txt" >/dev/null
grep -oE '[0-9]{6,}\s*$' "$OUT/httpx.txt" | sort | uniq -c | sort -rn | head -3
```

## 四、升级路径

| 拿到什么 | 下一步 | 交给谁 |
|---|---|---|
| 一批解析成功的主机名 | 端口与服务指纹 | `port-service-fingerprint` |
| 站活着但入口不明 | 目录与备份面 | `content-discovery` |
| 白屏/一堆 JS | 前端契约 | `js-spa-api-contract` |
| 挂着 CDN、源站不明 | 打源站 | `cdn-origin-trace` |
| 命中后台/管理面板 | 登录闸 | `admin-panel-gate` |
| 命中原站与测试环境同行 | 测试环境先进 | `content-discovery` 再 `admin-panel-gate` |
| 清单到手但不知道先打谁 | 按性价比排序 | `priority-triage` |
| 清单超出一开始的授权理解 | 先定范围与时间盒 | `campaign-plan` |

## 五、常见假阴性

1. **泛解析吃掉整批结果**：所有子域都回 403 且同一 IP，据此判「目标没有别的站」是错的——CT 里解析到**别的 IP** 的名字才是真 vhost，要单独挑出来用 `--resolve` 打。
2. **只查 A 记录**：CNAME/AAAA/TXT 全漏。TXT 里的 SPF、验证串、`_dmarc` 常直接暴露源站与第三方服务；`dig <TARGET> ANY` + `dnsx -cname -txt` 一起跑。
3. **CDN 前置时用同 IP 反查当归属**：拿到的是 Cloudflare/腾讯云的共享边缘 IP，邻居全是陌生人。此时归属只能走证书 SAN + favicon + ICP 三源。
4. **ASN 扩段直接开全端口**：一个 ASN 里大半是云厂商零售段，扫下去既打偏又惹事；必须 mapcidr 去重后只取 web 常用口，再用证书/标题二次过滤。
5. **字典没有行业词与数字后缀**：白标站群命名是 `<品牌><两位数字>.<域>`，通用字典命中率极低，用 `seq -w 1 99` 生成。
6. **只扩一个方向**：`domain=` 与 `ip=` 两个方向都要跑，只做域名收集会漏掉「同 IP 挂着同族另一批域」。

## 六、清理与留痕

- 原始三份必须留档：`ct.txt`、`cidr.txt`、`resolved.txt`，各自 `sha256sum` 记一行；去重表 `ledger.uniq.tsv` 才是报告用的那一张。
- FOFA/Censys 每次查询把 `qbase64` 原文与返回条数写进 `query.log`，报告里的资产要能回溯到具体一条查询。
- 子域爆破走代理出口（`-r socks5h://127.0.0.1:<PORT>`），出口 IP 与阶段一起记；被封换出口时写明换的是哪个。
- 库存里不写引擎 key；`$FOFA_KEY` 只从环境变量读，命令原文落盘前把 key 替换成 `$FOFA_KEY`。
- 收工时删掉中间 json，只留去重表 + 原始域名清单 + query.log。

## 七、与相邻卡的分工

- `campaign-plan`：定范围、时间盒、噪声预算——本卡的输入边界由它给。
- `port-service-fingerprint`：接手「有 IP 段」之后的端口与服务，本卡只出清单不打端口。
- `content-discovery`：接手活站点找入口，本卡不跑目录。
- `cdn-origin-trace`：同 IP 反查拿到的是边缘节点时转它，本卡不负责打源站。
- `priority-triage`：本卡出清单，排序归它。
