# SPA 管理后台侦察（bundle 到登录）

适用于 Vue/Vite 打包的 RuoYi 类后台：前端 200、API 502，或 bundle 混淆看不到路由时。

## 1. 先证实 SPA 是活的、死的是上游

- 取 `index.html` 的 `<script src>`，HEAD 拿 `Content-Length`，再下载比对大小。
- **静默截断是常态**：3,319,800 B 的 bundle 只下到 868,522 B 时没有任何报错，路由和密钥全缺。补全：
  ```bash
  for i in 1 2 3; do
    curl -s -C - -m 120 'http://<host>/assets/index.<hash>.js' -o app.js
    [ "$(stat -c%s app.js)" -ge <Content-Length> ] && break
  done
  ```
- API 502 时用第三方渲染器分层：`https://r.jina.ai/http://<host>/<api-path>` 也 502 ⇒ 上游全局死；渲染器 200 或渲染出登录页 ⇒ 只是你这边被墙。全局死就挂探活，不要继续 fuzz 路径。

## 2. 找登录 chunk，不靠猜

- 用 Playwright 打开登录页，监听 `request`/`response`：日志里必然出现 `assets/login.<hash>.js` 和 `login.<hash>.css`。
- 登录 chunk 里 `import{...}from"./index.<hash>.js"` 的别名就是加密函数；`grep -oE 'P\(s,"[^"]+"\)'` 可拿硬编码密钥。
- **硬编码密钥多半只用于本地记住密码/UI**；真实请求走 axios 拦截器的一次性 key + RSA 头（`isEncrypt:true`）。不要手抄加密实现：Playwright 填表提交，登录后 `page.evaluate(()=>localStorage.getItem('token'))` 取 token，再 `page.evaluate(fetch('/<api>/member/list?...',{headers:{Authorization:'Bearer '+t}}))` 直接打 API。

## 3. 从路由表反推后台 API 面

- 全量 bundle 里搜 `views/<模块>/<页面>` 和 `url:"/..."`，得到每页的 API。
- 典型 RuoYi 会员后台：`/member/list`、`/member/realNameList`、`/member/editLoginPassword`、`/member/wallet/recharge`、`/member/wallet/deduct`、`/member/banuserandson`、`/system/user`、`/monitor/job`、`/tool/gen`、`/common/uploadMinio`。
- 登录后按数据面优先：全量会员 → 改密 → 钱包 → 定时任务/代码生成 RCE。

## 4. 坑

- 路由 chunk 名在 bundle 的 `import("./index.<hash>.js")` 里；找不到多半是 bundle 被截断（见 1）。
- 面板 API base 写在 axios `create({baseURL:"/agent"})`；不要拿面板路径去猜 h5 后端的 `/apid/...`，两套过滤器互不相通。
- `/agent/register` 常是明文 JSON（`isEncrypt:false`），但注册开关可能关；登录页没渲染注册链接不代表接口关。
- 探活打业务端点（如 `/agent/captchaImage`）比打 `/agent/login` 准：GET 打登录接口在后端活时也可能回 405，502 才是上游死。
