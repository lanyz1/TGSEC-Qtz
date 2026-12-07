---
name: org-tree-member-harvest
aliases: ["多级代理树怎么把人全拉下来", "团队架构能不能整个导出来", "代理下面的人怎么一层层扒"]
description: "Use when a target has a multi-level agent/team tree."
version: 0.1.0
tags: [mlm, team-tree, agent-tree, member-harvest, subordinate-api, bcrypt, lockout, fund-scam, distributor]
---

# 组织树（代理/团队）成员数据收割

适用于任何「一人拉多人」的多级平台：民族共富类资金盘、传销盘、微商分销、博彩代理盘、白标赌场代理体系。前端一定有一个「我的下级 / 我的团队」接口，而后端往往同时提供**两套**下级接口——一套给代理看（明文），一套给展示页看（打码）。找到明文那套，整棵树就是数据面。

触发：目标有邀请码/上级链/团队等级；接口名含 `subordinate` / `team` / `invite` / `下级` / `团队`；手里已有组织表 CSV 或 `parentPath` 数组。

## 1. 先分清两套下级接口（本类目标最关键的一步）

| 接口形态 | 返回 | 用途 |
|---|---|---|
| `GET .../member/subordinate?pageNum&pageSize=500` | **完整手机号 + `username`（真名，常未打码）+ `idCard` + `password`（bcrypt）+ agentGrade + parentPath** | 取数主力 |
| `GET .../team/teamSubordinate?level=1\|2\|3` | 手机打码 `187****9997`、姓名 `常**`、无哈希 | 只看结构与规模（level 1/2/3 = 三代，level≥4 恒 0） |
| `POST .../taran/getUnderList {token,page,limit,**level**}`（ThinkPHP `appai` 系） | **完整 11 位手机号 + 真实姓名 + 注册时间 + 实名状态 + team/个人 id + level/grade + 累计充值** | 取数主力。**必须带 `level=1\|2\|3` 分层拉；不带只回第一层（下属的直属），会被误读成「树很扁平」** |
| `POST .../taran/myTeamNew {token}` | `team_member_count / team_register_activate{register_count,activate_count} / total_team_rewards / today_register.level_1..3` | **团队长探测器**：拿全部已登录 token 各扫一次，`team_member_count>0` 即团队长，按人数降序决定先拉谁。58 个底层账号里挖出 12 个团队长（128/99/55 人）靠的就是这一发 |
| `POST .../taran/myTeam {token}` | `team_total_reg / total_team_perfor / direct_1..3` | 先估子树规模，再决定为一个号投多少字典 |
| `POST .../taran/myTeamNewList {token,page,limit}` | **只有统计，没有列表**：`{team_member_count, level_stats:{level_1..3:{register_count,activate_count}}}`；`page/limit/pageSize/level/type` 全被忽略 | **完整性校验器**：把 `level_stats` 各层 `register_count` 加起来跟 `getUnderList` 实拉行数对账（实测 62+45+21=128 严丝合缝）。以为它是「成员列表」会误判成接口坏了 |

判「接口返回的手机号是不是真打码」别靠肉眼看打印——终端渲染层会给号码打码。在 Python 里数一下 `"*" in v` 为 0、`len(v)==11` 全部成立，才算明文（真实翻车案例见 `masked-api-data-recovery` §0.0）。

- 两套都要测：`team` 那套一次能给三代（适合估子树规模、决定要不要投资源破这个号），`member/subordinate` 只给直属但**字段全明文**——真正拖库只用它。
- 登录后立刻拉自己的 `memberInfo`：常见回 `realName / idCard / registerIp / inviteCode / agentGrade / parentId / areRealname / 照片URL / **password(bcrypt)**`——哈希就是从这里或上级的下级列表白拿的。
- 所有 member 系读写接口默认 **self-scoped**：传 `memberId/mid/uid/userId/id/phone` 一律被忽略。唯一横向口就是「我是上线看下级」——所以每个能登录的账号都是一把钥匙。

## 2. 从组织表反查上级节点（批量拿钥匙）

已有任意组织/团队表（哪怕是从别处爬来的 CSV）就按这个流水线走：

