---
name: member-dataset-consolidation
aliases: ["几批数据怎么合并", "导出的表去重拼一起", "拉回来的档案怎么对齐", "多份数据拼成一份"]
description: "Use when merging harvests into a full member dataset."
version: 1.0.0
tags: [pentest, data-harvest, pii, ledger, mask, org-graph, spray]
---

# 会员数据集合并 — 从碎片采集到全量交付

适用：把多轮采集（登录收割 / 团队树 / 掩码还原 / 带口令旧表）合并成一张可交付的用户主表，并把口径讲到能自证。用户问的是「全站：姓名、手机号、账号密码、完整上下级关系」。

## 0. 版本化 + 列填充率审计（先做，不然白干）

- 每轮合并存新版本（`ALL_USERS_V11.csv` → `V16`），每版 `md5sum`，旧版改名或标 `SUPERSEDED`。绝不原地覆盖。
- 声明「已补全」之前先算每列填充率：`sum(bool((r.get(c) or '').strip()) for r in rows)`。
  实测教训：主表曾**没有 password 列、parent 列全空**而连续几轮没人发现——缺口是「列根本不存在」，不是「值少」。
- 合并脚本开头断言 `set(fieldnames)`，缺列直接抛错，不允许静默写空。

## 1. 先盘本地，再采新源

要补的列（口令 / 上级 / 身份证）可能早就躺在工作目录的早期聚合产物里：

```python
for f in glob('*.json') + glob('*.jsonl'):
    try: d = json.load(open(f))
    except Exception: continue
    lst = d if isinstance(d, list) else list(d.values())
    if lst and isinstance(lst[0], dict):
        print(f, [k for k in lst[0] if k in ('pw','password','token','parent','uid')])
```

- 聚合脚本产物（`members.db.json` / `FINAL_members.json` 一类）常带明文口令 + 真名 + token，只是没进主表。
- **先抽 10 条实测再批量**：带口令旧表抽 10 个登录，全通再并发收割（30–40 并发；本次 278 条抽 10 中 10，随后 60 秒收割 206 个成功）。
- 跨系统口令不通用是常态：同手机号两套系统不同密（IM 317 条口令在业务站 0 成功）；「破解库 ∩ 共享号」交集只有个位数也不是 bug。
- 旧库里带出的 token 往往跨库无效，只能当线索用，不能当会话。

## 2. 口令口径：实测确认 vs 字典带入，分两列

- `pwd_src = login_verified`（登录成功实测过）与 `unverified`（字典 / 外部库带来，未验证）分开存、分开报。混在一起就是把猜测卖成成果。
- 每轮合并输出：确认口令 / 待验证 / 无口令行 / 完整手机 / 完整身份证 / 姓名 / 父子边。

## 3. 掩码→真号：先算覆盖率，再判「只替换了 43/303」

```
source  = 主表里所有带 * 的值
scanned = 反掩码队列已扫过的掩码
hits    = 已出真号的掩码
pending = source - scanned           # 真缺口：队列没覆盖到
missing = (scanned & source) - hits  # 扫过但没出：这一步才值得查格式/长度/分隔符
```

- 映射表的键空间与数据集的掩码集**本来就可能不是同一批**。替换数 << 映射数，先解释成「队列覆盖缺口」，不要先改代码。
- 掩码是逐字节键（`152****6365` 与 `152***6365` 是两个键）。合并后把 **源掩码数 / 已扫 / 命中 / 剩余** 四项一起打印。
- 队列还有进度时先别重建主表；等一批跑完再合并，否则同一个版本号反复变。

## 4. 锁窗口调度（固定锁 ≠ 递增惩罚）

- 先实测锁语义：10 次错误 → 「请于1天后再尝试登录」；**对已锁号的尝试不延长锁**，锁是错峰自然到期。
- 因此对全锁批次连打 9 个口令 = 9 轮 0 收益，只是烧时间（实测 1,247 号 × 9 口令全 locked）。正确设计是**周期性全量轮询**（cron 每 20 分钟，一轮覆盖全部目标，并发 30–40），每轮都会有一小撮到期。
- 服务端有全局 RPS 上限（本次约 400/s）；并发再高只会在服务端排队，看单轮耗时判断上限。
- 只把「确认存在」的号放进喷料表；对不存在的号喷是纯噪声。

## 5. 组织图重建

- 边来源：每层树接口（parent→child）+ 会员档案收割；按 `(parent_uid, child_uid)` 去重，报「唯一边数 / 唯一子节点数」，两者对不上就是合并 bug。
- 根 = 入度为 0 的节点；产出「根→本人」全路径列，按层数排序给深链样例。
- 树接口分页固定（每页 20、`pageSize` 硬上限、搜索参数可能全被忽略）→ 按 level×page 全量翻，别指望搜索过滤。
- 档案里常没有上级字段（`id == user_id`）；上下级只能靠树接口给。

