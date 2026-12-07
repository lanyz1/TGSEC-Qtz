# ThinkPHP 5 / FastAdmin 后台闸门指纹速查

## 响应指纹 → 层级

| 响应 | 层级 | 含义 |
|---|---|---|
| 400 + 90B JS 跳 `/unkonwdomain404/notfound` | CDN 边缘 | Host 不在 CDN 白名单 |
| 146B / 548B `<h1>403 Forbidden</h1>` | 源站 nginx | real_ip ACL 拒绝，或被 deny 规则挡 |
| ~21KB 带 `think_page_trace` 面板（常见 21.6KB） | 应用层 | 已过 nginx，应用自己抛 HttpResponseException |
| ~27KB JS 挑战页 / 461 + 挑战页 | CDN WAF | 出口 IP 拉黑或触发强挑战模式 |
| 302 → `/api.html`（带 `session_sslproxy_*` cookie） | CDN WAF 规则 | URL 命中 admin/master 关键字被重定向 |
| 280B `<title>404 - 页面未找到</title>` | 源站/默认 vhost | Host 未匹配任何站点（默认站点 404） |
| 514B 内联 JS 跳 `/<brand>/home.html` | 默认 vhost / 共享节点 | 命中的是共享节点上别家站点，不是目标 |
| ~34KB 正常登录页 | 应用层 | 入口可达 |

## TP5 调试页（app_debug=ON）能读到什么

- “基本”页：请求方法/URI、运行时间、**查询数**、缓存/配置加载数。`0 queries` ⇒ 闸门在 DB 之前。
- “文件”页：全部已加载文件及绝对路径，典型条目：
  - `/www/wwwroot/<站点名>/application/config.php`
  - `/www/wwwroot/<站点名>/application/database.php`（含 DB 主机/用户/密码，仅列大小不显示内容）
  - `/www/wwwroot/<站点名>/application/extra/site.php`（站点配置）
  - `/www/wwwroot/<站点名>/application/extra/appxtc.php`（授权/许可类配置，极小文件）
  - `/www/wwwroot/<站点名>/application/admin/common.php`
  - `thinkphp/library/think/exception/HttpResponseException.php` ⇒ 应用主动 `abort(403)`
- 站点目录名常带**旧站 IP_端口**（宝塔迁移保留站名）⇒ 可直接判断“新机复制旧站”，授权域名仍是旧值。
- 流程/错误/SQL/调试四个 tab 常为空：`abort(403)` 是无消息的 HttpException，不要等它吐代码。

## FastAdmin / TP5 关键机制

### deny_module_list
- 只检查 `s=` 路径参数中的模块名；`index.php?s=/admin/...` → 404。
- 兼容参数 `index.php?m=admin&c=index&a=login` 可绕过该检查，模块会加载（响应从 404 变为 302 或其它）。
- 但通常后面还有入口/域名/授权/WAF 闸门，302 到无害页不代表进了后台。

### 后台入口文件
- 默认 `public/admin.php`；常见改名 `master.php`。403 vs 404 可区分“存在但被挡”。
- 改名入口被 WAF/nginx 按文件名封时，`index.php?m=admin&c=...` 是唯一能到模块的路径（但会再次触发 WAF 的 admin 关键字规则）。

### 登录锁（Auth::login）
- `loginfailure >= ip_login_nums` 且 `time() - updatetime < 86400` ⇒ 锁 24h；判定在密码校验之前。
- 只有密码错误才 `loginfailure++` 并刷新 `updatetime`；**图形码错误不计**。
- 锁定是 `fa_admin` 行级，与 IP/XFF/代理无关；logout 不清锁。
- 后果：一次锁定窗口内只有“锁释放后的 1 次”真机会，必须先用正确的验证码把请求推进到 Auth::login()。
- 验证码可用 OCR（ddddocr）并以 raw / 补前导 0 / o→0 l→1 三候选提交；一张码给多个候选、码错就换码，不消耗密码次数。

