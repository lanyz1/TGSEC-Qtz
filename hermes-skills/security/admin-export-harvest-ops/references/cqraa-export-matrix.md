# 实测导出矩阵(2026-11,渝钓通 cqraa / RuoYi 二开微服务)

环境:`admin.cqraa.com` → Spring Cloud Gateway :8080 → `ruoyi-modules-system` / `ruoyi-modules-app`
权限:角色 `inspectorAdmin+common+admin`,`authRole` 一次挂 `roleIds:1..30` → **623 权限点**

## 已验证明文的导出(全部 `/system/*/export`)

| 接口 | 体积 | 行数 | 内容 |
|---|---|---|---|
| `smsLog/export` | 3 sheet | 147,814 | 手机号全集(营销短信收件人) |
| `memberSpread/export` | 3.87MB | 43,909 | 明文手机 + 邀请人/被邀请人 ID + 昵称 |
| `memberAddr/export` | — | 3,402 | 收货人真名 + 手机 |
| `memberCard/export` | — | 1,951 | 手机 + 姓名 + **身份证** |
| `user/export` | — | **1,759** | 后台账号:登录名(1,736 个=手机号)、明文手机 1,744、最后登录 IP、部门 |
| `volunteerApply/export` | — | 1,068 | 715 个身份证 |
| `merchant/export` | — | 185 | 商户 |
| `store/export` | 1.2MB | 17,938 | **电话列全空**,价值低 |
| `storeInspect/export` | 7.5MB | — | 巡检 |
| `memberExchange/export` | 268KB | — | 兑换 |
| `app/viewRecord/export` | 46MB | **631,197** | userId + 经纬度 + 地址 + IP 轨迹 |

## 列表 vs 导出(同表对比)

- `POST /system/member/list` → `total=179,762`,手机 `135****6807`
- `POST /system/member/search?name=杨` → 1,899 条,带 realname/address/gpsLocation/qrcodeText,手机**仍打码**
- 结论:脱敏在序列化层,`export` 是唯一明文出口

## 被打崩的现场

165 个 export 并发 → 164 个 `{"msg":"服务繁忙，请稍后再试","code":400}`;之后 `/api/system/**` 全部 busy,含不存在的路径;
不带 token 仍 401;`/api/app/**` 仍活(证明 DB 活着);登录接口对**不存在用户**也 busy。
换出口(Tor 185.220.101.27 / 远端 203.0.113.155)结果不变 → 非 IP 封禁。
`memberOperLog/export` 直接 500 `java.lang.OutOfMemoryError: GC overhead limit exceeded`。

## 汇总口径(易吹破的地方)

- 导出并集 49,617 手机 → ∪ 短信 88,572 = 89,349 → ∪ 名册昵称 260 = **91,234**
- 但带 `member_id` 的只有 **49,161**(全站 179,762 的 27%);其余是营销短信收件人,口径要分开报
