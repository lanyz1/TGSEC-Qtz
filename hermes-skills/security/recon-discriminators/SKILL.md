---
name: recon-discriminators
aliases: ["端口通但没响应", "扫出来满屏都是200", "域名全指向同一台机器", "这个dev站是个停放页"]
description: "触发: 端口通但零响应/疑似dev实为停放页/批量扫出满屏200/多域名同机。侦察防误判。"
version: 1.0.0
license: MIT

---

# 侦察判读:别把「连上了」当成「打通了」

## When to Use

任一条命中就进来对照:

- 端口扫出 OPEN、TLS 也握手成功,但**一个字节的 HTTP 响应都收不到**
- 某个域名的页面看起来像开发环境/占位站,拿不准值不值得继续
- 批量扫路径结果**满屏 200**,分不清哪些是真命中
- 手上有一堆域名,不知道该算成几个目标

目标:**把「看起来有戏」和「真的是」分开**,省下的是整轮无效请求。

---

## 1. HTTP/2-only 主机:端口通、零响应(2026-09 实测)

### 症状

TCP 通、TLS 握手成功(TLSv1.3),然后:**空回复**。

| 客户端 | 表现 |
|---|---|
| `requests` | `ConnectionError` / `RemoteDisconnected: Remote end closed connection without response` |
| `curl` | RC **35**(SSL connect error)/ **52**(empty reply)/ **92**(HTTP/2 stream error) |
| 原始 socket 发 HTTP/1.0 | 收到 `b''` |

极易误判成「WAF 拦我」「源站下线」「IP 被拉黑」→ 然后白等好几轮。

### 判定:先看 ALPN,再怀疑 WAF

```bash
python3 -c "import ssl,socket;c=ssl._create_unverified_context();c.set_alpn_protocols(['h2','http/1.1']);w=c.wrap_socket(socket.create_connection(('IP',443)),server_hostname='host');print(w.selected_alpn_protocol())"
```

- 返回 **`h2`** → 服务端只收 HTTP/2。此时发 HTTP/1.1 会立刻挨 **GOAWAY**(裸字节形如 `\x00\x00\x12\x04\x00\x00\x00\x00\x00\x00\x03…`)。
- 返回 `http/1.1` 或 `None` → 不是这个原因,回去查 WAF/出口。

### 接入:换 HTTP/2 客户端

`requests` 不支持 h2;精简版 `curl` 常编进 nghttp2 之外(报 RC 92)。用 **httpx**:

```bash
pip install --break-system-packages "httpx[http2]"
python3 -c "import httpx;r=httpx.Client(http2=True,verify=False,timeout=25).get('https://host/');print(r.status_code,len(r.content))"
```

**实测:同一目标从「零响应」变成 200 + 正常页面。** 换成 h2 后一切照常,不需要任何 WAF 绕过。

> 顺序纪律:**先判 ALPN,再谈 WAF**。ALPN=h2 时折腾 HTTP/1.1 的编码混淆、分块、HPP 全是无效功。

---

## 2. 域名停放页:看着像 dev 环境,其实是广告停放

### 指纹

```html
<title>Redirecting...</title>
```
页面主体是一段内联 JS,含以下任一特征:

- `router.parklogic.com`(POST 上报)
- `adBlockingDetected` / `parameters.isIframe` / `navigator.webdriver`(反自动化探测)
- `document.write('<a id="<随机串>" href="/.<随机串>"></a>')` 然后 `.click()`
- 广告位相关类名:`ad-overlay` / `prebid-wrapper` / `.dfp-ad-container`

### 结论与动作

**这是 ParkLogic 系的域名停放/变现页,不是真站点。** 域名解析得到 IP、80/443 也开着,但内容是空地。

**立刻放弃,不要把它当 dev/staging 继续投入。** 它还会配合反自动化检测返回流重置(`StreamReset … PROTOCOL_ERROR`),让你误以为「有防护要绕」。

> 教训:我在这里先把它标成「开发环境!」,耗了数轮才看页面正文。**看到 200 就先读 title + 正文片段,再下判断。**

---

## 2b. 整站下线/主机回收:只剩默认页 + 停放 rDNS

与 §2 不同:**页面没有任何广告 JS**,就是一张裸的 `Welcome to Angie` / `nginx` 默认页。

### 指纹(三条同时出现即定案)

