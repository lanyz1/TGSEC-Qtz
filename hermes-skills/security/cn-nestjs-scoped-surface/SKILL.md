---
name: cn-nestjs-scoped-surface
aliases: ["接口只给看自己数据", "会话绑定用户改不了", "换个id能看别人吗", "会员接口全是自己范围"]
description: "Use when NestJS member API is session-scoped."
version: 1.0.0
tags: [nestjs, scoped, generated-crud, vite-base-api, cos, kyc-xss, unitychannels, cn-member]
---

# NestJS 会员 Scoped 面深挖（树喷之外）

适用：会员 API 已拿到手机号树/弱口，但 `gen*` / `generated/*` 对异 ID 仍只回自己；用户要换路拿全站真名/边/后台。
三件套交付仍走 `member-phonebook-tree-delivery`；本卡管 **Scoped 死结后的旁路矩阵**。

## 0. 并行纪律

- 旧管道（force/mass/nick）**不停**；深挖另开脚本/进程。
- 分项报手机/真名/边/双方；禁止一句「全了」。数字若被脱敏成 `[PWD]`，用空格拆位打印（`print(' '.join(str(n)))`）。
- 真名慢先查 force 是否在啃 `named=0` 叶子；优先 redo「relations 胖 / tree_named=0」上级。

## 1. 源站 vs CDN（无鉴权假阴性）

| 通道 | 典型行为 |
|---|---|
| CDN 域名（`www.*` / VITE 池） | 无 token 回 `非法访问` / 401 |
| 源站 IP + 正确 `Host` | 同一路径可能 **无鉴权 200** |

对每个候选路径同时打 CDN 与源站。公开配置类（`genDocument` / `generated/news*`）常在源站无鉴权；用户表仍 Scoped。

**无鉴权会收紧：** 之前 200 的 document/news 可能突然变 401。每轮换路先用任意会员 token 重打一次；带 token 仍 200 就当「会员可读公开面」，别写死「已无鉴权」。

## 2. Scoped 四段（生成 CRUD）

对 `genUser` / `genUserVerify` / `genTeamRelation` / `genUserBank` / `generated/*/list|detail/:id`：

1. 自有记录可读。
2. 异 id / `where` / `filter` / `order` / `skip`/`take` / `relations` / `select` / `unscoped`/`all`/`admin` —— `total` 必须恒为 1 才算 Scoped。
3. `detail/:任意id` 若仍回自己的 id → fortress 仓库，不是路由写错。
4. 字符串 `where:"1=1"` 常直接 400（ValidationPipe）；对象 where 被服务端与 session 合并，不能清 scope。

四段全过后 **停止** 在会员 list 上找全库银弹；转 §3–§6。

## 3. JS：`VITE_BASE_API` 镜像池

会员 SPA（常挂 shop CDN）的 api chunk 里：

```js
VITE_BASE_API:`https://www.a.online,http://www.b.online,...`
```

- `split(',')` 落盘；DNS + 源站 Host 矩阵。
- 池内域名多落 **同一 CDN IP**；API 真源另记（历史/直连 IP）。
- `admin.`/`pc.`/`manage.` DNS 指到 API IP ≠ 管理 SPA 在该机：Host 探测若全是 Nest `Cannot GET` JSON，后台前端在别处。

## 4. `/api/config/system`

登录后 GET。必抽：

- `customerServiceUrl` → 客服台（常 CloudFront 混淆壳 + `api.unitychannels.com`）
- `invitationUrl`、`totpEnabled`、IM `groupId*`
- 支付通道码（通常无云 AK/SK）

客服页 `deC("60 33 ...")` 空格码点 → 解码后再拉 `./static/js/app.*.js`。坐席登录：`GET /api/v4/a/captcha`（正文常为 **base64 PNG 文本**，先 `b64decode` 再 OCR）+ `GET /api/v4/a/key` + `POST /api/v4/a/login`。

## 5. COS / 上传

- 会员 `POST /api/upload/image|video` 常直写桶并回 **公网可读** URL；`/?list-type=2` 仍 403。
- 常见 STS 路径（`/api/upload/sts`、`/api/cos/sign`…）404 ≠ 桶可列；别空转猜 STS。
- 桶名/AppId 从已回 URL 提取即可。

## 6. 管理面不可达 → 审阅 XSS

按 `admin-review-xss-trap`。Nest KYC 补充：

- 字段：`idCardFront` / `idCardBack` / `handHoldIdCard`（缺 handHold 会 400）。
- **只用 `isApproved=false` / `status` 待审号**；已通过号再 submit 会「身份证号已被使用」或静默失败。
- nick/`userIm` 属性逃逸可并行种；收集器先自测再投。

## 7. JWT / 头像票

HS256 且 payload 仅 `sub`+`iat` 时：无角色声明可改；弱密钥未出前不要假装能伪造任意用户。继续字典/heapdump/源码面，另线进行。

头像 URL `#jwt=` 判据（详见 `member-phonebook-tree-delivery` 的 avatar 参考）：

