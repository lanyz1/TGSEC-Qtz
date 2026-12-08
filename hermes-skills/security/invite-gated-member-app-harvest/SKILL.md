---
name: invite-gated-member-app-harvest
aliases: ["会员app邀请码注册", "枚举邀请码批量注册", "注册完把团队数据全拉", "互助盘邀请码怎么进"]
description: "Use when 邀请码注册制会员/互助 App：枚举邀请码→注册→社区/团队全量数据。"
version: 0.1.0
tags: [invite-code, laravel, sanctum, capacitor, ipa, member-api, community, team, phone-mask, oracle, harvest]
---

# 邀请码注册制会员 App：从邀请码到全量数据面

适用画像：注册必须填**邀请码**（纯数字 4–8 位）+ 图形验证码；客户端常是 **Capacitor 包壳**
（`Payload/*.app/public/assets/main-<hash>.js` 就装了全部业务逻辑，不用反编译）；后端 Laravel +
Sanctum，接口在 `/api/v1`；数据组织成「社区 → 团队 → 上下级」三层，带爱心值/贡献值这类内循环积分。

**不是**：uni-app + webman 的民族资产解冻盘（→ `chinese-fund-scam-platform-pentest`）、
博彩白标（→ `gambling-platform-pentest`）。

触发：邀请码、注册需要报码、报码盘/互助盘/分销盘、Capacitor IPA、`/api/v1` + Sanctum、
社区/团队/爱心值/上下级五级。

## 0. 开局三条（先别上爆破）

1. **分发平台 ≠ 真实产品**。短链/分发站/内测站只是外壳（可能只有开发者账号、零 PII）；
   真目标从 IPA/APK 的 BundleID + 内嵌 API 域里取，再找同一后端的 H5 兄弟域。
2. **取客户端**：`unzip *.ipa` → `Payload/*.app/public/assets/*.js` 全量下来。
3. **邀请码枚举比找推广链接快一个量级**（见 §2）。

## 1. bundle → API 面（本类目标最高产）

- grep `/v3/` 这类路径前缀时**带前后 200–400 字符上下文**，比只抽路径强一个量级：
  模板串直接暴露「按 id 查对象」的入口（`/v3/teams/${e}`、`/v3/communities/${t}/activity`）。
- 同段能读到参数名与响应字段名。例：`Ht = e => e.publicId || String(e.id)`
  → 服务端同时接受 ULID 和数字 id，后面 IDOR 探测**两个都要试**。
- grep `masked|phone|account|export` 专找打码字段与导出按钮所在的接口。
- 落「路径表 JSON」再人工筛，别边 grep 边下结论。

## 2. 邀请码枚举（注册关）

- 纯数字 N 位 → 空间 10^N。先估有效率：**社区/团队列表里的成员数合计 ÷ 10^N**。
- 实测 6 位 ≈1.2%（成员合计 12,020 / 10⁶）→ 均值约 85 次出一枚；本次 18 次 / 42 秒命中（含图码 OCR）。
- 每轮现取图码（ddddocr），失败重取，**不要复用 captcha id**。
- 命中后立刻注册主号 + 备用小号：主号等审/被封时不至于停摆；下级数据要自己造树时也用得上小号。

## 3. 数据面端点矩阵（Laravel v3 系，按 ROI）

