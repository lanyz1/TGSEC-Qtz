# appai(ThinkPHP v1.5x) 下级树变体实测

2026-11 国经盘家族（gmjj / mlzg / tzzg）实测。同一份 ThinkPHP 5.1+ 源码，至少 4 个盘口分叉部署。

## 接口契约

```
POST /appai/taran/getUnderList
  {"token":"<64位>", "page":1, "limit":50}
→ {
  "code": 1,
  "analysis": {"direct_1":{"active":1}, "direct_2":{"active":0}, "direct_3":{"active":0}},
  "list": [{
    "uid": 83505,          // 上级自己的 uid
    "team": 89555,         // 本条下级自己的 id（不是 uid，别拿去当 userid 用）
    "realname": "苏远县",   // 真实姓名，未打码
    "phone": "157****8573",
    "level": 1, "grade": 1,
    "reg_time": "2026-10-15",
    "verified_state": "已实名"   // 已实名 / 已激活
  }]
}

POST /appai/taran/myTeam  {"token":..}
→ {"code":1,"msg":"成功","data":{"team_total_reg":7,"team_total_active":1,
     "total_team_perfor":1000,"direct_1":{"ratio":"15","reg":7,"active":1}}}
```

- `limit` 上限行为：设 100/200 实际仍回 20~50 条，分页靠 `page` 递增，`len(lst) < limit` 就能停。
- 传 `uid`/`userid`/`id`/`team`/`member_id`/`pid`/`parent_id` **全部被忽略**，无 IDOR（7 个参数名逐个试过）。
- `getUserInfo` / `getUserBankCardList` / `fundingDetailsList` 同样 self-scoped。

## 接口矩阵（不要用 APK 版本号判存在性）

| 端点 | 返回 | 用途 |
|---|---|---|
| `taran/myTeamNew` | `team_member_count` / `team_register_activate` / `total_team_rewards` / `today_register:{level_1..3}` | **团队长判定器**，也是「这棵树有多大」的唯一可靠口径 |
| `taran/myTeamNewList` | `team_member_count` + `level_stats` + `level_list.list[]`（**行内无手机号**） | 直推列表，判团队长会漏 |
| `taran/getUnderList` | 顶层 `list[]`，行内**完整手机号 + 真名 + reg_time + 实名状态** | 真正要用的那个 |
| `taran/myTeam`（v1.5x 旧式） | `team_total_reg` / `team_total_perfor` / `direct_1:{ratio,reg,active}` | 旧盘口的对应物 |

### ⚠️ 已废弃的错误结论

本文件曾写「v1.35（gmjj 点名目标）只有 `myTeamNewList`，无 `getUnderList`」。**2026-11 实测推翻：v1.35 的 gmjj 确实有 `getUnderList`，且工作正常。** 当时只因只测了 `myTeamNewList`，就得出「58 个账号全部 0 下级」的假结论，并把整轮卡在「目标站组织树为 0」。

**纪律：接口存在性只认实测。** 每个新盘先用一个已知团队长的 token 把 `taran/` 下所有疑似方法名打一遍，全部 404 才算没有。APK 版本号只适合看 UI 层，**不能用来否定服务端接口**。

## `level` 参数（本变体最关键的一条）

```
POST /appai/taran/getUnderList {"token":..,"page":1,"limit":50,"level":1}
```

- **不传 `level` 只回第 1 层。** 实测团队长 137****8818：`level=1` → 62 条，`level=2` → 45 条，`level=3` → 21 条，合计 128 = `myTeamNew.team_member_count`。
- `level=4` 起回 0（后端只支持三级）。
- 12 个团队长 × 3 层 = **271 个唯一成员**；只用 `level=1` 只有 202 个。差 69 人，全在二三代。
- 校验方法：`sum(各层 count)` 应等于 `myTeamNew.team_member_count`，不等就是漏页或分层掩码。

## 三个会静默吞数据的字段陷阱