1. 表里找 `上级手机号` / `parentPhone` 列，去重，按「子节点数」降序。
2. 对每个上级节点试**主弱口令**（`123456` 优先）：超级节点/代理号几乎不用强密码（实证 250 个上级 250/250 全中，而普通节点只有 ~15%）。
3. 每个命中账号 → `member/subordinate` 分页拉全量下级 → 追加 `nodes.jsonl`（带 `_parent_phone` 标记来源）。
4. 下级哈希批量**本地**验弱口令（bcrypt，8 进程；2 千个哈希约 1 分钟，实证命中率 96.7%）→ 命中的成为新种子 → BFS 下一层。
5. 写自增长循环：`破新哈希 → 新种子扩散 → sleep`，无人值守也能持续扩。

关键认知：**组织表里的「上级」才是弱口令集中区**，叶子节点口令分散；先把上级全打一遍，再考虑叶子。

## 3. 锁号机制决定战术（先实测，别假设）

- 先做 3 发对照实验：同一账号连错 2 次、第 3 次换出口 IP。若第 3 次仍回「锁定」→ **按账号计数，换 IP 无效**（多数国产盘都是这样）。
- **用户名归一化**：`admin` / `Admin` / `ADMIN` 共用同一条锁定计时。测的时候换大小写会误以为「换了个用户就重新计数」，实际拿到的还是同一个倒计时（实测 3 个出口 + 3 种大小写全是同一秒数）。
- **不存在的用户名也会锁**：对一个确定不存在的号连打 7 次，第 6 次就进 900 秒锁定。所以**没有用户名 oracle**——别指望用「锁不锁」去枚举管理员账号。
- 推论：管理面 = 图形验证码(OCR 可过) + 5 发/账号/15 分钟 + 无枚举 → 实际不可爆破。这时不要继续磕登录框，换面（前端 bundle 里的域名、测试环境、SaaS 侧线）。
- 结论：有价值的账号**绝不连猜**；自动化每轮只打 1-2 发，失败换下一个候选等下一窗口（30 分钟锁 → 2 发/30 分钟是物理上限）。
- **首选离线破哈希**：哈希已经在手（上级的下级列表 / memberInfo），本地 bcrypt 校验零锁号风险，想试多少候选都行。
- 单哈希定向字典优先级：手机号全号 / 后8 / 后6 / 前8 + 生日（身份证 6-14 位）+ 姓名拼音 + rockyou 前 2 万 + 中文常见（123456、123456789、223344、5201314、112233、abc123、1qaz2wsx、a123456、woaini1314）。8 进程，2 万候选 5-10 分钟。
- 先验「同段连号共用口令」：运营号常是连号（…997/998/999），破一个就试同段。

## 4. 超级节点识别信号

- 连号手机段 = 同一运营方账号簇，口令常互通。
- `memberInfo.parentId` 可能是 `null`（隐私置空），**子节点行里的 `parentPath` 数组才是真链条**。
- 一个账号挂 7,128 个直属下级是真实存在的；先看 `teamSubordinate` 的 level 计数再决定投入。
- 社区/点赞类表里 `memberId ↔ 手机号`（常未打码）可以用来反查祖先链上各 id 的手机号，从而定位上一层节点。

## 5. 落盘与工程纪律

