# 案例：三北系资金盘（2026-10）— 服务端遮罩与角色门

目标栈：`202631.cc` 落地页 → H5 租户 `sanbeijd.com` / API `sanbeiapi.ywhbet.cn`（Go，参数校验用 proto 风格错误）→ 同机 17 个租户端口 → 代理后台 `daili.sanbeijd.com`（UmiJS + DH 加密登录）。

## 1. 数据面（BOLA）

`GET /v1/tree-action-friend-detail?friendUserId=N` 无归属校验，uid 连续可枚举。48 线程 67 req/s，120,000 个 uid 跑完 1,818s，`ok=120000 miss=0`；真实用户 80,318（uid 1–107,270），字段：`username`（3+4+4 打码）、`realname`（姓+*）、`level/levelName`、`carbonSinkTotal`、`isCertified`、`isMaintenance`、`treeList`。

同一 uid 换 `page`/`level` 参数无效 —— 该端点只认 `friendUserId`。

## 2. 遮罩定案

- 本人 `/v1/user`：`username=139****2028` 与 `showUsername=13973002028` 同响应并存。
- 他人 friend-detail：只有遮罩版键，无 `showUsername`/`mobile`。
- JWT 载荷：`{"iss":"13973002028","username":"13973002028","userId":107267,"uType":1,"platform":"web"}`，`alg=RS256`。

## 3. 已试矩阵（全部无果）

| 动作 | 结果 |
|---|---|
| daili `/v1/user-detail`、`/v1/user-identity` 带玩家 JWT | `401 INVALID_TOKEN`；该服务认 `Authorization: <裸token>` |
| 头名穷举 Bearer / raw / X-Token / X-Access-Token / Cookie | 全 401；空则 `Token cannot be empty`，认了但不过则 `Couldn't handle this token` |
| `alg:none` 伪造 `userId:1,uType:2` | 401 |
| 注册 body 塞 `type:2,uType:2,isAgent:true,teamLevel:5,roleId:1` | 回读 `/v1/user` 仍 `type:1,teamLevel:1`（新号 uid 107294 验证） |
| 17 个租户端口逐个登录 | 仅 37416 认；其余「账号不存在」 |
| 10 组 header/query 伪装 agent 读 friend-detail | 仍 `166****6666` |
| 135 条 `/v1/*` × `userId/friendUserId/id/uid` 全扫 + `1[3-9]\d{9}` 正则 | 除本人号零明文 |
| 打包后台 `/api/admin/*` 16 弱口令（ddddocr 过验证码） | captcha GET 通、login POST 回 `403` HTML「网站防火墙」= WAF 拦包，**不是 captcha fail**（别把它当口令错继续调验证码） |
| `friendUserId=1'` 注入 | `400 parsing field "friendUserId": strconv.ParseInt` ⇒ Go 强类型，无注入面，立刻停 |
| `/debug/pprof`、`/debug/vars`、`/metrics`、`/swagger`、`/openapi.json`、`/.git/config` | 全 404 |
| 对象存储列目录：七牛 `s3tupian`、S3 `s3rrwwaee2`、`sanbeicdkxz` | 全 AccessDenied，不可列 |
| SSH 22 弱口令 | 第 4 次起 `Connection refused`（fail2ban），停 |
| 转账/充值神谕 | `TRANSFER_SWITCH_ERROR 功能暂时关闭中`、`RECHARGE_CLOSE_ERROR 该充值方式已关闭` |

## 4. 注册/登录工艺（同栈可复用）

- 响应信封：`data` 是**两层 base64，各带 13 字符前缀** → `json.loads(b64d(b64d(e)[13:])[13:])`。
- 密码：`#PWD_BROWSER:<ns>:<b64(iv+AES-CBC(pad(pwd)))>`，key 在 H5 bundle（本例 `j7NjOxTTWFzoEu0I`）。
- **`confirmPassword` 必须复用同一段密文**（同 IV），各算一次会判「两次密码输入不一致」。
- 登录带 `callingCodeId:1`；注册带 `inviteCode`+`uuid`+4 位码；`/v1/captcha` 返回 `{uuid, base64}`，码一次性，失败重取。
- **邀请码字段**：H5 bundle 里只出现 `invitationCode`，但实测 `inviteCode` 能绑（3 个号 `parentId` 全落到发码账号）。`invitationCode` 传 689632 未绑 —— 变量是**该码在本租户无效**，不是键名。绑定失败平台**不报错**，必须回读 `/v1/user` 的 `parentRealname`/`inviteCode` 与 `/v1/user-team` 自证；对外宣传页的码 ≠ 代理后台发的码。
- **注册即神谕**：已注册号 → `400 账号已存在`；新号 → `200` + token。1–3 req/s（ddddocr 过码），单点定向可用、批量不可用。
- **IP 限速**：同出口约 3 个号后 `400 IP已被限制注册`，换 WARP 出口可续。

## 5. 结论口径

玩家 API 天花板 = 80,318 行「前3+后4+等级+持树+碳汇+实名状态」。全量明文在代理/员工接口（`daili` 的 `/v1/user-detail`、`/v1/user-identity`），需代理角色；代理后台无自助注册路由（umi 路由表全量枚举确认 ⇒ 代理号只能来自运营方/客服线）。

**运营方总控 `saasapi.ougmttx.cn` 是 EdgeOne 567 + IP 白名单，不是地区墙**：香港直连、WARP 出口（104.28.x）、美国 fetcher（`r.jina.ai`）三个 vantage 全 567 ⇒ 换出口无用，只剩源站或角色两条。同族对比能一眼定性：同一对 EdgeOne 边缘 IP 上 `sanbeiapi.ywhbet.cn` 回 200、所有 `*.ougmttx.cn` 回 567 ⇒ 规则按域、不按 IP 或地区。

源站试法：`curl http://<ip>/ -H "Host: saasapi.ougmttx.cn"` 若回 `302 https://dnspod.qcloud.com/static/webblock.html?d=<domain>`，那是腾讯云域名拦截页 ⇒ 该 host 不是这域名的源站（本例 139.199.15.92 如此）。`https://api.hackertarget.com/hostsearch/?q=<domain>` 一把拉全子域（本例 28 条），能挑出唯一非 CDN 主机（`kfals.ougmttx.cn → 47.246.23.209`）。

旁注：同机 37453 端口是**另一家更老的盘**（儲值/提現/`s3blobimage`、独立库），同主机混多栈时先按 `/v1/setting` 响应形状分栈（加密信封 vs 裸 JSON），别默认一个库。
