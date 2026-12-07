# 管理面访问确认链（L0–L9）

用途：用户问「管理面能访问吗」「给我访问确认」「连通性验证链」时按层交付。
每层三件套：**命令 + 判据 + 实测值**。缺任何一件，用户会当成没做。

## L0 域名 / 证书

```bash
getent hosts <host> <origin-host>
echo | openssl s_client -connect <host>:443 -servername <host> 2>/dev/null \
  | openssl x509 -noout -subject -issuer -dates
```

判据：解析到边缘还是源站；证书是否通配（`*.brand.com` 单证书 = 子域爆破结构性无效，直接停）；有效期。

## L1 边缘 / WAF

```bash
curl -sk -D - -o /dev/null https://<host>/
```

判据：`server:` 品牌（ESA / Cloudflare / nginx）；是否下发挑战 cookie（`acw_tc` / `cf_clearance`）；CSP 是否禁内联脚本；缓存状态是否 DYNAMIC。

## L2 应用指纹

```bash
curl -sk https://<host>/api/v1/health
```

判据：`service` / `environment` 字段直接暴露后端名与生产标记；`/openapi.json` `/actuator` `/swagger` 全 404 = 自研非框架。

## L3 公开端点

逐个取：health / public-config / 卡等级 / 验证码 / robots / sitemap。
判据：真返回内容且不含 PII 才算「公开面」；`{"error":{"code":"API_NOT_FOUND"}}` 不算。

## L4 鉴权三态（核心）

同一路径分别用：无票、低权票、低权票 + 身份头。

判据：
- 管理面全 401 且错误码统一（如 `ADMIN_UNAUTHENTICATED`）= 中间件在路由前，闭环。
- 会员面 200 但只回本人 = self-scoped。
- 低权票塞进管理 cookie 名，能识别 cookie 名却查不到会话 = session store 随机令牌（非 JWT，无伪造面）。

## L5 会话获取

图码 OCR + 登录，记录 `Set-Cookie` 名与值长度。
判据：值长度/字符集判断是否随机 token；能否稳定复现。
拿不到票时先量 Authorization 三态：`无头`=未登录 / `Bearer 短串`=格式错误 / `Bearer 64hex`=登录已失效，直接定出 token 长度契约。

## L6 数据面边界

每个「读别人数据」的参数做三组：换 query id、换 JSON body id、换身份头。
判据：参数被完全忽略 = 服务端只用会话；显式 409/403 = 有跨账号防护。两者分开写，别混成「未授权」。

## L7 第三方面

客服 widget / 对象存储 / 支付回调。
判据：token 是否与身份绑定（看前端生成逻辑）、桶 ACL、回调是否验签。第三方只算证据，不算主目标战果。

## L8 源站直连

```bash
curl -sk --resolve <origin-host>:443:<origin-ip> https://<origin-host>/api/v1/health
```

判据：能通 = 源站暴露；再测有无 `Origin` 头的差异（无 Origin 401 / 带 Origin 403 = Origin 白名单在位）。

## L9 限流边界

同一请求分别从边缘、源站直连、换出口打。
判据：写出「边缘 N 次/窗口、源站 M 次/窗口、换出口能否绕」，附 `retryAfter` 实测值。阈值靠干净出口连发 6 次错密量出来，不要只写「有频控」。

## 输出格式

一张表：层 / 检查项 / 实测值 / 判据。最后一行固定是：**断点在哪一层 + 缺什么**。
不要用「已尽力」「无法」结句；用「断点在 L4，需要 X」结句。
