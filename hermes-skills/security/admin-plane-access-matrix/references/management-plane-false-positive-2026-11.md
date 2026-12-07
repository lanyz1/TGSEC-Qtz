# 管理面「假 true」样本 — 2026-11（infinite-compute-grid / asdapp 案）

目的：把「登录成功」当成「管理面打穿」是这一案最大的误判来源。以下全是实测回包。

## 1. 登录 true、数据 false（FB / RuoYi-Vue-Plus 4.8.2）

| 账号 | 登录 | 权限数 | user/list | kyc/list | user/export |
|---|---|---|---|---|---|
| fb001 | 200 | 93 | total=2 | total=0 | 403（无 export 权） |
| zhangsan | 200 | 114 | total=1 | total=1（`testuser/1111111`，自造测试） | 200，XLSX 但 `sharedStrings=0` |
| lisi | 200 | 114 | — | total=0 | 200，XLSX 但 `sharedStrings=0` |

判读：
- `dataScope` 把行数裁到 0~2，菜单和权限都在，**数据是空的**。
- 判断导出是否为空，看 XLSX 里 `xl/sharedStrings.xml` 的字符串条数，别看文件大小（空模板也有几十 KB）。
- fb001 的 93 条权限全是 `facebook:*` 数据操作 + `system:oss:list/upload/download`，**没有任何 `system:user` / `tool:gen` / `monitor`**，所以在 RuoYi 里升不上去。

## 2. 令牌族报错语义（NestJS 双令牌）

| 令牌 | 算法/载荷 | 打错端点时的回包 | 含义 |
|---|---|---|---|
| 代理 token | HS256，`{sub, iat, type:"user", exp}` | `401 invalid signature` | 结构对、密钥不对 |
| 客户 token | HS512，`{sub, iat, type:"customer", exp}` | `401 invalid algorithm` | 令牌族不对 |

- 权限不在 JWT 里，`sub` 是 Mongo ObjectId，服务端查库 —— 所以伪造令牌 = 需要密钥 + 目标账号 `_id`。
- 试过 RuoYi 默认 `abcdefghijklmnopqrstuvwxyz`（不在 rockyou 里）→ `invalid signature`，证明两套系统密钥不共用。
- alg:none / 空签名 / 换钥签名 → 全 401；客户面验签（EIP-712 风格 challenge+signature）也是硬的，假签名回 `Wallet signature mismatch`。

## 3. nginx 边界拦截（早停，别烧时间）

- query 含 `[` / `{`（`key[$ne]=x`、`key[$regex]=.*`）→ **403**，NoSQL 注入走 query 这条路在边缘就死了。
- 路径穿越：`/api/../.env`、`%2e%2e`、`..%2f`、`%252e%252e`、`..%5c`、`/static../`、`/api/static/../` → **403**；带 `..%2f` 的 → **400**。18 种变体全灭。
- 结论：应用层就算有洞，也先被 vhost 级规则挡；换面，不要在穿越变体上循环。

## 4. 同机 vhost 探测（一个 IP 三套应用）

`api.asdapp.vip`、`minio2.piposocial.com` 同解析到一台 AWS 机；对该 IP 发 `Host: localhost` 直接吐出 **Face-Book后台管理** 前端（13918B 的 RuoYi 壳）——证明 mev / FB / MinIO 在同一台。

- 一台机器三套应用时，**任意一个文件读**都等于拿到 mev 的 `.env`（ENCRYPTION_KEY）。
- 但三套读面要分别验：mev 被 nginx 挡穿越；FB 写口全 403、actuator 只开 health；MinIO admin API 没有文件系统原语。
- 端口面：该机只开 22/80/443；Node inspector 9229、pm2 web 9615、5858、18080 全关。

## 5. 未鉴权端点发现（可复用）

- mev：把 SPA bundle 里的 `url:"/xxx"` 全抽出来，不带 token 逐条 GET+POST，过滤 401/403/404 → 只剩 `/api/settings/key?key=`。
- `/settings/key` 读一条 settings 记录，**无鉴权**；键名得自己猜。用 bundle 里 i18n/camelCase 词做 967 个候选跑完，只命中 `InvitationDomain`（值 `https://usdc.sundapp.vip`）——说明密钥不在 settings 表，是后端 env。
- RuoYi：`GET /prod-api/v3/api-docs` 未授权可得全路由；对 111 个 GET 全跑一遍，捞到 `system/user/getSysUser`(369)、`getCustomers`(303)、`tip/list`(1395)、`menu/treeselect`、`dict/type/optionselect`、`oss/config/list`。

## 6. MinIO 持久化样本

- 根 `minioadmin` 被删 → `InvalidAccessKeyId: The Access Key Id you provided does not exist`。
- 自建 `consoleAdmin` 号仍能 `list_buckets`（14 桶）→ **控制面靠自建号**。
- 桶内容定性要看实际文件，不要按目录名猜：`kyc/` 目录下的图抽样是宣传海报，不是证件。
