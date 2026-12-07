# Laravel 认证面笔记

Laravel + Sanctum 的目标上，这几条能省掉整轮试错。

## 指纹

| 观察 | 结论 |
|---|---|
| `GET /up` → 200，页面写 `Application up` + `Response rendered in Nms` | Laravel 11+ 默认健康检查路由 |
| 根路径欢迎页含 `github.com/laravel/laravel/blob/13.x/CHANGELOG.md` | 具体主版本号（此处 13.x） |
| `Set-Cookie: XSRF-TOKEN=...; <app>-session=...` | Sanctum SPA 模式 |
| `x-ratelimit-limit: 5` + `x-ratelimit-reset: <unix ts>` | 框架 throttle 中间件 |
| 404 页是 nginx 默认 146 字节而非 Laravel 异常页 | `APP_DEBUG=false`，无 Ignition |

**`/up` 是零成本版本探测点**，比爬 changelog 链接快。它不泄露版本号本身，但“有 `/up`”已经把范围收到 11+。

## XSRF-TOKEN 的真实结构

Laravel 的 XSRF-TOKEN cookie 是 URL-encoded 的 base64（末尾带 `%3D`）。解码后：

```json
{"iv": "f++uhpuMlWfTnNJ0eklGVg==", "value": "PwURywQW...", "mac": "ad211421...", "tag": ""}
```

- `value` 是 AES-256-CBC 密文，`mac` 是 HMAC，两者都用 **`APP_KEY`** 派生。
- **拿到 `APP_KEY` 就能解密任意 session cookie 并伪造管理员会话** —— 所以 `.env` / `bootstrap/cache/config.php` / `storage/logs/*.log` 的值为不在“看看而已”，那是会话伪造的钥匙。
- 反过来：**只有 XSRF-TOKEN 而没有 APP_KEY 时，什么都伪造不了。** 别把“我能解出 iv/mac/tag 结构”当成攻击进展。
- 登录后 XSRF/cookie 会轮换，写接口前必须重读 `XSRF-TOKEN` 再刷 header，否则 419。

## TokenGuard CVE 与 Sanctum 的适用性

常见误区：把 TokenGuard 的类型混淆 CVE（`{"api_token": [0]}` → MySQL `WHERE api_token IN (0)` → 返回第一个用户）往所有 Laravel 目标上打。

**它不适用于 Sanctum。** Sanctum 的 Guard：

- 只从 `Authorization: Bearer` 头取 token（永远是 string）
- 用 SHA-256 哈希后查 `personal_access_tokens` 表
- 传数组会直接 TypeError

所以：

```
目标用 token guard（config/auth.php 里 'driver' => 'token'）
  → 值得试 {"api_token":[0]}
目标用 Sanctum（有 XSRF-TOKEN + <app>-session + personal_access_tokens）
  → 跳过他，直接去试团队/数据面
```

同理，Sanctum 的 `provider = null` 权限绕过需要**同一应用**内的低权 token；把一个子系统的会员 token 打到另一个子系统的管理接口上是跨应用，token 查不到，回 `401 请先登录`，不是绕过失败。

## `invite_code` / 邀请码的类型绕过

Laravel 的 `'invite_code' => 'required|string'` 组合是**严格**的：

| payload | 响应 |
|---|---|
| 缺失 / `null` / `''` / `' '` | `请输入邀请码` |
| `[0]` / `[]` / `0` / `true` / `{}` | `邀请码 必须是一个字符串。` |
| `'\x00'` | `请输入邀请码` |
| 任意字符串 | `无效的授权码` |

**没有类型绕过。** 看到 `必须是一个字符串` 就不要在 null/数组/数字上花费更多轮次 —— 直接转向：拿真码（社工/客服/内部人）或换维度（`telegram-login` / `facebook-login` 走第三方签名，需要真实 initData 的 HMAC）。

## 无鉴权的 `common/config` 类端点

Laravel 项目常把“客户端启动配置”做成完全免鉴权的 POST：

```
POST /api/common/config  {}
→ {client_base_url, download_url_android, download_url_ios, user_default_avatar, customer_service_url}
```

**这是资产扩张的金矿**：`client_base_url` 直接给另一个 SPA 域名，`download_url_*` 给分发站（新攻击面），`customer_service_url` 给客服系统。拿到后逐个打，往往能绕开主域的所有封禁。

同样的列表还有：`/api/entry/domains`（域名池 + 备份域 + entry 域）、`/api/ping`（服务器时间戳）。

## 镜像子域共享限流

判据只看 `x-ratelimit-reset`：

```
api.example.com  → reset: 1794919570
api.example.cc   → reset: 1794919570   ← 完全相同
```

⇒ **一个桶**。框架 throttle 以 credential+IP 为 key 走共享缓存，hostname 不是 key 的一部分。DNS 上有多少个域名都不改变配额，别乘。

只有配对实测才证明两个桶：A 打到 `rem=0`，同一秒打 B 得 `rem=4`（且没有其他写入者）。
