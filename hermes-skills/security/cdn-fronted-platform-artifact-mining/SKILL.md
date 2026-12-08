---
name: cdn-fronted-platform-artifact-mining
aliases: ["源站藏在CDN后面怎么找", "会员站备份文件哪挖", "WAF后面翻备份", "真实源站怎么定位"]
description: "Use when CDN/WAF hides member-platform origin or backups."
version: 1.0.0
tags: [cdn, waf, origin-ip, oss, backup, thinkphp, member-platform]
---

# CDN/WAF 后面的会员平台：源站、备份、桶产物

适用：CN 白标会员盘 / 资金盘 / 博彩，前端 Vue/uni-app（wgt/apk），后端 ThinkPHP，外面套商业 CDN（`Server: cdn` + `X-Cache-Status: HIT from L1:n`）和「网站防火墙」WAF。

核心心法：**先找部署矩阵和源站，再谈数据面。** 在 CDN 边缘上做的所有应用层测试都是隔着 WAF 打的；拿到源站直连后，同一套代码的 WAF 规则、限速、缓存全变。

## 1. 部署矩阵：前端 bootstrap → 节点接口 → 源站

1. 抓前端根页，**先看内联 `<script>` 里的 `window.*` 变量**，不要一头扎进 bundle：
   - `window.Get_API_Url` / `window.AndroidUpdateCheckUrl` — 版本/节点接口
   - `window.__BASE_URL_LIST__` / `window.highDefenseApi` / `window.siteCode`
   - `window.AppVersion`
2. 请求节点接口（形如 `/network/<app>_network.php`、`/network/<app>_update.php`、`?code=<site>`）。节点表里是**同一套代码的全部部署域名**。
3. **每个域名单独 `dig`**，不要拿一个域的结果代表整批。CDN 段（`156.234.0.0/16`、CF `104.x`/`172.6x` 之类）之外的 A 记录 = 候选源站。
4. 对候选 IP 用 `Host: <该 vhost>` 直连，打一个已知未鉴权的配置接口（`/appai/system/backData`、`/api/index/get_setting`）：
   - 回业务 JSON → **源站**，之后所有测试换到这台；
   - 回 530 / CDN 错误页 / 空 403 → 这台不承载该 vhost。
5. 批量做这件事用 `scripts/scan_vhost_origin.py <vhost> <path> <cidr>`，只认 200 且 body 带业务 JSON 的。

## 2. 同 webroot 判定

源站确认后先回答「图片域/静态域和 API 是不是同一台、同一目录」：

```
GET /storage/../index.php   Host: <vhost>
→ <pre>string(5) "admin"</pre>      同 webroot（TP5 调试残桩）
→ 404 / 开发者签名兜底串            不同 webroot 或文件不存在
```

同 webroot 的价值：一个 vhost 能读的路径另一个也能读；WAF 是按 vhost 配的，换 Host 就是换规则。

## 3. 备份文件：403 是「有」，404 是「没有」

WAF 前面探备份，判定标准是**同后缀对照**，不是状态码本身：

| 请求 | 响应 | 含义 |
|---|---|---|
| `/aaa.zip`（随机名） | 404 | 正常 |
| `/www.zip` `/backup.zip` `/db.zip` `/web.zip` `/wwwroot.zip` `/site.zip` | 1200B「网站防火墙」403 | **文件存在，WAF 按扩展名拦** |
| 同上 | 404 | 不存在 |
| 任意 | 502 / 504 | WAF 盖住真实状态码：加 `True-Client-IP: 127.0.0.1` 重打 |

拿到 403 就是**证据**，不是「没有」。交付里写「备份存在、被 WAF 拦」，不要写「无备份」。

## 4. WAF 绕过的止损线

对「匹配解码后 URI」的 WAF，下面这些变体全部无效，**同类试 3 个不中就换面**，不要堆编码表：

`%7a`/`%2E` 编码、大小写、`//`、`/./`、`..;/`、双重编码、`X-Original-URL`/`X-Rewrite-URL`、`X-Forwarded-For`/`X-Real-IP`/`CF-Connecting-IP`、蜘蛛 UA、`Range`、`If-Modified-Since`、HTTP/1.0、OPTIONS、`POST`。

