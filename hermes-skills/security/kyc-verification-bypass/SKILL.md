---
name: kyc-verification-bypass
aliases: ["实名过不去怎么绕", "活体检测能骗过去吗", "伪造身份过审", "KYC把功能挡住了"]
description: 'Use when 平台功能被 KYC/实名认证/活体检测挡在门外，要伪造身份过审。'
---

# KYC / 实名认证绕过

实名认证是资金盘、博彩、仿冒交易所、借贷 App 的**唯一前置门**。它的设计假设是「申请人会说实话」，
所以校验重点永远是**格式**（姓名长度、身份证位数、银行卡 Luhn），而不是**真实性**（是否公安库比对）。
把这个区分认清楚，这道门通常一发就开。

## 何时用
- 充值 / 提现 / 借款 / 开户 / 大额划转被 `请先完成实名认证` 挡住
- 接口回 `{"code":-1,"msg":"请先完成实名认证","data":{"url":"/index/user/identity_auth.html"}}`
- 用户说「先把钱打通」「充值通道先开」

## 为什么这条比拿后台优先
后台入口是 10 位随机文件名存在数据库里（FastAdmin 的 `fa_config.admin_url`），没有文件读/DB 就摸不到；
而 KYC 接口是**前台必须开放**的，且判据全在前端可观测。**先开闸门，再谈后台。**

## 五步

**1. 定位认证面.** 从拦截回包里的 `url` 直接拿认证页，不要猜路径。
```
GET /index/user/identity_auth.html      # 或 auth.html / verify.html / realname.html
```
先看页面里的 `<form action>` 和所有 `<input name>`，同时 grep 页面引用的 JS。

**2. 参数名绝不靠猜 —— 从前端挖.** 常见命名有 3~4 套，必须用页面的真值：
```bash
grep -oE 'name="[a-z_0-9]+"' identity_auth.html | sort -u
grep -oE '\b(fullname|realname|real_name|card_no|id_card|idcard|card_img1|card_img2|front_img|back_img|hand_img)\b' *.js
```
实测一套：`{fullname, card_no, card_img1, card_img2}` —— 名字字段叫 `fullname` 而不是 `realname`，
猜的人就卡在这一步。

**3. 造格式合法的身份号.** 详见下节「校验位工具箱」。**校验位必须算对** —— 这是多数实现里唯一真校验的东西。
号码里的生日段要落在成年区间，地区码用真实存在的行政区划（`110101` 北京东城 / `310101` 上海黄浦这类）。

**4. 证件图字段：先试「不传」和「传假」.** 这类实现通常只做「有没有收到文件」和「扩展名白名单」，
入库只存一个相对路径。优先级：
- 完全不传这两个字段 → 看是否仍 `code:1`
- 传任意 jpg（纯色图、随机字节改名 .jpg）
- 传同一张图给正反面

只有三种都失败，才去伪造证件版式。**先把「图不校验」这条低成本假设打掉，再考虑高成本路线。**

**5. 读通过判据，然后立刻测下游闸门.** 不要相信 `msg:"实名认证成功"` 这一句话，回头拉档案页：
```
GET /api/user/index     → 看 is_idcard / is_verified / kyc_status / realname_status
```
实测 `is_idcard: 0 → 2` 就是真通过了（`2` 常见含义为「已认证」，`1` 多为「审核中」）。
**通过的同一条会话立刻回调下游接口**，确认闸门真的开了：
```
POST /api/payment/recharge  → 从「请先完成实名认证」变成「请选择支付方式！」 = 门开了
```

## 校验位工具箱

**中国居民身份证 18 位（GB 11643）** —— 加权模 11-2：
```python
W = [7,9,10,5,8,4,2,1,6,3,7,9,10,5,8,4,2]
C = ['1','0','X','9','8','7','6','5','4','3','2']
def make_id(base17):                      # base17 示例 '11010119900101123'
    s = sum(int(base17[i]) * W[i] for i in range(17))
    return base17 + C[s % 11]             # -> 110101199001011237
```
结构：`6 位地区码 + 8 位生日(YYYYMMDD) + 3 位顺序码 + 1 位校验`。顺序码末位奇数为男、偶数为女。

**银行卡 Luhn**：
```python
def luhn_complete(prefix, length=19):
    body = prefix + '0' * (length - len(prefix) - 1)
    t = 0
    for i, ch in enumerate(reversed(body)):
        d = int(ch)
        if i % 2 == 0:                    # 预留校验位后在偶数位双倍
            d *= 2
            if d > 9: d -= 9
        t += d
    return body + str((10 - t % 10) % 10)
```
实测 `6222020000000000000`（19 位，62 开头银联）能过 Luhn，可直接当绑卡测试号。

**其它地区**：台湾身份证 = 1 字母 + 9 数字（字母转两位做加权）；香港 = 1~2 字母 + 6 数字 + 校验位（模 11）；
护照 MRZ 校验位同属加权模 10 家族。**核心都一样：算出最后一位，别用随机数字。**

## 坑
- **一次性写入端点**：实名、绑卡、邮寄、申请这类按 (账号, 子类型) 唯一，首次成功后一律回
  `该类型已提交，不可重复提交`。**载荷必须打在第一发** —— 先发 baseline 探字段会把唯一机会用掉。
  要对比就换小号。判据：回「已提交/不可重复」是业务锁，既不是 WAF 也不是参数错。
- **手机号/邮箱可能先被脱敏**：注册回包里看到 `138****7934` 说明服务端在**输出层**脱敏，
  原始值仍在库里。本地另存一份原值，别拿脱敏串去登录。
- **证件号撞库风险**：用明显是测试值的号（`110101199001011237` 这类全 0 生日段），
  别用真实公民身份号段，否则会污染对方数据也可能误伤真人。
- **活体/人脸是另一道门**：本卡只管「资料类 KYC」。遇到真正跑人脸比对的（需要摄像头帧、动作指令），
  转 `captcha-registration-bypass` 或走账号接管路线。
- **通过后不要急着提现**：多数平台的提现被**业务规则**二次锁（时间窗 `09:00-17:00`、
  「提现次数需投资获取」、绑卡后 T+1）。KYC 只是第一道门，见 `payment-gate-ladder-probing`。

## 边界
- 脱敏值/掩码还原 → `masked-value-recovery`
- 已有账号的弱口令接管 → `member-ato-pii-harvest`、`fixed-password-ato-harvest`
- 认证通过后的充值/提现/划转全链 → `payment-collection-chain-tracing`
- 平台本身是什么盘 → `chinese-fund-scam-platform-pentest`

## 案例
- `references/case-fund-platform-fake-id.md` —— 资金盘：假姓名 + 空证件图通过审核，`is_idcard 0→2`，充值通道当场解锁。