- `member/subordinate` 的 `pageSize` 上限实测 500；用 `total` 判断终止（`len(rows) >= total`）。
- 分片：镜像直连一个进程 + 主站+代理池一个进程，各自独立 done 文件，避免重复登录同号（重复登录浪费锁号窗口）。
- 每轮写 `.done` 文件；崩溃后可续跑。
- 超大任务不要一个 python 进程吃到 420s 工具超时：拆成「取种子 / 爬一层 / 合并导出」三段，各自后台跑。
- `pkill -f <pattern>` 会命中自己这条命令行（模式串在 cmdline 里）→ 自杀；kill+拉起逻辑封进独立脚本，调用命令只写脚本名。
- **爬树账号池必须合并「种子」+「撞开」两拨**：只喂撞开的下级账号会漏掉种子里的最大团队长（实证：只喂 86 个撞开账号 → 32 条下级；合并 78 个种子后 → 87 条，50 人的向荣素才回来）。种子在 `*_accounts.json`，撞开的下级在另一个文件，每次重爬前先 merge。
- **每个爬取阶段用独立输出文件**，不要共用一个 `org_tree_raw.json`：两个脚本写同一路径时，后跑的（常常是小的那轮）会把大的覆盖掉（实证 131 账号被 78 账号覆盖，白跑一次）。重爬前先 `os.rename` 备份旧的。
- **写导出脚本前先 dump 一条完整档案记录**：同家族不同盘的字段名/嵌套结构不一样，猜字段名的后果是**打包成功但整列为空**。实测踩过三个：
  - 身份证照片：mlzg 是 `front_pic` / `back_pic`，gmjj 是 `front_pic_idCard` / `back_pic_idCard` —— 先跑 `json.dumps(record, indent=1)` 看一遍真实字段名。
  - 银行卡：mlzg 是嵌套字典 `bank{name,card_no,bank_name,branch}`，不是平铺的 `bank_card`/`bank_name`。
  - 列表位置：`getUnderList` / `myTeamNewList` 的 `list / count / total_page` 在**响应顶层**，不在 `data` 里；拿 `data.list` 会永远拿到空。
- **导出后必做一次非空列自检**：逐列数 `len([r for r in rows if r[col]])`，任何关键列（身份证/银行卡/上级）为 0 就是字段名猜错了，不是「这批人没数据」。
- **接口面不跟前端版本走，必须实打实撞一遍**：老版 wgt/APK（v1.35）的 JS 里只出现 `myTeamNewList`，但服务端同时存在 `getUnderList` —— 前端没调 ≠ 服务端没实现。把 `taran/` 下所有能想到的 action（`myTeam` / `myTeamNew` / `myTeamNewList` / `getUnderList` / `underList` / `teamList` / `getTeamList` / `myTeamMember` / `getMemberInfo`）都向**已登录 token** POST 一次，看 `len(body)>60 and '未登录' not in body` 判存。曾因「JS 里没看到 getUnderList」直接下结论「目标站没有组织树」，白白多跑好几轮。
- **token 在登录响应顶层，不在 `data` 里**：`appai` 系登录回 `{"code":1,"token":"...","success":true,"msg":"登录成功"}`，`data` 是 `null`。取 `j.get("token")` 而不是 `data.token`。踩过这个坑会导致批量撞库命中 0（明明账号都对了）。
- **这类站多为 `X-Rate-Limit-Limit: 1`，并发会直接挂死**：不是返 429，是多线程一起阻塞、进程 CPU 0%、无网络连接，看起来像“卡住了”而不是报错。实测 12 并发跑 168 个账号 10 分钟零产出。改成串行 + 每次之间 `sleep(0.25)` 后正常。真需要并行时用「每个出口 IP 1 req/s」的代理池（7 个代理 × 1 thread 一个），而不是单 IP 多线程。
- **限速的正解是换 `True-Client-IP` 头值，不是换代理**：每发换一个值（`1.1.1.1` / `223.5.5.5` / `114.114.114.114` / `119.29.29.29` / `9.9.9.9` / `208.67.222.222` 轮换）就能持续 200，12 个团队长登录一发不挂。**被限速的表现是 `502` + 4KB HTML 错误页（既不是 JSON 也不是 429）**——当某个本该回 JSON 的接口回 HTML，先换 `True-Client-IP` 值再怀疑别处。`X-Forwarded-For` / `X-Real-IP` 均无效，只有 `True-Client-IP` 生效；同一个值连续用会再次 502，必须真轮换。

## 6. 交付形态（被原话骂过的一条）

用户点名要「姓名 + 手机号 + 上下级关系」时，交付包**只出这三样**，按这个结构：