1. `nmap` 报告里的**主机名行**就是停放商:rDNS 为 `v1/v2.park-my-domain.net`、`*.parkingcrew.net`、`*.sedoparking.com` 一类;`nmap -Pn -p1-10000` 只剩 `80/443` 加一两个无关端口,之前的业务端口(如 2055–2062)**全部 timeout**。
2. 主域/白标域名 DNS 全部 `ConnectionError`/NXDOMAIN,14 个镜像入口无一存活。
3. 之前拿到的应用指纹(SPA bundle、管理端 401 文案)在 80/443 上一律消失。

### 结论与动作

**不是「WAF 拦我」、不是「源 IP 换了」——是运营方把服务整体下掉、IP 被回收。**

- 立刻停止对该 IP/域的 payload 投放与端口猜测;停留在停放主机上只会得到垃圾信号。
- 已经拿到的帐号/token 只能作为「历史状态」写进报告,不能再当活取数点。
- 报告里定位为「作业周期内被关停/迁移」,同时记录复核时间与命令(`nmap -Pn -p1-10000 --open`、DNS 解析)作为收网证据。
- 继续干活需要**新目标**:向操作方要新域名/IP,而不是在旧资产上反复验证。

---

## 2c. 带 Host 打 IP 出页面 ≠ 源站:CDN 边缘同样会答

拿到域名的 A 记录 IP、直连并带 `Host: <域名>` 打,回 200 + 真实业务页(甚至后台登录页),第一反应是「绕过 CDN 找到源站了」。**这是本类侦察最贵的假阳性**:先把边缘节点当源站,再把它当独占主机扫端口/猜面板,整轮作废(实测:一台 ozscdn 节点被当源站,对 8888/3306 一通猜,全是噪音)。

### 三条否证(任意命中 = 边缘节点)

1. **裸 IP / 默认 vhost**:`curl -k https://<IP>/`(不带 Host)回「请使用绑定域名访问」/ `default site` / 通用欢迎页 ⇒ 多租户边缘节点,不是目标独占主机。
2. **反查同 IP**:`curl -s 'https://api.hackertarget.com/reverseiplookup/?q=<IP>'` 回一堆互不相关域名 ⇒ 共享节点(CDN/托管商)。
3. **CNAME 链**:`dig +short <域名>` 本身是 CNAME 到 `*cdn*` / `*ozscdn*` / `*.eo.dnse3.com` / `*waf*` ⇒ 那个 IP 只是边缘落地。

真源站的判据是反过来的:**裸 IP 不招待见的多租户默认页,同 IP 反查只有同运营方域名,业务端口 TCP 直连能打到目标服务**。三条不齐就不许在报告里写「源站已定位」;该 IP 记「CDN 边缘」,继续走证书透明度 / 历史 DNS / 邮件头(SPF 里的 IPv6 UL A 也是线)找真源。

**顺带一指纹**:全族 A 记录(apex + `www` + `a`~`h` + `apd`)统一回 `127.0.0.1` = 运营方主动 DNS 黑洞下架,不是本站解析异常;这条域名线当轮作废,转 CT / 历史解析。

---

## 2d. 「Loading...」+ JS 跳转 = 流量 cloaking 前置站,不是客服/应用(2026-11 实测)

从 APK / 落地页里抠出来的「客服」域名,首页只有几百字节:

```html
<html><head><title>Loading...</title></head><body><script type='text/javascript'>
window.location.replace('/chatIndex?ch=1&js=<JWT>&sid=<sid>&visitor_id=1')</script>
```

第一跳把 `js=<JWT>`、`sid=`、`visitor_id=` 塞进 URL,第二跳才见真章。**这不是客服/IM 系统,是流量分发(cloaking)前置站。**

### 判据:换 UA 两发定死

| 请求 | 响应 | 判读 |
|---|---|---|
| 裸 `curl/x.y`、`python-urllib` UA | `401 Forbidden` / 自定义 `401 Scoped` | **cloak 的指纹门**把请求当 bot 拒了,不是 token 无效 |
| 完整 Chrome UA(同一 URL、同一 cookie) | `302` → `click-v4.<tracker>/click?i=<id>` | 真实访客被卖去落地页 |

⇒ 同一 URL 只换 UA 就从 401 翻成 302,说明**鉴权参数(js/sid/visitor_id)全是装饰**。别再铺 cookie / Bearer / X-Token 四形态矩阵——那些请求只是在被同一个指纹门反复拒,会把「解析会话机制」这条假线拖上十几轮。

### 必须立刻停手的三个信号

1. `/admin`、`/login`、`/dashboard` 在这个 host 上**同样被 cloak**(302 到点击器,或回同一张 Loading 页) ⇒ 域名后面**没有应用**,别在这里找后台。
2. `kefu_id=1/2/3/5...` 只是轮换点击 campaign(每次 `i=` 不同) ⇒ 枚举它是在画**广告投放图**,不是画后台拓扑。
3. 落地点击器域名本身 `/` 302、其余全 404 ⇒ 点击器也只是计量端点,同样没有管理面。