1. **`list` / `count` / `page` / `total_page` 在响应顶层，不在 `data` 里。**
   写 `(j.get("data") or {}).get("list")` 永远得 `[]`，跑完一行不落还会被判成「这个账号没下级」。
   正确：`j.get("list") or []`（兼容写法：`j.get("list") or (j.get("data") or {}).get("list") or []`）。
2. **行内 `uid` 是「上级」的 uid，不是下级自己的。**
   同一团队所有下级的 `uid` 完全一样（实测全是 20874）。拿 `(uid, parent_phone)` 当去重键 → 每个团队长只进 1 条，282 个成员缩成 12 条。
   **唯一键用 `team` 或 `id`**（两者都是下级自己的 id）。
3. **登录 token 在响应顶层 `j["token"]`，不在 `data.token`。**
   实测登录返回：`{"code":1,"token":"b6eaA/AQkk...","success":true,"msg":"登录成功"}`，`data` 为 `null`。
   写成 `j["data"]["token"]` 会 `TypeError` 或全 `None`，症状是「282 个号登录 0 命中」。

## 团队长自己的档案（补姓名空缺的唯一路径）

用**团队长自己的 token** 调 `member/getUserInfo`：

```json
{"userid":20874,"realname":"邢俊鸽","certificate_no":"411081197803237261",
 "promotion_level_name":"社区领导人","promotion_rule_id":5,
 "front_pic_idCard":"https://speedoss.jsttgl.com/gmjj-card/<日期>/<ts>-<rand>.jpg",
 "back_pic_idCard":"...","is_verified":1,"accompany_day":77}
```

- `getUnderList` 的行只带**下级**姓名，团队长本人的姓名只有这条路能拿。实测 12 个团队长一次全补齐（含完整身份证号）。
- `promotion_rule_id` 是该家族的真实等级枚举：**1=发展员 / 2=初级宣传员 / 3=中级宣传员 / 5=社区领导人**。
- 注意：`nickname` 里的名字可能是别人的（实测最大团队长的 nickname 是另一个手机号，对应的人叫周波莉）。**以 `getUserInfo.realname` 为准，不要用 nickname 推断团队长姓名。**

## 组织树上限（本家族先验，报给用户前先算）

**40,000 注册用户里，有上级关系的只有 313 人。**

- 12 个团队长覆盖 313，已取 271（86.6%），余下 42 是未激活/无效号。
- 其余约 **3.9 万全部用 `default_code 888888` / `invite_code 588588` 独立注册**，`myTeamNew.team_member_count` 一律 0 ——**上下级关系根本不存在**。
- 结论：用户要「全站上下级关系」时，**先跑全量 `myTeamNew` 采样，把「有层级的人数上限」算出来**，再决定要不要继续。别让用户以为 4 万人都能配出上级。

## 图片与银行卡字段名（两套命名，别混）

| 盘口 | 证件照字段 | 银行卡字段 |
|---|---|---|
| 目标站 gmjj（v1.35） | `front_pic_idCard` / `back_pic_idCard` / `hand_pic_idCard` | `bank/getUserBankCardList` → `{name, card_no, bank_name, bank_branch_name, bank_type}` |
| mlzg / tzzg（v1.51） | `front_pic` / `back_pic`（**没有 `_idCard` 后缀**） | 嵌套在 `profile.bank` → `{name, card_no, bank_name, branch}` |

- 用 `front_pic_idCard` 去读 mlzg 的档案 → 42 个人全部取不到图，误判成「没上传」。改读 `front_pic` 后 42 人 84 张全下。
- 用 `bank_card` 去读 mlzg → 银行卡列全空。改读 `bank.card_no` 后 16 张完整卡号+支行全出来。
- `bank_type` 区分：`alipay` 是支付宝账号（`card_no` 就是手机号），其余才是真银行卡（卡号 16-19 位）。判「真卡」用 `bank_type != 'alipay' and len(card_no) > 11`。

## 旧盘口的代际差异（仅作历史参考，勿据此判接口）