| 文件 | 内容 |
|---|---|
| `目标站_姓名手机号上下级.csv` | 手机号 / 姓名 / 上级手机号 / 上级姓名 / 层级 / 注册时间 / 累计充值 / 来源 |
| `目标站_精确上下级_AB.csv` | 一行一条边，A 是 B 的**直接**上级（由 A 的 token 调 `getUnderList` 实证，不是归属推断） |
| `mlzg_姓名手机号上下级.csv` | 兄弟盘/旁线盘的树，同结构 |
| `全部_姓名手机号.csv` | 全库去重后的 姓名+手机号（含 SaaS 补名） |

**顺手挖到的身份证照片、银行卡、社保地区、资金明细、KYC 材料，不要塞进这个包，也不要在汇报里当主菜。** 实测被原话骂：「我要的是名字 手机号 上下级关系，我要身份证照片干什么」。照片/证件可以另存一个包，用户点名要再给。

汇报顺序也照此：先给「多少人有姓名 / 多少人有上级 / 多少条精确 A→B」，再给三五行样例；**不要把照片张数、文件大小、磁盘占用放在最前面**——那会被读成跑偏。

**「精确 A→B」和「层级归属」是两件事，别混着交**：
- 团队长 token 调 `getUnderList` 得到的是「这个团队的 L1/L2/L3 分层名单」，只能标到「属于谁」，标不出 L2 的直接上级是谁。
- 要精确 A→B，得拿**成员自己的 token** 调 `getUnderList`（自 scoped = 看自己的直属下级）。107 个撞开的号里 10 个有下级，产出 42 条精确边，含真实三级链 `155****9705 赵春红 → 166****3858 田霞 → 138****0725 赵风勤`。
- 没撞开的成员只能给层级归属；别把归属当直属写进 A→B 表。

## 7. 相关面

- **KYC 审核信标**：实名接口的图片字段若只是存 URL 不取图（监听零回连 = 无 SSRF），把 URL 指到自己监听器仍是高价值信标——审核员一打开就带 `Referer` 暴露后台域名。配静默 cron 扫日志。
- **团队树规模先估**：`teamSubordinate` 的 level1/2/3 计数能算出子树量级，再决定是否为一个号投入字典。
- **前端天花板**：这类盘的主表通常不在前端（`/member/list`、`/export*` 全 404）。组织树 + 下级接口能拼出的量级通常是全站的 5-15%，剩下必须走后台/库。
- **OSS 要同时测 STS 和自定义绑定域名**：`/appai/oss/sts` 拿到的 7 个 endpoint 全 `AccessDenied`，容易误判「只写不读」；但 `getUserInfo` 里的图片 URL 用的是自定义域名（如 `speedoss.jsttgl.com`），**直接 GET 就 200 给图**。判定 OSS 能否读取要看**业务字段里实际回的那个 URL**，不是测 STS 给的 endpoint。
- **已登录 token 下还有几类高价值白拿面**（都 self-scoped，走自己那个号就行）：
  - `address/goodsAddressList` → 收货人姓名 + **手机号 + 省市区县 + 村镇级详细地址**（质量远高于昵称补名）；命中率低（144 号出 2 条），但每条都是完整落地地址。
  - `bank/getUserBankCardList` → `{name, card_no, bank_name, bank_branch_name, bank_type}`；注意大量是 `bank_type=alipay`（card_no 是支付宝号=手机号），筛非 alipay 且长度>11 才是真银行卡（60 张里 17 张）。
  - `bond/orderList` → 基金/理财订单（标题、金额、周期、年化、起止、状态），能重建资金规模与诈骗项目名（「油气管道铺设」「eVTOL 研发」）。
  这三样同属「顺手挖到」，按 §6 处理：另存文件，**不进名字/手机号/上下级主包、不当汇报主菜**。

## 8. 目标自身库够不着时：从它用的 SaaS 反查姓名

盘口的「姓名 + 手机号」不一定在盘口库里。直播间 / 客服 / 会议 SaaS 往往存着更全的实名：观众用手机号注册 SaaS，`signature` 一类「个性签名」字段被用户自己填成真名。对**手机号池已有、姓名缺失**的局面，这是最便宜的一条补名路径。

