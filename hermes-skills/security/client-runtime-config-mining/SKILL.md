---
name: client-runtime-config-mining
aliases: ["包里翻运行时配置", "客户端配置里带密钥", "启动配置泄露内网地址", "配置项能不能改环境"]
description: "Use when a client bundle carries runtime config."
version: 1.0.0
tags: [recon, bundle, h5, spa, apk, dnsswitch, antiblock, whitelist, config]
related_skills: [anti-block-fleet-mapping, spa-js-api-mapping, cloud-storage-bucket-recon, apk-recon]
---

# 客户端运行时配置侦察

前端 bundle 里的**运行时配置**往往比扫目录值钱：换线开关、备用域名、后端覆盖地址、上传白名单、
第三方 key、客服/社群入口都写死在里面。运营方为了“防封 + 多线容灾”必须把这些下发到客户端，
于是它们的**总开关**也一起下发到了我们手里。

## 何时用

- 目标是 CN App / H5 / uni-app / Expo，前端 bundle 可下载
- 主域被 CF/EdgeOne 封、找不到源站或“下一套后台”
- 要判定上传/导出接口的白名单边界（能不能托管 HTML、能不能穿越目录）
- 已拿到一堆资产但不知道为什么有多个 API 域名

## Procedure

### 1. 拿全量 bundle（entry 只是目录）

抄 `index.html` 的 asset 清单，再把 entry 里引用的 chunk 全下下来。Vite 命名规律好抓：

```
[\w-]+-[A-Za-z0-9_-]{8}\.js
```

一次会话实测 117 个 chunk / 4 MB；配置常量在 entry，**业务端点/白名单在 chunk**，只读 entry 会漏。

### 2. 按关键字表 grep（先 grep，再逆混淆，别反过来）

| 关键字 | 意义 |
|---|---|
| `DNS_TARGET_DOMAIN` / `DNS_BACKUP_DOMAINS` | 换线开关（见 §3） |
| `dns.alidns.com` / `dns.google` / `resolve?name=` / `type=TXT` | DoH 解析器 |
| `overrideBaseUrl` / `hostHeader` | 多后端 + 自定义 Host 直连 |
| `API_BASE_URL` / `baseURL` / `VITE_` | 后端地址与构建期变量 |
| `appKey` / `publicKey` / `tenant` | 租户标识（多为设计上公开） |
| `folder` / `whitelist` / `仅允许` | 上传/导出白名单 |
| `cms/contact` / `客服` / `t.me` | 官方客服与社群入口（社工投递面） |

### 3. DNS TXT 换线开关（最强一手）

App/H5 启动时去 DoH 查一条 TXT 拿当前线路——**运营方换域名前必须先改这条 TXT**。

```
curl -s "https://dns.alidns.com/resolve?name=<target>&type=TXT"
# Answer[type==16].data → 去首尾引号 → base64 -d → "https://a,https://b"
```

- 解出来是逗号分隔 url 列表 = **当前全部可用线路**（客户端按序探活）。
- 换线域通常**只有 TXT、无 A 记录**：它不是站点，是开关。
- 线路表里的域名才是真攻击面；同 apex 下其它 label、CT 历史名都值得顺手看一眼。
- 轮询 + diff（`scripts/dns_switch_probe.py`）能**在新域名上线时先手**，常比子域爆破更早拿到下一套后台。

### 3b. 换壳/防封壳页：配置在 inline script 里，不在 bundle 里

uni-app/防封系统的「落地壳」（域名被墙后跳转的那个极简页面）常把运行期配置直接写在首页 inline script：

```bash
curl -sS -k 'https://<壳域>/' -H 'User-Agent: Mozilla/5.0 (Linux; Android 13) Mobile'
# window.__BASE_URL_LIST__ = ["https://q80p306ft.<apex>"]     # 最新 API 域池
# highDefenseApi            = "https://<ip>:8088"              # 高防直连后端
# siteCode                  = "xx8"                           # 站点代号（兄弟盘定位）
```

- 壳页的域池**比 APK dex 里的新**（dex 是打包时快照，壳页是上线后实时改的）。
  **顺序：壳页 → H5 entry/chunk → APK**，反了就拿到旧域池。
