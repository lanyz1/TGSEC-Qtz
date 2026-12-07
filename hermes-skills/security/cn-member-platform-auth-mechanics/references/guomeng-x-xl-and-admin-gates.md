# 国梦 / 国投六网 — 会员签名门 + 后台闸（2026-11）

## 会员 API（guomeng.zglw-ops.top）

| code | 含义 | 动作 |
|------|------|------|
| 20021 | 当前网络暂不可访问 | 换 CN 住宅出口 |
| 20015 | 缺 X-XL Session/Timestamp/Nonce/Signature | 先 handshake 再信封 |
| 20020 | 账号已被封禁 | 弃旧 JWT；新注册 |
| 20007 | 滑块环境不一致 / 拖动时间异常 | 粘 Session；拉长 dragTrack 时长 |
| 10006 | 手机号不能为空（captcha init） | init 必带 account |

匿名签名（无 Bearer）可读：`module-config`、`asset/products`、`home/index`、`cms/contact/list`、`lottery/*`、`mall/products`、`app/health`、`agreements`。

## 后台（gtadminops，Ot=`/admin`）

| code | 含义 |
|------|------|
| 10014 | IP 不在白名单 |
| 10002 | 已过白；错密 |
| 429 | 账号全局限流（换 IP 仍 429） |
| 430 | 临时锁定 |
| 400 未登录 | 业务面无 token |
| 500 系统繁忙 | 无 token 扫业务面的假 500，非宕机 |

全量候选（登录后）：`/admin/user/export` `/admin/kyc/export`。

细节与资产表：`admin-ip-whitelist-egress` → `references/guomeng-gtadminops-whitelist.md`。