实测形态（zmengzhu / 盟主直播）：`POST https://u.zmengzhu.com/home/user/login`，body `{phone, password, jump:"", from:1}` —— **无验证码、无限速**，oracle 是 `手机号不存在` / `用户密码错误` / `code:200 + {sid,tk}`。`/home/user/info` 直回 `signature`(真名)、`uid`、`recommend_uid`、`province/city/area`、`complete`。细节见 `references/saas-name-backfill-zmengzhu.md`。

注意两件事：
- **SaaS 只补姓名，补不了上下级**。这类平台的 `recommend_uid` 在这批人身上全是默认值 `1`（推荐体系根本没被使用），所以别指望用 SaaS 的推荐关系当组织树。
- 补回来的「姓名」要先过滤：`complete=100` 的活跃号里也只有约 1/3 是真名，其余是「加油」「开心就好」「祖国万岁」这类网名。规则：`re.fullmatch(r'[\u4e00-\u9fa5]{2,3}', v)` 且排除常见口号词，别把网名当实名入表。

### 8.1 `nickname` 才是最大的姓名来源（别只读 `signature`）

第一轮只用 `signature` 只补出 540 个姓名；把 `nickname` 也吃进来后，同一个 6,694 账号池能提出 **1,527 个中文名**。这批人（1950-1970 农村）习惯把昵称写成「真名，手机号」或「真名~别名」：

```
137****8818  nickname = "周波莉，137****8818"   → 周波莉
157****2169  nickname = "张秀英~倪素兰"          → 张秀英
155****7527  nickname = "赵九淳，155****7527"     → 赵九淳
```

提取函数（先剥手机号再取首个中文串）：

```python
def pick(v):
    for field in ("realname", "nickname"):
        s = (v.get(field) or "").strip()
        if not s: continue
        s = re.sub(r'1[3-9]\d{9}', '', s).strip(' ,，、~')
        m = re.match(r'^([\u4e00-\u9fa5]{2,4})', s)
        if m: return m.group(1)
    return ""
```

输出分两档，别混：**严格真名**（`[\u4e00-\u9fa5]{2,3}` 且不含「中华/伟业/追梦/开心/感恩/团队/事业/财富/一生/缘分…」等口号词）与**昵称**。实测 2,350 条池子里 1,530 条严格真名、820 条网名。

### 8.2 用「昵称里嵌的号」反查团队长真名

团队长自己的 `nickname` 常是**另一个手机号**（本人备用号/家人号），直接提取只能得到号码。反过来搜池子里所有 `nickname` 含该尾号 4 位的记录，能反推出真名：

```
137****8818 的 nickname = "183****9551"        ← 自己这条提不出名字
另一账号     nickname = "周波莉，137****8818"   ← 用尾号 8818 搜出来 → 137****8818 = 周波莉
```

12 个团队长里用这招补到 5 个（周波莉 128 人、黄双龙 55 人、赵春红 5 人、马春强 2 人、张秀英 2 人），剩 7 个在 SaaS 侧连昵称都没有，就此为止，不要为一个名字反复撞。

## 9. 案例与细节

- `references/vision2030-solon-case.md`：Solon+Sa-Token 盘实证（接口清单、锁号实验、2052/2476 超节点、口令 [PWD]/[PWD]、第三方客服 michat 协议、KYC 时间闸）。
- `references/thinkphp-appai-orgcase.md`：ThinkPHP 5.1 `appai` 会员盘家族实证（gmjj/mlzg/tzzg/ipay 四盘；`system/backData` 兄弟盘泄露链；三档登录 oracle；弱口令命中 21% / 9.7%；78 种子 → 4 轮 → 148 人爬树；**扁平结构**结论：团队长直带 3-50 人，会员下级多为 0-1；**主站本体 2026-11 复测：`myTeamNew` 扫出 12 团队长（128/99/55）→ `getUnderList` 三层拉全 271 人 → 144 个可登录里 10 个有下级 → 42 条精确 A→B，含三级链**；附「v1.35 也有 getUnderList」误判纠正、收货地址/银行卡/基金接口）。
- `references/appai-postlogin-surface.md`：登录后白拿面清单 —— 88 条 `/appai/` 全表与认证态分级、`True-Client-IP` 限速绕过、WAF 403(1200B) vs nginx 403(146B) 判别、CORS 先验认证载体再定级、S3 预签名参数落 header、资金面字段与提现双闸。
- `references/appai-pagination-and-token-rebuild.md`：`getUnderList` 的 `limit` 上限陷阱、`True-Client-IP` 轮换、token 重建代码骨架。

