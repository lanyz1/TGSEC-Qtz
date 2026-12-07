---
name: asset-takeover
aliases: ["CNAME指到云上能不能接", "子域解析到s3空的", "这站能不能劫持", "404是个陌生默认页"]
description: >-
  子域 CNAME 指向第三方云、且那个资源已经不存在时的接管可行性判定。触发：dig 出 CNAME 到
  s3/herokuapp/github.io/azurewebsites/trafficmanager/aliyuncs/qiniu/vercel、子域回
  NoSuchBucket 或 "no such app"、404 页是陌生默认页、老板问「这站能不能劫持」。
  产出：三判据实测表 + 归属否证结论 + 四件套证据，明确写「可接管」还是「悬空但未证可接管」。
group: recon
chain_stage: ① 信息收集
absorbed:
  - subdomain-takeover（CNAME/NS/MX 悬挂判定与 provider 指纹）
  - asset-takeover-feasibility（五路实测矩阵、默认证书识别白牌 CDN）
  - attribution-disproof-gate（并案前反向闸、多出口三角定位）
  - subdomain-enum（子域清单作为输入）
version: 1.0.0
---

# 子域接管可行性判定

## 一、触发信号

- DNS 侧：`dig +short CNAME <SUB>` 指向 `*.s3.amazonaws.com`、`*.herokuapp.com`、`*.github.io`、`*.azurewebsites.net`、`*.trafficmanager.net`、`*.cloudfront.net`、`*.oss-cn-*.aliyuncs.com`、`*.cos.*.myqcloud.com`、`*.qiniudn.com`、`*.vercel.app`、`*.netlify.app`、`*.surge.sh`、`*.fastly.net`、`*.pantheonsite.io`、`*.zendesk.com`、`*.statuspage.io`、`*.readme.io`、`*.wordpress.com`、`*.ghost.io`。
- 响应侧：子域返回 provider 的「资源不存在」专属页——`NoSuchBucket` / `The specified bucket does not exist` / `There isn't a GitHub Pages site here` / `No such app` / `Repository not found` / `Unknown domain`。
- 现场侧：404 页是陌生默认页（不像目标自己的品牌样式）；子域 `curl` 回 000 但 DNS 解析正常。
- 需求侧：用户问「能不能接管」「这个子域能不能抢注」「悬空域名有没有」。

## 二、判据（三判据缺一不可）

| 档位 | 门槛 | 记什么 |
|---|---|---|
| `takeover-confirmed` | ① **悬空**：CNAME 目标回 provider 的「资源不存在」专属文案（不是通用 404）或 NXDOMAIN；② **可注册**：在 provider 侧该名字当前无人占用，**且该 provider 不要求域名归属验证**（无 TXT/CNAME 校验）；③ **可服务**：注册后该子域确会返回内容（provider 不校验 Host）。三条全部有实测输出 | DNS 链 + 三判据逐条回显 |
| `takeover-unverified` | ① 已证 + ② 看起来可用，但**没实测 claim**；或 provider 存在域名验证闸 | 只进台账 |
| `takeover-hint` | 只有 CNAME 存在且目标 404；或指向陌生接入域（白牌 CDN）而厂商未定 | 记来源与候选 |
| `false-positive` | CNAME 目标域本身活着且在注册期内（无悬挂）；Host 200 但内容是目标自己的应用；provider 回通用 404 而非专属文案；默认证书认出头部 CDN 厂商（后台这条路判死） | 记排除原因 |

**硬门槛：`CNAME` 存在 ≠ 可接管。** 判真的分界线是「**目标资源是否已不存在、且那个名字现在还能被别人占用**」，不是「有没有 CNAME」。

## 三、命令

### 3.1 枚举与悬挂判定（① 悬空）

```bash
# 全量子域过一遍：CNAME 链 + 响应
while read h; do
  cn=$(dig +short CNAME "$h" | tail -1)
  [ -z "$cn" ] && continue
  code=$(curl -sk -m 12 -o /tmp/t.html -w '%{http_code}' "https://$h/")
  printf '%-42s -> %-46s %s | %s\n' "$h" "$cn" "$code" "$(head -c 110 /tmp/t.html | tr -d '\r\n')"
done < subs.txt
```

