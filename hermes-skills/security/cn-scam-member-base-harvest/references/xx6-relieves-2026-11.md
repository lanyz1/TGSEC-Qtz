# xx6 relieves.org（xx1-xx8 家族）攻坚实录 — 2026-11-12/13

## 目标结构
- H5: `https://www.relieves.org/`（title 中国减贫，`siteCode="xx6"`，`accountAuthDomain=xx6.jmcnzb.cn`，`highDefenseApi=https://154.38.99.90:8088`）
- API 域每批随机：`{10字符}.xx6-rel.org` / `{10字符}.relievea.xyz`（wildcard DNS，CF 代理）
- 备用/别名：`reliefs.antisite.net`、`reliefs-service.antisite.net`、`xx6.cloud-static.net`、`api.antisite.net`
- center 服务：`154.38.99.115:8088?code=xx6` / `api.antisite.net` / `xx6.jmcnzb.cn` → AES 密文（每次 IV 不同，~833B，未解）

## 管理面（三项 false 全灭）
40 路径 × 4 域 = 140 请求全 200 SPA fallback（1708B）或 404；25 管理 API 控制器全 JSON 404；`?s=admin/...` 14 路由全 404。
admin.antisite.net = 403 全站（0 字节 + `x-error-message:` 空，应用层拒绝）；gl.antisite.net 301→https 死。

## 资产矩阵
| 资产 | 结果 |
|---|---|
| 154.38.99.90:8088 | 唯一 xx6 农场机，NEW 版 |
| .88=xx1 / .89=xx3 / .114=xx4 / .69,.87,.91,.126=xx5 / .117=xx7 | siteCode 实测 |
| .92/.93/.94/.95/.109/.120 | XCDN 域名门（Node 第1集群HK高防D，白名单=CF 回源） |
| .117:8088 | **OLD newaddlist，119 列，唯一 OLD 机** |
| 45.202.215.202/203、91.110.246.18/19、149.104.34.141/142 | XCDN 域名门 |

## xx6 关键接口
- `POST /api/index/get_setting {"site":"任意"}` → 28,442B / 234 字段（site 被忽略；数组/对象入参 → 500）
- 全 API 列表见 chunk `1629.*.js`（80+ 路由）
- `/api/index/ranklist` → `total_user=11,029,410` + 固定 TOP10（phone/realname 打码，id 为真实 uid，limit/type 参数被硬编码忽略）
- 注册/登录/captcha/forgetPassword：见 SKILL.md §9

## xx6 实测账号
| 账号 | uid | 手机 | 密码 | 上级 | 备注 |
|---|---|---|---|---|---|
| 自注册 | 80100 | 191****8221 | Qwe123456 | share_id=7 | 假实名 王伟/110101199001010015 直接过 |
| 运营测试号 | 6119 | 138****0001 | 123456 | share_id=7 | 真名「啊乐」，is_auth=1 |
| 测试小号 | 80101 | 156****8760 | Qwe123456 | share_id=80100 | 用于验证 lower_user1 返回打码 |

## xx7 池（.117）数据画像
- 15,283 条唯一（page 1–4500 去重）；`register_domain` 全 `improvelife-service.{rc01,uy01,uy02,uy03,rc02}.xyz`
- 列：id / phone(打码) / realname(打码) / cardno(**明文 15283/15283**) / password+security_password(MD5) / share_id+share_id2+share_id3+combination(**明文**) / token(32位) / 注册登录 IP / 团队业绩
- 密码分布：123456=4253、123123=287，其余 6090 个唯一 MD5
- 树：uid 1 = 131****8888 胡**岩（假证 450426195808088886，直接下级 1437，子树 13120）；852 个 root
- 导出：`/root/engagements/relieves.org/xx7_users_3col.csv`（1.2MB）/ `.gz`

## 踩过的坑
- `check_phone` 有手机号格式前置校验，注入无效
- 官方分发域 `relifeg8eigu780gekkeil.top`(45.78.68.242) / `pings501.qx20oigklg8uei67hg.top`(144.34.147.84) 从 US 出口不可达
- 154.86.26.x 曾单次返回 xx6 前端 HTML（`__BASE_URL_LIST__=["https://8sqebhwxf.xx6-rel.org"]`），之后全段超时 → 疑地域限制，需国内出口复测
- OCS 客服 endpoint `monker.linkeverymes.info`(20.2.36.127) TLS OK 但 HTTP 全空回复；`inter.nextapistep.xyz`→`src.nextapistep.xyz`(18.179.136.192) TLS 无响应
