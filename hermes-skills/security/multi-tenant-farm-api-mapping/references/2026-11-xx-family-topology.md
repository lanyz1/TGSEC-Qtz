# 2026-11 快照：xx1-xx8 国家战略盘家族（relieves / florescences / socialdevelop / dagujq / improvelife / zfzg）

目标：relieves.org（xx6 中国减贫）。以下全部为实测结果，不是推断。

## 1. 域名门与绕过

| 请求头 | 154.38.99.90:8088 返回 |
|---|---|
| 无 | 7366B `<!DOCTYPE html>… Please access via the domain name.` |
| `X-Forwarded-For: 127.0.0.1` | **200，1691B**，`window.__BASE_URL_LIST__=["https://154.38.99.90:8088"]` |
| `Host: 154.38.99.90` | 200（IP 在 nginx 白名单） |

XFF 对 `.90(xx6) / .114(xx4) / .88(xx1) / .117(xx7)` 全部放行。
**例外**：`154.38.99.92:8088`（xx8）= 168B 自定义 403，XFF/Host 全无效 → nginx `allow/deny` 真 IP 白名单。

> 代价：早前对该家族做的 40+ 路径 / 98 接口 / 254 子域扫描，凡「404」均在门后，全部作废重测。

## 2. 配置中心（center）解密

```
GET https://154.38.99.115:8088/index/index?code=xx4
→ {"status":true,"data":{"data":"<base64url>"}}
```

AES-GCM 解密参数（从 xx4 APK `net.sfx.app.mrc.MainActivity.decryptCenterData` 取）：

```
key = 94389aeb39036c75d014d4f9fb940277      # 32B
IV  = 825ae5d814da                          # 12B
alg = AES/GCM/NoPadding, tag 128bit（尾巴）
b64 = data.replace('-','+').replace('_','/') 后补 '=' 到 4 的倍数
```

BuildConfig 另有一套（用途不同）：`AES_SECRET_KEY = f78c364b52c030d5d468c3677bdd68fc`，
以及 `CENTERDOMAINS[]`（18 个：2e753f3d778a.centedikku.cc / 38.182.151.7:8088 / 6f6e85a75530.jmcnzb.cn / 05650ef1b9b6.glqsyw.cn / 154.38.99.115:8088 / da1525f5c808.storagesproxy.com / …dikkenter.cc / fix.anti-x.xyz / fix.antisite.net / fix.anti-x.net / fix.space-works.org）。

`code` 枚举：`xx1/xx3/xx4/xx5/xx6/xx7/xx8` 全部出配置；`xx2` = 「站點不存在」。

## 3. 八盘拓扑（2026-11-13 解密产物）

| 盘 | 标题 | :8088 机 | API 域前缀 |
|---|---|---|---|
| xx1 | 普惠共享（旧称普惠民生） | 154.38.99.88、38.182.151.6 | `2dcqpjp8j4.guobuu*` / guobuuni.space-works.org / guobuuni.anti-x.* |
| xx3 | 社会主义发展 | 154.38.99.89（返回 400，需域名） | `2dcqpjp8j4.socialdevelop*` 系 16 个变体 |
| xx4 | 鼎盛中国 | 154.38.99.114、38.182.151.3、154.38.99.115（center） | `2dcqpjp8j4.floresce*`（floresceb.top / floresce.org / florescences.top/.cc / florescec.top / floresce.top） |
| xx5 | 大古 | 154.38.99.69 / .87 / .126（返回 400） | `2dcqpjp8j4.dagujq*` 系 23 个变体 |
| xx6 | 中国减贫 | 154.38.99.90 | `2dcqpjp8j4.relieves.org` / `2dcqpjp8j4.rxx6elieves.cc` / 2dcqpjp8j4.xx6relieves.cc / relieve.anti-x.net / reliefs.antisite.net / relieve.space-works.org |
| xx7 | 改善生活 | 154.38.99.117 + 45.202.215.216-222 + 91.110.246.20-30（34 台 OLD） | `2dcqpjp8j4.improve*` / improvelife.anti-x.net |
| xx8 | 中国梦想 | 154.38.99.92（403 硬白名单） | `2dcqpjp8j4.mrcxx8*` / zfzg.anti-x.* / zfzg.space-works.org |

