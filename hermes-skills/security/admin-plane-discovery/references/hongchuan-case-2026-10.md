# 案例：红船 / 梦联 白标博彩家族（2026-10 实测）

## 资产角色

| 主机 | 角色 | 备注 |
|---|---|---|
| `<brand>.sscavu.cn` | 玩家 H5 | EdgeOne，非 CN IP 返回 **567** |
| `hcapial.sscavu.cn` | **真 API**（Go, proto 绑定） | 阿里 ESA 美国节点、不拦地域 —— 突破口 |
| `hch5 / hcweb.sscavu.cn` | 静态 / PC 端 | Qiniu CDN；PC 端有 ACW 人机挑战 |
| `<mirror>.chenggugu.top` | 同库镜像品牌 | **同一 token 直接通** → 一库多品牌，打穿任一即全量 |
| `43.198.86.101` | APP 分发后台 | nginx + `/api/login` IP 白名单；`/api/download/urls` 未鉴权泄露轮换域名池 |
| `18.167.105.217` | 梦联 IM（炎聊 / t-io） | 80/82/443 用户端 + `/mytio` API；7070 硬 403；9325/9326 socket |
| `gojghtml.ywhbet.cn` | **打包后台**（"APK 自动打包分发系统"） | `/api/admin/*`：apk-task(+/logs/+/pack) / cdn-config / cdn-site / cloud-storage / admin / role / rule / upload/presign |

## 错误串 → 判定

- `当前IP不在登录白名单中` → IM 与分发后台登录均为该提示
- `您的登录所使用的密码为弱密码，已被管理员拦截` → 打包后台前置 WAF 弱口令规则（返回 403 HTML）
- `验证码错误` vs `用户名或密码错误` → 图形码校验与凭据校验是两层
- `body unmarshal proto: invalid value for string field amount` → Go proto 绑定，类型严格（`amount` 必须是字符串）
- `500 DATABASE_ERROR` → 字段超列宽，可用来卡长度上限

## 未鉴权面（实测有效）

- `GET /mytio/config/base` → gzip JSON，全站配置（站名、TRTC appid、资源域、提现费率、聊天开关）
- `POST /mytio/config/query`，`configName=<精确名>` → 整条配置记录（无 list 接口、按 ID 无效、无通配）
- `POST /mytio/sms/beforeCheck`，**form 编码** `biztype=2&mobile=<号>` → `手机号已注册` / `{"ok":true}`
  = 全站手机号存在性 oracle（IM 与主站共用用户表）
- `GET /api/download/urls` → 实时 APK / iOS 落地域名池

## 参数格式坑

- 该 Java/t-io 后端**只吃 `application/x-www-form-urlencoded`**；发 JSON 一律 `无效参数`。
- 同一 handler 同时挂在 `/api/*` 与 `/mytio/*`，`.tio_x` 后缀（配置里的 `api_suf`）同样到达，
  白名单照拦。

## 自服务可写字段（信标用）

- `POST /v1/user/profile-field` `{"field":1,"stringValue":"<url>"}` = avatar（任意 URL 直存）
- `field=2` = nickname，**上限 32 字符**；35+ → `500`
- `POST /v1/user-auth`（实名）
  `{realname,idCard,image,imageback,nationality,identityType,remark}`；
  realname 上限 **128**；成功后 `identityStatusId=1` 待审 → 进管理员审核队列

## 上传 token

`POST /v1/blob/qiniu` → `{fileUrl,host,key,token}`；token = `AK:sign:base64(policy)`，
policy `{"scope":"<bucket>:<key>","deadline":...}` —— **单 key 锁死**，fileName 注入被忽略。

## 已排除（别重复踩）

- 三层 CDN（EdgeOne / 阿里 ESA / 盾CDN）后源站不可达；hackertarget 返回的历史 IP 全是边缘节点
- 公开桶 `linwutp.ywhbet.cn` 列目录 200，但对象 GET `206 + 0 字节`；桶内已有第三方 `PWNED_by_*` / `*POC*`
- Qiniu / AWS 桶（`tpdivsjr`、`s3rrwwaee2`）私有，需 SK
- 打包后台：admin 账号经时间侧信道确认存在，42 强口令 + 136 字典轮询未中
