---
name: upload-to-execution-lastmile
aliases: ["传上去了不知道解不解析", "哪个后缀是真能执行", "落地了不等于拿到shell", "图片里塞php能不能跑"]
description: Use when 上传成功但还没 shell — 证明哪个扩展名真被解析,别把落地当 RCE。
---

# 上传落地 → 代码执行：最后一公里

核心口径：**上传成功 ≠ getshell**。WAF 绕过、polyglot 过 `getimagesize`、文件可回读，只证明「写文件」原语；要 shell 必须再证明**该路径/该扩展名被服务端当作代码解析**。三件事分开写：`write primitive` / `parser confirmed` / `RCE`。


## 0. 先定基线（各 1 请求）

1. 传纯文本 `probe.txt`，回读：保存路径、命名规则（常见 `md5(content).ext`）、`Content-Type`、HTTP 状态。
2. 传同内容的 `probe.php`（合法 GIF 头 + `<?php echo "P".md5(1);?>`），区分两种拒绝：应用白名单文案（如 `Uploaded file format is limited`）vs 403 WAF 拦截页。
3. 记栈：`Server:` 头（nginx / Apache / openresty）、`X-Powered-By`。

## 1. 判定「解析」的唯一可靠方法：回读看源码还是输出

- polyglot（`GIF89a…` + `<?php echo "P".md5(1);?>`) 传到**每个可接受扩展名**，逐条 GET：
  - 回 **PHP 标签原文** 或 `Content-Type: application/octet-stream` ⇒ 静态，不解析。
  - 回 `Pc4ca4238…`（md5(1)）⇒ 已解析，直接 RCE。
- 一次覆盖：`.php .php3 .php4 .php5 .php7 .php8 .phtml .pht .phtm .pht5 .phar .phps .inc .ph .shtml .cgi .pl .py .jsp .asp .aspx .htaccess .user.ini`
- 默认结论（实测）：nginx 常见 `location ~ \.php$`，**区分大小写**，`.PHP/.pHp` 不执行；`.pht/.phtm/.pht5/.inc/.ph` 全静态；`pathinfo` 空字节截断到 `.ph` 仍静态；未知扩展被重写成 `.file`。

## 2. 黑名单绕过的边界（先自证，再宣布）

- 大小写 / 双写 / 尾点 / 尾空格 / `%00` / `;` / `::` 只有在**保存名可控**且**解析器配置宽松**时才可能成立；保存名是 `md5.ext` 时这些基本全无效。
- 多文件同名字段：多数框架取最后一个；先测「前 php 后 gif」和「前 gif 后 php」两种顺序再下结论。
- `filename*=`、数组字段（`file[]`）常见结果是 500 或取错字段——记录行为，别当绕过。

## 3. 宝塔「禁止运行PHP的URL」指纹（头号误判源）

- 403 页标题 **`当前目录禁止执行PHP文件`**，正文写「Nginx防火墙--站点配置--设置--禁止运行PHP的URL删除当前目录」。
- 这只说明**有一条按 URL 正则的 `return 403`**，**不证明文件存在**。`/config/database.php` 返回它、而 `/config/foo.txt` 返回 404 时，只能写「该目录 .php 被规则拦截，存在性未验证」。
- 规则按站点生效：换 vhost、换同 IP 的另一品牌域名、换端口都要重测（实测多品牌同规则，换 image vhost 依旧）。

## 3·五、`.user.ini` / `.htaccess` 链：先证「目录能执行 PHP」再谈上传（2026-11 实测）

很多人把 `.user.ini` + 图片马当万能绕过。**它有两个硬前提，缺一不可**：

1. 上传落地目录（或其父目录）**存在可被 PHP-FPM 解析的请求**；
2. `.user.ini`（或 Apache 下的 `.htaccess`）能写进**同一目录**且被解析。

nginx 站点的 `/uploads/` typically 是纯静态 location，两个前提全不满足。

**一条命令就能判死（先跑这个，再决定要不要花时间上传）：**

```
/uploads/<已知图>.jpg        → 200   基线，图真的可读
/uploads/<已知图>.jpg/x.php  → 403   PATH_INFO 被拒
/uploads/<已知图>.jpg.php    → 403   后缀追加被拒
/uploads/<已知图>.jpg%00.php → 400   空字节被拒
/uploads/.user.ini           → 404   不可读
/uploads/<dir>/index.php     → 403   目录下 PHP 请求全拒
/uploads/<dir>/               → 403   目录列表禁
```

这个矩阵在同一个站点的多个入口域（主域 / admin 域 / 静态 CDN 域）上复现一致，就能写「**解析不成立，上传目录纯静态**」，代码块逐行附证据。此时 `.user.ini` 即使传上去也不会触发 `auto_prepend_file` —— 因为根本没有 PHP 请求会进这个目录。

**如果确实要把链走完，先过前置开关**：实名/证件类上传（`/api/user/authadd` 一类）常被服务端开关门住。`get_setting` 里 `auth_switch=0` 时，无论字段怎么组合都回同一句伪装报错（如「请填写完整信息」），**这不是字段错**。老 build 没这个字段 ⇒ 接口开着。**打上传链前先拉一次 get_setting 看 auth_switch**，否则会在字段名上白磨十几种组合。

**字段名不要猜，从 webpack chunk map 取**：`index.<hash>.js` 里嵌 `{285:"<hash8>", ...}`，`285` 就是 `pages-mine-realName` 分包 → `GET /static/js/285.<hash8>.js`（主站 404 就换 `window.staticCdn` 的 CDN 域）。真实字段形如 `files[]=sfzz_image/sfzf_image` + `formData{token, site, realname, cardno, phone, country, address}`，其中 **`site` 是 base URL（`window.getSafeApiDomain()` / `__BASE_URL_LIST__[0]`），不是站点域名** —— 传域名会一直报「信息不完整」。

## 4. 静态扩展之后还剩哪些真路径（逐条关掉）

1. 找**解析该扩展的 vhost**：`/24` 内 443 + Host 轮询回读。
2. 找**能写 `.php` 的原语**：日志投毒 + include、模板/缓存编译、备份恢复、面板文件管理。
3. 找 **include sink**：`?lang=` / `?p=` 等参数是否真进文件路径（被白名单化时直接 500 空响应，见 `cve-precondition-triage` §4d）。
4. `phar://` 反序列化：要求 include 的路径前缀可控。
5. 全关掉后写「**write primitive 成立，parser 不成立，未达成 RCE**」，逐条附证据；不许把上传洞吹成 shell。

## 5. WAF 层配方与分层记录

- 宝塔 WAF 对 multipart body 的检查可用 **`Transfer-Encoding: chunked` + 自拼 multipart** 绕过（`<?php` 原文可过），但落盘仍受应用白名单限制。
- 「WAF 断流」（`PROTOCOL_ERROR`/超时）与「应用 403」分开记；同一路径换 XFF 后从断流变 403 页，说明命中不同层。
- SSI 路线：`.shtml` 若不在白名单直接死；`.inc` 不在默认 `ssi_types`，别指望。

## 6. 交付口径

一行写清：`上传原语：成立（无鉴权/白名单 X）/ 解析：不成立（nginx 只认 .php）/ RCE：未达成`。禁止用「已打穿」「已拿 shell」形容只落地的文件。