记「运营方流量层」,价值定位在**反查诈骗落地域/投放渠道**,不是拿 shell。

---

## 2e. 主机名写着产品名 ≠ 那个产品存在（网关统一 404 壳）

`grafana.<dom>`、`argocd.<dom>`、`auth-openvpn.<dom>` 这类命名极易让人直接在报告里写「Grafana / ArgoCD / OpenVPN 暴露」。实测三家全返回同一段 96 字节：

```json
{"status":"NOT_FOUND","data":[{"env":"prd","version":""}],"message":"API Gateway run normally."}
```

这是**网关自己的 404 页**：host 存在、路由没配，后面根本没有那个产品。

判据：`GET /` 取 `<title>` 与首段正文；命中 `API Gateway run normally`、或一批「疑似产品」主机返回**完全相同的长度**（如都 96 B）⇒ 记「主机名保留、服务未部署」，产品名从资产清单里划掉。

代价与善后：这类假阳性进了交付报告会被当场打回。下一版**显式列「更正：x、y 作废」**，不要静默删除——静默改会让读过上一版的人以为结论没变。

## 3. 满屏 200: catch-all 基线法

同模板多租户站、SPA 站会对**所有未知路径**返回同一个 `index.html`(状态 200)。

**判据不是状态码,而是长度:**

1. 先请求一个**保证不存在**的路径,记下字节数 = **catch-all 基线**。
2. 之后**只有长度 ≠ 基线的响应才是候选命中**。
3. 同一 host 下多个不同路径返回**完全相同的长度** → 全是兜底页。

### 这个坑有多贵(实测)

批量扫 `/admin/register`、`/.env`、`/bootstrap/cache/config.php`、`/artisan`、`/database/database.sqlite` 时,多个租户**逐路径返回完全一致的长度**(如 18108 / 10951 / 9115 / 6872 / 7939),看起来像「注册开着」「配置缓存可读」。逐条比对长度后确认:**全部是 catch-all,零命中**。

**若不设基线,会把 catch-all 的 200 写进报告当发现** —— 这是最容易自欺的一类假阳性。

> 反向利用:catch-all 的**长度差异**也是指纹。同一批同模板租户长度不同(18108 vs 6872)说明它们的构建/主题版本不同,可作为「哪个租户是异类」的线索。

---

## 3b. 前端在、后端不在:SPA 死壳(2026-11 实测)

Vite/React 前端 + 反向代理到后端的站,**静态壳子可以完整上线而 API 后端根本没部署**。

### 指纹

- 首页 200、`/assets/index-<hash>.js` 200、bundle 里满是 `/prod-api/*`、`/prod-api/auth/code`、`/system/user/getInfo` 这类框架路径(典型若依 RuoYi-Vue-Plus);
- 但把 bundle 里的 API 前缀逐条打一遍,**全部是 nginx 的 404 页**(`text/html`、不是 JSON),连 `/actuator`、`/druid/*`、`/v3/api-docs` 也一视同仁 404;
- 换 `Host`、换协议、加 `clientid` 头都不变 ⇒ 请求根本没到应用,停在 nginx 的 `try_files` 上。

### 结论与动作

**这是「前端壳 + 空后端」,不是「后端有 WAF 在拦」**。后端没部署时,再按框架的漏洞面(actuator/env、druid、api-docs、默认口令)投入全是空转。

判据一句话:**API 前缀上有没有任何一个路径回 JSON(哪怕是 401/400)。** 一个都没有,就不要给这套框架画攻击面;记成「同一运营方的前端壳,后端未上线」,进守望表或转其它直连面。

---

## 4. 同 IP 多品牌归组:资产聚合必做

拿到一批 vhost/子域后,**每个都解析并按 IP 归组**:

```python
import socket
for h in HOSTS:
    try: print(h, socket.gethostbyname(h))
    except Exception: print(h, 'ERR')
```

### 实测结果(8 个域名 → 3 个 IP)

一个「目标站」背后的真实形态往往是:同一台机器上同时挂着

- 目标站 + **几十个同模板 demo 租户**
- **厂商站**(卖/部署目标那套代码的,通常弱得多)
- 邮件 + **Webmail**(Roundcube 之类)
- **支付网关 / API 网关**
- 控制台 / IDE / 发布面板
- 另一台机器:消息网关、测试站、第二个品牌的赌场

