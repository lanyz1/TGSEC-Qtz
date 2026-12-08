---
name: upload-rce-layer-triage
aliases: ["传上去了但没回显", "马传上不执行卡在哪", "三道关到底卡哪一步", "上传成功还是拿不到shell"]
description: "Use when an upload won't yield a shell: triage 3 gates."
metadata:
  tags: "file upload,webshell,upload bypass,chunked,multipart,waf bypass,宝塔,thinkphp,getimagesize,polyglot,.pht,nginx php-fpm,move_uploaded_file"
  category: "exploit"
---

# Upload → RCE 三层闸门分诊

上传点拿 shell 失败时，别乱试编码。把它拆成 **三道互相独立的闸门**，每道用可控 marker 单独证明，哪道没过就只打哪道：

| 闸门 | 谁在拦 | 怎么证明过了 | 过不去怎么办 |
|---|---|---|---|
| G1 WAF 内容检查 | 宝塔/安全狗/云锁等 body 规则 | 同一 body 用 Content-Length 发 = 403/断连，用 chunked TE 发 = 应用层正常回显 | 换 `TE: chunked` multipart（见下）；不要指望 chunked JSON |
| G2 应用校验 | 扩展名黑白名单、MIME、`getimagesize`、重命名 | 上传一批 marker，看响应里的保存名/扩展名/报错文案 | 图片头 polyglot；扩展名映射表；null 字节截断 |
| G3 服务器解析 | nginx/Apache 的 PHP handler、`security.limit_extensions` | 回读已上传文件：`Content-Type` + body 是源码还是执行结果 | 见“G3 失败后的真出路”，别继续磨 G1/G2 |

**纪律**：三道闸门全部过完才谈 shell。G3 已证死还回头磨编码 = 白烧时间。

## G0 — 先查服务端功能开关（2026-11 实测：省掉一整天的弯）

真名 / 证件照上传这类接口常被一个**后端开关**关掉：`get_setting` 里 `auth_switch=0` 时，上传接口**恒定回「请填写完整信息」**，与字段名、字段值、`site` 参数完全无关。本轮在字段名上猜了 20+ 组（realname / real_name / name / truename × cardno / id_no / idcard / sfz × sfzz_image / sfzz / front / zm ÷ file1）全部回同一句，最后才在配置里看到 `auth_switch=0`。

**顺序纪律：拿到上传端点后第一步不是构造包，是拉一次站点配置**：

```
POST /api/index/get_setting {"site": "..."}
  → 找 auth_switch / realauth_switch / upload_switch / 各类 *_switch
  → 值为 0 即功能面已关，客户端字段全对也进不去
```

开关为 0 时的交付写法：「上传面存在但服务端开关关闭（auth_switch=0），前置条件不可达」—— 不要继续猜字段，也不要把它写成「上传被封」。

**反方向的现场证据**：同家族另一盘（xx7）`auth_switch=0`，而旧版盘（xx6）**根本没这个字段** → 旧版实名上传可用。同一家族不同盘的开关不一致是常态，**逐盘拉 get_setting 对比**，别用一个盘的结论推全部。

### 字段名从 webpack chunk 拿，不要猜

真实字段在 `static/js/pages-mine-realName.<hash>.js` 里：

```js
uni.uploadFile({
  url: i + "/api/user/authadd",
  files: [{name:"sfzz_image"},{name:"sfzf_image"}],
  formData: {token, site: i, realname, cardno, phone, country, address}
})
```

注意 **`site: i` 是 baseUrl（API 地址），不是站点域名** —— 传域名会被后端判「信息不完整」。chunk 直取 404 时：试 `window.staticCdn` 指向的 CDN、或从主 `index.*.js` 里的 `{285:"hash",...}` 分包映射拼文件名。

## G1 — chunked multipart 绕 WAF（实测有效）

宝塔 WAF 检查 multipart 请求体（`<?php`、`.php` 文件名 → 403/连接重置），但给同一请求体加 `Transfer-Encoding: chunked`、不发 `Content-Length`，WAF 不重组 body，payload 原样到应用：

```bash
python3 scripts/chunked_multipart.py https://ORIGIN/api/common/upload HOST.TLD a.pht payload.php
```

- 脚本见 `scripts/chunked_multipart.py`（纯 stdlib；走 SOCKS5 时用该脚本 `SOCKS5=` 环境变量，或见 references 里的 curl 版）。
- 必须 **不带 Content-Length**；curl `--data-binary @-` 从 stdin 读即自动 chunked。
- **只对 multipart 稳定生效**：PHP-FPM 会解析 chunked multipart 进 `$_FILES`/`$_POST`，但 **chunked JSON / x-www-form-urlencoded 在 PHP 里常是空 body**（`$_POST` 空、`php://input` 读不到）。别拿它打 JSON 接口的 SQLi/命令注入。
- 查询串和请求头不在这个盲区：URL 里 `../`、`php://`、`think`、`system` 等关键字照拦；`Accept-Language` 这类头不被内容规则检查，但应用层若有遍历检测会自己 500。

## G2 — 扩展名矩阵与 polyglot

**先枚举，再绕。** 对每个候选扩展名传一个无害 marker，记录响应里的保存名/扩展名：

