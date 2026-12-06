---
name: cn-vue-im-admin-gate
aliases: ["管理后台有锁屏码", "IM管理端卡解锁", "vue后台加锁码怎么绕", "管理端登录要解锁码"]
description: "Use when CN Vue IM admin has lock codes + OpenIM."
version: 1.0.0
tags: [pentest, im, openim, admin, vue, lockout, zhikang]
---

# 国产 Vue IM 管理后台闸门

触发：标题「IM后台管理系统」、`/admin/auth/login`、`baseURL=/admin`、wallet/withdraw/realname、OpenIM 同运营。

## 登录面

```http
POST /admin/auth/login
{"username","password","googleCode","smsCode"}
```

| code | 含义 | 动作 |
|---|---|---|
| 10002 | 账密错 | 换密/用户 |
| 10009 | IP 频控 | 换出口 |
| 10010 | 账号锁 ~30min | **停该用户**；cron 冷却后再单发 |
| 10014 | IP 白名单（同族 ops 面板） | 大陆住宅 |

- SMS 可关（「后台短信验证未开启」）→ 不是 2FA 墙。
- Google 字段在；错密先 10002，别把「没到 4001」当无 2FA 结论。

## 出口

dmdaili 一批短命：`need1.dmdaili.com:7771`。**探白名单 + 试密必须同一 Session**（粘 IP）；并发打同一 `admin` = 自我续锁（见 `attack-surface-rotation` §0）。

### 粘 Session 喷密纪律（2026-11 实测）

1. 一批代理里先用**假用户**探通（code≠10009/10014），再**同一 Session** 对该 IP 打真实用户名。
2. **每个用户名独立 10010**：`admin` 刚解锁立刻连打 3 次错密 = 立刻再锁；`ops/imAdmin/kefu/manager/...` 也会各自进 10010。
3. 冷却窗内：**停该用户**；挂 one-shot cron（`in Nm`）单发，**禁**并发多用户同出口刷。
4. 锁返回文案带剩余秒数（`请 N 秒后再试`）——用它排 cron，别瞎猜 30min。

## OpenIM 兄弟面

1. APK/`libapp.so` + **DNS TXT base64** → `im.*` / 客服域清单。
2. secret 字典**必含短串 `openIM123`**；只试 `openIM123456` 会 `1002 secret invalid`（漏教程默认）。
3. `/chat/account/login` 强制滑块时：先 GET 根路径。**16B gateway stub / 无 H5** = 无处 Playwright，别空排自动化；改打自研 admin 或 `get_admin_token`。

进后台优先：`/im/user/page`、`/wallet/*`、`/withdraw/*`、`/realname`、邀请码、登录日志 export；`unique == total`。

战例：`references/zhikangtiangong-im-admin.md`。交叉：`openim-chat-stack-pentest`、`chinese-private-im`。
