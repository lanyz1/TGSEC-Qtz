# IM 运营账号枚举 + 收银网关测绘（实战摘录）

配套 SKILL.md §2c3 / §2c4。全部取自一次资金盘家族实战（品牌站 FastAdmin + 独立 IM 子站 + 轮换支付网关）。

## A. `api_v2.php?route=` 型 IM 的行为矩阵

基址 `https://<host>`，JWT HS256（~713h）。注册走 `auth/register-captcha`（算术题，`expires_in 300`）
+ 提交 `{phone, password, display_name, captcha_token, captcha_answer}`，**无短信无邀请码** ⇒ 自注册永远可用，
是拿到「可搜索会话」的最便宜入口。

| route | 行为 / 判读 |
|---|---|
| `contacts/search` POST `{query}` | 全库按手机号或 uuid 可搜；返回昵称＋**打码**手机＋`can_create_group`＋头像。`match_type` 恒为 `uuid`，**昵称搜不到**（`query` 被当 uuid 解析）⇒ 只能按号码枚举 |
| `contacts/qr/resolve` | 返回完整资料，手机号仍打码；自己 →「不能添加自己」；裸 uuid →「不是有效的好友二维码」。**与 search 共用同一 IP 限流**——不要以为换接口就换了计数器 |
| `contacts/request` | 回 `success:true` 但仍需对方接受才进通讯录 ⇒ 绕不开打码 |
| `profile/details` | 最有料：`last_login_ip` / `created_at` / `gender` / `region` / `birthday` / `status` / `ban_until` / `mute_until` / `uuid` / `short_code`。**`user_id`/`uid`/`id`/`target_id`/`peer_id` 全被忽略，只回自己** |
| `profile/password` | 必须原密码正确；带 `user_id:1` 依旧回「原密码不正确」⇒ 无越权重置 |
| `system-settings` | 403「没有系统设置权限」 |
| `rtc/config` | `ice_servers: []`，无 TURN 凭据可偷 |
| `messages/upload` | 白名单 `png/jpg/gif/webp` + `mp4`。图片做解码/`getimagesize` 校验（假头 →「图片文件无效」），**mp4 完全不校验内容**（52 字节假 mp4 也 200）。图片会生成 `_thumb.jpg` ⇒ 后端跑 ImageMagick/Pillow，`.webp` 是唯一还开着的理论 RCE 面（CVE-2023-4863 需真 PoC） |
| `groups/*` | 只回自己加入的群；`groups/join` 无 oracle（任何 id 都回「群组不存在」）；**没有 `groups/search`**；`groups/license` 的 `used=` 能读出全站群总数（如 165/166） |
| `messages/broadcast`、`conversations`、`reports/mine`、`notifications/pending` | 新号全空 / 需权限 |

限流：IP 级令牌桶，搜索 ~4.4 req/s，约 590 次/token 后全 429。没有可用代理池就按整晚预算估枚举量。

## B. FastAdmin 前台（`/api/*`）判读纠错

- `Config.moduleurl` **只用于设 cookie 的 `path`**，与后台入口地址无关 ⇒ 别拿它去推随机 admin 路径（围绕它的扫描是白跑）。
- `/api/sms/send` 回「请在后台插件管理安装短信验证插件」⇒ **短信插件没装，所有依赖短信验证码的路线一次性作废**。三秒判死，不要逐个 endpoint 去试。
- `/api/payment/*` 对**不存在的 action 也返回 401**（「请登录后操作」）⇒ auth 在 `beforeAction`，早于 action 解析。推论：这个前缀的 401 不能用来判断哪些 action 存在，**支付回调也不在这里**；`/addons/*` 全 404（插件路由禁用）同样排除。
- `/api/common/init` 必须带 `?version=<x.y.z>`，否则「未知参数」。返回只有 `uploaddata`/`versiondata`，不含支付密钥。
- 会话模型：登录响应 `data` 只有 `userinfo`，**不发 token**；cookie `icbcuid`（明文 uid）+ `icbctoken`（UUID）。实测篡改 `icbcuid=1` 无效 ⇒ **uid 是误导项，服务端只认 token**。
- `/api/user/resetpwd`：未登录 401；错误驱动出参数名 `oldpassword`/`newpassword`/`renewpassword`（6–20 位）；传 `id`/`uid` 被忽略，**只改自己**；`forget`/`findpwd`/`reset` 登录后 404，是空壳 action。
- 上传：扩展名白名单 + `getimagesize()` 内容校验，`.php.jpg` 最终扩展仍是 `.jpg` ⇒ 不解析。
- `myTeamList`：**POST**，`{level:1..5}`，按 `last_page` 翻页，`per_page` 硬编码 20；`level`/`page` 严格整型转换（`SLEEP(3)` 无延迟 ⇒ 无注入）；返回含 `card_no`/`fullname` 明文，但只有自己那条线。

## C. 收银双栈取值

- Rails 侧订单页 82,982B，带 New Relic；`x-req-id` 里的 `PS-LAX` 判落地机房。
- 订单号样本：`2026110807294014151681733` = `2026`+`1108`+`072940`+`14151681733`。
- `order_id` 32 hex 与订单号的 md5（裸拼、前后加盐共 5 种）**全不匹配**。
- 不存在/已过期 order：`/cashier/order/<id>` → 302 到 `baidu.com`；有效期内真订单 → 200 收银台。
- `queryStatus` 返回 `{"code":200,"data":1}`，1=待支付（2 成功 / 3-4 超时）。