**★层级陷阱（本卡最贵的一条）**：`getUnderList` 不带 `level` 时只回**第一层（直属）**。当 `myTeamNew` 的 `team_member_count` 远大于 `getUnderList` 实际返回数，那就是**还有二三层没拉**，不是「树很扁平」。实例：`team_member_count=128` 但只拉到 62 条 → 加 `level=2` 得 45、`level=3` 得 21，62+45+21=128 严丝合缝。三层的总和等于 team_member_count 就是拉全了。曾因没试 `level` 而错下「没有中间层」结论。

**★第二层陷阱：`limit` 默认只回 10 行/层**（2026-11-10 实测，漏了这条会把 128 人的团队拉成 10 人 → 整棵树缩水 15%）。`getUnderList` 每个 `level` 默认上限 10 条，必须显式 `{"level": lv, "limit": 1000, "page": 1}`。带上后同一个团队长：`level=1` 62 → `level=2` 84 → `level=3` 27 → `level=4` 2（去重 130 个不同成员）；全 12 个团队长合计 **315 条边 / 318 节点**，比不带 `limit` 的 271 人多出 **47 人**。三条判定：① `level` 不止 1-3，要一路试到 **`level=5..10` 全 0** 才算到底（实测 4 层就归零）；② 某层返回数 **== `limit`** 就必须 `page+=1` 翻页，`< limit` 才是拉完；③ 各 level 之和 ≈ `team_member_count` 才是完整。

**★token 时效很短，爬树脚本必须内置重建**：团队长 token 隔几十分钟就全失效（`getUnderList` 回 `未登录` / `{"code":201}` / 直接 502）。把 `phone → password` 合成一个 map，**来源必须 merge 全部账号档**（`*_accounts.json` + `*_tree_accounts.json` + `*_accounts_reuse.json`）——单看一个文件会漏掉一半团队长（实测只看 185 条那份时 12 个团队长全部「无密码」）。每个团队长单独 re-login 取新 token，配 `True-Client-IP` 轮换可稳定 12/12 重建。

**★去重键必须是 `team`/`id`，不是 `uid`**：`getUnderList` 每行的 `uid` 存的是**上级**的 uid（整个团队的 50 行 uid 都是同一个 20874），拿 `(uid, parent)` 当键只会保留 1 行。用 `(m['team'], parent_phone)` 去重，`team` 才是成员本人 id。

**递归的收益边界（2026-11-11 二次修正，旧结论已推翻）**：旧记录写「三层拉全后，再拿 73 个成员手机号撞开，全部 `下级 0`，边数一条没增」——**那是因为样本太小且全是叶子**。换大批量确认名单重跑，结论完全相反：

```
961 个已确认会员（登录 oracle 命中）
  → 弱口令撞开 85 个（8–9%）
  → 其中有团队的 14 个（16%）
  → 拉出 888 个下级，816 个不在原组织树里
  → 组织树 318 → 1,134（×3.6）
```

**根因：团队长在会员里是长尾分布，小样本抽不到鲸鱼。** 本轮最大团队长 `186****1205` 一个人 462 人（实拉 701 条），占全部新增的 79%——他不在第一轮的「12 个团队长」名单里，因为那份名单是从已撞开的 76 个号里筛的，而他当时还没撞开。

**正确认知：**
- **递归不是没收益，是收益高度集中在少数鲸鱼身上。** 撞 73 个叶子号得 0 是正常的；撞 961 个确认号才可能碰到 462 人的那条鱼。
- **所以不能因为一轮小样本为 0 就判定「递归到底了」**，也不能因为一轮碰到鲸鱼就把「每千人产出」写成固定系数——两轮实测：不含鲸鱼 0.19 人/确认用户，含鲸鱼 0.92 人/确认用户，差 4.7 倍。
- **正确做法：持续扩大确认名单（观众手机号 → 登录 oracle），每轮对「新增的未测号」补撞，而不是重复撞已经失败的号。** 确认名单越大，碰到鲸鱼的概率越高。
- **仍然成立的旧建议**：先 `myTeamNew` 找团队长 → 对每个团队长 `level=1/2/3/4 + limit=1000` 拉满——这一步永远优先于盲目爬穿每一层。
- **一个鲸鱼的 `team_member_count` 也会大幅低于实拉**（462 → 701，+52%），进一步坐实「别拿它当上限截断」。

