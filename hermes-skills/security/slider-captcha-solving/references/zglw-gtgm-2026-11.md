# 国投六网 / 国梦（zglw 族）2026-11 实战记录

目标族：
- 后台 `https://gtadminops.zglw-ops.top`（18.167.60.125，AWS ap-east-1，**全端口只有 80/443**，65533 filtered）
- 会员后端（国投六网/中国六网）：`webh5.rzcoz.com`、`gis20x.zglw-ops.top`、`webdom.rzcoz.com`（EdgeOne），签名协议原生可通；`guomeng.zglw-ops.top`（国梦）走 Cloudflare 且有地理门（`20021 当前网络暂不可访问`，需大陆出口）
- 客服 IM：`glwkf.rzcoz.com`（自建 SaaS，visitor appKey 在 `/c/<id>` 302 的 location 里）
- COS：`gmxoskw.kkyfl.com`、`gtgm0906-1394740319`（`gtgmstatic` / `gtgmtong.kkyfl.com`）——均匿名列表/写入 403，仅已知 key 可读

## 后台登录口（`POST /admin/auth/login`，JSON `{username,password,googleCode?}`）

| 输入 | 返回 | 判读 |
|---|---|---|
| `admin` / `Admin` / `ADMIN` / `admin ` / `admin\t` | `10014 当前 IP（<真实出口IP>）不在后台访问白名单内` | 账号存在 + 绑了 IP 白名单；**按 DB 行读，不按字符串匹配** |
| `root` / `kefu` / `finance` / `ops` / `manager` | `10002 用户名或密码错误` | 账号存在（连打 4–5 发后翻 `430 账号已被临时锁定`），**无白名单门** |
| 随机名 / `gtadmin` / `service` / `audit` / `boss` / `zongbu` / `risk` / `demo` / `operator` / `support` / `caiwu` | `10002`，且**永不锁** | 账号不存在 |
| 任意账号错密 4–5 发 | `430 账号已被临时锁定，请于N分钟后重试` | **账号级**锁，换出口无效 |
| 同 IP 连续失败 / 被拉黑 | `430 当前IP已被临时锁定` / `当前IP已被列入黑名单` | IP 级，换出口可继续 |

- 白名单只挂 `admin` 一个号；员工账号任意出口都能试密
- **探活一发也算失败计数**：用真账号“测锁态”会把刚解封的号重新锁 30 分钟（实测烧掉一整窗口）
- 非凭据通道全否：`/admin/**` 统一 `400 未登录`（含不存在的路径），方法层/路径重写头/编码规范化/HPP/CORS/认证载体/源站直连/vhost 全无效；`.git`、`.map`、`backup.zip`、Vite dev(`/@fs/`) 均无
- 认证载体：`Authorization: Bearer x` → `401 token无效或已过期`；无 Bearer → `400 未登录`；Cookie 无效
- 穿越：`GET /api/client/auth/login/../../admin/system/admin/current` → `20000 请先登录`；签名 `POST /api/client/..;/admin/auth/login` → `20000`（该后端管理前缀有独立鉴权，无登录口）
- 会员 JWT 打管理端 → `401`；会员手机号当后台用户名 → `10002`

## 后台接口表（从 `index-BDFZJe4j.js` + 161 chunk 挖，60 条，均需 token）

`/user/page|export|{id}|ban|reset-pwd` `/kyc/page|export|stats` `/withdraw/page|batch-pass|batch-reject|export` `/finance/flow/page|export|adjust` `/agent/team/page` `/recharge/page|export|usdt-chain/orphans` `/telegram-report/token|send` `/system/config/settings|update` `/system/ip-blacklist/page` `/sys/app-wgt-release` `/reward/order/page` `/statistics/*`

## 会员面（国投六网）

- 签名：`/api/client/secure/public-key` → RSA 加密 AES key → `secure/handshake` → `X-XL-*` 头 + AES/CBC 信封；参考旧脚本 `recon/gm_client.py`
- **只认 POST**：所有业务接口 GET 回 `500 系统繁忙`（不是 405/404）
- 95 个端点（挖自 app chunk）：`user/info` `user/login-pwd` `user/pay-pwd/init` `team/summary|level-detail|invite-info|leader-reward/*` `zglw/user/profile|home/index|membership|product/*|activity/*|flow/page|message/*|wheel/*|sign-in/*|receipt/*` `kyc/detail|submit` `common/upload|media-preview`
- 越权实测全否：`team/level-detail` 传 `userId/uid/parentId/id` 任意 → `memberCount=0`；`message/detail`、`order/detail`、`activity/detail` 全隔离；`user/info` 换任何 id/phone → 只回自己
- 上传：`common/upload` 字段 `file` → `gtgmtong.kkyfl.com/misc/<日期>/<md5>.png`（**强制 .png、hash 命名、COS**）→ 无上传落地/穿越面
- 实名：`kyc/submit` 字段 `{realName, idCardNo, idCardFront, idCardBack}`，图片**必须相对路径**（外链回 `身份证正面图片必须传相对路径`）→ 信标/SSRF 向量关闭；但 `idCardNo` 有**唯一性 oracle**：已存在 → `该身份证号已被使用`

## 注册/邀请码

- 注册字段：`{phone, loginPwd, payPwd(6位数字), confirmPayPwd, inviteCode, deviceId, captchaId, captchaPassToken}`；登录：`{phone, loginPwd, deviceId, captchaId, captchaPassToken}`
- 滑块：canvas 320×180 / slider 54×54 / `sliderY` 随机；竖边配对定位（见 `slider-captcha-solving`），`verify` 200 → `captchaPassToken`（单次使用）
- 邀请码枚举：`100000` → `邀请码不存在`，**`100001` → 注册 200**（拿到的账号 `19148588221 / Aa123456!`，uid 35803，JWT HS256 `typ:"client"` 7 天）
- 国梦与国投六网**不同库**：国梦的 6 位码（`147384` 等）在国投六网回 `邀请码不存在`

## 客服 IM（自建 SaaS）

- `/im/api/public/session {appKey}` → visitor token；`POST /im/api/visitor/conversations` → 会话 id（每次调用新建一个，**轮询要复用 token+conv，别每次新建**）
- 发消息：`POST /im/api/visitor/conversations/{id}/messages {msgType:"TEXT",content,clientMsgId}`（字段是 `msgType` 不是 `type`）
- `/im/api/poll?conversationId=&lastSeq=` 取回包；`/im/api/agent/*` 全部 `401 token无效或已过期`（坐席面不开）
- 用途：向运营方客服要邀请码/加白，做实时人工渠道
