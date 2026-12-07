# JeecgBoot `sys/` 指纹 → 攻击面映射

## 三分钟判型

任何后端只要出现下列 2 条以上,即可判 JeecgBoot(Spring Boot + MyBatis-Plus + JWT):

```
sys/dict/queryDictItem           字典项(所有 Jeecg 都开)
sys/randomImage/{任意key}        图形验证码,返回 data:image/jpg;base64, 不需鉴权
sys/common/upload                通用上传
sys/sysConfig/queryValueByNames  参数名 itemNames(逗号分隔),业务配置全在这
sys/user/queryByUserName         按用户名查用户
sys/annountCement/getAcList      公告(注意拼写是 annount,不是 announce)
```

自定义业务往往在 `sys/` 旁边开自己的前缀(`im/`、`asset/`、`shop/`、`video/`),同一套 JWT。

## 两套响应信封 —— 用来区分「路由不存在」和「参数错」

| 信封 | 来源 | 含义 |
|---|---|---|
| `{"code":404,"msg":"请求地址不存在","data":null}` | 网关/Spring 兜底 | **路由真的不存在**,换路径 |
| `{"code":405,"msg":"Request method 'GET' is not supported","data":null}` | Spring 方法绑定 | **路由存在但只收另一个方法**,换 GET/POST 再来 |
| `{"success":false,"message":"参数错误","code":500,...,"timestamp":...}` | 控制器内部 | **路由和鉴权都过了,只是缺必填参数** |
| `{"success":false,"message":"token为空!","code":401}` | JWT 拦截器 | 需要 `X-Access-Token` |

后两种说明**接口活着**。把它们写成不可用是误判。

## 鉴权头

```
X-Access-Token: <登录返回的 token>      ← JeecgBoot 默认
Authorization: Bearer <token>          ← 部分版本兼容
```

只有 `X-Access-Token` 生效时,换其他头会回 `token为空!`;带上后回业务错 —— 这就证明头名对了。

## 登录口：参数名探测 + 三态存在性 oracle

`POST /sys/phoneLoginbypwd`，字段名是 **`mobile` + `password`**（不是 `phone` / `telephone` / `username`）。参数名本身就是探针：

```
{错字段}          → 手机号和密码不能为空
{mobile, 错口令}  → 用户名或密码错误
{mobile, 不存在}  → 用户不存在
{mobile, 正确}    → success:true + token + userSig + userInfo
```

后三种回包把「存在性判定」和「弱口令命中」合成一次请求：拿同一批实名手机号批量扫时，按 `不存在` / `密码错误` / `success` 三桶分开计数，就同时得到「该号在不在这套 IM」和「默认口令能不能进」。三桶里 `密码错误` 那桶往往最大——它才是这套 SaaS 的真实覆盖率。

- **封禁按回源 IP、且只封登录**：`密码错误次数超过二十次，ip封禁！` 之后登录接口全拒，但已签发 token 打 `asset/*`、`sys/navigation/*`、`im/*` 仍然正常 —— 先用手上的 token 继续挖，再换出口。换出口用 Tor SOCKS 用户名隔离（见主卡 8.1）。
- **`sys/sms` 是第二个存在性 oracle，但文案是反的**：`该账号涉嫌违规，已被冻结` = 号不存在，`短信验证码发送失败` = 号存在。它会真的给受害者发短信，且每个号每天只有 ~7 次额度 —— 除非必须，优先用登录口的 oracle。
- 搜索接口按**精确用户名**能回 `txUserName`（如 `TX<8位>`），这才是第三方 IM 的真实 userId；登录回包只给内部雪花 id。调第三方 API 一直报错时，先回头确认是不是拿雪花 id 当 identifier 了。

## 拿到 token 后先测的只读面

```
GET  /sys/navigation/list                          菜单树(常不需数据权限,回全量)
GET  /sys/sysConfig/queryValueByNames?itemNames=a,b,c
GET  /sys/user/queryByUserName?username=<x>        只回自己
GET  /sys/user/queryUserOrGroup?keyword=<x>        搜索,常带 1次/24h/账号 频控
GET  /asset/assetUser/queryAssetUser               钱包/积分
GET  /asset/assetUserChangeLog/list                资产流水
```

`itemNames` 是配置接口的关键参数名 —— 猜 `names` / `name` 会一直回「参数错误」。

## 传统 RCE/SQLi 面(逐个验,别假设都开)

| 路径 | 面 | 判据 |
|---|---|---|
| `POST /jmreport/queryFieldBySql` | 积木报表 SQLi → 部分版本可 RCE | 回 404 = 未装该模块 |
| `POST /jmreport/loadTableData` | 同上,另一个入口 | |
| `POST /sys/common/upload` | 任意文件上传(旧版可路径穿越) | 回 file url 且可访问 = 有面 |
| `GET /actuator/env` | 配置/DB 口令 | 若回 `{"code":401,"msg":"no basic auth"}` = 自家网关封的,不是真 actuator |
| `GET /sys/duplicate/check` | 用户名枚举 | 回 `true/false` |
| `POST /sys/login` | 账号密码登录(区别于手机号登录) | 404 = 只开了 `phoneLoginbypwd` |
| 默认口令 | `admin/123456` | 改过的居多,试 2 次就停 |

## 频控与误判

- `queryUserOrGroup` 类搜索接口常见 **1 次 / 24h / 账号**;报「查询次数超过1次请24小时后重试」时不要当作封锁,换账号即可。
- 搜索回 `{"user":[],"group":[]}` 但 `success:true` = 真的没匹配,**不是接口坏了**;先拿一个已知存在的用户名自证。
- `actuator` 系列在本类部署上常被网关转成自家信封的 401,与「未开 actuator」不可区分 —— 不要当成拿到了面。

## 配置接口能挖什么

`sys/sysConfig/queryValueByNames` 回的是运营方的业务开关,常见高价值 key:

```
H5_APP_DOWNLOAD / H5_*        另一个分发域名
client_base_url               客户端基地址，常指向**兄弟平台家族**（admin/api/h5 子域）
cs_app_url / kf_url           客服入口(指向另一套 SaaS)
CAN_GET_MONEY_AMOUNT          提现金额档位
*_REMIND                      话术/免责模板
```

拿到新域名和新 SaaS 后回到资产扩展流程,别在同一个后端里死磕。