### 归组后要重算的三件事

1. **攻击面按「同机」算**:一台的 shell = 全品牌通吃;某一站加固 ≠ 整机加固。
2. **厂商站与目标同机是高价值支点**:厂商站通常弱得多,且它卖的就是目标那套代码 → 拿到平台源码 = 出厂凭据 + 0day 面。
3. **同模板租户是天然对照组**:后台注册/密码重置/调试开关在某个租户是开的,就说明模板能开 → **值得逐个横切比对**,而不是只盯目标那一个实例(只打目标站会得出「全都关着,无路可走」的错误结论)。

### 顺手把证书 SAN 读完

主域证书的 SAN 常把关键内部服务一起暴出来:`webmail.` / `api-gate.` / `gateway.` / `evo-api.` / `xagents.` / `demo-battle.` … **这些往往比主站更值得先打。**

---

## Pitfalls

1. **端口通 ≠ 服务可用**。先看 ALPN + ALPN 选中的协议,再谈 WAF。
2. **200 不等于命中**(§3)。不设 catch-all 基线就会刷出满屏假阳性。
3. **看到 200 先读 title 和正文片段**,再下「这是开发环境」这类判断(§2)。域名有 IP、端口开着、有 HTML,都不代表它是真站点。
4. **别只看主域**:证书 SAN 里的内部服务名优先打。
5. **别只打目标主站**:同机同模板租户的「开着的那个开关」才是突破点(§4)。
6. **区分「路由不存在」与「鉴权拦截」**:`404 + JSON "Route not found."` vs `401 + 业务文案`。两者混淆会让报告自相矛盾。
7. **探针脚本保持短小单一用途**,批量探测由「URL/载荷清单文件 + 几行循环」驱动,而不是把几百行塞进一个脚本。远程上传执行链路上,长脚本更脆(改一处要整份重发),且失败时难以定位。
8. **业务端口集体 timeout + 只剩默认页 = 资产已死**(§2b)。先看 nmap 主机名行的停放 rDNS,再决定要不要继续;别把「主机回收」误判成「被封需要换出口」。
9. **框架指纹 ≠ 活后端**(§3b):bundle 里全是 `/prod-api/*` 但所有 API 前缀都回 nginx 的 HTML 404 = 后端未部署;先要一条 JSON 响应(连 401/400 都算)再决定是否投入框架漏洞面。
10. **Host 头打 IP 出业务页 ≠ 源站**(§2c)。先跑「裸 IP 默认页 / 同 IP 反查 / CNAME 链」三条否证,再决定要不要把这台机器当目标打。

11. **小页面 + JS 跳转 + `js/sid` 参数 = 流量 cloaking 层**(§2d)。同一 URL 只换 UA 就从 401 翻 302 = 指纹门;此时 JWT/sid/visitor_id 全无意义,`/admin` 也被一起 cloak,直接停手。

12. **域名里的产品名不是证据**(§2e)。`grafana.`/`argocd.`/`openvpn.` 前缀只说明运营方起过这个名字;先看 `/` 的 title 与正文,一批主机返回同一段 96 B 网关 JSON 就全是空壳。

## 关联

| 技能 | 定位 |
|---|---|
| `site-recon-bypass` | 边界/源站测绘总纲(CF/EdgeOne/WAF/JWT) |
| `space-mapping-engine-recon` | Shodan/Fofa/Censys 语法与额度 |
| `blocked-page-recovery` | 被拦/付费墙页面的回退获取 |
| `ip-ban-bypass` | IP 风控诊断与跳板换出口 |
| `vendor-doc-default-credentials` | 拿到 API 文档后的默认凭据打法 |


---

## 外部库增量（2026-10-11 分享包）

## References(本技能 `references/`)

- `vendor-vs-operator-discriminators.md` —— 厂商(卖模板的) vs 运营方(用模板的):五条判别指纹、默认端口语义、
  静态托管 ≠ API;**★ 含「从厂商前端仓反推真管理面」与「骨架仓里的凭据先判归属再谈用途」两条**(§35)。
- `decoy-page-and-deception-layer-triage.md` —— 诱饵/欺骗层(假后台登录页 + `/gotcha.html`)的三组判别矩阵、
  触发路径全表、页面解剖与处置红线(§34)。
- `size-oracle-compression-and-cf-header-traps.md` —— 体积一律取落盘 `wc -c`,优先用 md5/稳定子串(§31)。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `probe_alpn_http2.py` | 判定目标是否 HTTP/2-only,并给出可用的取值方式。 |

```bash
cd /root/.hermes/skills/security/recon-discriminators/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
