---
name: im-business-api-bulk-dump
aliases: ["IM业务接口能拖用户", "聊天后台账本接口批量导", "业务API能拉全量用户吗"]
description: "Use when IM chat business API can dump users/ledger."
version: 1.0.0
tags: [openim, chat, bulk-export, user-table, ledger, s3, white-label, data-mining]
---

# IM 会员站业务 API 批量取数（openim-chat / OpenCorp 系）

适用：目标跑 openim-chat 业务服（`/chat/*`）+ 会员站 API，前端是 OpenCorp/umi SPA，响应 `{"errCode","errMsg","errDlt","data"}`，或 APK 里出现 `https://<brand>/chat`、`https://<brand>/api`。
目标只有一个：**用一个普通用户 token 把用户表和资金流水整表拉下来，并证明自己注册的号在库里**。不要先猜密码、不要先爆破后台。

## 0. 先拿普通 token（最快路径）

会员站注册通常比 chat 侧注册松：图形码为空/未启用、邀请码用落地页的 sharecode 即可。注册成功后**同一手机号+同一密码直接登录 chat 业务服**——会员注册会同步建 IM 账号。

```
POST https://<chat-host>/chat/account/login
Content-Type: application/json
operationID: <随机 16 位>
{"phoneNumber":"<手机>","areaCode":"+86","password":"<密码>","platform":5,"autoLogin":true}
→ data.imToken / data.chatToken / data.userID
```

- `20002 AccountNotFound` = 该手机号不在这个集群；`20001 PasswordError` = 号在但密码不同（会员站与 IM 未必同密，先试会员密码）。
- 每个请求都必须带 `operationID`；token 头字段是 **`token`**，不是 `Authorization`。
- 有的部署连 `/account/login` 都要求 `token` 头（回 `header must have token`）；跨集群 token 回 `signature is invalid`（不是 1505）。

## 1. 证明「号在库里」（先做，别等全量）

```
POST /chat/user/search/full
{"keyword":"<完整手机号>","pagination":{"pageNumber":1,"showNumber":10}}
→ userID / phoneNumber(掩码) / nickname(真实姓名) / inviteCode / createTime

POST /chat/user/find/full
{"userIDs":["<uid>"]}
→ 同上，可批量 100 个一批
```

配合会员侧存在性 oracle（如 `POST /api/user/check {uid,mobile}` 回 realname）做三路一致，才算实证落库。

## 2. 全站用户表

```
POST /chat/user/search/full
{"keyword":"","pagination":{"pageNumber":N,"showNumber":10000}}
```

- **`keyword` 空串 = 全站用户**；`showNumber` 实测可到 10000/页。
- 字段：`userID`、`account`（完整手机，部分用户有）、`phoneNumber`（掩码）、`nickname`（真实姓名）、`email`、`faceURL`、`gender`、`birth`、`balance`、`balanceExtOne~Three`、`parentUser`、`inviteCode`、`loginIp`、`createTime`、`registerType`。
- `data.total` **含重复行**：按 `userID` 去重后的数量才是人数。
- offset 翻到约 80 万后开始回重复/空页；正确做法是**两遍全量拉取再按 userID 去重**，不要用单遍 total 交差。
- `faceURL` 里的域名（`chat.<brand>`、`pma.<brand>`）是基建线索：`pma.*` 常是 OpenIM-Admin 后台；`<brand>` 泛解析时所有子域回同一 SPA，只有 `pma.` 是单独 vhost。

## 3. 全站资金流水

```
POST /chat/user/account/log
{"accountType":T,"pagination":{"pageNumber":N,"showNumber":2000}}
```

- 记录字段：`logID`、`userID`、`userNickname`、**`userPhoneNumber`（完整手机）**、`amount`、`balance`、`remark`、`accountType`、`createTime`。
- 先 `T=0..10` 各打一页枚举类型，再按可用的 type 分桶全量拉，按 `logID` 去重。
- 单条坏记录（`balance` 溢出 int32）会让某些 type 整查询回 500 `mongo all: error decoding key balance: -4294967296 overflows int32`；**按时间切窗无效**（过滤仍扫同一集合），直接换下一个 accountType。
- 备注字段是金矿：`会议奖励`、`奖励现金`、`奖励绿色债券`、`用户提现`、`拒绝提现`、`团队邀约奖励`——直接给出盘的奖励/提现口径与话术。

## 4. 群与 S3 旁路

- `POST /chat/group/get_user_group_list_page`：官方群 + `totalNumber`（常见 10 万~30 万级）。群成员列表不在 chat 服；在 10002 IM API，需该集群 token。
- 会员端 JS 里的 `imageBaseUrl`（如 `https://<bucket>.s3.<region>.amazonaws.com`）直接给桶名：
  - `GET https://<bucket>.s3.<region>.amazonaws.com/?list-type=2&prefix=uploads/` 可列；`?delimiter=/&prefix=uploads/` 一次拿全部日期目录。
  - `uploads/YYYYMMDD/` 是实名照片/收款凭证；抽样 OCR（`tesseract -l chi_sim`）查「居民身份证/公民身份号码」，命中率约 15%，足以证明 KYC 照片公开。
  - `uploads/file/` 可能有运营自己导出的 xlsx（直播观看明细：uid/昵称/手机/终端/地理/IP/消费/邀约人）。
  - 公开 READ 不等于可写；`/api/images/upload` 保留扩展名但路径固定 `uploads/日期/随机hash.ext`，`dir`/`fn` 参数被忽略，不能穿目录。

## 5. 交付与校验

1. 用户表 gzip JSONL + 去重后计数；流水 gzip JSONL + 按 type 计数。
2. 报告三方数字：服务端 `total`、去重后 unique、缺失数；`missing=0` 才算完。
3. 统计：distinct 用户、时间范围、按 type 金额合计、top 备注、单笔最大、按 userID 聚合的 top 用户（团队长/运营号）。
4. 邀请树：`parentUser` 建图，算根数/最大子树/最深链；单根占 99% 即「单根多级团队盘」，抓根号=整棵树入口。
5. 交付样本 CSV（1000~2000 行）+ 全量 gz 路径；大文件走本地路径，别硬塞聊天窗口。

## 坑

- `total` 是行数不是人数：同一批数据里重复 1~3% 很常见，去重后才可写「用户数」。
- 不要用 `startTime/endTime` 绕 Mongo 坏记录：时间过滤在同一集合扫描上，照样 500。
- chat 的 `level` 字段可被 `/user/update` 真改（回读生效），但**不改变任何鉴权**；`/user/withdraw` 仍回 `not admin`。别把字段级赋值写成提权。
- OpenIM-Admin（`pma.*`）登录对已存在手机号强制短信码（`20025 请输入验证码`），默认口令打不进；`/auth/get_admin_token` 存在但 secret 通常强随机。
- 非标端口上的宝塔面板可用 TLS 证书 issuer 识别（`Issuer: O=宝塔面板`），全站 Basic 401 时先记为「面板暴露」而不是「已接管」。
- 桶里出现别人的 `rce.xml`/`evil.xml`（Spring Bean / XXE 载荷）说明有竞争队伍在同一桶作业；只记录，不跟着往生产写配置。

## 脚本

`scripts/dump_chat_business.py`：按 `--base/--token` 拉用户表或流水，自动分页、去重、断点续跑、输出 gzip JSONL 与计数。先 `--mode users` 验证 token，再 `--mode ledger`。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `dump_chat_business.py` | Generic openim-chat business API bulk dumper. |

```bash
cd /root/.hermes/skills/security/im-business-api-bulk-dump/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