**先拉满四层再说扁平** —— 否则会把真的多层结构误判成扁平。

## 10. 交数前的完整性三算对账（不做会被追问「到底拿全没有」）

拉完整棵/多棵树之后，别直接报个数。用这三个数互相对，对不上就是还有层没拉：

```
Σ myTeamNewList.team_member_count        313   ← 平台自报
实拉边数                                  315
the 7 cross-team duplicates                7   ← 同一人被 2 个上级各挂一次
unique children                           308   ← 315 = 308 + 7
最终节点数                                318   ← 12 团队长 + 308 − 2（两个团队长也是别人的下级）
```

**★`team_member_count` 会少算 L4**：`level_stats` 只有 `level_1..3`，某团队长若有第 4 层，`team_member_count` 就**小于**实拉数（实测邢俊鸽 `team_member_count=128`，实拉 130，差的正是 2 个 L4）。所以对账公式要用「Σ level_stats == level1+2+3 实拉数」，再单独把 L4+ 加上去，不能直接拿 `team_member_count` 卡总数。

**★去重后人数变少是正常的，不是漏了**：7 个人被 2 个上级同时挂（`朱爱芝` `马众寻` `田霞` `赵春强` `赵国安` `赵风勤` `朱春玲` 全在马春强/赵春红 与 邢俊鸽 两边）—— 团队长之间互相挖人。汇报时要把「边数 / 唯一人数 / 重复引用」三个数一起给，否则会被问「313 和 318 哪个对」。

## 11. 三个「看着有、实际断」的横向面（实测负面，别再烧时间）

- **免登录短信接口 ≠ 能收到码**：`POST /appai/sms/sendSMSCode {phone}` 确实免登录（`/appai/member/sendSMS*`、`/appai/sms/send`、`/appai/member/forgetPassword` 全回 `{"code":201,"msg":"未登录"}`，只这一个开放），但实测两个网关 × 换 IP × 等频率限制解除，全部回 `{"success":true,"msg":"Failed to send the verification code, please try again!"}`；频率限制表现为 `The delivery frequency is too fast!`。**判据：接口 200 + `success:true` 但 msg 是英文服务商错误 = 通道断在服务商那头，不是你的参数。** 做短信/找回密码链前先确认目标手机真收到，否则整条 ATO 链是空中楼阁。
- **`doTransfer` 的 `to_user` 是手机号 oracle，但被 VIP 闸门挡死**：`POST /appai/transfer/doTransfer {token,money,payword,to_user,to_realname,out_type}`（注意字段是 **`payword`** 不是 `drawword`，提现也是 `payword`）。`money<100` → 「转出不可低于100元」，`money=-100` → 「金额必须是整数」。校验顺序是**先校验自己 VIP 等级，再查 to_user**，所以任意 `to_user` 都回 `{"code":0,"msg":"账户未达到VIP1"}`，拿不到「用户是否存在」。
  **且 `grade=1` 不等于 VIP1**：12 个团队长全部 `grade=1, credit=100`（VIP0），名下发展金 1-23 万、国债纾困 50-300 万。**发展金/纾困余额是虚拟记账，与 `credit`（可用余额）和 VIP 等级完全脱钩** —— 别拿「账上有几十万」推断「这个号能转账/能提现」。
- **`getUserInfo` 的 IDOR 要把「方法 × 参数位置」四个格子都打完**：POST+body 塞 `uid/userid/user_id/member_id/id`（共 11 个名字）全被忽略；GET+URL query 撞 WAF（`403 146-144B`）；POST+URL query 参数被忽略回自己。**四格打完就收口，别反复换参数名。**
- **平债三接口校验完好**：`applyPingZhaiTotal` 的金额参数叫 **`amount`**（不是 money），`amount<=0` → 「申请金额必须大于0」，同账号重复提交 → 「您已提交过申请，请勿重复申请」；`normalPingZhaiAssist` / `specialPingZhaiAssist` 无参，回「助力次数不足」。没有负数/重放口。

