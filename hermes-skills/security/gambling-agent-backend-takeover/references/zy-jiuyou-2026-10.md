# 实战记录：九游娱乐 / 3udk4f 系（2026-10）

## 资产地图

| 角色 | 地址 | 指纹 |
|------|------|------|
| 会员站 | `https://www.3udk4f.vip:6510` | Next.js，buildId `607e93946d49857e4d08f61365ee0600`，427 chunk |
| 代理 PC 后台 | `https://www.tj6xp6.vip:2466` | Next.js，buildId `52rXUUDc5tX6sb_ex6Twu`，120 chunk |
| 代理 H5 | `https://www.pp6f2l.vip:9122` | `/entryV2`、`/entry/checkPhone` |
| 静态 CDN | `p3static.qwevo7g2g.com` | 阿里云 OSS，对象可读、**桶不可列**（AccessDenied） |
| 微服务网关 | `production-microservices.yk8s.in` | `/api/~node/{services,actions,events}` 未授权可读 |
| API 域 | `api.qwerub85c.com` | 兄弟域 |

兄弟品牌域（反查 H5 同 IP 得到）：`youxun1.vip`、`vihaud.vip`、`uf9cet.vip`、`ko2mzx.vip` 等 114 个。

## 会员站 API 面

- 路径总数 **319**：`sact 139 / act 88 / site 63 / game 19 / fd 5 / agent 4 / dc 1`
- 登录 `POST /site/api/v1/user/login`（`x-api-client: h5` + `X-API-XXX` 签名）
- 验证码 `GET|POST /site/api/v1/user/register/defaultKaptcha`、`POST /site/api/v1/user/member/kaptchcate`
- JWT `GET /site/api/v1/user/member/jwt` → payload `{id, name, isAgent}`；传任何 `memberId/id/uid/name` 均恒返回自己
- 配置 `GET /site/api/v1/configuration/preInfo` ← **agentPcDomainUrl 从这里出**

签名模块 webpack id **922284**；ID 混淆模块 **3853**（`nm()` 实为恒等/位移函数）；加密 **56127**（`HI()`）。

## 代理后台接口面

- 150+ 条 `/agent/api/v1/*`；token 形如 `DL_<32hex>`，头 `X-API-TOKEN`
- 无鉴权：`security/getRsaPublicKey`、`security/getRsaPrivateKey`、`front/Hf6dtBdmHx`、`front/perInfo`、`member/registerFlow`、`member/validateCode`、`member/checkInfo`
- 有鉴权（需 token）：`member/list`、`member/detail`、`member/getAgentInfo`、`finance/excel/{list,get,team,handlingFee}`、`promoteCenter/{promoteLink,getShortUrl}`、`personCenter/apply`、`unlimitedAgent/{settled,commissionStrategy}`

字段收敛过程（registerFlow）：

```
password        → 密码必须是32位MD5加密串
passWord        → 请输入验证码！
+ confirmPassWord + XCode + XCodeId → 注册成功
```

注册后：`{id: 5174857xx, inviteCode: 72778302, agentStatus: 1, teamId: 0, totalAgentId: 0}`。

## 被挡住的面

- `member/list`：空参 → `查询时间范围不能为空`；`startDate/endDate` 或 `registerStartDate/registerEndDate` 均无效；放宽 → `当前查询数据量过大，请缩小查询范围`
- `game/api/v1/venue/getBalance`：任意 `memberId` → `{"message":"请求参数错误","status_code":6008}`
- `page/fd/api/v1/payment/bankList?merchantId=`：`1` / `1'` / `1 and 1=1` / `1' and '1'='1` 无差异
- 代理站目录爆破 30+ 前缀（admin/manage/boss/ops/…）→ 统一 **4191 字节**兜底页
- 微服务 `/api/~node/list?withServices=true` → 500；`/api/api.addRoute` 建路由未见回显（SSRF 未落地）
- 会员站后台路径 `/admin /manage /backend /system /boss /console` → 全兜底

## 错误码与判据

- `6008` = 参数/业务校验失败（不是未授权）
- 代理站兜底页固定 4191 字节（目录爆破用这个过滤）
- 「仅支持查询您的下线或团队下线数据」= 对象级鉴权生效，立刻换面

## 产物

`aclient.py`（OCR 登录 + AES + `agent_call`）、`aesc.py`（AES-CBC POST）、`agent_register.py`（OCR+加密注册）、`api.py`（会员站签名客户端）、`agent_priv.pem`（泄露私钥）。
