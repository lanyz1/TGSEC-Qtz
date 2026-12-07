# 宝塔 WAF + ThinkPHP6 上传面实测记录（2026-11，单一目标）

目标形态：ThinkPHP6 会员 API + 宝塔 WAF + nginx/PHP-FPM，源站 3 台、共享 docroot；上传接口 `/api/common/upload` 未授权。

## G1：WAF 内容盲区（实测）

| 请求形态 | 结果 |
|---|---|
| `Content-Length` + multipart，`filename=a.php` | 403 / 断连（PROTOCOL_ERROR） |
| `Content-Length` + multipart，body 含 `<?php` | 403 / 断连 |
| `TE: chunked` + multipart，同样文件名/内容 | **200，应用正常处理**（应用层再拒扩展名） |
| `TE: chunked` + JSON | 应用收到**空 body**（返回“请填写完整信息”） |
| `TE: chunked` + urlencoded | 同上，`$_POST` 空 |
| GET `?lang=../../etc/passwd` | 403（查询串照拦） |
| Header `Accept-Language: ../../..` | 200/500（应用层遍历检测；见下） |

## G2：扩展名矩阵（实测）

- 允许并原样保留：`pht phtm pht5 inc jpg png gif webp txt css xml svg js zip pdf doc mp4`
- 黑名单拒绝：`php php3 php4 php5 php7 php8 phtml phar phps`（大小写变体 `.Php/.PHP` 也拒）
- 未知扩展名 → 保存为 **`.file`**（如 `a.php.`、`a.php%20`、`a.php::$DATA`）
- 保存名 **`md5(内容).ext`**，扩展名取自 `pathinfo`；`a.ph\x00p` 保存为 `.ph`（null 截断，证明是 C 字符串 pathinfo）
- 内容校验基于图片头：`GIF89a` + `<?php ...` 作为 `.pht` 上传成功，文件原样含 PHP 代码；纯 PHP 文本被拒（“not a valid image”）
- `Content-Type: image/gif` 不改变黑名单结果（扩展名判定优先）

## G3：解析面（实测）

- `.pht/.phtm/.pht5/.inc/.ph` 回读全部 `application/octet-stream` 静态源码 → nginx 只解析 `.php`
- `GET /index.php/foo` → 404（nginx 层），PATH_INFO 未传 PHP → CVE-2019-11043 不适用
- 多 vhost（主域/图片域/下载域/九品牌域）逐个换 Host 回读 → 同样静态

## 宝塔目录级 403（硬停止）

- `GET /config/database.php` → **403 1160B**，页面标题「当前目录禁止执行PHP文件」；`/config/app.php` 同
- `GET /runtime/`、`/runtime/log/...`、`/runtime/cache/` → **403 146B**（目录 deny）
- 无效绕过（全试过）：`%2e/%70`、`.PHP`、`//`、`/./`、`--path-as-is` 的 `..`、换 vhost、POST/PUT/OPTIONS/HEAD、XFF/X-Real-IP/X-Original-URL、无 Host/HTTP1.0
- 结论：403≠404 只证明文件存在，源码读不到

## TP6 i18n 行为

- `?lang=en` 切英文（GET 生效）；`Accept-Language: en` 也切（精确值匹配，`en-US` 不切）
- `Accept-Language` 带 `../` → 500（应用层遍历检测/异常）；`a.b`、`a/b` → 200；带 `/`+`..` 一律 500
- lang include 追加 `.php` → session.upload_progress（sess_ 无后缀）链直接不可用

## MySQL 分诊（数据面）

- `.91/.97/.113:3306` 从任意外网 IP 可连：错误 `1045 Access denied for user 'root'@'<our ip>'`，不是 `1130`
- 字典：`root/jiwi/站点名/www` × rockyou 2000 × 3 台 ≈ 2.4 万次，0 命中（随机口令）
- 数据库口令在 `/config/database.php`（403 挡死）→ 库直连可达但拿不到口令，别当“数据到手”

## 管理端审核面诱饵（方法）

1. 公网起 listener（0.0.0.0:8899），用 Tor 出口 curl 自己的公网 IP 验证可达。
2. 会员接口的图片字段（实名字段 `sfzz_image/sfzf_image`、`avatar`、`huzhu_image` 等）**接受任意 URL 并原样入库**；API 层不做服务端拉取（用 `10.255.255.1` 时序测试排除）。
3. 提交指向 listener 的 URL 等后台审核：服务端拉 → SSRF 入口；审核人浏览器拉 → 管理员 IP/UA。
4. 若确认服务端拉取，下一跳指 `http://127.0.0.1:888/`（宝塔/phpMyAdmin 的 IP 白名单旁路）。
