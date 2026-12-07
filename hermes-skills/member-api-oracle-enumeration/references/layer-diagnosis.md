# 阻断层判别、头矩阵与全球探活

## 按响应体指纹判层

| 指纹 | 归属 | 应对 |
|---|---|---|
| 26–27KB 静态 HTML（403/461，无 JS） | CDN/WAF 的 IP 黑名单 | 只能换 IP；静态页不是挑战页，别逆向它的 JS |
| 548B `<center><h1>403/404</h1></center>` | ThinkPHP `HttpResponseException` 模板（应用层） | 应用自己的检查：IP/域名/授权 |
| 146/280B nginx 默认页 | 源站 nginx（ACL/默认 vhost） | 查 Host 匹配或 nginx 规则 |
| 所有 admin 路径一律 302 → 固定落地页 | WAF 或应用对 admin 关键字的统一重定向 | 试编码变体；不行换入口 |
| 带 `think_page_trace` 的大页面 | app_debug=ON，异常页带全量加载文件 | 直接读文件路径/大小/查询数 |

## 信任 IP 头矩阵

同一条 admin 路径，每次只加一种头，逐个打：

`True-Client-IP` / `X-Real-IP` / `Client-IP` / `CF-Connecting-IP` / `X-Originating-IP` / `X-Remote-IP` / `X-Forwarded-For` / `Forwarded: for=…`

- 某个头把 548 小页翻成**大调试页**（本案 21,680B）⇒ 那就是 nginx 的 `real_ip_header`，ACL 是 IP 白名单且信任它。
- **nginx 读的头 ≠ 应用读的头**：TP5 `Request::ip()` 优先读 `X-Forwarded-For`。CDN 若用真实客户端 IP 覆写 XFF，应用层 IP 校验伪造不了——到此为止换面，别在头伪造上耗。
- 头矩阵用真实浏览器 UA/Referer，别用裸 curl 默认 UA：部分 SaaS 对默认 UA 直接 403，会误判成 IP 白名单。

## 调试 trace 的用法

- `基本` tab：请求行、耗时、查询数（`0 queries` ⇒ 拒绝发生在 DB 之前）、配置加载数
- `文件` tab：加载文件绝对路径 + 大小 ⇒ 站点根目录、框架版本、是否整站从旧机复制（目录常为旧 `IP_端口`）
- `错误/流程/SQL` tab 对 `HttpResponseException` 通常为空，别指望它给异常行号

## 域名授权锁

同一 548 403 在所有 Host / XFH 值上不变 ⇒ 疑应用级域名授权（FastAdmin 常见 `application/extra/appxtc.php` 这类小配置文件，授权域名常写原始服务器 IP）。

- 通过 CDN 改 `Host` 会先被 CDN 拒（未知 Host 回 `unkonwdomain404` 之类），CDN 的 Host 校验在应用之前。
- 出路是源站 IP 直连 + 授权域名 Host。源站溯源走既有 CDN/源站技能；DNS/CT/被动 DNS/同段扫描都无果时收手，别死磕。

## check-host 全球探活（判「全球死亡」还是「只封我们」）

```
GET https://check-host.net/check-http?host=<url>&max_nodes=6   (Accept: application/json)
→ request_id
GET https://check-host.net/check-result/<request_id>
```

节点覆盖 CH/IR/IT/RU/SE/HK/JP/SG。判读：

- 全部 `Connection timed out` ⇒ 主机全球下线（关机/停付/落地黑洞），不是我们 IP 被封；别再换代理测它。
- 全部 `502` ⇒ 边缘在、后端挂（FPM/上游死）；换代理没用，等重启或另找入口。
- 同一域名不同节点返回不同 IP ⇒ GeoDNS 多边缘；拿到的 edge IP 可直连测试（SNI 与 Host 分别设）。