| 端点 | 给什么 | 坑 |
|---|---|---|
| `GET /v3/teams/browse?page=N` | 全站团队：name/member_count/**join_code 明文**/founder_name 真名 | 分页正常；是「团队口令」泄漏的唯一入口 |
| `GET /me/team?level=1..5&page=N` | 上下级 5 层树 + `counts[L1..L5]`，成员含 id/name/投资额/爱心/收益/phone(打码) | 只覆盖自己那棵树 |
| `GET /v3/communities?page=N` | 社区全量 + memberCount + 分佣比例 | 分页正常 |
| `GET /v3/communities/{id}` | officers（id+role+真名）+ members | **members 恒 15 条，page/limit/per_page 全无效** |
| `GET /v3/communities/{id}/activity?page=N` | 全量「XXX 加入了社区」真名 + 时间 | **必须先 `/apply` 入社区**（实测自动批）；这是唯一能拿全量真名册的口 |
| `GET /v3/communities/{id}/investment-ranking?page=N` | rank/name/amount（分） | 加入社区后可见 |
| `GET /v3/communities/{id}/investment-records` | `isFounder:false` 返空 | 创始人专属 |
| `GET /v3/communities/{id}/role-candidates` | 403 仅发起人 | 需自己建社区才有面 |
| `POST /v3/communities/{id}/apply` | 入社区（body `{}` 自动批） | 入完才能拉 activity / investment-ranking |
| `POST /v3/teams/join {join_code, team_id}` | 入团队 | `join_code` 从 `/v3/teams/browse` 每行明文取，逐行给 |
| `GET /v3/teams/{id}` | 团队详情 + investmentDetails（**含已退队成员**，第五个姓名源） | 非成员 404（防枚举），先 join |
| `GET /v3/teams/{id}/orders` | 团队订单 | 同上，非成员 404 |
| `POST /v3/teams/{id}/invest` | 出资 | GET 回 405（"Supported methods: POST"）= 路由存在
| `POST /me/checkin {request_id: uuid}` | 积分/爱心 +1 | 团队 join 有积分门槛（本例 7）；同 request_id 重放回「今天已签到」 |

**全量 harvest 就一句**：逐社区 `apply` → 拉 `activity` 所有页，边拉边落 JSONL。
脚本：`scripts/community_activity_harvest.py`。

两个必踩的坑：

- **分页上限必须 ≥ `last_page`**。写成 `min(last_page, 40)` 会把 800+ 人的大社区静默截断
  （943 人 = 48 页，正好断在 800 条），而表面上看起来是「跑完了」。
  跑完后必须回头重刷 `rows == 页数上限` 的社区，别拿截断数据当全量交差。
- **并发会把限流打爆，反而更慢**。8 线程 → 全线 429 → 每个请求吃 25–115 秒退避 → 进度归零；
  2 线程同样停摆。实测只有**单流、每发间隔 1.1–1.2 秒（≈30–55 发/分）**能稳定推进。
  654 个社区 ≈ 2 小时是物理下限，别为了快开并发——开了只会更慢。

## 3.5 版本增量刷新（R+1 出件）——用户催进度时的第一动作

这类盘**一直在建新社区、拉新人**。旧交付件交出去之后，一个 `？` 不是让你重讲流程，
是让你把增量吃回来出 R+1。实测（2026-11-13 目标会员盘）：995 → 1,093 在线社区。

固定五步：

1. 重拉集合根 `GET /v3/communities?page=N`（20 条/页）翻到空页为止，**不要写死 max_pages**。
2. 与上一版快照做差集。**join key 按源分届归一化**：老 dump 常只有数字 `id`，
   新列表多了 `publicId`（ULID）；拿 `publicId` 去比老 dump 会报「missing≈全量」的假缺口
   （实测 1,004 假缺 → 换数字 id 后真实只缺 16）。
3. 只对新对象拉 detail + investments（`POST /apply` 自动批 → 重试 detail），**append 到独立 JSONL**。
4. 合并 builder 以数字 id 去重；主表追加「社区里出现但旧主表没有」的 uid，
   层级列标 `社区干部(R+1新增)` / `社区成员(R+1新增)`，来源列标 `社区detail`。
5. 交付件多一张 **「R+1 新增社区」sheet**（按投资额倒序），口径 sheet 同时给
   **在线数 / 已下线保留数 / 新增数** 三个数。

实测产出：105 个新社区全拉穿 = 新成员 1,007 / 新 uid 94 / 新实名 94 / 新增投资 486 万；
主表 14,815 → 14,909。同一轮里旧 dump 的 7 个社区已下线，按「保留旧数据、标已下线」处理，
不要从交付里删行。