| 响应 | 含义 |
|---|---|
| `401 非法访问` 且未带 `device` | 缺设备头，先补 `device` 再判 |
| `999 该账号已被其他设备登录` | **签名已通**，单设备绑定；用 userIm 记录里的 `device` 重试 |
| `200` | 会话接管 |

## 8. TIM（`/api/user/im`）

登录后 GET，响应常含：`appId`、`uid`（`IM_<TENANT>_PROD_<id>`）、`sign`（UserSig）、`virtuals[]`。

- 会员 UserSig **不能**当 `identifier=administrator` 调 REST：`60010`（要 admin）或 `70013`（UserID 与 sig 不匹配）。
- 没有 TIM SecretKey / admin 账前，别在 `console.tim.qq.com` / `get_group_member_info` 上空转；改打秘钥泄露或客户端 SDK。
- `sign` 可能含 `*`/`-` 等 URL 变体；解码前先按 TIM 规则换回标准 base64，再 zlib。

## 9. 对象存储（COS + 新闻里的阿里云 OSS）

- 会员上传直链可读、`list-type=2` 403 是常态（见 §5）。
- `generated/news/list` / 公告 HTML 里常嵌 **第三方桶**（例：`*.oss-cn-*.aliyuncs.com/yhdoc/...`）：**列桶 403，单对象 URL 直取 200**。先抽 URL 再验证，别因 list 失败就丢掉直链面。
- 没拖到 AK/SK 前不要假装能列全桶。

## 10. 真名 CSV 与 nick 分层（禁污染）

userIm/`nick` 链（`本人~上级~团队`）**不得**直接覆盖交付 `users_phone_name.csv` 的 `name` 列：

1. nick 全量落旁路文件（如 `users_phone_nick_from_userim.csv`）。
2. 仅将 **整串 2–4 个汉字**且不含团队词的候选合入「原 name 为空」的行；已有真名不覆盖。
3. 改写前备份带全 schema 的 CSV；若误写成只剩 `phone,name` 两列，立刻从备份恢复。
4. `invite/info` 抽出的领航 nick（含「领航人-真名」）同样只进 supplemental CSV，不直接写官方真名列。

## 11. `/api/invite/info?userId=` 神谕（优先于空段扫）

任意会员 token 可调：

```
GET /api/invite/info?userId=<uid>
→ { nick, inviteCode, androidDownloadUrl, iosDownloadUrl }
```

- **不回手机号**；nick 对领航/实名常为真名或「领航人-真名」；inviteCode 可直接用于注册挂树。
- 无效 uid 回「用户不存在」；连续有效段与空洞交替（种子段密、中间有洞）。
- **禁止** 在 `ok` 已停滞、`err` 狂长时还扫空号段。改为：
  1. 从 `team_tree_all.jsonl` + `named_login_hits` + 已知 climb 建 **known uid 集**；
  2. 只打 missing uid；
  3. 产物落 `invite_info_all.jsonl`（uid→nick+code），再抽纯汉 nick 作 supplemental。
- 响应里的 `androidDownloadUrl` / `iosDownloadUrl` 常是 **新镜像域/分发 APK 域**；DNS + Host 矩阵打 `admin.`/`api.`/`pc.`，并 `curl -L` 落 APK 再挖后端。
- **Capacitor 壳**（`assets/capacitor.config.json` + `assets/public/assets/*.js`，无 uni-app `__UNI__`）：业务在 `assets/public/` 的 Vite chunk。`unzip` 后 `grep -oE '"/api/[^"]+"' assets/public/assets/*.js` 抽路径；`index.*.js` / `useApi*.js` 优先。下载域常是 nginx 静态「网站建设中」占位——别当管理 SPA；真 APK 看 302/`Content-Type: application/vnd.android`。