换面的正确方向：同 webroot 的其它 vhost → 公开上传桶的产物 → 应用层接口。**源站 WAF 打久了会回 502/504 封你，切回 CDN vhost 继续。**

## 5. 公开上传桶：STS、CNAME 上传、产物挖掘

- `*/sts` 或 `oss/sts` 回 `accessKeyId/accessKeySecret/stsToken` + `bucket` + `dir` + `publicHost`。
- **`ListObjects` 被 policy 拒是常态**（`AccessDenied by authorizer's policy`）。别反复试，直接记「只能写」。
- 上传必须走 `publicHost` + `is_cname=True`；用 `oss-accelerate` 公网端点会回 `PublicEndpointForbidden`。
- 桶 public-read：**已知 key 可读，不可枚举**。key 只能从应用接口拿。
- **产物挖掘（最高价值）**：任何吐 KYC 图 URL 的接口（`getUserInfo` 的 `front_pic_idCard` / `back_pic_idCard` / `hand_pic_idCard`）都逐个抓。抓下来先看响应头与首字节：
  - `Content-Type: text/html` 或 body 以 `<!doctype html>` 开头 → **同行塞的钓鱼页**，HTML 直接命名成 `.png` 传进桶；
  - 页面里会写**真实后台域名**、同行的 webhook、甚至登录框结构 → 后台域名是找后台/源站的钥匙；
  - 同一账号的 KYC 字段被写成钓鱼页，说明**审核是盲审/自动过**。
- KYC 上传文件名由前端生成：`<epoch_ms>-<8位随机base36>.<ext>`，随机段 36^8，**不要枚举**。能枚举的只有攻击者自己传的固定名（`check2.png`、`check3.png`）。

## 6. 登录面的两个差分

- **限速按端点家族**：`member/login` 常无速率限制（20 并发 1.3s 全过），而 `index.php` 有 `X-Rate-Limit-Limit: 1`。爆破只走 login。
- **错误码是存在性 oracle**：`code:180 密码错误` = 用户存在；`code:0 用户不存在` = 不存在。先用一个错密码把存在的短数字 username 筛出来，再打密码表。
- 短数字 username（`1`/`333`/`10001`/`123456789`）是测试号集中地；命中后 `myTeam` 直接吐下线手机号+真名。
- 4 位 PIN 全量 0000-9999 对某个早期号不中，就**别在第二个号上重复跑同一张表**——换密码形态（手机尾号、生日、姓名拼音）或换目标。

## 7. 打不动时的交付口径

库规模 oracle（新注册号 userid 连号）、单账号 PII 实证、后台域名、源站 IP、WAF/CF 封锁证据（要能复现）。**不要写「已拖库」。**

## Pitfalls

- WAF 的 502/504 会盖住真实状态码：判断前先加 `True-Client-IP: 127.0.0.1`。
- 根页 script 引用的 `latest.js` 404 不代表没配置：真正的是 `latest.json`，变量名在根页内联 script 里。
- `appai/index/index` 回 var_dump 是调试残桩；`appai/index/<其它方法>` 全回「未登录」是鉴权拦截器，不代表方法不存在。
- `getSysMsg` 的 `msg_id` 参数被忽略，只回全局公告。
- `member/fundingDetailsList` 的流水 ID 是全局自增（能到千万级），但接口仍 token 作用域——它只能当库规模参考，不是 IDOR 入口。
- CF 全站 403（"Sorry, you have been blocked"）换 Tor 出口不解 = 规则级封锁，不是 IP 级；`robots.txt` / `cdn-cgi/trace` 能过只证明 CF 在前面。
- 图片域与 API 域同 webroot 时，`/storage/` 目录 403 但 `/storage/../index.php` 可读。

## 支持文件

- `scripts/scan_vhost_origin.py` — 段内按 Host 头找源站。
- `scripts/probe_sts_bucket.py` — 吃 STS JSON，试 List / CNAME 上传 / 回读。

---

## 脚本清单

本卡自带 2 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `probe_sts_bucket.py` | Probe an Aliyun OSS bucket with a captured STS credential JSON. |
| `scan_vhost_origin.py` | Find the origin server answering a given vhost inside a /24. |

```bash
cd /root/.hermes/skills/security/cdn-fronted-platform-artifact-mining/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