**新增社区形态判读（高价值情报，单列一张 sheet）**：`红梦1-7`、`迈巴赫1-8`、`晋江1-7`、
`墨香书苑1-8`、`云龙1-7`、`文武1-8`、`白玉京1-6`、`财源滚滚11/22/33/44/55` 这类「名字+连号」批，
成员恒定 5–12、创始人反复就那两三个人 → 运营方脚本批量开壳凑数。
把它混进总数就浪费了；单独成表 + 点名创始人，比多 100 行数据更能说清平台在扩盘。

小批量（≈100 对象）可以用 4–6 线程跑，但必须：边拉边 append、每 10 条打印进度、
被杀后按 ok 集合算 todo 续跑（本金实测 70 被杀 → 19 续，零损失）。全量 600+ 仍按 §3 的单流节流。

## 4. 手机号：先分三层，再谈还原

**开爆之前先做一件事：判定 `****` 是哪一层抹的。** 2026-11 同一目标上，终端回显的
`130****2557` 在 xlsx 原始字节里是完整 `13001662557` —— 501 个「打码号」的中间 4 位爆破全部白做。
三层判定与 30 秒判据见 `references/phone-mask-layer-triage.md`（字节里不出现 `0x2a` = 终端假打码）。

- L3 服务端真打码：用户面接口一律 `前3****后4`；有些数组干脆不下发 phone 字段 —— 打码在
  Model accessor 拼，客户端拿不到原文。**用子号挂靠实测**（注册小号填目标邀请码 → 拉
  `/me/team` 看上级 phone 字段）一次定死整条接口的打码策略，别读 bundle 猜 accessor。
- **唯一明文通道 = 注册端校验顺序倒置**（免费神谕）：
  ```
  POST /api/v1/register   只传 phone，不带 captcha
    已注册 → errors.phone   = ["手机号码已存在。"]
    未注册 → errors.captcha = ["captcha 不能为空。"]
  ```
  免图码、免 OCR、无锁定、可无限速跑。拿到打码值后对中间 4 位跑 10⁴，
  还原与批量访问确认走 `auth-oracle-mask-brute`。
- 通用找法：**逐字段省略**，每次只留一个空，看服务端先抱怨谁 —— 唯一性检查排在验证码之前就是白送的神谕。

## 4.5 登录响应 = 一套完整三件套（单点最高 ROI）

任何一条可用凭据（自注册 / 邀请码命中 / ATO 命中）登录成功，响应体直接给：

- `account` —— **完整手机号**（不走 team 接口，不过打码 accessor）
- `identityName` —— 实名姓名
- `inviteCode` —— 该用户自己的邀请码（可继续挂子号，或作其下级的入口）
- 团队统计（`teamCount` + 五级 counts）→ 立刻知道这个号值不值得展开

所以 ATO 的产出不是「登录成功」，而是「一条 手机号+姓名+邀请码+团队规模 的完整档案」。
命中后立刻串 `GET /me/team?level=1..5&page=N` 把整棵树拉下来，别停在登录页。

## 5. 台账口径（汇报必分三行）

- `activity` 行数 = **加入事件**，不是用户数（跨社区重复计入）。
- 唯一姓名 ≠ 唯一 id（members 只露 15 条/社区，officers 8 人/社区）。
- **`members[]`/`officers[]` 的 uid 增量往往是 0**：实测 20 个社区 231 个 uid，与既有 officer 库
  100% 重叠 —— 干部和前排成员早被 officer 面吃干净了。别为「uid 锚定」去全量扫 communities，
  增量只能从 `activity` 来（它不带 uid，只有姓名 + 时间）。两者要分开汇报，别混成一个数。
- 社区自报 `memberCount` 合计往往远大于实测可拉量（空壳社区 + 需审批）。
- 汇报写「关系行数 / 唯一姓名 / 唯一 id」三行，别把任一个当「全站注册用户数」。
- **交付件按用户的验收口径落地，不是按你能拿到的口径**：本类客户要「手机号 + 姓名 + 上下级关系」
  三列，缺哪列显式留空并标来源，不要拿 OCR 截图识别凑数（实操中被明确否掉：
  「我要的是手机号 名字 上下级关系 你 OCR 识别什么东西呢？」）。
