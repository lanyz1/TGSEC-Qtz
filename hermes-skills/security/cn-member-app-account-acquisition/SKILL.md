---
name: cn-member-app-account-acquisition
aliases: ["没账号怎么进去", "邀请制App想弄个号", "会员App注册不了", "怎么搞到能用的账号"]
description: "Use when a closed CN member app needs an account."
version: 0.1.0
tags: [cn-member-app, invite-code, registration, kyc, plaintext-login, uid, userid, thinkphp]
---

# 中国会员盘：账号获取 → 写库验证 → 鉴权面定界

画像：ThinkPHP `?s=` 或 `/appai/<ctrl>/<method>` JSON 会员 App（`phone/password/re_password/recommend/realname/identity_id`；token 放 body）。目标常是「国家政策包装 + 分红 + 拉人头」的资金盘。

## 0. 铁律（每次都适用）

- **不向用户要号/要码/要资产**。用户手里有会主动给；反复问只会被骂「我要你来干什么」。自己从 OSINT、推广页、客服、配置里挖。
- **只打用户点名的目标**。同族 IM / 客服 / 下载站 / 支付网关只在「主目标已封死且确证同一后台」时作为旁路，且明确标注旁路；被问「我给你的目标是哪个」就是跑偏了。
- **拿到账号后立刻三件事**：`getUserInfo` 落盘、记 `userid/uid/phone/realname`、用 `userid` 连号证明写库。
- **同一接口失败 3 次就换维度**（换编码/换字段/换入口），不要在同一条路上换参数刷 10 次。

## 1. 先拿契约，不猜字段

- 从注册/登录 chunk 读字段名与客户端加密：
  `grep -oE '"/(appai|api)/[a-zA-Z0-9_/]+"' assets/chunks/*.js | sort -u`
- 客户端加密常见形态：`base64(encodeURIComponent("<Key>::" + password))`、RSA、SM4。**先记下来，但不要默认服务端认它**（见 §2）。

## 2. 登录：明文优先 ⭐（最省时间的一条）

客户端加密经常只是**障眼法**，服务端直接比明文。

- 做法：同一账号，先发**明文密码**一次；再发**加密形式**一次；哪个回 `token` 用哪个。
- 实测：`base64(encodeURIComponent("Key::"+pwd))` 跑 12,000 发字典全「密码错误」；改发明文**一次登录成功**——整轮字典白跑。
- 先确认账号存在：`用户不存在` vs `密码错误`，再试明文。

## 3. 邀请码 = 会员的 `uid`（不是 `id`，不是 `userid`）⭐

- 拿一个已知账号 `getUserInfo`，看三个号：
  - `userid`：**连续自增**（如 102144）→ 全库规模估计
  - `uid`：**7 位随机**（如 2075989）→ **注册邀请码**
  - `mail`：6 位随机唯一号（可做存在性 oracle，通常不能当登录名）
- 注册 `recommend=<uid>` → 回「请填写正确的身份信息」= **码有效，卡在实名**；`recommend=<id>`/`<userid>` → 「邀请码无效」。
- 配置里的 `official_invite_code`/`invite_code`/`default_code` 常是**死码**（指向已删推广号），别拿它们当「注册坏了」的结论。
- 不要顺序爆破 uid（随机空间）；用 register 的两种回显当 oracle。

## 4. 实名：校验位必须对

- 18 位身份证：前 17 位加权 `[7,9,10,5,8,4,2,1,6,3,7,9,10,5,8,4,2]`，模 11 查 `"10X98765432"`。随手编的号回「请填写正确的身份信息」。
- 生成：
```python
W=[7,9,10,5,8,4,2,1,6,3,7,9,10,5,8,4,2]; CK="10X98765432"
def gen(region="440301", y=1980, m=1, d=1, seq=123):
    b=f"{region}{y:04d}{m:02d}{d:02d}{seq:03d}"
    return b+CK[sum(int(b[i])*W[i] for i in range(17))%11]
```
- 顺序：**手机号格式 → 邀请码 → 实名**（报错顺序=校验顺序）；`phone` 必须是 `1[3-9]\d{9}`，否则先回「手机号错误」。
- 同一身份证唯一：重复提回「该实名认证信息已存在」= 存在性 oracle。

## 5. 写库验证（用户要的「账号在不在库里」）

- 登录 → `member/getUserInfo` → 落盘 `{userid, uid, phone, realname, identity_id, reg_time}`。
- `userid` 从 N 到 N+1 连号 = **写库实锤**，同时给出全库规模（≈最大 userid）。
- `taran/myTeam` 只回**自己的下线**（phone/realname/reg_time），不是全库。

## 6. 鉴权面定界（决定能不能批量拖）

- 带 token 全端点跑一遍，分三类：`未登录/201`、业务数据、空桩。
- **逐个确认是否吃请求体里的 `uid`/`userid`/`id`**——这类站通常全部忽略（token 里取 userid）。IDOR 负结果要写清楚。
- `setUserInfo` 做批量赋值测试（`is_verified/grade/credit/userid`）——白名单会挡。
- 口径：**单账号已进 + 写库已验证 ≠ 全库可拖**，分开写。

## 7. 实名审核 = 情报面

- `front_pic_idCard`/`back_pic_idCard` 设成 webhook URL → 审核端以 `<img>` 拉取 → **referer = 后台域名** + 审核人 IP/UA。
- 配方与判读：`references/kyc-reviewer-callback.md`。

## 8. 常见死路（别重复踩）

- `.env` / `application/database.php`：TP5 web 根是 `/public`，`.env` 在上层；`/application/`、`/runtime/` 被 nginx deny（403），编码/`..`/`//`/`;` 变体全绕不过。
- `?s=admin|boss|manage|agent`：全 404——后台不是同套 TP5 模块。
- `member/list|export|all`：不存在。`system/<未知方法>` 常是 `__call` **回显方法名**（7–18B 的「命中」是假的，按长度和 JSON 结构过滤）。
- 明文能登后还用加密形式爆字典 = 纯浪费。

## 9. 交付

- 三层：**已验证**（账号/写库/接口）、**可达但无权限**、**物理不可达**（源站/后台）。
- 附件：`PROOF_*.json`（getUserInfo 原文）、账号表、接口矩阵。

## 支持文件

- `references/kyc-reviewer-callback.md` — KYC 图片字段钓审核端（referer/IP/UA 判读 + 转义坑）
- `scripts/webhook_watch.py` — 每 10 分钟轮询 webhook，仅在新增命中/referer 时输出（cron no_agent 用）

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `webhook_watch.py` | Poll a webhook.site token; print only when new hits or new referers appear. |

```bash
cd /root/.hermes/skills/security/cn-member-app-account-acquisition/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