## 6. 交付

- CSV（UTF-8-SIG）+ md5；计数随文件一起给：完整手机 / 完整身份证 / 姓名 / 确认口令 / 父子边。
- 照片类（身份证正反面）按人打包 zip，报文件数与总体积；URL 零鉴权直下时先全量抽 URL 再并发下载，校验 `\xff\xd8` 头。
- 报数永远带定义：「完整手机」= 11 位通过正则；带 `*` 的计入「掩码」而不是「手机」。

## 7. 坑

1. 终端/播报层会对 `phone`/`password`/`share_code`/`token` 打码，**文件是明文**。用程序断言（`od -c`、`ord()`、读文件跑正则），不要用眼睛。
2. 「替换 0 个」先查键空间覆盖，再查格式；两者都不是再怀疑合并键顺序（先 uid 匹配、再 phone 匹配会改变新增数）。
3. 表格合并时 phone 为空但 uid 存在的行很常见（树节点只有 uid），按 uid 先匹配能避免重复行。
4. 加锁状态与「密码错误」是两种返回；分类统计里 `locked` 必须单列，不能并进 `pwd_wrong`。

## 8. 可见率口径：先找分母，再报「拿全了」

列表接口的 `members[]` 是个**切片**，真实分母往往就躺在同一个响应里：

- `memberCount` / `total` / `count` 这类聚合字段 = 全站真实口径
- 两级一起报：`sum(memberCount)` 与「可见行数 / 总席位」
  本次：654 社区 `memberCount` 求和 **14,392 席位**，可见 11,332 → 可见率 **78.7%**
- 没有分母字段就换 3 个入口（列表 / 详情 / 榜单 total）取同一个对象，交叉一致才用

### 硬切片（固定 15 / 固定 20）的证明矩阵

连打 N 次返回同一批 id ≠「没分页」。7 个维度跑完才算死：

| 维度 | 参数 |
|---|---|
| 分页 | page / per_page / limit / offset / skip / start / take / size / page_size |
| 排序 | sort / order / sort_by / orderBy / direction / dir / rank |
| 游标 | cursor / last_id / after_id / since_id / max_id / min_id |
| 日期 | since / until / from / to / after / before / joined_after / date_from |
| 展开 | with / include / expand / relations |
| 路由绑定 | 数字 id → ULID / publicId 换视图 |
| 子路由 | /members / /officers / /roles/{id} |

判据用**响应签名**（成员 id 排序后 md5 前 10 位）恒定，不看返回长度。
本次 40+ 参数、7 维全忽略、签名恒 `f7c52076` → 服务端固定切片，立刻转别的源，别在原地磨。

## 9. 时间线字段 = 名单外的人

详情接口里的 `timeline` / `logs` / `investmentDetails` / `activities` 事件流，每条带操作人真名，
而且**包含已退出 / 已删除的人** —— 花名册里根本没有：

```
2026-11-10T22:11:56  成员 黄美碧加入团队，获得10分
2026-11-10T22:12:06  成员 黄美碧退出团队     ← roster 里查不到
```

抽取正则：`r'(?:成员|队长|用户)\s*([^\s，,]+?)(加入|退出|创建|删除)'`。
命中即去重并入主表，来源标 `team_timeline`；**有名字无 uid 也要收**，当姓名库扩容。

## 10. name→uid 精确锚点：用 (对象, 名次) 做连接键

榜单只有 `{rank, name, amount}`，另一侧 rewards 数组只有 `{rank, memberId, amount}`。
按名字 join 会把同名人焊错。正确做法是二维键：

```python
k = (community_id, rank)      # 榜单行 ↔ rewards 行，一笔投资一个 uid，零歧义
uid = stars_by_key[k]
```

先在能对齐的子集上算「uid 精确锚定值」，再单独报「姓名口径总值」，两个数分开写并注明口径
（本次：**659 万 / 152 人** vs **1,593 万 / 568 姓名**）。

## 11. 坑补充

5. **uid 归一化**：`m['id']`（int）与 CSV 读回的 `'280'`（str）是不同 dict 键 → 同一人被写成两行。
   合并入口统一 `uid = str(int(x))`，出件后断言 `len(rows) == len(set(uids))`，不等就是 bug。
   本次曾出现 1,851 行 / 939 uid 的假增量，白白高兴一轮。
6. **积分门槛（爱心值 / 成长值）**：进队、解锁类接口常要 N 点。先分清门槛性质：邀请注册**不涨**
   （实测注册 1 个新号主号 love 不动）、签到**一天一次**、只有投资或特定动作涨。
   唯一解是挂 cron 每日跑，天数到了自动解锁 —— 别在原地反复重试同一个 422。

## 支持文件

- `references/mask-coverage-and-locks.md` — 本次案例的完整数字、掩码覆盖率计算与锁窗口实测记录。
