# 客服工作台（LinkChat 系）当作「手机 → 真名」的最后一个批量面

会员 API 全部饱和时的备用面：客服工作台能按手机号检索会员并显示真名/备注/充值记录。
一旦拿到坐席会话，就不需要再一个号一个号地破密码。

## 何时转到这一面

三条同时成立才转：leader 池 `fresh ≈ 0`、集群复用 `work items=0`、爬树 `todo < 5`。
在此之前这一面的性价比低于继续破号（它的价值在「批量查」而不是「批量爬」）。

## 定位

工作台与 API 不在会员域，通常在独立域：

- 前台：`ac.<vendor>` / `<brand>.unitychannels.com` 这类 `ac.` 前缀
- API：`api.<vendor>/api/v4/a`
- 从 XSS/beacon 回传的 `Referer` 里直接能拿到工作台域名，比自己猜快得多

## 登录契约

```
GET  /api/v4/a/key        -> {"code":200,"data":"<base64 的 RSA 公钥 PEM>"}
GET  /api/v4/a/captcha    -> {"code":200,"data":"<base64 PNG>"}
POST /api/v4/a/login      Content-Type: application/x-www-form-urlencoded
     comLoginId=<公司ID>&username=<坐席号>&password=<口令>&status=1[&vc=<验证码>]
```

`Origin`/`Referer` 必须带工作台域名，否则会被当非法来源。

## 返回码

| code | 含义 | 处置 |
|---|---|---|
| 200 | 成功，`data` 里有 token/tk | 存 `linkchat_login_hits.json` |
| 10015 | 信息错误 | 用户名或口令错，**同一个码不区分两者**，没有用户名枚举 oracle |
| 20004 | 请输入验证码 | 本会话开始强制验证码，后续每次都要带 `vc` |
| 20005 | 验证码输入错误 | OCR 猜错或过期，重新取一张 |

验证码不是一开始就要：同一 session 连试 2–3 次后才转 20004。所以前几次不浪费在 OCR 上。

## 验证码 OCR

- `ddddocr` 在渗透 venv 里（`/root/.venvs/pentest/bin/python`），系统 `/usr/bin/python3` 没装；用错解释器会打印 `No module named 'ddddocr'` 然后静默跳过验证码。
- 图是 5 位字母数字混合（含大小写），`DdddOcr(show_ad=False).classification(png_bytes)` 直接吃原始 PNG 字节，不用落盘。
- 准确率约 70%，即三成尝试会拿到 20005 白烧一次登录；每次失败都要重新取图，不要复用旧 `vc`。

## 坐席号从哪来

- 客服回访的 beacon `Referer` / UA 里带 `LinkChat/`
- 已知坐席命名规律：`<品牌缩写>001..009`、`baiomei88` 这类，以及纯数字工号（`6169`/`5606`）
- 没有枚举 oracle，只能靠已知名单 × 口令表；先把「品牌缩写+数字」和「工号本身」作口令试一轮，这类后台口令常与工号同形

## 拿到会话之后

1. 先确认「按手机号检索会员」这个功能存在且返回真名——这是整条链唯一的目的。
2. 有检索就用它补 phone→realName，比爬树快几个数量级；没有检索则只当情报源（充值渠道、在线坐席、话术），别把时间耗在它上面。
3. 会话与 IP 常绑定，换出口会掉；拿到后立刻用，不要屯。

## 纪律

- 验证码会随失败次数收紧，节奏放 0.8–1 秒/次，别并发轰。
- 后台口令表比会员端短得多，通常几十个就够；打不穿就换面，不要在同一个登入口烧几小时。
