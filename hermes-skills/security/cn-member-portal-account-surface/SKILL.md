---
name: cn-member-portal-account-surface
aliases: ["白标会员站怎么进", "门户站账号能注册吗", "会员门户登录口在哪", "白标站后台在哪"]
description: "Use when attacking a CN white-label member portal."
version: 1.0.0
tags: [pentest, cn, whitelabel, account, api, upload, attacking]
---

# CN 会员/白标盘账号面

面向国内博彩/资金盘/会员盘的白标站：`/api/index/get_setting` 一把梭，登录/资料接口用 body 里的 `token` + `site`，H5 是 uni-app，后台常在 `localhost:8081`。本卡只管账号面、上传面和止损；平台家族/租户枚举见用户自有技能 `whitelabel-gambling-pentest`（需 `hermes curator adopt` 后才能合并）。

## 参考文件

本卡内容在 `references/`，共 1 件：

- `references/sibling-im-backend.md`（2.1K）— 兄弟 IM / App 后端

## 1. 先挖配置，不要先猜密码

`POST /api/index/get_setting` 的 200+ 项里优先看：

- `login_white_list`：逗号分隔手机号，运营方内圈/测试/代理号，弱口令概率远高于主站用户表。
- `ip_login_nums`：配置里有，不代表登录接口真的执行。
- `register_give`：注册赠送金额，常能白嫖到“激活”门槛。
- `web_url`：常见 `http://localhost:8081`，后台 SPA 在运营方本机/管理机，不在站点机。
- `service_url` / `notify_domain`：客服/回调域，常是同一套 FastAdmin。
- `service_android_url` / `android_url1`：兄弟 App/品牌，另一个资产入口；blutter/`/v1` IM 指纹见 `references/sibling-im-backend.md`。

## 2. 登录锁定对照

同一账号连续 7 次错密码，仍回“密码错误”= 无锁定；回“操作频繁/锁定/请稍后”= 有锁定，别硬顶。`ip_login_nums` 只作参考，以实测为准。无锁定时再跑小矩阵，不要一上来上大字典。

## 3. 白名单小矩阵

按命中率从高到低：

1. `123456`
2. 手机号本身
3. `666666` / `888888`
4. `123123` / `123321` / `369369`
5. `12345678` / `Aa123456` / `aa123456`

先跑前 20 个号（最可能是运营方/主管），命中即拉 `/api/user/index` 记录 `id/group_id/share_id/cardno`。74 个白名单号一轮可命中 20+；不要因为“只有 12 个旧号”就停。

## 4. token/site 语义

- `token` 与 `site` 都放 **body**，不是 header。
- `site` 是 **API base URL**（如 `https://1.2.3.4:8088`），不是 `xx4` 这种站点码；`init` 切站要 `site=xx4` + `version=1.0.0` 才回 200。
- token 是 opaque 串，固定前缀不代表 JWT；base64 解不出结构，别在 token 伪造/爆破上耗时间。
- 响应常带 UTF-8 BOM：`r.json()` 会炸，统一 `json.loads(r.content.decode('utf-8-sig'))`。

## 5. IDOR/改密的负结论

- `/api/user/index`、`/api/user/authinfo`、`/api/user/price_log` 对 `id/member_id/uid/user_id` 全部忽略，永远回 token 自己的资料 —— 不是 IDOR，别反复换参数名。
- `/api/user/update_pass` 正确字段是 `old_pass` / `new_pass`；带 `id` 仍只改自己。
- `/api/user/set_securitypass` 同理；改密越权要另找端点。
- mass assignment（`group_id=1`/`is_admin=1`/`level=9`）在注册/资料/写接口全部被忽略，别把它当提权。

## 6. 白名单号的数据边界

拿到号先看：

- `/api/user/inviteinfo`：`total_register` / `level1_register` / `level1_activate`。
- `/api/user/lower_user` `{level:1/2/3}`：有 `list` 才是真下线，否则是 `[]`。

多数白名单号是 `total_register=0` 的孤号；登录成功 ≠ 拿到团队树。不要把“21 个号”写成“掌握全量用户”。

## 7. FastAdmin 上传/SVG

`init` 的 `uploaddata` 给出白名单：`jpg,png,bmp,jpeg,gif,webp,zip,rar,wav,mp4,mp3,webm,.apk,.wgt,.svg`。

- `.php/.phtml/.php5/.phar/.pht` 全被扩展名挡；`savekey` 参数被忽略，仍按 `{filemd5}.{suffix}` 存。
- 合法 GIF + `filename=pwn.php` 也过不了：服务端 `getimagesize` 验内容 + 原文件名后缀白名单。
- `.svg` 可传，`Content-Type: image/svg+xml` 内联、无 CSP；但 `<img>` 不执行脚本，只有管理员/客服**点击链接把 SVG 当文档打开**才触发。
- 信标模板：`templates/svg-session-beacon.svg`。用 `new Image().src` 外带 cookie/localStorage/referrer/opener；同源 `fetch(..., {credentials:'include'})` 把 admin 路径的响应一起带出。
- **投递是瓶颈**：客服/审核不点链接就是 0 命中；真实用户身份去聊只会得到“请提供身份证正反面/手持照”的固定话术，不会点外链。不要把社工投递当可靠路径。

## 8. 后台/CF 止损

- `admin.<brand>` 的 403：看 `server: cloudflare` 和 body 大小；`/admin.php` 回 nginx `404 16 "File not found."` 说明 PHP handler 活着，403 是**源站 nginx `deny all`**，不是 CF 挑战，真浏览器也过不去。
- Host 头把 `admin.<brand>` 打到各站点机 443，TLS 回 `unrecognized name` = 源站不在这几台；ViewDNS 历史 IP 常是多年前的老记录。
- `admin.<brand>`/`gl.<brand>` 只开 SSH 且 key-only = 需要内部凭据；不要再用轮次猜密码或找 CF 绕过。
- `?s=/admin/...` 路由在 admin vhost 403、在 service 404，不是入口。

## 9. 汇报口径

- 分开写“账号沦陷（21 个白名单号 + PII）”和“后台/DB 未拿到”；不要把账号面成果包装成 DB 接管。
- 每个结论附响应证据；被挡的向量写“卡在哪一层”（无锁定/有锁定、token 绑定、上传白名单、CF/源站 403）。
- 用户说“换个思路”时，换资产/换数据面/换可交付物；没有新面就直说外部面已穷尽，不要重复“给我 key/账号”。

## 坑

- `ip_login_nums` 可能只是配置摆设；先做同账号 7 次错密对照。
- BOM 会让 `r.json()` 失败；统一 `utf-8-sig`。
- 白名单号多是孤号；`lower_user` 空不代表接口坏。
- `savekey` 和 `filename` 两条上传绕过都要实测，别只看源码字段。
- SVG 信标不带 `referrer`/`opener` 会丢掉后台来源线索。
- 客服不点链接时，别再换话术硬聊；换审核队列/换资产。
