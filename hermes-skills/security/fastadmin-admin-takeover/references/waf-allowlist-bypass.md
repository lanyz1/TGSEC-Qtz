# WAF 白名单 / XFF 伪造绕过

## 适用条件

- 边缘是宝塔 btwaf（或同类）且按 `X-Forwarded-For` 判白名单
- 已从应用泄露里拿到管理员白名单 IP（ThinkPHP debug 的 `PHP_ADMIN_ALLOW_DOMAIN`、nginx 配置、错误页）

## 找白名单 IP

1. ThinkPHP debug 页的 Environment Variables：`PHP_ADMIN_ALLOW_DOMAIN`、其余 `PHP_*`。
2. 后台网关行为差分：不带 XFF 403、带某个 IP 200 → 该 IP 在白名单。
3. 站点配置/源码泄露里的 `admin_allow_domain`。

## 验证矩阵（同一 payload 跑三遍）

| 请求 | 预期 |
|---|---|
| 原始 payload，无 XFF | 403 宝塔「网站防火墙」页 |
| 原始 payload，`X-Forwarded-For: <非白名单>` | 403 |
| 原始 payload，`X-Forwarded-For: <管理员 IP>` | 200 直通应用层 |

只有第三行 200 才算绕过；三行都一样说明拦在 nginx/应用层，别归因到 WAF。

## 绕过之后要做什么

- 把所有此前判「已修复 / 403」的结论**全部重测**：LFI、RCE 模板、SQLi、标签注入。WAF 只挡边缘，应用层补丁依然有效 —— 重测是为了把「WAF 挡的」和「真修了的」分开。
- 别把「带 XFF 后 200」当成漏洞利用成功；200 只代表到达应用。
- 200 之后仍要按应用层逻辑验证：参数是否被强转/忽略、标签是否被 strip_tags、路径是否被白名单化。

## 出口被封时的恢复（btwaf）

- 直连全 `000` / 连接被重置 = 源 IP 被拉黑，不是站点挂了。
- 换代理后常见 302 → `/api.html` + `Set-Cookie: server_session_*`；**用同一个 cookie jar 先 GET `/` 完成握手**，后续 API 即 200。裸代理不握手会一直 302/403。
- 代理会逐个失效：准备 3+ 个出口，失败即换，不要在一个代理上重试到超时。
- 恢复后先验证一个已知应答（登录接口）再接续任务，避免在 502/302 上做无效判断。

## 纪律

- 只在授权目标上用；XFF 伪造是绕过边缘控制，不是隐藏身份。
- 目标若在 CDN 后面，先确认 XFF 是否被边缘覆盖/追加，再判断是否仍可控。
