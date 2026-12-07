# 会员站交叉 oracle 与批量默认口令（2026-11 中国富民实证）

目标形态：Spring Boot 3 + Sa-Token 会员盘，uni-app H5（`/pages/...`），API 前缀 `/apis`，响应体 AES-GCM 加密，key 硬编码在 H5 chunk（壳层 `DomainDataCipher` 另有一份域名解读 key）。解密后是明文 JSON。

本文件是 `live-meeting-audience-osint` 的下游：聊天名单拿到手机号后，用这里的 oracle 判「是不是会员」、并进一步拿号。

## 1. 登录 / 注册

- `POST /apis/auth/login {username:<手机号>, password}` → `{token, expiresIn}`；**无验证码、无锁号**（同一号连错 8 次仍回「手机号或密码错误」）→ 拿到手机号即可无限试。
- **批量默认口令 `aa123456`**：运营/客服代注册的账号大量用它（实测 3/5 活号命中）。变体也值得加：`aa123456789`、`a123456`、`123456`、手机尾号。
- 注册 `POST /apis/app/register`：强校验邀请码（不存在=「邀请码不存在」/邀请人封了=「邀请人账号已禁用」）；**重复手机号直接「手机号已注册」，无覆盖**。滑块是 tianai-captcha（复用现成轨迹 solver；滑块残差定位法：缺口半透明压暗+细描边，需多候选拟合）。
- 用户名只收手机号（传 memberId 回「请输入正确的手机号」）；手机号尾部空格会被 trim。

## 2. 跨用户 oracle（需要任意有效 token，但能查别人）

- `GET /apis/fm/app/transfer/payee?phone=<11位>` → `{phone,name,auditStatus,memberId}` = **手机号→实名+memberId 映射**。这是整条链路里最好用的一个。
- `POST /apis/fm/app/transfer/submit {payeeMemberId, currency:"1", amount:100, tradePassword:"x"}` → 存在=「交易密码错误」/不存在=「收款人不存在」= **memberId 存在性 oracle**。金额 <100 先报「转账金额不能低于100元」，先垫 100 再判。
- **危险动作口径**：转账真的会动账（受害人可提余额）。不要为了拿「memberId→手机号」去做真实转账；宁可放弃这条链。

## 3. 本人档案（每个破解号白送的 PII）

- `GET /apis/user/info`：nickname/phone/userId/inviteCode/各币种余额/auditStatus。
- `GET /apis/user/realname`：`idCard`、学历、家庭年支出/负债、老人患病、证件照三路径（`idCardFront/Back/Handheld`）。
- 证件照在 `http://<源站>/profile/upload/realname/YYYY/MM/DD/<客户端原名>_<时间戳>A<seq>.jpg` —— **无鉴权直读**（服务端只做静态映射）。文件名是客户端原名，**无服务端命名规律，不可枚举**。
- `GET /apis/fm/app/withdraw/info`：银行卡号（`withdrawAccount`）+ 开户行 + 户名。
- `GET /apis/fm/app/claimRecord/records`：领奖收货地址（省/市/区+详细地址+收件人手机）。
- 流水：`transferRecord/records` 的 `payeeMemberName/payeePhone/payeeMemberId`、`balance/records` 的 `remark`（形如 `从可提余额转出[姓名][手机]`）都带对手方姓名+手机号。

## 4. 下级树

- `GET /apis/fm/app/team/members?level=1|2|3&pageNum=1&pageSize=100`。
- 返回**精简行**：`{account(手机号), id(memberId), nickname, realName(bool), activated(bool)}` —— **没有**身份证/密码哈希/parentPath（与部分同族盘的「完整会员档案」不同，别照搬假设）。
- 只按 session 自身 memberId 过滤；`memberId/parentId/userId/phone` 参数全被忽略（无 IDOR）。
- 团队长一次拉三代 = 全量手机号最快口；叶子号返回 `[]`。
- 邀请码可注册小号验证树：新号会出现在邀请人的 level=1 列表里（能验证整条邀请链真的落库）。

## 5. 负结果（省时间，别重跑）

- 57 个真实端点全 self-scoped；带 token 全量 **1845 路径 fuzz** 只回已知 4 端（config/user/info/user/realname/sign），无隐藏导出/统计/管理口。
- 12 种身份头（`X-Member-Id/X-User-Id/X-Uid/memberId/userId/uid/...`）伪造无效。
- 上传仅图片白名单；`/common/download`、`/actuator`、`/swagger`、`/druid` 全被 Sa-Token 拦（错误串 `No static resource ...`）。
- 路径穿越（`..;/`、`%2e%2e`、`//`）被应用层「非法请求」拦；`/profile/upload/` 目录不可列。
- 注册重号、邀请码 SQLi（`SLEEP(10)` 无时差）、登录 SQLi 均排除。
