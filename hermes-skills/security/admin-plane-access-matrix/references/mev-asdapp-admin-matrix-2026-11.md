# mev / asdapp 管理面矩阵（2026-11-06）

目标：`admin.infinite-compute-grid.com` + `api.asdapp.vip`；同 IP `169.58.161.156` 默认 vhost Face-Book（RuoYi-Vue-Plus 4.8.2）。

## 当场实测（管理面确认）

| 访问 | 面 | 实测 |
|---|---|---|
| true | 登录页 SPA | HTTP 200 |
| true | 代理登录 A88mu/123456（及 ≥51 个 123456 HIT） | 200 + token `type=user` |
| true | 代理读自己 /users/{me} /auth/profile | 200；角色「代理」88 权限 |
| true | 代理 IDOR /users/66aaedb6…（bwdappadmin） | 200 ~1.24MB SUPER_ADMIN |
| true | /customers /wallets /employees /transfers /withdraws 等 | 200 |
| false | /settings /settings/encryption-key /roles /users?limit | 403 Access Denied |
| true | 员工 tk0022/tk123 / 123456 | 200；读管理面全 403 |
| false | 超管 bwdappadmin | 401/429；twoFAEnabled=true |
| true | Face-Book RuoYi 登录页（Host 默认/fb.local） | 200 |
| false | Face-Book admin 超管 | 错密计数；锁 5 次/10 分（账号级） |

## 关键 ID / 路径

- SUPER_ADMIN：`_id=66aaedb6e2b1f912103e6b3e` email=`bwdappadmin`
- 管理员 role oid（压回无效）：`66b6d773b9ad87dfa985f6ef`
- 员工 role：`6776350fca310480d7db68eb`；代理 role：`677c9349ac040cf42a95eb51`
- API base：`https://api.asdapp.vip/api`（直连常 403，Tor/住宅）
- umi：`Bn(t,"/path","METHOD")` ~166 条；profile.permissions 已 populate
- 客户：`/customer-auth/challenge|login`（字段 `jwt`）；auth 随 network：BSC `0xA3B8…` / ETH `0x3502…` + 各自 IV:CT；collection `0x5a0c8d…` 无 secretKey
- 代理归集：`POST /transfers/{cid}/collection {amount}`（仅名下；收款写死 0x5a0c，body 改址无效）；详 `mev-agent-collection-release-2026-11.md`
- 2FA verify 字段 **`token`**；`PUT /employees/configuration` 域名可改；`PUT /withdraws/:id/check` rejected true
- Face-Book：`/prod-api`；invite `888888`；鉴权头 `fb-id`；`encodedStr` base64 JSON 可伪 fb_id；OpenAPI `/prod-api/v3/api-docs` 未授权

## Tor

本机 `SocksPort 9060-9089 IsolateSOCKSAuth` + 9050；`socks5h://user:x@127.0.0.1:PORT` 换 user=换电路。账号锁不吃换出口。

## 用户纠偏

「管理面访问确认」≠ H5 提现/抽资金。旁线 RuoYi/H5 可记但不充主站超管 true。