- 常见映射：允许的扩展名原样保留；**未知扩展名落到固定 fallback**（实测见过 `.file`）；危险扩展名（`php/php3/php4/php5/php7/php8/phtml/phar/phps`）被黑名单拒；大小写变体一般也拦。
- 保存名常是 **`md5(内容).ext`** —— 原始文件名换不来路径，只能拼扩展名。
- **null 字节截断**：`a.ph\x00p` 在 `pathinfo` 里被截成 `.ph`（可用来确认后端用的是 C 字符串 pathinfo，而不是 PHP 字符串函数；拿不到 `.php`，但能证明解析差异）。
- **图片内容校验**（`getimagesize`/finfo）只认文件头：`GIF89a` + `<?php ... ?>` 作为 `.pht/.phtm/.inc` 能通过校验并 **原样保留 PHP 代码**。这一步保证“任意内容可上传”，但不等于可执行。
- `Content-Type` 通常不参与扩展名判定（改成 `image/gif` 不改变黑名单结果），别在这上面浪费轮次。

## G3 — 服务器到底解不解析

回读每个上传文件，看 `Content-Type` 和 body：

- nginx + PHP-FPM 绝大多数站 **只 `location ~ \.php$`**：`.pht/.phtm/.pht5/.inc/.ph` 全部静态 `application/octet-stream`。
- PATH_INFO 探测：`GET /index.php/foo` → **404（nginx 自己）说明 PATH_INFO 没交给 PHP**，CVE-2019-11043（PHP-FPM underflow）不适用；返回 PHP 报错/业务响应才值得上 phuip-fpizdam。
- 多 vhost 逐一遍历：同一 docroot 换 Host 有时换 nginx server block（`/config`、handler 都可能不同）。

### ★ 假 `storage=local` / CDN 落地（G3 头号假阳性，2026-11 清廉工程实证）

回包常写 `storage:"local"` + `file_path:"uploads/image/..."`，**不等于源站可解析**：

| 读法 | 典型结果 |
|---|---|
| `https://CDN/<file_path>`（回包 `cdn_domain` / `file_cdn_domain`） | **200** 真图（CloudFront→S3） |
| `https://ORIGIN/<file_path>` / `/public/` / `/storage/` / `/api/` | **404** nginx |
| S3 桶直链（回包 `domain`） | **403** AccessDenied |

判据三连（各 1 请求）：CDN 200 + 源站 404 + 桶 403 = **写原语在对象存储，不在 PHP docroot** → G3 直接死，别再磨 `.pht`/chunked/`<?php`。

- 含 `<?php` / `.php` 文件名：宝塔 WAF 常直接掐连接（RemoteDisconnected/timeout）；chunked 也可能空回包——这是 G1 噪声，**不能**当「已绕过」写进 RCE。
- 交付口径：`上传原语：成立 / 落地：CDN-only / 源站解析：不成立 / RCE：false`。
- 细节：`references/fake-local-cdn-upload-2026-11.md`。

### G3 失败后的真出路（按优先级）

1. **找到真正可写 `.php` 的点**：另一个上传接口（管理端/旧接口/分享接口，白名单更松或直接 `move_uploaded_file` 原名落盘）、框架模板/缓存编译产物、日志文件（`.log` 不是 `.php`，单靠 LFI 后缀追加吃不到）。
2. **换一个 handler 配置不同的 vhost/主机**（同代码不同运维配置很常见）。
3. **LFI 链**：只有“include 不加后缀”才有用。TP6 的 lang include 会追加 `.php`，`session.upload_progress` 的 `sess_*` 没扩展名 → **Chain A 直接死**，别在上面耗。
4. **管理端审核面**：如果上传物要人工/后台审核，把图片字段换成你的公网 listener URL，看是**服务端拉取（=SSRF 入口）**还是**审核人浏览器拉取（= 管理员真实 IP/UA）**。先用 Tor 出口验证 listener 公网可达。

## 硬停止信号（别再试了）

- **宝塔面板的 `/config/`、`/runtime/` 目录**：请求 `.php` 返回 **403「当前目录禁止执行PHP文件」**、目录本身 403 —— 这是 location 级 deny。`%2e/%70`、大小写、`//`、`/./`、`--path-as-is ..`、换 Host、换 method、XFF/X-Real-IP 全部实测无效；`403≠404` 只能说明**文件存在**，读不到源码。
- 应用对数组参数做了兜底（`username[]=x` 只回业务错误）时，别指望 TypeError 泄源码。
- **MySQL 3306 可连 ≠ 可爆**：`1130 Host not allowed` = 来源 IP 被拒；**`1045` = 主机被允许、用户/口令错**。1045 状态下可以把 `.env`/`config/database.php` 当唯一目标；rockyou 几千条打不穿随机口令，别把“库直连可达”当成“数据到手”。

- **上传目录对一切 PHP 请求 403 = `.user.ini` / `.htaccess` 链已死**，不是没试对。判据（拿任意一个已上传成功的图片，1 轮 6 请求）：原图 200 / `图.jpg/x.php` 403 / `图.jpg.php` 403 / `图.jpg%00.php` 400 / `.user.ini` 404 / `index.php` 403。`auto_prepend_file` 需要 PHP 请求才会触发，nginx 在 location 层就把 `.php` 全拒了，配置上传再成功也无效 —— 停。这三条在 xx6 / xx7 / xx8 三个域上一致复现。

## 参考

- `references/bt-waf-chunked-multipart-2026-11.md` — 宝塔 WAF + TP6 上传面实测记录（扩展名矩阵、403 页面原文、lang/header 行为、MySQL 分诊、listener 诱饵步骤）。
- `references/fake-local-cdn-upload-2026-11.md` — 假 `storage=local` + CloudFront/S3 落地、源站 404、G3 死判（清廉工程/uni-app+ThinkPHP）。
- `scripts/chunked_multipart.py` — chunked multipart 上传器（可指定文件名/扩展名/content-type/body 文件）。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `chunked_multipart.py` | Chunked multipart uploader for WAF body-inspection bypass. |

```bash
cd /root/.hermes/skills/security/upload-rce-layer-triage/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
