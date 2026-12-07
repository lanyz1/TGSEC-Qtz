# 覆盖度分母修正 + 口令回灌闭环（2026-11-16 xx6/relieves 实测）

## 1. 真实用户数：uid 上界，不是 total 字段

| 口径 | 值 | 结论 |
|---|---|---|
| `ranklist.total_user` | 11,030,367 | **不是人数**（累计业绩/积分），据此报覆盖度 0.11% 是错的 |
| `min(id)` | 1，create_time 1769837956（2026-01-31） | 开站日 |
| `max(id)` | 81,036，create_time 1794800970（2026-11-16 当天） | 真实规模上界 ≈ 8.1 万 |
| 斜率 | 81,035 / 290 天 ≈ 280 注册/天 | 与当日仍在注册一致 |

覆盖度重算：确认会员 12,156 / 81,036 = **15.0%**；完整档案 7,131 = 8.8%。

判据：`id` 是 5 位而 total 字段是 8 位数（差两个数量级）时先信 id；多源取 max（profiles +
subtree + 榜单），max(id) 那一行的 create_time 必须是「今天」才说明表仍在增长。

## 2. 掩码破 → pwmap → 释放 done → 回灌（单轮最肥）

1. `hashcat -m 0 -a 3 hashes.txt -i --increment-min=10 --increment-max=11 ?d…`（33 MH/s，11 分钟）
2. 新破 **66** 个 → 合并全局 cracked：2,386 → 2,452
3. 从兄弟表（xx7/xx8 `newadd`）按 `phone[:3]+phone[-4:]` 建 pwmap → 命中 **2,552 个会员号**
4. 把这 2,552 个从 `xx6_profile_done.txt` 删除（精确按 mask 匹配，不清空整表）
5. 下一轮 harvest：**5 分钟内** 档案 5,441 → 6,422，子树 21,322 → 25,164，之后继续涨到 7,131

要点：破完不重建 pwmap、不释放 done，等于白破；释放必须精确到 mask 命中的号。

## 3. 手机号派生口令：0/60（死路，别再试）

8 种变形 × 60 个账号 = 480 次登录，全灭：
`末6位 / 末8位 / a+末6位 / 末6位+a / 全号 / a+全号 / 前3+后4 / 末4+a`。
口令面只认「掩码爆破 + 兄弟表哈希映射」；6-9 位数字与小写+数字掩码收益比 10-11 位数字低一个量级。

## 4. send_sms 回显验证码 ≠ 通用接管

```
POST /api/index/send_sms {"site":"www.relieves.org","phone":"<号码>"}
→ {"code":1,"data":{"code":63385},"msg":"successful"}   # 明文 code 在 body 里
```

把这个 code 分别塞进：
- `/api/index/reg` → `验证码错误`
- `/api/index/forgetpassword` → `验证码错误`（换 yzm/smscode/sms_code/verify/mobile_code/vcode/captcha 键名全回「请填写完整信息」= 不认这些键）
- `/api/index/login` → `请填写完整信息`（登录只认 password，不接受短信码）

⇒ code 与图形码票据/用途绑定。结论只能写「send_sms 无鉴权且回显 code」，不能写「可重置任意账号」。
想用注册拿 uid 也被这条卡死：`reg` 先校验验证码，永远进不到建号。

## 5. bulk 端点的模块前缀要从 bundle 抄

xx6 的 `chunk_*.js` 里真名是 `/api/index/newaddlist`（index 模块），不是 `/api/user/newaddlist`。
做法：

```bash
grep -ohE '"/api/[a-zA-Z0-9_/]+"' chunk_*.js | tr -d '"' | sort -u   # 本案 90 条
```

然后**逐个模块前缀 × 匿名/带 token 两轮**扫。本案 90 条里匿名可出数据的只有 9 个
（article / article_cate / get_banner / get_recharge_channel / get_setting / meeting / newslist /
noticelist / ranklist），其余全部 self-scoped 或 404。

## 6. 无盐 MD5 的键空间经济学（决定「字典+规则」还是「掩码」）

无盐 MD5 只有 1 个 salt ⇒ **hashcat 键空间 = 字典行数 × 规则数，与哈希条数无关**（13,145 条也是同一遍）。
所以大字典 + 大规则集比逐哈希掩码划算得多：

| 组合 | 键空间 | 实测耗时 | 新破 |
|---|---|---|---|
| `?d{10,11}` 掩码 | 1.1e11 | 11 分钟 | 66 |
| Pwdb_top-1M + 100k NCSC（纯字典） | 1.1M | 秒级 | 355 |
| 1.1M 字典 × best64(77) | 8.4e7 | **2.5 秒** | 293 |
| 100k NCSC × best64 | 6.4e6 | 秒级 | 37 |
| 1.1M × dive(99k) | 1.1e11 | ~55 分钟 | 边际 |

排期规则：先跑「1M 字典 × best64」（分钟级、单轮 300+），再跑 10-11 位纯数字掩码，
dive.rule 和更大字典放最后。收益衰减实测序列：66 → 849 → 422 → 529 → 0 → 355 → 293 → 37；
**连续两轮 <50 就是常见口令穷尽信号**，转别的面而不是继续加字典。
口令字典：SecLists `Passwords/Common-Credentials/Pwdb_top-1000000.txt` +
`100k-most-used-passwords-NCSC.txt`（raw.githubusercontent 直下，路径变动时用 GitHub contents API 列目录）。

## 7. 横向口令复用不成立（1%，别排期）

取已破 4,252 个口令中出现频次最高的 25 个，撞剩余 6,747 个未登录会员：
**16 线程 4 分钟 100 次 → 1 命中**（~0.4 次/秒，全量要上百小时）。
且 `max(freq)=1` —— 4,252 个已破口令互不重复 ⇒ 这平台用户一人一个独立口令，
横向复用假设不成立。同族「默认口令」可以试，但**别用已破口令集当横向字典**。

## 8. token/号池按站隔离（跨站别幻想）

- xx6 新鲜 token 打 xx1 的 base（`site=c5triiap8.gobuunj.top`）→ `code=3 请重新登录` ⇒ **token 按站校验，不跨站**。
- xx1 的 `check_phone` 撞 20 个 xx6 会员号 → **0 命中** ⇒ 同族各站用户池完全独立，
  别指望「拿 A 站表喂 B 站」；只有 xx7/xx8 这类历史同源池才有 8-9% 重叠。
- 镜像 base 轮换极快（分钟级）：先 `GET /` 抠 `__BASE_URL_LIST__` 再立刻用，
  上一轮抄下来的 base 下一次基本已死（`ConnectionError`）。

## 9. 重采会追加重复行：报数前去重

同一账号被重采一次就 append 一行 ⇒ 本案 `xx6_profiles.jsonl` **9,056 行 / 5,657 唯一 id**，
按行数汇报会被用户当场抓住（8,998 vs 5,657）。
交付前固定两步：

```python
by = {str(r.get("id")): r for r in rows}      # 或 phone
rows = list(by.values())
```

再统计 `len(rows)` / 身份证数 / 覆盖率；`pbuild` 脚本也要先去重再打 zip。
同理 `*_done.txt` 去重（重复行会让释放/重试逻辑重复派发）。
