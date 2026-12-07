# root 之后：一台机上的多套栈（主站 + IM SaaS）

来源：2026-11 LIVEHUB/知聊案例。同一台轻量服务器上同时跑业务主站（PHP）+ 自研 IM SaaS（Node），两套各带自己的数据库和 `.env`。只 dump 主站会漏掉一半资产。

## 一、怎么发现「还有第二套」

```bash
find / -maxdepth 3 -name '.env*' 2>/dev/null      # 主站 .env 之外常另有 /www/*server*/.env.single
ss -lntp | grep -E 'node|8080'                    # Node 服务不占 80/443，靠反代
ls -d /www/*server* /www/*im* 2>/dev/null
```

关键：**DB 用户权限是隔离的**。主站 `.env` 给的 `DB_USER=live` 读不到 `im` 库（`Access denied`），只有 root 才能跨库 dump。别把「主账号读不到」误判成「库不存在」。

## 二、IM 这一套（`<vendor>-server`，本例 `dreamim-server`）

- 目录 `/www/imserver-<brand>/`，`src/index.js` 入口，包名写在 `package.json`。
- `.env.single` 里全是明文：`DB_USER`、`DB_PASSWORD`、`<VENDOR>_SECRET`（= AppKey）、`SUPER_ADMIN_PASSWORD`（**32 位 MD5 串，该串本身就是登录口令**，不是哈希）。
- `accounts` 表口令**明文**，含 `super_admin` 与各租户管理员。
- `apps` / `orgs` 表直接列出客户 App（本例：社交主 App、游戏版、体育博彩盘、试用组织）→ 一个 IM 库背后是一批灰产 App。

### API 面

| 项 | 值 |
|---|---|
| 登录 | `POST /api/login {userId, password}`，直查平台账号表 |
| 手机通道 | `/api/auth/login-phone`、`/api/auth/register-phone`、`/api/auth/phone-code` |
| 认证头 | `Authorization: Bearer <userSig>` |
| 数据面 | `/api/users`、`/api/messages`、`/api/groups`、`/api/apps`、`/api/orgs`、`/api/sensitive/words` |
| 平台面 | `/api/platform/{merchants,orders,topup,pay-channels}`、`/api/statistics` |

三个判据：

1. **`super_admin` 不带 `orgId` = 全量**。越权来自默认值，不是改参数。
2. **`DEPLOY_MODE=single` 只关 `/api/platform/*`**，租户级与 `/api/users` 仍全开。平台级 404 不等于整套死。
3. **`/api/auth/register-phone` 等于自助开商户**：自动建 org + app + 体验额度池。

## 三、公网入口常是假的

`im.<domain>` 可能 DNS 不解析或 nginx 只 serve 静态（405）。真服务在机内 `127.0.0.1:8080`，用云 API/TAT 在机内 curl。同理后台 SPA 的 `/api` 也要区分「静态壳」和「真接口」。

## 四、内存 store 比库新

本例 MySQL `users` 82 行，`/api/users` 回 191 行（有实时注册）。IM 服务把注册写进了内存/独立存储。**两边都拉，按 `createdAt` 合并去重**，只信库会漏掉最近一批用户。

## 五、对齐主站用户表

IM 用户 id（`u31`、`u45`）与业务库 `lh_users` 主键一一对应时，说明 IM 是内嵌聊天层、不是独立客户平台——**先做这个对齐再决定要不要把它当新主线**。本例：191 IM 用户 = 183 直播用户 + 少量测试号。

## 六、前置入侵者

`users` 表按创建时间排序会暴露别人的痕迹（本例 `pentest9901` / `admin2` / `super_admin` 同一小时内注册）。发现后：比对后台日志 IP、检查非本人创建的管理员号、避免在对方正在操作的账号上做写操作。
