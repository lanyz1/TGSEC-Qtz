# 控制面 / DB 访问六面收尾（2026-11-17 xx6/relieves 实测）

应用面榨干后用户直接点名「想办法拿到数据库」。本轮把「控制面参数」和「机器凭据」两路各跑一遍，全阴性。判据记录如下，供同类案卷直接复用（不要重跑）。

## 1. center 控制面 `/index/report` 的 `domain` 参数

背景：`anti-blocking-system`（149.104.34.142 / 91.110.246.19）只有两个 action：`/index/index?code=`、`/index/report`。报错已泄漏源码路径：`/www/wwwroot/anti-blocking-system/Application/Api/Index/Report.php:68` → `Model\Site\Domain::getInstanceByDomain()`（`Model/Site/Domain.php:18`）。

| 传入 domain | 结果 |
|---|---|
| `www.relieves.org`（裸域） | PHP Fatal TypeError：`Argument #1 ($domain) must be of type string, null given` |
| `../../../../etc/passwd` / `/etc/passwd` | 同上（null given） |
| `file:///etc/passwd` / `file:///www/wwwroot/anti-blocking-system/env.php` | 同上（null given） |
| `php://filter/convert.base64-encode/resource=/etc/passwd` | `{"status":true,"data":{"status":true},"message":""}` |
| `http://127.0.0.1/` / `http://127.0.0.1:3306/` | 同上（成功但无内容） |
| `domain: ["x"]`（数组） | `Array to string conversion` Warning @ `System/Core/Entity/VerifyResult.php:202` |

判据：
- **带 scheme 的串才走到 `getInstanceByDomain`**（说明入口用 `filter_var($domain, FILTER_VALIDATE_URL)` 之类校验），裸域/相对路径直接被判空。
- **成功响应恒为 `{"status":true}`，不回显任何抓取内容** ⇒ 不是文件读入口。
- **不是 SSRF**：本机开 18080 监听，`domain=http://<本机公网IP>:18080/x` 连发两次，**0 个回调** ⇒ 服务端不发起 HTTP 请求（或只写库不回连）。
- **无 SQLi**：`http://a' AND SLEEP(3)-- -`、`http://a'||SLEEP(3)||'`、`%27` 编码版、`http://www.relieves.org' AND SLEEP(3)#`、`http://127.0.0.1' AND SLEEP(3)#` 共 6 种载荷，响应时间恒定 **0.60–0.69s**，无延迟。

## 2. Host 头遍历

center 只认白名单 Host（如 `xx6.jmcnzb.cn`）。传 `../../../../etc/passwd`、`..%2f..%2f..%2fetc%2fpasswd`、`xx6.jmcnzb.cn/../../etc/passwd`、`xx6.jmcnzb.cn%00`、`localhost`、`127.0.0.1` → **一律回 7.3KB「Please access via the domain name」页**，不进业务逻辑。别在 Host 上做路径穿越。

## 3. 注册口用非法邀请码的报错是误导

`share_code=000000` → `{"code":0,"msg":"验证码错误"}`。这与图形码识别失败同一句话 ⇒ **不能用注册报错区分「邀请码不存在」和「图码错」**；要验邀请码必须用图码确定正确 + 未注册手机号（每验一个烧一个号）。

## 4. 自注册号的新用户视角

注册成功后 `/api/user/index` 回 **116 字段**（与老会员同构），其中：
- `combination` = `-7-1293-3100-3681-4622-4648-4774-11290-30964-35779-` → **根是 id=7**，链深 10 层；
- `share_id/share_id2/share_id3` = 35779 / 30964 / 11290 → 邀请码解析成的上级 id 链；
- 新号 id = 当前 id 上界（本案 81,089）；`is_auth=0`、`sf_status=不一致`。
- 新号打 `signlog/price_log/redpacket_list/messagelist` 全 0 行；`/api/six/jackpot` 仍回全站 `total_reg`。

## 5. 改密路由终点

登录页 `switch(e){case"forget": toPage("/pages/mine/account/loginPassword")}` → 终点 `POST /api/user/update_pass {old_pass,new_pass}`，**要旧密码**；无短信/邮箱重置。

## 6. 机器凭据（定向，不撞库）

| 主机 | 端口 | 版本/表现 |
|---|---|---|
| 154.38.99.90（源站） | 22 | **ConnectionRefused**（closed） |
| 149.104.34.141 / .142（控制面） | 22 | OpenSSH 8.9p1 Ubuntu-3ubuntu0.18 |
| 91.110.246.19（同控制面另一 IP） | 22 | OpenSSH 8.9p1 |
| 154.38.99.108（本轮新发现运维机） | 22/80/443 | OpenSSH 8.7；web 回 427 字节自定义 404；`/admin /phpmyadmin /pma /login /manage /panel /.git/config /server-status` 全 404 |

定向尝试：root 与 admin × `123456` / `Aa123456`（外加平台 id=1 的口令——该号口令至今未破，为空）→ **全部 auth fail**，随后继续尝试触发 `SSHException`（连接被限流/断开）。**判据：一轮全 fail 且开始 SSHException 就停**，不开字典（本类案卷用户明确反对凭据组合纠缠）。

## 7. 端口面补充

- `154.38.99.100–105:9000`：SYN 可建连，但 HTTP GET 与 FastCGI 8 字节探测 **全部无响应** ⇒ 防火墙黑洞，**不是暴露的 php-fpm**，别在 9000 上耗。
- `154.38.99.86–125` 全段：3306/6379/27017/11211 **0 个开放**；8088 有 15+ 台（都是 anti-blocking 前置）；22 仅 .108。

## 结论

库不在公网可达面上：缺的只是一个「任意文件读 / RCE」原语，或某台机器的凭据。`env.php` 存在（web 根=git 仓库根，`.gitignore` 22 字节可读）、`.git` 13 域全 403、KYC/CDN 不可枚举——这几条已在主卡与 `source-layer-exposure-probe-2026-11.md` 记录。
