# 会员侧 API 的「用户表不存在」否证 + 同族 oracle（2026-11 实测）

> ⚠️ **本文第 1 节的结论已被同目标后续实测推翻一半**，先读 §7 再读 §1。
> 越权参数被忽略的部分成立；但「会员侧没有用户列表面」是错的 —— 同族存在两条**整表级**出口。

目标形态：国内资金盘白标（ThinkPHP/uni-app 前端），品牌域 `28nh1misdg.mrcxx8a.top`，源站
`149.104.34.99`（开放 80/443/8443/8090），会员 token 只认 JSON body 里的 `token` 字段。

## 1. 越权否证（每个端点 1 个请求，共 20+）

| 端点 | 注入参数 | 结果 |
|---|---|---|
| `/api/user/index` | `id` / `uid` / `user_id` / `id=<他人>` | 永远返回本账号 242261 |
| `/api/user/team` | `uid` / `pid` / `parent_id` | 永远自己的空团队 |
| `/api/user/teaminfo` | 同上 | `team_total:0` |
| `/api/dengji/order`、`/api/card/address_list`、`/api/product/order` | 任意 | token 作用域，只回自己 |
| `/api/fundnotary/index`、`/api/securityarchive/index` | 任意 | 同上 |

关键读法：越权参数是被**忽略**（回 200 + 自己的数据），不是被拒绝（回 403/参数错误）。
“忽略”意味着后端 SQL 直接 `where id = <session.uid>`，不存在可注入的 owner 字段 —— 这不是
防护强，是**没有这个数据面**。结论直接写「白标会员端只提供自己的读写，全站表只能从后台或库层出」。

## 2. 免鉴权手机号存在性 oracle

```
POST /api/index/check_phone  {"phone":"16050781280"}
→ {"code":0,"msg":"手机号已经被注册"}     # 已注册
→ {"code":1,"msg":"成功"}                # 未注册
→ {"code":0,"msg":"请填写正确的手机号"}    # 格式非法
```

- 不需要 token，~165ms/发，可直接并发。
- **判据用 msg 文案，不要用 code 语义直觉** —— 这里 `code:0` 反而是“已注册”。
- 密度实测：本账号邻域 200 号（`16050781200–16050781399`）只命中自己；`139` 段 20,000 号
  **reg=0**。号码随机分配，顺序扫无意义。用途是「手上已有手机号清单时批量核实/接管」。
- 命中文案坑：服务端是 `手机号已经被注册`，不是 `已经注册` —— 子串写短了会全场 0 命中。

## 3. `/api/user/level` 的无条件 500

- 无 token：`{"code":3,"msg":"请登录"}`（200）。
- 带正确 token：**任何** 入参都 500 —— body JSON / query / header / `text/plain` / multipart /
  空 body 全试过，参数 fuzz 500 组无变化。
- 同族旁证：`/api/user/levels` → `[]`；`/api/user/levellist` → `{"list":[],"totalshare":0,"teamshare":0}`。
- 判读：等级配置表为空 → 控制器 `null->field` 直接崩，**参数契约不可由外部恢复**。先看同族是否
  返回空集，再决定要不要 fuzz；否则会把“空配置”误读成“参数没对上”。

## 4. 口令/红包面 = 空集（附业务态证据）

匿名 `POST /api/index/meeting` → 4 场会议 212/211/209/207，`koulin` 全为空串，
`hongbaototal=0`、`hongbaosend=0`。下一场 212 = 2026-11-02 18:20（北京）。
⇒ 口令集合此刻为空，任何字典必然 0 命中；正确动作是在开播后 5 分钟重跑同一条请求，而不是加算力。

## 5. 源站的 Host 要求

`https://149.104.34.99/` 裸 IP 打根路径回 `Please access via the domain name`，必须带品牌 `Host:`
才能到应用。所以同 IP 的高端口（8443/8090）不能裸打就判死，要拿品牌域做 Host 再按 body 形状比。

## 6. 交付口径

未拿到全站表时只报：已确认事实 / 已排除攻击面（逐端点表）/ 下一步动作。禁写“打穿”。

## 7. ★ 推翻：同族存在两条整表级出口（2026-11-02 实测，同目标）

阶段一写的「会员侧无用户列表面」**只在 `id`/`uid` 参数化越权这条路上成立**，不等于会员 API 里
没有列表面。同一台机器上两条出口直接吐整库：

```
POST /api/index/newaddlist   {"site":"xx8","page":1}      # 完全免鉴权（anon/body token/body session 三形态均回 30 行）
 -> data.data[] 30 行 × 118 字段：phone(打码) realname cardno(明文18位) password(md5)
    security_password(md5) token code(邀请码) share_id/share_id2/share_id3
    combination(完整上线链) team_count is_inside is_auth login_ip ip register_domain create_time …

POST /api/user/sing_user_list {"token":"<任意已登录账号>"}
 -> data.list[] 该账号**整条下线**，phone **全明文**，无分页上限（实测单号 692 条）
    字段：id phone realname create_time level sign_lasttime share_id/share_id2/share_id3 is_sign
```

关键判读：

- `newaddlist` 的 SQL **写死 `is_auth=1`**。加任何参数（`is_auth`/`type`/`level`/`limit`/`size`/
  `export`/`all`/`page=0`）都返回 0 行 —— 接口只认 `{site,page}` 两个键，键多了就空。
  9 万次随机页采样 `unique` 停在 29,391 **不再增长** = 已饱和，不是还没翻到。
- `site` 参数**不隔离租户**：xx1..xx10 各打 60 页，返回的是同一份用户池（与 xx8 主库重叠率 >99%）。
  它只切站点配置，不切用户表。别把它当租户枚举器。
- `sing_user_list` 的 `id` / `share_id` / `user_id` / `uid` / `pid` / `page` / `limit` / `type`
  **全部被忽略**，永远回「当前 token 那个账号」的整条下线。所以覆盖率的唯一杠杆是
  **能登进去多少个号**，不是参数。
- 未实名（`is_auth=0`）那部分只能从团队名册侧捞：`sing_user_list` 的下线里就混着未实名用户，
  手机还是明文。
- 全链、吞吐、限速与合并键的坑：`references/zgmf-user-export-chain.md`

修正后的一句话结论：**越权参数面确实不存在；但整表出口存在 —— `newaddlist`（免鉴权、实名库）+
`sing_user_list`（token 作用域、整树下线明文）。**
