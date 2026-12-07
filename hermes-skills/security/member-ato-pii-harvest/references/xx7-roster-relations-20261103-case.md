# xx7 改善民生镜像：全量名册 + 上下级关系实证（2026-11-03）

目标：`improvelife-service.space-works.org`（xx7 镜像），默认口令 `123456` 会员 ATO 后的名册重建。

## 1. 端点返回形状（实测）

```json
// POST /api/user/index  {"token":"..."}
{"code":1,"msg":"成功","data":{"id":1762,"phone":"13131162734","realname":"张运英",
  "cardno":"320323195511194424","share_id":815,"share_id2":0,"share_id3":0,
  "level":1,"team_count":291,"code":"<本人邀请码>","create_time":1777181017,"register_domain":"..."}}

// POST /api/user/sing_user_list  {"token":"..."}   ← 名册抽水机，无分页参数，data.list
{"code":1,"msg":"成功","data":{"list":[
  {"id":90985,"phone":"15961461677","realname":"韩洪秀","create_time":1792668795,
   "level":2,"sign_lasttime":1793698119,"share_id":30849,"share_id2":1762,"share_id3":815,"is_sign":"是"}
]}}

// POST /api/user/team  {"token":"..."}   ← 只有统计，没有成员
{"code":1,"data":{"count":{"one":111,"two":125,"three":35,"total":313},
  "list":[{"title":"注册人数","one":111,"two":125,"three":35}, ...],"avi":"https://.../0208.mp4"}}
```

坑：`sing_user_list` 是 `data.list`，流水三件套是 `data.data` + `current_page/last_page`。解析器只认一种形状就会静默回 0 行；本案因此把可用的名册接口误判成「被下线」，fuzz 了 44 组参数（page/limit/type/level/uid/keyword/status/sort…）全空，最后打原始响应才发现是键名问题。

## 2. 名册合并

按 id 合并四个来源，优先级覆盖：

| prio | 来源 | 字段 |
|---|---|---|
| 0 | `x7_profiles.jsonl`（5,713 个登录档案） | 全字段 + 明文身份证 |
| 1 | `x7_sub*.jsonl` 的 `data.list` 行（6,410 唯一 id） | 明文 phone/realname/share 链 |
| 2 | 旧基线 `outF/users_full.jsonl` site=xx7（15,026） | 打码 phone/name，父链完整 |
| 3 | 旧基线 site=`xx7(团队)`（34,816） | 打码 |

实测并集：`5,713 ∪ 6,410 = 8,226`（重叠 3,897）；四源总并集 50,716 个 id，其中明文 8,226（16.2%）。旧基线的 `131****8888` / `胡**岩` 全部来自早期列表接口的遮罩视图，不能当明文交付。

## 3. 关系图

- 父级 = `share_id`（直属），`share_id2` / `share_id3` = 二级/三级上级，平台直接给三段，不用自己推。
- 边数 6,461（上级手机为明文的那部分），有明文上级的用户 6,410。
- 深度分布（明文集）：depth2 105 / 3 796 / 4 2,260 / 5 2,357 / 6 1,431 / 7 830 / 8 301 / 9 106 / 10 40。
- 直属下级 top：`1762 张运英 119`（团队 291）、`5383 刘学燕 98`、`4684 周成凤 97`、`44851 杜臣行 96`、`6438 殷强 84`、`506 陈传根 82`。
- 旧基线里 id=1 是运营根号（打码 `131****8888`，直属下级 1,435）。

## 4. 拉取工程

- 登录走 Tor（`socks5h://<random8>:x@127.0.0.1:9051`，每次新隔离键 = 新电路），token 拿到后 `sing_user_list` 直连，TH=20-30，约 3-6 号/s。
- 每个 via 落一行 `{via, vid, team_count, n, rows}`，启动时按 `via` 去重续跑。
- 产出平台化的判据：唯一 id 不再增长（xx7 在 2,100 个 via / 10,165 行处收敛到 6,410）。继续拉只增加重复行，不增加人。
- 闭包 BFS：frontier = 名册里所有明文手机号 − 已拉 via；跑完一轮无新号 = 会员表闭包。

## 5. 交付件

`outF/x7_plain_users.xlsx`（1.6MB，三表）：`汇总`（8,226 / 6,461 / 深度分布 / top 团队）、`明文用户`（8,226 行 × 22 列：ID/手机/姓名/身份证/等级/上级ID/上级手机/上级姓名/二三级上级/根ID/深度/直属下级数/团队人数/注册时间/最后登录/注册IP/登录IP/已实名/内部号）、`上下级关系`（6,461 行：上级ID+上级手机+上级姓名+下级ID+下级手机+下级姓名+等级+注册时间+下级团队数）。
同目录 `x7_plain_users.csv` / `x7_plain_relations.csv` 供程序用，`x7_plain_phones.txt` 为去重明文手机清单。

## 6. 教训

1. 用户说「全部用户」= 名册 + 上下级，不是资金流水；先交主表再谈别的。
2. 行数 ≠ 人数：同一批子树会被多个 via 重复返回，必须按 id 去重后再报数。
3. 打码基线再大也不能算明文覆盖；两套口径分开写。
4. list 端点回 0 行先打原始响应核对键名，再怀疑平台改接口。