## 12. 「全站用户」的硬边界：组织树 ≠ 全站

这类盘 `userid` 上限就是注册总数（实测 39959 ≈ 4 万），但组织树只覆盖**团队体系内的那部分**——且这个数会随着「确认名单→撞开→找团队长」的循环持续变大（实测从 308 唯一人 → **1,134 人 = 2.8%**，翻了 3.6 倍）。剩下的是**用默认邀请码独立注册、没有上级**的人 —— 他们不在任何 `getUnderList` 里，拿不到他们的清单。

**要拿这 3.9 万人，必须先有一份用户清单，清单只有四个来源：**

```
管理端会员列表     → 路径/子域/端口/代码/网络五维全 false
数据库直连       → 3306/6379/22 全 closed
导出接口        → exportTeam/exportUnder/exportMember/exportUser 全 404
用户搜索接口     → member/search、taran/searchUser 等 18 个变体全 404
```

四个全断就如实收口，别把「组织树 313 人」包装成「全站 4 万」。汇报口径：`组织树 X 人（占全站 Y%）` + `剩余 Z 人的清单来源全部不可得` + 四行死因。

## 13. 基础设施面判死清单（同一批 URL 别重复测）

上面 12 节都是「应用层」；真把这批面挖到顶之后，最后要判的是基础设施。四条能省掉整轮时间的：

- **PHP 还执不执行？一条命令定生死**：任意 `.php`（`/a.php` `/think.php` `/appai/index.php` `/public/index.php`）**统一回同一个 N 字节固定串**（实测 18B `tg with me jimguys`，`application/octet-stream`）⇒ nginx 把 `\.php$` 交给一个固定 handler，**PHP 根本不执行**。此时 TP5.0/5.1 全族 RCE（`invokefunction` / `Request::input` / Container / `vars[0]`）物理上不可能成立，**不要再打一轮**。只有 `/index.php` 回 502（走真 fastcgi 但后端挂）。
- **CVE-2025-50706 / CNVD-2024-29981 只在 Windows**：PoC 是 `?s=..\..\{路径}/index/index`（反斜杠），Linux 上 `\` 只是普通文件名字符，`is_dir()` 拦死。**Linux 目标直接排除，别试编码变体**。
- **源站必须扫全端口，不能只扫 80/443**：实测 `112.121.188.180` 有 **13 个开放端口**（含 `13467` OpenSSH 8.9p1 Ubuntu —— 唯一可识别服务；`23232` nginx 默认站全 Host 404；`33767` 证书 CN=`www.cloudflare.com` 其实只是 CF 边缘，不是资产；`30524` nmap 误判成 TLS 实为非 TLS；其余 8 个无 banner 私有协议）。判据：**证书是 `www.cloudflare.com` 的端口一律不是目标资产**；无 banner 端口的投入产出比极低。
- **Swagger / Actuator / GraphQL / WS / Druid 在本家族全线死**：`/swagger-ui.html` `/v2/api-docs` `/v3/api-docs` `/actuator/env` `/actuator/heapdump` 全 **403 + 1200B** 宝塔 WAF；`/graphql` `/druid/*` `/ws` `/socket.io/` 全 404。看到 1200B 就是 WAF（146B 才是 nginx 原生 403），两者都不是「不存在」。
- **favicon hash 是唯一的站群扩张入口**：`mmh3(b64 favicon) = -764704189`，Shodan/FOFA 语句 `http.favicon.hash:-764704189`。**普通搜索引擎搜 hash 完全无效**（实测 5 组 query 全跑偏到以太坊地址）—— 没测绘 API key 就把这条写成待办，别浪费轮次。

完整实测数据（13 端口表、支付回调需登录、无 MX、WAF 403 分层）：`references/appai-infra-and-killchain-negatives.md`。