```bash
# provider「资源不存在」专属文案（判定 ① 的唯一依据）
curl -sk -m 15 "https://<SUB>/" | grep -oiE "NoSuchBucket|The specified bucket does not exist|There isn't a GitHub Pages site here|No such app|Repository not found|project not found|Unknown domain|Domain not found|This site is not configured|No such application|404 Web Site not found|Sorry, this shop is currently unavailable"
# 自动化（三件一起跑，互相印证）
subzy run --targets subs.txt --hide_fails
dnsreaper --domain <DOMAIN> --out runs/takeover-<domain>.json
nuclei -l subs.txt -t http/takeovers/ -silent
```

```bash
# NS 与 MX 接管常被漏掉：只查 CNAME 会漏掉整类
dig +short NS <SUB>; dig +short MX <SUB>; dig +short SRV _sip._tcp.<SUB>
```

### 3.2 三判据逐条实测

```bash
# ② 可注册：只读 claim 探测，不要真注册
aws --no-sign-request s3api head-bucket --bucket <BUCKET>          # 404 NoSuchBucket = 名字可用
dig +short CNAME <CNAME_TARGET>; curl -skI "https://<CNAME_TARGET>/" | head -5
```

```bash
# ③ 可服务：provider 是否校验域名归属（有校验 = 不可接管，这一条最常被跳过）
dig +short TXT _github-pages-challenge-<USER>.<SUB>
dig +short TXT _github-pages-challenge-<ORG>.<ROOT>
dig +short TXT _vercel.<SUB>; dig +short TXT _netlify.<SUB>
# GitHub Pages 自定义域 = CNAME 文件 + DNS 校验；Vercel / Netlify / Cloudflare Pages 都要域名归属证明
# Azure Traffic Manager / App Service 需要 asuid.<host> TXT 记录
dig +short TXT asuid.<SUB>
```

```bash
# 依据表：can-i-take-over-xyz 里该 provider 的状态（Vulnerable / Not Vulnerable / Edge case）
curl -s "https://raw.githubusercontent.com/EdOverflow/can-i-take-over-xyz/master/fingerprints.json" \
 | jq -r '.[] | select(.service|test("<PROVIDER>";"i")) | "\(.service)\t\(.status)\t\(.fingerprint)"'
```

### 3.3 归属确认（防误打，先于任何利用动作）

```bash
# 这个域真是目标的吗
whois <ROOT_DOMAIN> | grep -iE "Registrant|Registry Expiry|Domain Status|Name Server" | head -12
dig +short NS <ROOT_DOMAIN>; dig +short A <ROOT_DOMAIN>
curl -sk "https://api.hackertarget.com/reverseiplookup/?q=<IP>"
# 反证闸：先假设「不是目标」，由证据翻转；证据不足就写「未证」
```

```bash
# CNAME 背后是白牌 CDN 还是真第三方 PaaS：默认证书一认就判死
timeout 15 openssl s_client -connect <CNAME_IP>:443 </dev/null 2>/dev/null \
 | openssl x509 -noout -subject -issuer -ext subjectAltName | head -8
# CN=*.certfallback-esa.com + O=Alibaba → 阿里云 ESA（initba.com/initkk.com 是它的接入域）
# CN=default.chinanetcenter.com + SAN 含 *.wscdns.com / *.v.cdn20.com → 网宿（gccdn.net 是接入域）
# CN=*.<目标主域> → 客户自有泛域名证书，按 SNI 分发，不泄露厂商
```

判读：一旦认出头部 CDN 厂商，**CDN 白牌后台这条路当场判死**——这类接入域的 apex 通常没有 A 记录，是纯 DNS 区（`curl` 一律 `000`，不是被封）。

### 3.4 证据四件套（报告能不能交出去全靠这个）

```bash
D=runs/takeover-<sub>; mkdir -p "$D"
dig +noall +answer CNAME <SUB> > "$D/dns.txt"; dig +short <SUB> >> "$D/dns.txt"
dig +short NS <SUB> >> "$D/dns.txt"
curl -sk -D "$D/hdr.txt" "https://<SUB>/" -o "$D/body.html" -w '%{http_code}\n' | tee "$D/code.txt"
sha256sum "$D/body.html" | tee "$D/sha.txt"
# 截图：浏览器打开子域，留地址栏 + provider 404 文案全景
# 依据：can-i-take-over-xyz 的 provider 状态条目落 "$D/reference.json"
```

