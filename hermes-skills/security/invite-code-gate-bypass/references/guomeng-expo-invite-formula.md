# 国梦资产 / Expo 资金盘 — 邀请码公式与注册面（2026-11）

## 目标指纹
- H5：`*.pdoob.com` Expo SPA，EdgeOne 护面
- API：`guomeng.zglw-ops.top`（X-XL 加密信封）
- 真后台：`gtadminops.zglw-ops.top`（国投六网，见 admin-ip-whitelist-egress 参考）
- 话术：国梦资产 / 债务释放 / KYC 证件

## 邀请码
| 形态 | 例 | 状态 |
|---|---|---|
| 圆码 | `444444` | 曾可直注，运营可停用 |
| 公式码 | `223457` / `923458` | 尾5 = uid + 23456；前缀位可变 |
| 错误码 | `10007 邀请码不存在` | 存在性闸 |

推导：自己 `inviteCode` 与 `uid` 做 `int(尾5) - uid` 得 offset；用 offset 推 `uid=1` 尾码，前缀 1..9 扫。

## 注册/登录
- 滑块可过（`moveX` + `dragTrack` 轨迹；缺轨迹 → `20007 滑块轨迹数据不足`）
- **注册成功直接返 JWT**；`login` 常 `code:500` → **用注册 token 继续**
- 机房 IP → `20021`；CN 住宅可过。**init/verify/register 必须粘同一出口+同一 deviceId**，否则 `20007 环境不一致`
- 批量注易 `20020` 封号；立即落盘号档+token

## 数据面（负结果也要记）
- `team/*`：仅自有下线明文手机，**无跨用户 IDOR**
- JWT HS256，常见字典/规则猜未破 → 不能伪造 uid 全表拖
- 上传 `folder` 仅 `kyc/avatar/care-plan/debt-relief`，图片后缀 → 无 RCE
- KYC：`realName` + `idCard`/`idCardNo` + `idCardFront`/`idCardBack`（folder=kyc）
- 支付回调：多数要登录/签名；勿当未鉴权 RCE 面空耗

## 全库路径（会员 API 死锁时）
1. JWT secret / 后台超管（白名单过后再试密）
2. Sparrow 企业 API Key（visitorToken 不够）
3. 源站 RCE / 管理面
4. 客服人工线

不要报「已全库 dump」除非盘上有可验文件。