### 域名授权（allow_domain / appxtc）
- 老站配置常为 `allow_domain = <老站IP>`；整站复制到新机后授权值不变。
- 结果：新域名访问前台正常（前台不校验），后台模块一律 403。
- `X-Forwarded-Host` 伪造仅在 ThinkPHP 配置了 `proxy_server_ip` 时被 `host()` 采纳；否则只看 `HTTP_HOST`。
- 通过 CDN 访问时 `HTTP_HOST` 由 CDN 决定，无法改成授权值；只能直连源站（源站 IP 需另行获得）。
- 实测补充：nginx 的 `real_ip_header` 可以是 `True-Client-IP`（ACL 放行），而应用 `Request::ip()` 仍优先取 XFF（被 CDN 覆写成真实客户端 IP）——两层看到两个不同 IP，只满足一层照样 403。

## 同源副本鉴定（partial import）

同一套代码常有 2–3 份副本（老站 / 内网镜像 / 新生产）。先鉴定，再决定把一次性预算投在哪台：

- 取任一已注册用户 token，抽样读：`/api/user/recharge_list`、`/api/user/withdrawal_list`、`/api/user/transfer_list`、`/api/user/price_log`、`/api/user/lower_user`（团队）。
- `code:1` + 空数组/`total:0` 全空，而 `authinfo`/`bankcardinfo` 正常 ⇒ **只导了用户表的残缺副本**。它的后台拿下也只有用户表；完整库（流水/团队）在该副本自己的源站磁盘上。
- 副本按“数据完整度 × 后台可达性”排序：无 CDN、直连 `IP:端口` 的镜像/旧生产通常闸门最薄（历史 XFF/ACL 绕过仍成立），优先打它的后台。
- 每份副本的 `fa_admin` 锁状态可能各自独立：别把 A 副本的 LOCKED 结论套到 B 副本。

## 迁移监控（配置端点当哨兵）

- 每 30 分钟用干净出口拉一次 `get_setting`，与上次快照 diff 这些字段：`line_list`、`image_domain`、`notify_domain`、`hot_file`、`service_url`、`service_android_url`、`service_ios_url`、`invite_url`、`zhibo_url`、`android_url`。
- 出现新域名 → 立即解析 + 探 `/api/index/get_setting`、`/index.php?s=/index/user/login`、`/master.php/index/login`，记录状态码/长度。
- 运营方换机时新服务器最先在 `line_list` 露头；DNS 历史/CT 通常查不到（新域无历史、证书只在 CDN 边缘签）。
- 主域被停放（GoDaddy `LANDER_SYSTEM="PW"`、脚本来自 `img1.wsimg.com`）不等于目标死：`api.*` 子域可能仍在 CDN 上服务。

## 包与热更新

- APK 内 `assets/apps/__UNI__*/www/app-service.js` 与热更新包 `.wgt` 解出的同名文件做 MD5 对比；同长度不同 MD5 多半只是版本号差异。
- 端点集合要单独 diff（`grep -oE '"/api/[a-zA-Z0-9_/]+"' | sort -u`），不要用整体 MD5 判断“有没有新接口”。

## 公开配置端点侦察价值

未授权可读的设置端点（如 `get_setting`）常一次返回 100+ 键，典型高价值字段：
- `line_list`：App 线路/备用 API 域名（可能是直连源站或已失效）
- `allow_domain` / 授权域名
- `service_url` / `service_android_url`：客服 SaaS 与下载域
- `image_domain` / `notify_domain`：静态/通知域名
- 充值通道（`get_recharge_channel`）：支付网关通道号（三方聚合，非个人卡）
- `android_url` / `hot_file`：APK 与热更新包
- `ip_black` / `ip_whites`：运营方自己的 IP 黑/白名单

## CDN 厂商自身面（可选）

- 对 CDN 根域做证书透明度查询（certspotter）可列出其 `console.` / `agent.` / `apidoc.` / `ops.` 等面板子域；控制台是 SPA，租户级视角，看不到别家回源，侦察价值有限，别在此深耗。