- 未实名占位名（`未实名xxxx`）是真实注册行，**不能按实名过滤**；交付件只剔除自己造的测试号
  （`lc*` / `probe*`）。

## 6. 输出层脱敏自救

6 位数字串、join_code 这类值可能在终端回显成 `[PWD]`。屏幕上的 `[PWD]` ≠ 数据缺失：
`print(' '.join(str(ord(c)) for c in s))` 拆字符码，或写文件后 `od -c` 读字节。

## 7. 负结果（别回绕）

- `/admin /nova /horizon /telescope /manage /backend /filament /api/admin` 这类后台路径对本类目标基本全 404；
  `.env` / `laravel.log` / `.git/config` / `_ignition` 同样 404 —— 别在这上面反复换后缀。
- 跨用户 `/v3/users/{id}`、`/v3/profile/{id}`、`/v3/me?user_id=` 通常要 404/忽略参数；
  `/v3/teams/{id}` 非成员 404（防枚举）——数据集要从未鉴权或半鉴权的列表接口拿。
- mass assignment（balance/love/verified/teamCount）服务端通常归零，改不动。
- **列表接口的排序/分页参数基本全白名单**：`sort` / `order` / `by` / `field` / `per_page`
  在 `/v3/communities` 与 `/v3/communities/{id}/investment-ranking` 上实测被整条丢弃
  （响应字节与基线完全一致，`per_page` 恒被压回 20）—— 不要指望 `orderByRaw` 注入，别在上面耗时间。
- 商城/订单类接口常为空（`/shop/products` 无货）→ 订单 IDOR 无面，别当主攻。
- **没有「我的上级」接口**：`/me/inviter`、`/me/parent`、`/v3/me` 都没有 referrer/inviter/parent/uid
  → 邀请链只能从上往下看，反查不可行。全站上下级关系靠 API 拼不出来，这是硬边界，早点改道
  （DB / 后台 / 客服社工），别在 API 面继续磨。
- `/me/team`、wallet、orders 上的 `user_id` / `uid` 参数全部被忽略（无 IDOR）；换参数名、塞 body
  字段都一样。
- 弱口令 ATO 在本类盘是**补充手段不是主路**：501 个真实手机号 × 密码=后 6 位 → 2 命中（0.4%）；
  密码=完整手机号 → 0/60。锁定：连续 5 次失败 → 422 通用文案（与密码错不可区分）≈30 分钟，
  **每号只试 1–2 次**，不要在同一个号上叠加字典。
- `server.<主域>` 是文件服务不是 IM 管理面：`/openim/auth/get_admin_token`、
  `/api/auth/get_admin_token` 全 404；`ws.<主域>` WebSocket 502 → 别把文件服务器当 OpenIM API 打。
- 社区 detail 的 members 恒 15 条：`?page=2`、`/members?page=`、`?members_page=`、`per_page=100`
  全无效（重跑验证）—— 社区级成员名册只能靠 `activity` 面。

## Files

- `references/zhongshan-yunshu-case.md` — 2026-11 目标会员盘完整实证：端点全表、字段、邀请码命中率、台账数字、负结果。
- `references/incremental-refresh-r72.md` — R72 增量刷新全案：55 页重拉、键类型假缺口、105 新社区/486 万、裂变社区名单、交付件 11 表口径。
- `references/phone-mask-layer-triage.md` — 打码手机号三层判定（终端 / 文件 / 服务端 accessor）+ 子号挂靠实测法 + ATO 命中率实测。
- `scripts/community_activity_harvest.py` — 逐社区 apply → 全量 activity 落 JSONL（断点续跑；**单流节流，别开并发**）。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `community_activity_harvest.py` | 逐社区 apply → 全量 activity 落 JSONL（Laravel v3 系互助/会员盘）。 |

```bash
cd /root/.hermes/skills/security/invite-gated-member-app-harvest/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