- `highDefenseApi` 才是不过 CDN 的后端，常与同族另一个盘**同 IP 段不同端口**
  （实测 xx3 是 `154.38.99.89:8088` 回 `+PONG`，xx8 是 `154.38.99.92:8088` 回 403 需正确 Host/SNI）。
- `siteCode` + 源站 Host 直连（`curl -k --resolve <api域>:443:<源站IP>`）可完全绕开 CDN 限速。

### 4. 线路覆盖 = 可能直连源站

`overrideBaseUrl` + `hostHeader` 说明客户端能切到**另一套后端并自带 Host 头**。浏览器带不了 Host，
但说明服务端按 Host 分虚拟主机 —— 拿这些 Host 去打已知 IP，常能命中源站/备用后台。

### 5. 白名单错误文案 = 配置导出器

上传/导出接口用三发把边界问出来：

1. 传一个不在白名单的 `folder` → 错误文案**列出全部允许值**（业务 PII 面直接暴露）
2. 改后缀传 `x.html` → 后缀白名单
3. 传 1x1 假图 → 是否真解析内容（假图被拒 = 有内容校验，别想伪魔数）

### 6. 无鉴权配置端点优先拉

`module-config` / `client-config` / `config/events` / `agreements` / `public-key` / `cms/contact`
这类接口常年免鉴权，里面常有：开关列表、第三方 key、客服/社群链接、支付与提现配置。
即使返回值“看着没数据”，也要用真实 Origin 再试一次（CORS 白名单常按 Origin 放行）。

### 6b. bundle 里的服务 token 常只对配置端点有效 —— 但它指向的对象是金矿

bundle 里的 UUID / 长十六进制串，先当**服务 token**（`Token:` / `X-Api-Key:` / `Authorization: Bearer`）打配置端点，别当垃圾丢掉：

```bash
TOK=<bundle 里的串>
curl -s "https://<api>/shiip/public-api/config/get" -H "Token: $TOK"
# 200 + data 键值表 = 配置读取面到手
```

- **作用域当场验证**：同一 token 打 8–20 个兄弟端点（`/v2/shop/all`、`/v2/order/search`、`/v2/station/list`、`/v2/fee/get` …），全回 `Token is not valid!` ⇒ 只绑 config，别再把它当万能钥匙烧轮次；配置面本身仍是情报。
- **配置值会链到公网对象**：键值里出现 URL（`config_app_*` / `app_config` / `remote_config`），直接取；GCS 桶「列举关闭、对象 public」的语义与取法见 `cloud-storage-bucket-recon` §1b。
- **配置里没有密钥也算战果**：feature flag / 限额 / 合作方清单（如物流合作方 ahamove、KYC 供应商、贷款产品参数）能直接决定下一步打哪个下游系统与哪个上传/审核面。

### 7. 对账

把 bundle 里出现的**所有 host** 与已知资产表 diff，新 host = 新面（本次靠这招拿到第二个 Web 实例与存储桶）。

### 3c. 对象存储远程配置（api_origins 总开关，比壳页还新）

新一代客户端不在页面里写域池，而是**启动时去对象存储拉一份 JSON**。这份 JSON 就是运营方的
换线总开关，也是你能拿到的最完整后端清单。

```js
// entry bundle 里原地可见，无需解混淆
const cfg = "https://<bucket>.oss-cn-<region>.aliyuncs.com/app-config.json"
const fallback = { api_origins: ["https://a.brand.xyz", "https://b.brand.xyz"] }
```

- **程序约定**：`cfg` + `fallback` 双保险 —— 即使拉不到远程，fallback 也已列出全部备用域。
- 探测顺序：`app-config.json` → `config.json` / `notice.json` / `version.json` /
  `hot-update.json` / `manifest.json` / `latest.json`。
- **桶定性一发力**（阿里云 OSS / 腾讯 COS / S3 通用）：

| 现象 | 结论 |
|---|---|
| 任意 path 回 `<Code>NoSuchKey</Code>` 且 `<Key>index.html</Key>` | **静态网站模式**：只服务对象、拒绝列举，对象通常 **public-read** |
| `?list-type=2` / `?prefix=` 也回同一个 NoSuchKey（而非 `ListBucketResult`） | 列举关闭，但对象可读 → 只能猜 key |
| `PUT probe-<rand>.txt` → `AccessDenied ... bucket acl` | **只读**，改不了 |
| `PUT` 成功 | 开关可写 = **可对全部客户端做 API 劫持**（供应链级），先只验证、绝不动生产 key |