## 四、升级路径

| 拿到什么 | 下一步 | 交给谁 |
|---|---|---|
| 三判据齐（`takeover-confirmed`） | 记域名控制面得分，出证据表 | `score-coverage` |
| 悬空但 provider 校验域名归属 | 转钓鱼面/可信域评估，不进接管结论 | 出证据表，交 `asset-takeover-feasibility` |
| 桶名 `NoSuchBucket` 且无人占 | 桶投毒一路（仍以只读判定为主） | `cloud-asset-osint` |
| 接管成功（测试租户）后要利用 | 父域 Cookie / CORS / OAuth 回调面 | `api-authz-idor-testing` |
| 域名即将到期（<60 天） | 排期盯 drop | `asset-takeover-feasibility` 的域名过期一路 |
| 发现对方盗用第三方证书/资质 | 单列打击点（价值常高于劫持） | 报告单列，不进接管结论 |
| 该 CNAME 目标属于无关第三方 | 停止，写「越界，不打」 | `attribution-disproof-gate` |

## 五、常见假阴性

1. **CNAME 存在就当可接管** → 目标域活着、服务在跑、资源没删的占绝大多数。必须拿到 provider 的「资源不存在」专属文案。
2. **通用 404 当悬空** → provider 的普通 404 与「资源已释放」是两种页；前者说明服务活着。认文案，不认状态码。
3. **provider 有域名归属校验（TXT/CNAME 挑战）却仍写「可接管」** → 技术上悬空、事实上拿不到。`_github-pages-challenge-*`、`asuid.*`、`_vercel.*` 这几条 TXT 一查就知道。
4. **白牌 CDN 接入域（`initba.com`、`gccdn.net`）apex 无 A 记录** → `curl` 全 `000` 既不是被封也不是死站；默认证书一认，这条路判死，别再爆破 apex。
5. **只查 CNAME 漏掉 NS / MX / SRV 接管** → 把子域 NS 指到自己的 DNS 服务商是另一整类，同样能接管。
6. **把 provider 的 200 停放页当「已接管」** → 停放页（registrar / ParkLogic）不是可接管证据。
7. **只查主域不查二级子域** → `a.b.target.com` 的悬挂与 `b.target.com` 完全独立，深度枚举是前提。
8. **巡检脚本只比对指纹串不比对 provider 文案** → 同类文案在多家 provider 复用，会把「别家的 404」算成命中。

## 六、清理与留痕

- **绝不真去注册目标资源。** 占了就是接管生产域名，且不可逆。本卡只做只读 claim 探测（`head-bucket`、provider 侧名字可用性查询）。
- 不给任何目标子域添加 TXT / CNAME / A 记录；不改 DNS，不碰注册商后台。
- 证据四件套归档：`dns.txt`（CNAME 全链 + NS）、`hdr.txt`（原始响应头）、`body.html` + `sha256`、截图、`reference.json`（provider 依据）。
- 报告口径：`takeover-confirmed` 才可以写「可接管」；其余写「悬空但未证可接管」。劫持做不到就直说做不到——把「向注册商投诉」「向 CDN 提滥用」写成接管是吹牛。
- 若 CNAME 目标属于无关第三方，结论里明确写「越界，不打」，并把依据（whois/NS/证书）一并留档。

## 七、与相邻卡的分工

- `subdomain-enum`：产出子域清单，本卡消费它；不做枚举。
- `cloud-asset-osint`：管桶的四动词与桶内容；本卡只管「桶名悬空能不能抢注」这一条。
- `cdn-origin-trace`：管「绕边缘找活着的源站」；本卡管「死了的资源能不能占」，方向相反。
- `asset-takeover-feasibility`：老板问「能不能劫持」时的五路矩阵（域名过期 / 注册商挂起 / 子域接管 / 桶投毒 / CDN 面板）；本卡是其中「子域接管」这一路的执行细节。
- `attribution-disproof-gate`：并案前的反向闸；本卡在动手前和出结论前各过一遍，防止把第三方资产算成目标。
