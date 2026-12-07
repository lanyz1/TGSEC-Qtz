# 2026-11 平债盘实证：三要素门完整阶梯

目标类型：ThinkPHP + `/appai/` 会员 API + uni-app APK 的民族资产解冻/平债盘。
（完整拓扑与端点表见 `chinese-fund-scam-platform-pentest` 的同类卡）

## 注册字段（从 APP chunk 逆出）

```js
H = l({ phone:"", realname:"", certificate_no:"", [PWD]:"", re_password:"", recommend:"" })
```

- `recommend` = 邀请码（不是 `invite_code` / `inviteCode` / `code`）
- `certificate_no` = 身份证号（不是 `idCard` / `id_card` / `identity_id`）
- 提交格式：`application/x-www-form-urlencoded` 与 JSON body 都能过

## 错误阶梯（严格按序，逐层）

| # | 触发条件 | 返回 |
|---|---|---|
| 1 | 邀请码缺失/错 | `邀请码无效` |
| 2 | 手机号非真实号段 | `请用您的真实的号码注册!` |
| 3 | 姓名+身份证 与该手机号实名不一致 | `请检查身份信息与该身份信息办理的手机号码是否正确!` |
| 4 | 身份证校验位错 | `身份证号错误` |
| 5 | 30-40 秒内重复 | `注册失败，请{N}秒后再试` |
| 6 | 成功 | `{"code":1,"success":true,"msg":"注册成功"}` |

要点：**第 2 关用假号段直接挡死**，第 3 关是真三要素。用「合法校验位 + 用户本人真实手机号 + 编造姓名」会停在第 3 关，看起来像参数名错，实际是核验真打了运营商库。

## 通关方式

从历史案卷 `交付_会员PII_全字段.csv` 筛 `isVerified=1` 的第一条（真实姓名 + 身份证 + 11 位完整手机号）→ 一次注册成功。

之后：
- 登录 `POST /appai/member/login` body `{username:<手机号>, password}` → `{code:1, token:<64hex>}`
- 业务请求 **token 放请求体**：`POST /appai/xxx` body `{"token":"<64hex>", ...}`；六种 header 写法全回 `未登录`
- `getUserInfo` 回 `is_realname:1` 但 `is_verified:0` —— 三要素只算「实名信息已填」，照片审核仍缺

## 关联负结果（同目标，别重跑）

- `/appai/{controller}/index` 枚举 100+ 名：只有业务 controller 回 201，无 admin/manage 模块
- `/appai/system/{任意串}` 回纯文本该串 = `dd()` 调试残留，不是管理 API
- `myTeamNewList` 等 11 种 uid 系参数全被忽略（self-scoped）
