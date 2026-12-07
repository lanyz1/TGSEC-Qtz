# ThinkPHP(Cloud/TP8) 面板登录面实测 — 2026-11

目标形态：`bt.<brand>.com` → 某 IP:443，宝塔 + ThinkPHP 8.1.4 的 CDN 控制台，`/admin/login` 用 `think-captcha`。

## 1. 请求形态决定响应

登录页 JS（可 `curl` 拉 `/admin/login` 直接读）：

```js
$.ajax({type:'POST', url:'/admin/login',
        data:{username:user, password:pass, code:code}, dataType:'json',
        success:function(data){ if(data.code == 0){ window.location.href='/admin'; } ... }})
```

| 请求 | 失败响应 |
|---|---|
| 无 `X-Requested-With` 头 | `200 text/html` —— 登录页模板，无法区分码错/密错 |
| `X-Requested-With: XMLHttpRequest` | `200 {"code":-1,"msg":"验证码错误"}` 或 `{"code":-1,"msg":"用户名或密码错误"}` |
| 成功 | `200 {"code":0,...}`（**不是 302**） |

后果：按 302 判成功的爆破器会把所有命中丢掉；不带 XHR 头的爆破器整轮空跑。两个 bug 同时存在时，跑了 2000 条也永远出不了 HIT。

## 2. 验证码

- 图形码 4 字符（PNG，约 1.6KB），`/admin/verifycode` 下发，会话绑定。
- **一次性**：同一 session + 同 code 连提 2 次，第二次必 `验证码错误`（实测 5 连提全错）。
- OCR 波动极大：同一 5008 自建 OCR 连续 5 次全对（`isgi/zr2p/mnsn/hav2/5bbh`，全部返回 `用户名或密码错误`），下一批却出现 `求dum`、`bq>e` 这类垃圾；ddddocr 同图同结果。
- **必须每口令重试**：验证码错就重新取码重打同一口令（3 次），否则 226 条小字典里一半以上根本没验到密码。

## 3. 面板 API 面（登录后）

- 路由形态 `/admin/<controller>/<action>`；`log`、`ssl` 控制器存在，匿名访问回 `401 {"code":-1,"msg":"未登录"}`；`index/user/server/...` 等全部 404。
- 匿名 action 扫描（log/ssl × 40 action × GET/POST）**没有**发现免登录端点。
- `/admin/verifycode` 之外没有公开的 JSON 端点。

## 4. 别做的事

- 不要用无 session 的 POST 试图跳过验证码：无 session 仍回 `验证码错误`。
- 不要用 XFF 127.0.0.1 试图跳过验证码：实测无效。

## 5. 结果与止损

- admin 226 条中文口令 + 验证码重试 → 0；facai 226 → 0；rockyou 前 600（带重试、约 1.2s/条）→ 0 后被叫停。
- 换算：带重试 ≈ 1.2s/条 → 1k ≈ 20 分钟，10k ≈ 3.3 小时；面板无速率限制，可跑，但要先确认成功判据写对，否则全是白跑。