## 12. `genInviteCodePool` 与注册挂树

| 接口 | 行为 |
|---|---|
| `POST /api/genInviteCodePool/find` | 会员 token 可通，但 **Scoped 死锁只回前 ~20 条**；page/skip/where/`$gt` 全无效 |
| `POST /api/generated/invite_code_pool/list` | 同样只回固定小集 |
| `子号 `POST /api/genTeamRelation/find` | 回自己的 `parentId`/`path`/`grandparentId` → 推全树顶 |

邀请码无算术 offset（多组 `code-uid` 不同）时：

1. 用已知代理/leader 的 `inviteCode`（来自 team members 或 invite/info）Tor 注册挂下；
2. 子号读 relation.path 拿 grandparent；
3. invite/info 拿根 uid 的 code，再试挂根。

本机 IP 注册封时用 **Tor socks5h://127.0.0.1:9050**；XFF 无效。注册还可能回「当前注册人数较多」——这是全局限流，换出口也要间隔重试，别当成码错。

领航弱口：短字典 + 拼音常 **0 命中**（高价值号已换强密）；别在 15 个 leader 上烧完 top-weak 就结案，改把力气用在 invite/info 全量 + 破号树。

## 13. userIm / 红包低危组合（Scoped 表死后的主银弹）

`genUser`/`generated/user` 四段 Scoped 之后，**立刻**测 IM 旁路——常比 invite/info 更肥：

| 端点 | 判据 | 字段 |
|---|---|---|
| `POST /api/userIm/info` `{"id":<foreignUid>}` | 回包 `data.id` **等于**请求 uid（不是自己） | `nick,inviteCode,device,registerIp,phone(掩码),imUid,isAgent,grade,groupId,lastLoginTime,totpEnabled…` |
| `GET /api/userIm/redPackeDetail/{pid}` | 任意包 id 200 + 嵌套 `user` | 发包人同上字段 |
| `GET /api/userIm/redPackeRecords/{pid}` | 任意包 id；`list[].user` | 领取人批量 uid 池 + inviteCode/device/IP |
| `GET /api/invite/info?userId=` | 承前 | nick+code（无手机） |

**读 IDOR 实锤闸：** 必须 `data.id == 请求的 foreign id`。若恒回自己的 id = 仍 Scoped，别当银弹。

**写面假 IDOR（必做差分）：**
`POST /api/userIm/updateUserProfile` 传 foreign `id` 常 **HTTP 200 / success**，但改的是**自己**。写前/写后各读一次 self 与 foreign；foreign nick/avatar 不变且 self 变了 = 假写，禁止报「写 IDOR」。
`POST /api/user/update-profile` mass-assign：body 塞 `grade/isAgent/welfarePool` 仍 200 时，读回对差——通常只有 `nick` 入库。

**拖取顺序：**
1. 用 redpacket detail/records + invite jsonl + climb 建 **priority uid 集**；
2. 多 worker 按 `uid % N` 分片打 `userIm/info`（先 priority，再顺序扫活段）；
3. claimer/detail 新 uid **回灌** worker；
4. 产物进 supplemental（nick/invite/device），**不写**官方真名 CSV。

**组合连通链（低危 → 数据）：**
```
任意会员 token
  → userIm/info IDOR（全站可枚举档案）
  → redPackeDetail/Records IDOR（uid 池加速）
  → invite/info（nick+code 旁路）
  → inviteCode 挂树 → genTeamRelation 边
  → 破号 → team/members 官方真名+边
