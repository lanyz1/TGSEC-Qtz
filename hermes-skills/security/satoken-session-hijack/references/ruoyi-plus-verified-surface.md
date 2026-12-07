# RuoYi-Vue-Plus 实测面（2026-10，公网单体部署）

前端 `baseURL=/prod-api`，后端真实控制器在根路径。

## 匿名可达

| 路径 | 返回 |
|---|---|
| `/prod-api/v3/api-docs` | 全量 OpenAPI（实测 250 接口，常不鉴权）|
| `/prod-api/auth/tenant/list` | 租户下拉框：`[{tenantId, companyName, ...}]`，租户 ID 是后续所有请求的锚点 |
| `/prod-api/auth/code` | 验证码开关 `captchaEnabled` |
| `/prod-api/resource/sms/code`、`/resource/email/code` | 未授权发码（可用于短信轰炸/枚举）|
| `/prod-api/actuator` | 需 basic auth，默认 `ruoyi:123456` 常见 |

## 登录面

`POST /prod-api/auth/login`，body `{clientId, grantType:"password", tenantId, username, password, code, uuid}`。

- 被 IP 白名单锁时恒返回 `{"code":403,"msg":"没有访问权限，请联系管理员授权"}`，HTTP 状态仍是 200。
- 补 `clientid` 头、换 tenantId、改 XFF/True-Client-IP 均无效 —— 不必在正门反复试。
- 有 token 时反而可调 `/auth/login`（若该路由被误配成需认证）。

## 持 token 后高价值面

- `/system/user/getInfo` —— 身份、租户、`permissions`（`*:*:*` 即超管）
- `/monitor/online/list` —— 在线会话，**含完整 tokenId**，可直接拿别人会话
- `/system/tenant/list`、`/system/user/list`、`/system/client/list`（含 clientSecret）
- `/resource/oss/config/list` —— 云 AK/SK（常为演示默认值，先验证再用）
- `/tool/gen/db/list` —— 全表清单（实测 62 表），据此定位业务表
- `/monitor/logininfor/list`、`/monitor/operlog/list` —— 运营 IP 与操作画像
- `/system/user/export`（POST，只读导出）、`/system/config/list`

## 业务面示例（倍投/对冲 SaaS）

`/system/account/list` 直接返回下注明文密码与站点；`/system/betExecLog/list` 下注流水；`/system/martingaleStrategy/*` 策略；`/system/dashboard/overview` 看板。这类平台的下游是真实博彩站，`account.site` 即入口线索。

## 前端键名

- localStorage：`Admin-Token`（token 原文）
- client_key：bundle 常量，默认 `e5cd7e4891bf95d1d19206ce24a7b32e`

## 落地清单

抓到的数据按 `h<punct>.json` + `REPORT_*.md` 落盘，md5 追加 `DELIVERY_md5.txt`；token/密码类只写文件、在聊天里打码。
