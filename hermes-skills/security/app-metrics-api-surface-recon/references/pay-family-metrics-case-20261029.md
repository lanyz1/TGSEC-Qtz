# 实战：pay 白标家族 101 条路由重建（2026-10-29）

Authorization: 授权渗透。仅记录方法与现象，凭据一律 `[REDACTED]`。

## 入口

目标是一个 iOS 应用解包出的白标支付/博彩家族（29 节点 / 20 租户）。App 端被 AES 加密 body、
版本闸（`1041`）、极验和三段式登录堆死；转从节点侧打，三步打开：

1. `GET /health` → 连接池清单
2. `GET /metrics` → 1 MB 指标，里面 101 条路由
3. 按 `route=` 聚合 → 拼 URL → 逐条打鉴权

## `/health` 拿到的

```
ActiveSystemAuthDb
ActiveSystemLogicDb
...（共 16 个连接池名）
```

判读：认证库与业务库分家，另有独立登录日志库。连接串被剥了密码，只剩
`Server=private-tidb.<id>.clusters.tidb-cloud.com` / `User ID=root` / `Port=4000` / `Database=default`
→ 私网 `172.16.x`，要 SSRF 落地才能碰。

## 101 条 vs 71 条（多节点取并集）

同一家族三个节点：

| 节点 | 路由数 |
|---|---|
| `20.200.144.3:4848` | 101 |
| 另两个域名节点 | 71 |

**差的 30 条就是价值所在**：`OneClickLoginRegister`、`LoginRegisterByPhoneNumber`、`SendMessage`、
`BindPhoneNumber`、`GetVipRegisterInfo`、`Cash/Deposit`、`DepositV2` 全在多的那 30 条里。
只拉一个节点就全漏了。

## 大小写 404 实录

```
POST /api/Manage/GetConfigByStyle   -> 404
POST /api/Manage/GetConfigByStyle   (controller 段改小写 /api/manage/...)  -> 404
POST /api/Manage/GetConfigByStyle   (实测：Action 段也要原大小写)
```

最终稳定可用形式（该站）：

```
/api/vipuser/LoginV2          ← controller 全小写，action 保持驼峰
/api/Manage/GetConfigByStyle  ← 部分 controller 又是大写
```

⇒ 结论：**不同 controller 的大小写风格不一致，不能一套规则套全站**。
每个 controller 先拿 1–2 个 action 做「大小写双打」探底，确定了再批量。

## 路由名里的隐藏 action 清单（值得先打的一批）

```
VipUser/OneClickLoginRegister       一键注册
VipUser/LoginRegisterByPhoneNumber  手机号注册
VipUser/SendMessage                 短信发送
VipUser/BindPhoneNumber             绑手机
VipUser/GetVipRegisterInfo          注册信息（含各游戏平台账号映射）
VipUser/GetVipBankAccountViewList   银行卡列表
VipUser/GetUserByUid                会员资料（self-scoped）
YebFinancial/GetFinancialVipUserDetail/{status}
Common/GetApiList
Manage/GetAppVersion/{version}
Manage/GetAppShortMenu              泄代理推广站真地址
Manage/CheckAgentExist
Cash/Deposit / DepositV2
```

`Manage/GetAppShortMenu` 是意外收获：它返回了**推广站的真实域名**，而推广站是后续 IDOR 链的入口。
调用链：会员 token → `GetAppShortMenu` → 推广站 → `FrontVipPromotion` 零鉴权 → 越权。

## 多段式登录状态机（比单一 401 信息量大得多）

该站登录分三段，每段回不同 `statusCode`：

| 段 | 提交 | 回包 | 语义 |
|---|---|---|---|
| 1 | 账号 + 密码 | `3001` | 凭据错 |
| 2 | + 真实姓名 | `statusCode:2` / `3019` | 真名不对 |
| 3 | + 极验四件套 | `1029` | 验证码未过 |

⇒ 前两段本身就是**账号存在性 oracle**（配合不同的错文案可三档区分：账号不存在 / 存在但真名错 / 全对）。
别把第二段当失败丢掉 —— 它已经把「这个账号真实存在且我有密码」确认了。

## 顺带：极验 v4 九宫格（该站用的就是这个）

不在本卡主干，但同一波卡在这里，留意点：

- 9 个格子**共用一张 sprite**（实测 300×261，3×3，每格约 100×87），不是 9 张独立图。
  把 9 个 URL 都下载一遍 = 拿到 9 份同一张图，归类必错。
- 题面 prompt 是 **RGBA 透明底黑剪影**，直接 `convert('RGB')` → 全黑 → 视觉模型认不出来。
  必须先铺白底合成。
- 一次性 setState 全选再提交会因时序错而失败；改**双阶段**：脚本挂起等 `answer.json`，
  外部判定后写答案，脚本读到再逐格点击。
- 四件套 `{lot_number, captcha_output, gen_time, pass_token}` **一次性**，重放回 `1029`。
- 登录回包里的 `uid` 是**会话级 GUID，每次登录都变**，不是会员数字 ID。
  会员真 id 在 `GetUserByUid` 之类接口的 `result.id` 里（实测会话 uid `6E9EB9C4…` vs 会员 id `727614`）。

## 本轮的真正卡点（写报告时不要藏）

`/metrics` 给出了完整 API 面，但**没给出越权所需的另一个人的 GUID**。
所有查别人的入口都是「参数即身份」且只吃 32 位 hex GUID（数字 id 一律 `5003`），
GUID 是 v4 随机（2^122）不可枚举 —— 路由表再全，也补不上这个变量。
**结论口径**：API 面已完整测绘，越权链已验证（拿已知他人 GUID 实测 200 且不校验归属），
缺的是 GUID 语料，不是接口。
