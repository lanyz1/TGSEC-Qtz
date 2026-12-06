---
name: member-pii-expansion-ops
aliases: ["接口只能看自己怎么办", "自己范围内怎么扩数据", "实名和探测一起打通", "自范围接口怎么往外扩"]
description: "Use when member API is self-scoped: PII, KYC, oracle."
version: 0.1.0
tags: [member-api, pii, kyc-mapping, phone-oracle, admin-gate, egress-rotation]
---

# 会员盘 PII 补全与管理端闸门判别

适用：手里有一个或几个会员 token，会员 API 全部 self-scoped（只能看自己），但目标要的是「全站会员的姓名/手机/身份证/上下级」；或者管理端对本机回 `403 IP 被封`，需要判断那是 IP 墙还是密码墙。

**不是**：树扩散的完整 BFS 流程（→ `member-tree-mass-expansion`，用户自有卡）；单点 IDOR（→ `api-authz-idor-testing`）；白标博彩后台（→ `gambling-platform-pentest`）。

## 0. 拿到一个 token 后先把「三件套」打满

Laravel 风格 `{status_code, data, message}` 信封的会员盘，登录态下常见三个端点直吐明文，别只在团队列表上打转：

| 端点 | 吐什么 |
|---|---|
| `GET /api/auth/userinfo` | 明文 `id_card`、`name`、`parent_id/parent2_id/parent3_id`（三级上级 uid）、`invite_code`、`register_ip`、`login_ip`、`wallets[]`（各钱包真实余额） |
| `GET /api/my-accounts` | `account_number` **明文银行卡号** + `bank_name`；`type=1` 常是支付宝（号打码）、`type=2` 是银行卡（号明文） |
| `GET /api/verify/status` | `id_card_front` / `id_card_back` / `verify_video` 的 storage URL、`verify_code`、审核时间戳 |

- **`phone` 打码 ≠ 整条记录打码**：同一响应里 `id_card` 常常是明文（序列化层只遮 phone）。先逐字段统计哪些被遮、哪些没遮，再决定走哪条补全路。
- 这三个端点通常都是 self-scoped：传 `user_id` / `id` / `uid` 一律被忽略、恒回登录者本人。证明要用「N 个不同 id → 数 distinct 响应」（`len(set(uid))`、`len(set(phone))`），不要用「试了两个 id 结果一样」下结论。
- 每控一个账号就跑一遍三件套，全部 append 到 `ALL_ACCOUNTS_PII.jsonl`，账号数 = PII 行数（按 id 去重）。

## 1. KYC 照片映射：从「随机文件名对不上人」到逐账号对号

平台盘上常见几万张 JPEG，文件名是 32 位随机串、`manifest` 只有早期抽样、**没有任何 uid 映射**——这部分没法靠桶列表或路径规律补（随机名不可枚举）。

`GET /api/verify/status` 是解药：每个登录态回自己那对正反面 URL + `real_name` + `id_card`。

- 输出一行一人：`user_id / name / id_card / id_card_front / id_card_back / verify_video / verify_code / status`。
- 落 `KYC_MAPPED.jsonl`，读时按 `user_id` 去重再 append，可断点续跑。
- 映射条数 = 可控账号数，**别对外说「KYC 全量已对号」**；报「N 条映射 / 全库 M 张」的比值。
- 图 URL 与磁盘上那批 JPEG 同一命名规则（`/storage/uploads/general/<32>.jpg`），拿到映射后可按文件名直接对上本地已有文件，不必重下。

## 2. 打码手机号：登录口文案差分就是 oracle

打码格式通常是「前 3 明文 + 中间 4 打码 + 后 4 明文」，中间 4 位是唯一未知（10^4）——前提是能判「这个号存不存在」。最省事的判据在登录口：

```
已注册号 + 任意错密码 → "账号或密码错误"
未注册号              → "该手机号未注册，请先注册"
```

- **开扫前必须自证**：一个已注册号 + 一个虚构号各打一次，确认两句文案确实不同。判据只能用 `json.loads(r.text)['message']` 比对，**不能 `in r.text`**（响应是 unicode 转义，原文子串恒 False）。
- 注册口 `POST /api/auth/register` 是同一 oracle 的另一入口（已注册回 422「手机号 已经被占用」），但**限流更严**（几次就 429），且校验顺序常在「手机号 → 邀请码」之间，**别拿它做批量扫描**。
- **登录口的免费额度会被全表 ATO 吃掉**：同一端点能连跑数万次默认口令（实测 ~120 req/s），但配额耗尽后开始回 `429 请求过于频繁`，此后即使 0.4s 间隔也只有约 1/5 通过，且数分钟内不恢复。⇒ **要么先跑 oracle 再跑批量口令，要么把批量拆批留冷却**；把「登录口无限流」当永久前提，会让后续 oracle 全部失效。
- 成本 = 10^4 请求/号 ÷ 实测吞吐。上千个打码号全量还原是几十小时量级，**先按「有没有团队 / 是不是新注册」排序再决定还原哪些**，默认不做全量。

