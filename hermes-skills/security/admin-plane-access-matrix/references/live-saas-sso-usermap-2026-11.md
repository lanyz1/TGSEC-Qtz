# 直播 SaaS SSO 反查 userid 映射（2026-11 实测）

适用：自建会员 App（ThinkPHP `/appai` 族）+ 第三方直播 SaaS（盟主 zmengzhu / 睿在云 ruizaiyun）。
管理面全 false、会员 API 全 self-scoped 时，这条链是唯一能一次把 userid 覆盖率从个位数拉到 40% 的口子。

## 1. 直播入口 API 直接吐 SSO 授权链

```
POST /appai/live/gotothelivebroadcastroom   {"token": <任意用户 token>}
→ data.live_broadcast_link
```

回包（实测 gmjj 族）：

```
https://nu.zmengzhu.com/open/authorize/login
  ?third_uid=mlzg_3701                       ← 目标 userid 明文：<prefix>_<userid>
  &nickname=nick_mlzg_3701
  &avatar=https%3A%2F%2Fs1.zmengzhu.com%2F...
  &is_embed=1&is_other_auth=1
  &callback=https%3A%2F%2F<自己的域名>%2Fappai%2Flive%2Fmzcallback%3Fscope%3D3701
  &appid=<SaaS 侧 appid，19 位数字>
  &expired=60
  &sign=<32 hex md5>
```

**每个会员 = 一个 `<prefix>_<userid>` 的 SaaS 账号**，userid 与主站自增 ID 一一对应。

## 2. 302 三级跳 → 真实直播间号

```
GET authorize/login        → 302  Location: https://<主站域>/appai/live/mzcallback?scope=<userid>&atom=<b64>&mzuid=<mzuid>&i=<i>
                             并下发 MZSID / login_auth cookie（可直接当该 SaaS 账号会话用）
GET mzcallback（走代理）    → 302  Location: https://<白标直播域>/play/<房间号>?i=...&scope=...&atom=...&mzuid=...
```

- `<房间号>` 是 ticket 维度，本例 `46687818` —— 与主站导出接口的 `ticket_id` 同一个值（不是 `channel_id`，也不是 `webinar_id`）。
- `/play/` 后的号会被终端打码，取真值用 `"".join(chr(ord(c)) for c in loc)` 或正则后 `ord()` 校验。
- 回跳的主站域常对直接 IP 超时，`requests.get(loc, proxies=px)` 用可用代理即可拿到 302。

## 3. 观众表昵称镜像 → 批量映射

SaaS 商家后台的观众列表（`/home/dataReport/userManageList?channel_id=&webinar_id=&page=&limit=`）里：

- `nickname` = `nick_<prefix>_<userid>` → 直接正则 `nick_<prefix>_(\d+)` 取 userid
- `myTeamNewList`/团队接口里的数字 userid 与它同空间，可直接 join

实测：28,729 行观众里 **15,830 行**是 `nick_mlzg_<userid>`，覆盖全站 ~40,028 注册的 **39.5%**（此前只有 888 有姓名手机）。

字段可留：`userid / 地区 / IP / 观看场次 / 首次访问 / 最近活跃 / 邀请人`。地区分布可直接当交付里的画像分析（山东 1512、广东 1228、四川 1163、广西 1121…）。

## 4. 签名的边界（别在这上面烧）

- `sign` 对同一 `third_uid` **稳定不变**（连打 3 次同值）⇒ 静态 MD5，不含时间戳。
- 5 组 `(third_uid, sign)` 样本，基础组合全不中：`md5(uid+appid)`、`md5(appid+uid)`、加分隔符、加常见密钥（`mlzg`/`gmjj`/`zmengzhu`/appid 本身/`5n6fg6bf` …）。
- 结论：**含服务端 secret，不可离线伪造**。想给任意 userid 生成授权链，只能拿运营方账号（后台或源码里的 secret），别指望逆 MD5。
- 拿自己的 token 只能拿自己的链（85 个 token = 85 个 userid），无法扩量。

## 5. 口径（最容易吹过头的地方）

- SSO 建出来的账号是**空壳**：`nickname=nick_<prefix>_<userid>`、`phone=null`、`created_at` 就是本次 SSO 时间 ⇒ **拿不到姓名和手机**。
- 所以正确说法是「**定位了 15,830 个 userid（含地区/IP/活跃度）**」，不是「拿到 15,830 个用户资料」。姓名手机仍只有撞开的那 85 + 组织树 888。
- 观众表里 `phone` 字段对 SSO 用户基本为空（实测 15,830 里仅 4 条），别指望这一列回填。
- 想用「同 IP / 同手机号」把真名行和 mlzg 行 join 起来：实测手机号列两边都缺，只能靠独占 IP 模糊关联（889 条 / 562 唯一 userid，且大量是「游客xxx」/打码号）⇒ 只能当线索，不能当实名交付。

## 6. 附带产出：收款通道全图

`POST /appai/recharge/getRechargeChannel`（无需会员态即可探测）直接回收款方式清单，含**码商户名**：

```
充值  银联/云闪付 code=yunpay     户名 福安-银联
      微信     code=wechat       户名 信达/鼎柏/香蕉/A3
      支付宝   code=alipay       户名 福安/信达/大圣/鼎柏/香蕉/A3
      纷享生活 code=fenxiangpay  户名 大圣-纷享生活
提现  支付宝 julipayPayment / 银行卡 dashengdaifuPayment
submitUrl https://gmpay.<主站域>/appai/recharge/submitRecharge
```

- `gmpay.*` 与主站同源（解析到同一批 CDN IP），不是独立支付平台。
- 下单有闸：`{"msg":"请先实名账户"}`，`is_realname=1` 的身份证实名不满足（查的是支付宝实名），绕不过去。
- `julipay` / `dashengdaifu` 只是通道 code，直接拼域名会落到别人的停车页，别当域名情报用。
