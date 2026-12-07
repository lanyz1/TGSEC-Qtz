# 舰队自建 IM：WuKongIM / 唐僧道道（TangSengDaoDao）实测链

> 2026-11 资金盘集群附带的自建 IM。Go 服务端 + Dart 客户端，国内白标 App 复现率很高。
> 本文件只记白标侦察视角需要的东西；IM 专属家族卡由 `chinese-private-im` / `im-chat-platform-pentest` 持有（二者 user-owned，需 adopt 才能写）。

## 1. 指纹

- APK `libapp.so` strings：`hexinda`、`hxdsdk`、`/v1/user_api`、`/v1/msg_api`、`/v1/group_api`、`/v1/wallet_api`。
- applicationId 常是随机三字母组合（实测 `com.mcuxyye.kjykhlz`）——不靠包名认，靠上面的 strings。
- **先分栈**：OpenIM = `/api/auth/user_token` + `/msg/search_msg`；WKIM = `/v1/*`。两套链完全不通用。

## 2. 节点与部署

- IM 节点：`<ip>:5100` TCP（长连接）、`:5200` WS；实测 AWS 新加坡。
- HTTP API 单独 443 + nginx；`api.<brand>` 常解析失败 → 回落裸 IP 直连。
- nginx 前置时 `/v1/*` 可能被 Basic Auth 或 `limit_req` 包裹：无 token 回的是 **nginx 401 HTML**（不是应用 JSON）；并发 12 就 **429**。

## 3. 匿名 / 弱鉴权面（实测过）

| 方法 | 路径 | 鉴权 | 实测 |
|---|---|---|---|
| GET | `/v1/common/appconfig` | 无 | 整套配置：`register_mode`、`phone_search_off`、`register_captcha_on`、`rsa_public_key` |
| POST | `/v1/user/register` | 无 | 直发 token |
| POST | `/v1/user/login` | 无 | 用户名/手机号 + 密码 |
| GET | `/v1/users/<32hex>` | 无 | 直出完整档案 |
| GET | `/v1/user/search?keyword=` | 源码匿名组，部署常加 nginx Basic Auth | 带任一普通用户 token → 200 |
| POST | `/v1/message/send` | 只校验 body 内 `token` | 拿得他人 token 即可以其名义代发 |
| GET | `/v1/group/list` | 需 token | 我的群 |

响应形状：

```jsonc
// GET /v1/users/<32hex>
{"uid":"<32hex>","name":"superAdmin","username":"","sex":0,
 "short_no":"","status":1,"follow":1,"receipt":1,"be_deleted":0}

// GET /v1/user/search?keyword=<short_no|username>
{"exist":1,"data":{"uid":"<32hex>","name":"...","vercode":"..."}}
// 匹配不到
{"exist":0}
```

## 4. 判死项（别重复踩）

- **短号枚举**：`short_no` 随机，不是自增。88 个数字候选只命中 1 个系统账号。
- **uid ≠ 手机号**：uid 是 32 位 hex；传手机号/用户名一律「获取用户详情失败」。
- **IM 用户 ≠ 平台用户**：两套账号库分离。平台已注册手机号在 IM `search` 里 `exist:0`。想靠 IM 拉平台全量用户，前提是已有平台手机号清单。
- **superAdmin 登录**：有尝试计数（「用户名或密码错误！还剩3次尝试机会」），用完就锁。

## 5. 往上走

- `group/list` → 群号 → `/v1/groups/<group_no>/members` → 批量 uid → 逐个 `/v1/users/<uid>`（IM 侧唯一现实的批量路径）。
- `/v1/message/send` 无鉴权代发 = 可向任意 uid 推钓鱼文案。
- 后台管理端登录口错误回显带剩余次数 → 「该管理员是否存在」的 oracle。