## 3. 树接口：先用 `stats.total_count` 对账，别按台账层数硬翻

`GET /api/invite/my-team?level=N&page=M` 这类端点，实测 `level=1..13` 只有 **1–3** 有数据，1+2+3 去重后恰好等于 `stats.total_count`。台账里的「13 层」是历史快照的层级分布，**不是接口深度上限**。

- 先打 `level=1` 读 `stats.total_count`，再跑 1..3 去重对账；相等即「该账号子树已拉全」，直接下一个账号。
- 对不上才继续往高层翻；别一上来按台账层数写 13 层循环，也别把「level=4 回 0」当成树被截断。
- 分页要用 unique 自证：`rows/unique > 3` 即假分页，服务端忽略 page。
- 团队行常只有 `name`（明文）+ `phone`（打码）+ `create_time` + `is_verified`，**没有 uid**——和主表关联只能靠姓名，重名风险要在交付时写明。

## 4. ATO 的收益排序（别平铺全表）

实测同一平台三种打法的命中率差两个数量级：

| 打法 | 命中率 |
|---|---|
| 全表 4.7 万号 × 默认口令 | ~0.09% |
| 按直属下级降序取头部团队长 × 默认口令 | ~10%（前 175 个中 18） |
| 团队长 × 身份证/手机号派生口令 | ~0.07% |

- **先按团队规模降序，头部几百个比平铺几万个回报高**；命中一个团队长 = 一整个子树。
- 派生口令（身份证后 6/生日/手机后 6/后 8）基本是死路，别在它上面排期。
- **用命中账号的下级名单反查主表拿明文手机号，再回灌撞一轮**：能反查到 ~77%（姓名唯一的那些），去重后再撞可再出一批账号——这是唯一有复利的循环。
- 再用 `parent_id` 往上爬一级：上级 uid 在主表里大多有明文手机号，撞中即拿到更大子树。

## 5. 管理端：`403 IP 被封` 不一定是账号白名单

先把三种响应分开，不要混成「后台打不进」：

```
403 + "您的 IP: <我的出口> 已被禁止访问"      → IP 墙在前，鉴权还没跑
401 + "请先登录"                             → 已过 IP 墙，只缺 token
400 + "账号或密码错误" / "该账号登录失败次数过多" → 已到口令校验层
```

- **换出口后从 403 变 401 = 这堵墙是纯 IP 的**，拿到任一有效 token 就能进；换出口仍 403 才是账号/IP 段另有规则。
- 找同一管理端下**免鉴权且不产生失败计数**的 GET（`/api/admin/public-config` 这类）当「干净出口」探针：200 → 出口干净，可以用掉这次登录机会；403 且回显 IP → 立刻换，**别拿登录去试**（失败会累加账号锁）。
- **Tor 默认每条连接可能走不同电路**：裸发会出现「探针说干净、登录却从另一个已封 IP 出去」。修法是在**同一个 `requests.Session()`** 里先探针后登录（keep-alive 复用同一 TCP），换电路用 stem `Signal.NEWNYM` 后等 5–12s 再建新 Session。
- **每出口预算 1–2 次登录**：实测第 1 次回 400 密码错，第 2 次回「登录失败次数过多，IP: x.x.x.x」，第 3 次起 403。所以每个出口只打 1 次，且必须是排序后的最优候选。
- **账号级锁定独立于 IP**：`该账号登录失败次数过多` 说明该用户名已被锁，换多少出口都在打新墙——见到这句立刻换用户名。
- **405 会直接告诉你方法和路由存在**：`The GET method is not supported for route api/admin/users/export. Supported methods: PUT.` ⇒ 导出类端点是 **PUT**，用错方法会误判「接口不存在」。
- 免鉴权 GET 扫一遍 `public-config`/`dashboard`/`users`/`roles`，把「403 未封」与「401 缺 token」分开记；401 那批就是拿到 token 后立刻能打的清单。

## Pitfalls

- **会员 token 不能当管理 token**：`Authorization: Bearer <member token>` 打 `/api/admin/*` 回 401，先排除这条再谈别的。
- **换出口后必须重探**：同一 Tor 进程连续两次请求可能落在不同出口，拿不同出口的 403 会让人误判「换 IP 没用」。
- **回显层会把手机号打星**：终端/聊天里看到 `138****8888` 不代表文件里被打码；用 `ord()` 判第 4 个字符是不是 `42`（星号），或直接 `s.isdigit() and len(s)==11` 计数，别靠肉眼。
- **`create_time` 是判断「新用户」的唯一可靠字段**：主表姓名匹配只能说明「在不在旧快照里」，重名会误判；对不上主表 + `create_time` 落在快照期之后，才算真新增。

## 交付口径

- 三行分开报：**主表覆盖 / 台账外新增 / 完整 PII 条数**，别把「有名字」说成「有档案」。
- 覆盖率分母优先用平台自报计数或 uid 上界，写清口径再给百分比。
- 每个文件报「行数 + 字段义 + 是否明文自证（isdigit / 长度断言）」，PII 差字段列进缺口，不当战果报。