- key 猜测 20 发值得打：`users/<id>.json` / `messages/<id>.json` / `<id>.json` / `data/<id>.json`；
  NoSuchKey=没有，任何 200 = 活的用户数据。

### 3d. 双域同源判定（别把孪生域当新目标）

`api.brand.xyz` + `x.brand.xyz` 同时出现在 `api_origins` 里，多半是**同一套应用同一套库**，不是两个目标。
三步定死，然后停止对孪生域重复打：

1. 同一读接口两边比 **body 长度 + 字节**，不只看状态码；
2. 两边各触发一次 **500**（如 `/api/v1/content/999999999999999999999`），回**等长**的通用
   `{"message":"Server Error"}` = 同一份代码；
3. 用**同一组账号密码**登两边 —— 都成功且 `/me` 结构一致 = 同一数据库、**同一套打码策略**。
   孪生域不解锁任何字段，换域这条路直接判死。

### 3e. 预埋域名 = 下一批线路

壳页/entry 里常有按 hostname 强制跳转的常量：

```js
if(/^(zsys\.net|zsyss\.cc)$/.test(location.hostname)) location.replace("https://"+location.host+...)
```

这些域**当前 NXDOMAIN 不代表废弃**，而是封堵后要启用的下一批主域。记进资产表，下一轮直接复查。

## Pitfalls

- **孪生 API 域先证同源再决定投不投入**：同一 Laravel/ThinkPHP 换个 CDN 边缘再服务一遍，打两遍是纯浪费。

- **base64 ≠ 加密**：TXT/配置里那串 `aHR0cHM6...` 就是明文域名的编码，`base64 -d` 即得；不要绕去猜密钥。
- **TXT 是当前值不是历史**：要历史只能靠你自己轮询落盘；一旦运营方换线，旧值就没了。
- **只看 entry 会漏**：配置在入口、业务端点在 chunk，117 个 chunk 里才有上传/导出/团队接口。
- **`appKey`/`publicKey` 多是设计上公开的**：能证明租户归属，不能直接当越权/漏洞报。
- **`overrideBaseUrl`/`hostHeader` 只在原生容器生效**：浏览器没法带 Host，别在网页端白试。
- **“管理端 SPA 200” ≠ 后台可打**：SPA 对任意路径回 200，必须打 `/admin/auth/login` 看 JSON 错误码才能确认后端在。
- 配置里的硬编码 AK/SK 要先验形态（`AKID`/`LTAI`/`secret[:=]`），管理端 chunk 里多数是空的；
  别把一段看着像密钥的常量直接写进报告。
- **只扒 APK 会拿到过期域池**：先打壳页 inline script，10 个字节的 curl 就能拿到比 98MB 包更新的域池和高防后端。
- **前端字段表≠服务端字段表**：同代壳页/兄弟盘的字段清单只能当**候选表**；命中要到本盘同代客户端或调用点验证。
  若空 body 与全字段 body 回**完全相同的错误串**，就是部署漂移（前端与后端不是一代），停补字段，记版本，挂到版本变化时重测。
  实测：`references/xx8-shell-config-and-deploy-drift.md`。

## Support files

- `scripts/dns_switch_probe.py` — 解析 TXT 换线开关，打印线路表并 diff 出新增域名（可 cron 轮询）。
- `references/zglw-ofssi-case-20261027.md` — 完整实测：ofssi.com 换线域、TXT 解码、上传三探原文、117 chunk 结果。
- `references/xx8-shell-config-and-deploy-drift.md` — 壳页 inline 域池/高防后端提取、部署漂移判据（同错字串）、全 self-scoped 数据面的负结果清单。
- `references/remote-config-oss-and-twin-domain.md` — OSS 远程配置桶（`app-config.json` 总开关）定性四发、双域同源三步证据链、宝塔自签证书 SAN 泄 VPC 内网 IP。附完整命令与真实回显。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `dns_switch_probe.py` | DNS 换线开关探针 — 解析 CN 反封生态的 TXT 线路表。 |

```bash
cd /root/.hermes/skills/security/client-runtime-config-mining/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