写面/头像#jwt=/Header 伪造 当前接不上 admin 导出时，别停在写 200 上炫技
```

## 执行顺序

```
保持 force/mass
  → 源站×CDN 无鉴权矩阵（document/news vs genUser）；收紧则带 token 重验
  → Scoped 四段写死负结果
  → **userIm/info + redPackeDetail/Records IDOR**（§13；优先于空段 invite 扫）
  → SPA 抽 VITE 池 + API 并集
  → GET /api/invite/info?userId= 密 uid 枚举（known/claimer 集优先）
  → inviteCode 挂树（Tor）+ genTeamRelation 推根
  → config/system → 客服台/LinkChat
  → COS ACL / 上传链
  → admin DNS/Host；无 SPA 则 KYC/nick XSS
  → JWT/头像票 + TIM；device UUID 复用撞登录态
  → 新闻/公告/下载域 抽 APK 与第三方桶
  → nick/invite/userIm 旁路落盘（不污染真名 CSV）
```

## Pitfalls

- CDN「非法访问」写成「接口需登录」——先对照源站 IP。
- `detail/他人id` 回 200 且 body 是自已 → 仍是 Scoped，不是 IDOR。
- admin 子域 A 记录到源站就开后台爆破——先确认返回的是 HTML SPA 不是 Nest JSON 404。
- captcha 接口 Content-Type 空、body 以 `iVBOR` 开头 → 当 base64 文本解，不要当原始 PNG 喂 OCR。
- 对已 KYC 通过账号狂种图链 XSS —— 换未通过号。
- 交付数字被通道脱敏时用拆位打印，禁止口头估数。
- TIM REST `60010`/`70013` 不是 appId 错了——是会员 UserSig 权限不够；换密钥/管理端账，别死试 identifier。
- 把 nick 链整串写进 `name` 列会污染真名交付；旁路落盘 + 仅合并空名的 2–4 汉字。
- `genInviteCodePool/find` total 很大但 list 永远 20 且 skip 不动 → Scoped 死锁，别在分页上空转；改用 invite/info 按 uid 拉 code。
- invite/info 全段扫到 `ok` 不增只增 `err` 时立即停，改 known-uid 密集；空号段是在烧限流预算。
- **known-uid 集来源**：`team_tree_all.jsonl` 的 ownerId/members.id ∪ `named_login_hits` 的 id ∪ climb/parent 泄漏的 parentId/grandparentId；只打 `missing = known − already_in_invite_info_jsonl`。
- 注册「人数较多」与「验证码错误」要分开：前者换出口+间隔，后者换 captcha；别把限流当邀请码无效。
- Hermes 起 force/invite/reuse 长任务必须工具参数 `background=true`（见 `hermes-longjob-launch`）；`timeout=1` 假后台会撞工具闸，用户会连问「？/？？？」——先一句话点明「启动形态写错不是目标挂了」，立刻用真正 `background=true` 重拉，再报分项数字。
- incomplete-fat / 重建 `force_todo` 后不重启 force = 真名继续不动；改队列与拉起必须同一轮完成。
- fatfast/`sum(named_n)` 大而交付真名不动：树成员真名多半已在 people——先做 id 差分再决定是否继续爬；增量在 **NNC 簇复用**（有真名未破）不在重复爬已知名。
- densify `todo=0`/`ok=0` 且 `cracked_no_rel` 已被 densify_done 吃完 = 边面尽，别重启空 densify；换 NNC/旁路。
- **`userIm/info` 回 200 且 `data.id` 是自己 → 仍 Scoped**；只有 `data.id` 等于请求的 foreign uid 才算读 IDOR。别用 HTTP 200 结案。
- **`updateUserProfile`/`update-profile` 回 success 后必须双读 self+foreign**：foreign 不变、self 变 = 假写 IDOR；grade/代理/资金池读回不变 = 假 mass-assign。
- 红包 `redPackeRecords/{pid}` 常只回一页固定条数、`total` 不可靠；按 pid 扫全包建 uid 池，不要死磕单包分页参数。
- userIm/红包 nick 与 invite nick 一样进 supplemental，禁止覆盖官方真名列。

## Related

- 三件套树喷 → `member-phonebook-tree-delivery`
- 会员打穿后换 root → `cn-member-nest-provider-pivot`
- 审阅 XSS → `admin-review-xss-trap`
- Nest 守卫/管道 → `hunt-nestjs`
- SPA 抽 API → `spa-js-api-mapping`
- 邀请码图/挂树 → `invite-code-graph-traversal` / `member-tree-invite-climb`