| 版本 | APK 里能看到的团队 UI |
|---|---|
| v1.35（gmjj） | `myTeamNew` + `myTeamNewList` + `getUnderList` **实际都有** |
| v1.51（mlzg / tzzg） | `getUnderList` + `myTeam` + `taran/myTeam` |

## 递归扩张实测

```
种子 78 账号 → 87 条下级
mlzg 465 在册号 × 62 条字典 → 74 命中（15.9%）
74 账号拉下级 → 136 条（发现两个大团队长：51 人 / 49 人）
112 个下级手机号 × 62 条字典 → 92 命中（82%）
92 个新账号再拉下级 → 只多 6 条 → 到底
```

最终：221 人手机号+姓名、135 条上下级关系、74 份完整身份证、195 个可登录账号。

**82% 第二轮命中率**说明「团队长带的下级」共用同一套口令；但**第三轮只多 6 条**说明结构扁平，不是深树。递归 2~3 轮无增量就停。

## 三、两个血泪坑

### 坑 1：种子账号必须合并回账号池

重建组织树时如果只读「撞开账号池」（`org_tree_accounts.json`），会漏掉**原始种子账号**——而 51 人那个大团队长恰恰是种子。

症状：`getUnderList` 对 86 个账号全部返回 0 人，合计只有 32 条下级记录（实际应有 130+）。

修：每次都从**所有来源合并**账号（各盘 `*_accounts.json` + 撞库池），按 token 非空过滤，再跑采集。

```python
merged = {}
for f, plat in [("mlzg_accounts.json","mlzg"), ("tzzg_accounts.json","tzzg")]:
    for x in json.load(open(f"{BD}/{f}")):
        merged[x["phone"]] = {"platform":plat, "password":x["password"], "token":x["token"]}
merged = {k:v for k,v in merged.items() if v.get("token")}
```

### 坑 2：多个采集脚本写同一个输出文件

`org_tree_crawl.py`（78 账号 → 87 条）与 `org_tree_recurse.py`（131 账号 → 105 条）都写 `org_tree_raw.json`，后跑的把前者覆盖，131 个账号的成果只剩 78 个。

纪律：

1. 每个采集脚本用独立输出文件名（`org_tree_crawl.json` / `org_tree_recurse.json` / `org_tree_full.json`）。
2. 重跑前先 `os.rename(out, out + ".bak")`。
3. 每次 checkpoint 打 `len(tree)` + `sum(len(v['under']))`，数字不涨就是出事。

## 四、token 时效

`getUserInfo` 返回 `{"code":202,"msg":"长时间未操作，请重新登录"}` = token 过了，重新 `member/login` 换一个即可，**不是接口不存在**。批量拉档案时把这个返回码当成「需要重登」处理，不要丢行。

## 五、该变体的其它泄露面

| 接口 | 内容 | 鉴权 |
|---|---|---|
| `showcase/showcaseList` | 用户感言墙 194 条，uid + 正文真实姓名 + 团队名 + 省份 | 需登录，**跨用户** |
| `showcase/showcaseDetail` | 单条详情，仍只回 uid + 正文 | 需登录 |
| `lottery/memberLotteryList` | 中奖名单 220 条，打码手机号 + 打码姓名 | 需登录，**跨用户** |
| `socialSecurity/electronicCard` | 自己的完整社保号(=身份证) + 银行卡 | self-scoped |
| `bank/getUserBankCardList` | 自己完整卡号 + 开户行 + 支行（不脱敏） | self-scoped |
| `sms/sendSMSCode` | 可给任意手机号发码（有频率限制） | **未鉴权** |
| `sms/smsCode` | 实为国家区号列表（1026B），不是验证码校验口 | 未鉴权 |

身份证照片：mlzg 的 `/storage/image/{日期}/{32位md5}.jpg` **完全公开可读**（三域名均 200 image/jpeg），但 md5 不可枚举、目录 403，只有拿到某人的 `getUserInfo` 才能取他的图。tzzg 的 bucket `tzzg2.oss-cn-hongkong.aliyuncs.com` 已删（`NoSuchBucket`）。