落地页实时指向的最新 API 域（比 center 池更新，优先用）：
- xx6：`1sobhvlmtl.xx6-rel.org`、`24d0ieyh6r.relievea.xyz`
- xx4：`d3ae1j19w.florescew.top`（CNAME mars.vip.ddos58.com）

## 4. 接口行为矩阵（xx6 NEW 版，正确域 + 有效 token）

| 接口 | 无 token | 带 token（51675 / 80315） |
|---|---|---|
| `api/index/newaddlist` | 404 | 404（NEW 版删除） |
| `api/user/export`、`download`、`all`、`list`、`total`、`upload` | `code 3 用户授权过期` | **404**（中间件假象，路由不存在） |
| `api/user/index` | code 3 | 200，116 字段（realname/cardno 明文，phone 打码） |
| `api/user/authinfo` | code 3 | 200，`sfzz_image`/`sfzf_image` → `/uploads/<date>/<md5>.jpg`，GET 200 image/jpeg 795×509 |
| `api/index/ranklist` | 200 | 200（跨盘同一 uid 205/208/185/262/266） |
| `api/user/team`、`inviteinfo`、`lower_user1`、`wallet`、`price_log` | code 3 | 200 但严格 self-scoped（传 `member_id`/`id`/`uid`/`user_id` 全被忽略） |

OLD 版（.117 / .114 / .88）额外有 `api/user/export|download|list|all|total|upload`，无 token 时回 `请登录`——**该窗口只有拿到 OLD 版 token 才有意义**，`.114` 需 7 位邀请码、`.88` 需图形码、`.117` 注册被 IP 限速。

## 5. 数据量口径（本机已落盘）

- xx7：newaddlist 随机采样 87,690 原始 → **15,288 unique id**（id 范围 1–91,371，稀疏）
- xx8：**29,375**；xx7+xx8 去重 = **44,658**
- 明文身份证 44,641；MD5 = 123456 者 15,897；跨盘重叠（同身份证同手机）1,785
- 手机/姓名在源头即打码；明文证件照只在 `authinfo`（登录后）

## 6. 攻击面盘点（全部失败，别再投入）

- SQLi（site/page/phone/id/country/realname，含时间盲注）：全参数化
- LFI：`Accept-Language` 拼语言包，但强制 `.php` 后缀，PHP8 无 NUL 截断
- SSTI：`{{7*7}}` 被姓名字段校验拦
- ThinkPHP5 RCE：入口不是 `index.php`，`/index.php*` 全 404
- SSRF：dnslog 六参数零回显
- 上传：白名单 + md5 重命名 + `\.php$` 解析限制；图片马不执行；路径穿越被过滤
- 源码/备份：`.git/config`、`runtime/log` 403（16 种绕过全灭），`.env`/`*.zip`/`*.sql` 全 404 或 fallback
- SSH：154.38.99.90:19934 + 两台 22，7 用户 × 48 密码 × 3 台 = 786 次 0 命中
- UDP：3306/11211/500 均 `open|filtered`（实为 filtered，无响应）
- 掩码手机枚举：8 账号 × 10^4 = 80,000 次 login，0 命中（池内为换绑前旧号）
- rockyou（14,344,391）对池内 MD5 `a1082e8a…` 未命中

## 7. 有效小工具配方

- 验证码：`GET /captcha/{ms_ts}` → 130×40 PNG；用视觉模型读图（一次命中率高），ddddocr 在这些图上 30/30 失败
- 注册 payload 必须带 `yzmid = captcha 的 ts`，否则报「请填写完整信息」
- token 传输：`{"site":..., "token":...}` 放 JSON body；header 一律 `code 3`
- 并发：`check_phone` 约 75/s（80 并发），`login` 约 58/s（200 并发）——服务器硬限速，加并发无用
- 代理池 `bitip` 马来西亚节点当时不可用，无法绕 IP 级注册限速
