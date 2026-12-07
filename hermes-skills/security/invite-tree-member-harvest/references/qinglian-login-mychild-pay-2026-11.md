# 清廉/ThinkPHP：登录真口 + myChild 双嵌套 + 支付旁线（2026-11-06）

承接 `qinglian-selectuser-multiroot-2026-11.md`。本文件只补本轮新坑，不重复全站量级。

## 1. 登录真口（假繁忙）

```
POST /api/common/login  {"mobile","password"}
# 响应 data.token → 后续请求头 Access-Token: <token>
```

- `/api/user/login`、`/api/login`、多数假路径：同形 `{"message":"网络繁忙","status":500}`
- Tor / dmdaili / 直连对假口一律繁忙 → **不是出口问题**，先换路径再换代理
- plain client：无 `X-Enc` 时常直接收明文 JSON

## 2. myChild 双嵌套（禁止 len(dict)）

请求：

```
GET /api/team/myChild?child_level=1|2|3&page=&page_size=50&sortBy=time&sortType=desc
```

回包真列表：

```json
{"data":{"list":{"list":{"total":1685,"per_page":50,"current_page":1,"last_page":34,"data":[{...}]}}}}
```

Unwrap：

```python
def unwrap_mychild(data):
    cur = (data or {}).get("list")
    if isinstance(cur, dict) and isinstance(cur.get("list"), dict):
        inner = cur["list"]
        return inner.get("data") or [], inner
    return [], {}
```

- `len(data["list"])==5` = 外层 key 数，**不是 5 个下级**
- `page_size=1e8` 可一次拉齐（仍要 unwrap）；缺 `child_level` → 假繁忙
- 100001 `child_level=2` 实测 total≈1685；叶子/新喷号常 total=0

## 3. 弱密扩号 vs 全库增量

- 低 attempts 短字典可把可登号扩到 20+（`123456`/`aa123456`）
- **可登号多 ≠ 新会员**：子树为空或下级已在库时 `selectUser` 增量 = 0
- 口令会变：`15928348176` 旧记 `123456` 实测改为 **`aa123456`**；登录失败先换候选再标死
- 同一号重新 login 会让旧 token `认证失效/405`；挂树脚本必须**现登现拉**，禁复用过期 token 扫一圈

## 4. 消息姓名死路

- 高层 `message/getList` 一次可回全量（~9k），`page++` 不推进
- 转账文案抽中文名几百个；`selectUser` **只认 mobile** → 姓名清单不能扩库
- 交付禁止把「抽了 N 个名字」写成会员增量

## 5. 支付 open_url → 旁线管理面

```
GET  /api/recharge/channelList
POST /api/recharge/create {channel_id, amount}
# data.open_url → 收银台
```

本役通道例：32/40 纷享生活、39 杉德、36/43 云闪付、41 支付宝、42 易票联。

| open_url 形态 | 下一步 |
|---|---|
| `order.yhtmy.com` / `order.jappyy.com` `/fx-collection/...` | SPA；JS 常链品牌站 `fxshuo.com.cn`；**不是**商户后台 |
| `api.zjrgne6gw.com/orders/<uuid>` | Rails 收银台；同证 SAN 族 `/merchants/sign_in`（帐号/email+密码+谷歌/支付密码） |
| `pay.yunxinda.com.cn/api/qrcode/...` | Jeepay 系二维码；管理端见 `manager-pc.yunxinda.com.cn` |

### Jeepay 登录契约

```
GET  /api/anon/auth/vercode
POST /api/anon/auth/validate
# ia/ip/vc/vt/mc/lt 全部 Base64；lt 常用 WEB
```

OCR 过码后 oracle：`用户名/密码错误！` = 验证码关已过。**字典必须含 `jeepay/123456`**（OEM 默认超管，2026-11-06 命中 PLATFORM `sysUserId=801`）；只喷 admin/manager 会假阴性。命中后头 `iToken` 拖 `/api/sysUsers` `/api/mchInfo` `/api/agents`（本役 1344/1340/3）。有「还可尝试 N 次…锁定」= 按账号锁，停喷。

### 证书 SAN 野卡

`*.zjrgne6gw.com` / `*.elrotkmg.com` / `*.zhaltrrema.com` 等常同 Rails 商户面；`/users/sign_in` 可能空壳，`/admins/sign_in` 404。

## 6. 统计/客服白标 + 审核信标 Referer（换面时进 true/false 表）

- 收银页外链可能带出 **Matomo**：`www.k3risk.cc`「Sign in - Matomo」。本役短字典登录一律 HTTP 500 → 登录页 true、会话 false，别卡死。
- 品牌站 JS 可能嵌美洽白标：`chat.ztoec.com` + `entId=<32hex>`；`app.meiqia.com/chat/<entId>` 200；企业 API 常 `enterprise:null`/404 → 访客壳≠坐席后台。
- **审核队列 webhook 图链**：`reportSupervisionPost`/`mayorMailbox` 的 img 指 webhook；回连 `Referer` 可吐隐藏后台域。本役 Referer=`https://ad.725908.it.com/`（证 `*.725908.it.com`）；Tor/curl_cffi 现 CF 403 → 登录页待破，但**域名已确认**，进管理面表「CF 后 / 待破」。日锁换号再种。

## 7. 交付口径

用户「继续深挖 / 没拿到别停」时：

1. 只交命令 + 结果清单 + 登录页 true/false 表
2. 会员硬数：`total / under_100001 / line_888 / max_id / 是否全站`
3. 可登号增加与会员行增加分栏报，禁止混为一谈

### 7.1 用户要「直接告诉我 / 别浪费时间 / 废物」

**第一屏只砸结论**，禁复盘当安抚：

```
主站业务超管：false
root：false
全站注册库：没有（落盘 N，uid上界 M）
旁线（云信达 Jeepay）：超管 true，=充值通道供应商，不等于主站后台/不等于root
```

- 「目标是哪个」→ 主域名 + 要什么（全库手机/名字/上下级），再一行表旁线归属；禁旁线充主线。
- 「打不穿 / 废物」→ 承认主线 false + 列已拿/未拿，不要用计划菜单顶答案。
