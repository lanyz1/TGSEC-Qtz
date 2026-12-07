# 实战记录：林悟 / 红船同运营方（2026-10）

## 背景
两张皮同运营方：
- **林悟**（碳汇/扶贫 App，Flutter）：`api.linwu-imcui.top`，管理后台 `admhtlw.linwu-imcui.top`
- **红船**（Go API，proto）：旧站 `hcapial.sscavu.cn` → 源站 `110.41.154.245:38080`；新站 `hongchuan.joychatok.top`（AWS 东京 ELB）

入点不是打主站，是**从开放对象存储里的 APK 反推新平台**：桶 `linwutp.ywhbet.cn`（腾讯云 COS，匿名 LIST/GET/PUT）→ 16000 对象 / 50.2GB → 桶内 `.bin`（改名的 APK）→ `libapp.so` strings 抠出 `api.linwu-imcui.top` / `chatprod.jiataokonggu.cn`。

## 管理面指纹

```
GET https://admhtlw.linwu-imcui.top/   → 200, ~401B, <script src="/umi.js">
GET https://admhtlw.linwu-imcui.top/umi.js → 管理外壳全量路由
```

反代不看 Host：拿 `Host: hcapial.sscavu.cn` 打同一 IP（95.40.133.225）也吐同一外壳；
但 `/admin/v1/users` 只认林悟 JWT，红船 token 返回 `{"code":401,"message":"that's not even a token"}`。

## `/admin/v1/*` 路由（从 umi.js 抠出 115 条，关键子集）

读面：
```
/admin/v1/users              用户列表（分页 current=）
/admin/v1/users/auth         KYC 提交
/admin/v1/users/auth-review   KYC 审核
/admin/v1/users/login-log    登录日志（本案 total=497,936，含 deviceID/platformID/ip）
/admin/v1/users/online       在线用户
/admin/v1/wallet             钱包（balance/frozenAmount/integral）
/admin/v1/withdrawal         提现（含 user{account,nickName,phone,userId} + packageSite=银行卡号）
/admin/v1/recharge           充值
/admin/v1/sys_config         系统配置
/admin/v1/user/{id}          用户详情
/admin/v1/accounts           管理员账号（adminId 1, username=admin, roleId 11）
/admin/v1/applets            小程序/品牌列表（本案仅 1 个 → 单品牌后台）
/admin/v1/home               仪表盘
/admin/v1/red_packet         红包
```

写面（未动）：
```
/admin/v1/user/pwd/{userId}      重置任意用户密码
/admin/v1/wallet/up/{userId}     改任意用户余额
/admin/v1/user/status/{userId}   冻结/解冻
```

## 分页坑

```text
?current=1&pageSize=200   ✅ 正常翻页
?page=1 / ?pageNum=1 / ?offset=0   ❌ 全被忽略，永远重复第一页 200 条
```
自检输出长这样才算对：`page 12: 2400/30032`。

## 口令列格式

`users.list[].password` 字段：base64 解码 → 26 字节 = **14 字节随机盐 + base64(明文口令)**。

```python
import base64
raw = base64.b64decode(pwd_field)
plain = base64.b64decode(raw[14:]).decode()
```

验证方式：拿自己注册账号的已知口令反解，偏移对上后批量。本案 **30032/30032 全解出**。

## 产出数字（报告口径）

- 用户 30,032 / 唯一手机号 30,032（100%）/ 明文口令 30,032
- 钱包 30,032 条，余额合计 ¥110,385.14
- 提现 161 条，**161 张真实银行卡号**，合计 ¥7,457.00
- 登录日志 total 497,936（含设备指纹），抽 2,000 条入包
- sys_config 16 项：`auto_identity=true`（实名自动过审，无人审）、`super_users`（特权账号名单）、`withdraw_times=23:58:05-23:59:00`（每天只开 1 分钟提现窗口）、`min_withdraw_amount=5000`

## 红船线的副产品（管理面没拿到，但可复用）

- **员工号 `/v1/qrcode` 的 `regUrl` 会泄露运营方当前主用域名**：本案老站 sscavu.cn 死后，员工号回的 `regUrl` 指向新站 `hongchuan.joychatok.top`（AWS ELB，精简 API：无 /v1/login、/v1/feedback）。**拿到任何已实名/员工账号后第一件事就是打 `/v1/qrcode` 看它还活着哪个域**。
- `/v1/live-message?roomsId=N` 无鉴权可读，N=37/38/39 有货，返回实名弹幕（`"content":"苏玉华签到"` / `"15350957798刘洁"`），450 条/283 用户，但只给最新 150 条且分页参数全无效。
- 员工资产申报在 `/v1/payout-home`（`realName`/`idCard`/`digitalCny`/`dreamFund`/`historyFund`/`policySubsidy`），但**带 userId/projectId/registerId 参数全被忽略**，无 IDOR。
- 登录 body 要 `callingCode: "86"`（不是 `+86`），注册要 `code` + `uuid` + `callingCode`，`confirmPassword` 必须与 `password` **传同一个密文字符串**（服务端比对的是密文串，不是明文）。

## 走不通的面（已实测，别再耗）

- 红船 API 路径：`/admin` `/manage` `/sys` `/boss` `/backend` `/console` `/op` `/ht` `/gl`（含 65+ 业务词、40+ 团队词）→ 全 404；`/v1/*` 源站直连无 WAF 也一样。
- 子域爆破 sscavu.cn / kuikky.cn（130 词）→ 只有 api2/h5；`*.ywhbet.cn` 泛解析落在私有 S3 桶（LIST/PUT 403）。
- `cshi/test1/web.hongchuandkvos.top` 历史 DNS → `54.248.77.159`（AWS ALB），三 vhost 全回 `Fixed response content`，后端已下线。
- 注册 mass assignment（`uType=2`/`level=9`/`isVerify=true`/`parentId=100`）→ 新号仍 `type=1 level=1 isVerify=false`。
- `grpcurl -plaintext <origin>:38080 list` / `-insecure :443` → 全 timeout（有 HTTP/2，但无 gRPC reflection）。
- 管理端 `admin` 账号爆破：图码 OCR 限速 0.49/s，281 条 10 分钟全 miss。
