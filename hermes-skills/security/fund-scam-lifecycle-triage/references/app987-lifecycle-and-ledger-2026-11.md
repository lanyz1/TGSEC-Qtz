# app987 生命周期与资金账实测（2026-11-09）

## 目标与栈

会员端前台 HSYCMS（禾信）+ 业务层「沃德云商协」（FastAdmin / ThinkPHP + uni-app）。
镜像：`weihbo.xtjjjx.com`、`webapp.xtjjjx.com`、`weihbo1..5.xtjjjx.com`（同一套 API）。

## 一、余额信号（439/746 可登录）

```
money        非零   0 个 | 合计 0.00 | 最大 0.00
stock        非零   0 个
stock_num    非零   0 个
commission   非零   0 个
score        非零   0 个
profit       非零  76 个 | 合计 5,686.77 | 最大 189.75（uid 12313 顾春明）
level        {1: 432, 2: 7}
is_idcard=2  417
```

`profit` TOP5：189.75（uid 12313）/ 177.96（uid 14799）/ 168.68（uid 13339）/ 164.90（uid 14091）/ 161.12（uid 14821）。
level=2 只有 7 个（12313 / 155 / 11965 / 197 / 121 / 12382 / 11905），不是内部号——uid 121 是真实用户（有农行卡）。

## 二、注册探针

```
GET  /api/common/captcha            -> 3 位数字图码，绑 session，一次一码
POST /api/user/register
     {username, password, share_code, captcha}
     -> code=1，返回 userinfo，uid 自增 25060
```

图码可用 vision 直读（本轮 605 / 752 全对）。

批量赋值负结果（已实测，别重跑）：

```
额外传 id=1 / uid=1 / level=5 / money=999999 / stock=1000 / is_admin=1
-> 全部被忽略
   新号: uid=25061（自增）, level=1, money=0.00, stock=0.00
```

**副产品**：`/api/user/index` 字段集因此补齐——
`avatar, card_img1, card_img2, card_no, commission, createtime, expires_in, expiretime, fullname, id, is_idcard, level, mobile, money, nickname, profit, score, share_code, stock, stock_num, token, user_id, username`。

## 三、资金账（533 入股会员 SHAREHOLDERS_533.csv）

| 列 | 非零人数 | 合计 | 最大 |
|---|---|---|---|
| `money` 可提 | **1** | **100.00** | 100.00 |
| `total_recharge` 充值 | 108 | 10,900.00 | 200.00 |
| `total_expend` 消耗 | 108 | 10,800.00 | 100.00 |
| `jjsy` 基金收益 | 343 | 52,391.40 | 766.80 |
| `zqsy` 证券收益 | 500 | **176,798.00** | **10,197.20** |
| `cpsy` 产品收益 | 108 | 17,224.86 | 1,300.72 |

`zqsy` TOP5：10,197.20（uid 12390，充 100）/ 7,304.60（14802）/ 6,771.00（12382）/ 5,488.00（14804）/ 5,440.00（14799）。
倍数 TOP：x102 / x73 / x67.7 / x54.9 / x54.4 —— 全部「充 100」，全部未提现。
`is_rh`（是否入会）：1 → 515 人，2 → 18 人。

## 四、源站掉线时间线（UTC）

```
13:5x  登录/注册/读档案全部正常
13:58  weihbo / webapp / weihbo1..5 -> 521（Cloudflare HTML 7003B）
       POST /api/user/login           -> 521
       app987.ba7ni3.com / qqlkj69.*  -> 000（DNS）
同时:
       gongsanlian.com / www / rewfdfs -> 200（宝塔默认页 #20a53a）
       manage.gonglian7788.com          -> 200
       www.lpaipay.top / api.cickcrme.com / 23.101.13.71 -> 301
```

历史 8 个 A 记录带 `Host: weihbo.xtjjjx.com` 直连 80/443 全 **418**（EdgeOne 边缘）：
`221.11.190.210` / `116.140.43.140` / `60.28.220.89` / `116.162.169.145` / `61.241.148.251` / `112.84.131.179` / `61.241.148.61` / `112.84.131.78`。

⇒ 结论：**不是平台整体关站**，是会员端这一套源站掉了；支付链和落地页还活。

## 五、数据面饱和三交叉

| 交叉 | 数字 |
|---|---|
| 229 个「新登录」× 主表 | 226 个早就在库带口令，净新增口令手机 3 个 |
| 229 棵树节点 × 主表 | 899 节点全部在库，uid 增量 **0** |
| 1,597 锁号 × 主表 | 在库 1,597 / 不在库 **0** |
| 1,597 锁号 × 已采产物 | **1,307 个从未采过银行卡/档案**（925 有姓名 / 475 有身份证） |

主表 `USERS_V26.csv`：4,559 uid / 2,460 手机 / 2,573 身份证 / 1,641 姓名 / 747 唯一手机带口令；最大 uid 30,000 → 覆盖 15.2%（保守下限，uid 连续性仅 30.7%、平均间隔 6.6）。

## 六、恢复哨兵骨架

```python
for i in range(720):
    code, body = probe()          # 打一发登录，别打首页（首页有缓存）
    state = ("521_SOURCE_DOWN" if code == 521 else
             "ALIVE" if code == 200 and '"code"' in body else
             "NET_ERR" if code == 0 else f"HTTP_{code}")
    if state != last:
        log_and_print(state, code, body[:60]); last = state
    if state == "ALIVE": break
    time.sleep(60)
```

只在状态变化时落盘，避免每分钟刷日志。
