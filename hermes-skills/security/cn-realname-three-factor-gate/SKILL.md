---
name: cn-realname-three-factor-gate
aliases: ["实名要姓名身份证手机", "三要素对不上过不去", "实名认证一直卡住", "姓名身份证手机号都要"]
description: "Use when CN realname gate checks name+ID+phone."
version: 1.0.0
tags: [cn, realname, kyc, three-factor, registration-gate, fund-scam, member-api]
---

# 运营商三要素核验门（姓名 + 身份证 + 手机号）

注册或实名时平台把三元组丢给运营商实名库比对。**本地合成/格式合法的身份证过不了**——这是与「只校验校验位」的假门最根本的区别。

## 参考文件

本卡内容在 `references/`，共 1 件：

- `references/appai-pingzhai-3factor-case.md`（2.2K）— 2026-11 平债盘实证：三要素门完整阶梯

## 三种实名门，先分清再动手

| 门型 | 指纹文案 | 合成身份能否过 |
|---|---|---|
| 纯格式校验 | `身份证号错误` | ✅ 本地算 mod11-2 校验位即可 |
| **运营商三要素** | `请检查身份信息与该身份信息办理的手机号码是否正确!` / `身份信息与手机号码不匹配` / `姓名与身份证不符` | ❌ 必须真实一致的实名三元组 |
| 人工审核 | 提交即入库，回 `待审核`，无即时结论 | ✅ 先入库等审 |

看错误串就能分型，不要看状态码。

## 三要素门的唯一可靠破法：跨案卷实名三元组复用

前提：这类平台（资金盘/白标博彩/会员盘）批量部署，核验接口调的是同一批运营商数据源；**同族任一盘导出的实名数据就是其他盘的注册通行证**。

1. 在历史案卷导出里筛 `isVerified=1`（或 `is_realname=1`）且 `姓名 / 身份证 / 完整手机号` 三列齐全的行。
2. 本地先校验身份证 mod11-2 校验位，剔掉脏数据。
3. 用该三元组注册。先拿一条试，别占主号——成功后该手机号就绑在目标平台上了。
4. 注册成功立刻登录取 token，再谈数据面；**三要素通过 ≠ 实名完成**，多数盘还要传身份证正反面（`front_pic_idCard` / `back_pic_idCard`）才置 `is_verified=1`。

反例：拿本地现生成的合法校验位号码去撞 → 一直回「身份信息与手机号码不匹配」，看着像参数错、实际是核验真打了运营商库，换号码也没用。

## 坑

- **字段名必须从客户端 bundle 读，不许猜**。`realname` / `certificate_no` / `recommend`（邀请码）这类名字猜错时会回「请填写真实姓名和身份证号和手机号」——看起来像缺参，实际是参数名不对。注册页 chunk 里的表单对象通常是一整行 `l({phone:"",realname:"",certificate_no:"",...})`，grep 一个特征字段（如 `re_password`）就能定位到文件。
- **限速常是 30-40 秒级且按手机号键**，连发只会拿到 `请{N}秒后再试`，把真错误盖住。每次只改一个变量、单发。
- 换出口不一定解限速：限速按手机号时换代理无效。
- 别把「三要素通过」当成拿到访问权——后面还有实名照片审核、支付密码、绑卡等阶梯。

## 关联

- 资金盘会员面打法与数据面清单 → `chinese-fund-scam-platform-pentest`
- 注册字段级联与外部核验终点 → 同卡 `references/member-api-field-cascade-and-external-gates.md`
- 被封出口判定与代理再入 → `egress-rotation-and-ban-hygiene`

## 参考

- `references/appai-pingzhai-3factor-case.md` —— 2026-11 平债盘实证：完整错误阶梯、字段名、注册结果。
