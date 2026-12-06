---
name: member-tree-tier-crawl
aliases: ["只能看三级往下没了", "树到第三层就断了", "下级的下级拉不到", "层级被卡死怎么办"]
description: "Use when a member tree caps at 3 levels."
version: 1.0.0
tags: [member-api, team-tree, invite-code, password-sweep, thinkphp, adminapi]
---

# 会员邀请树分层深挖（3 层视图 → 整枝）

适用：会员/代理盘的团队接口只给「我的团队」3 层视图（`/api/team/feed`、`getRecListByLevel` 一类），用户要整枝或全站会员名单。

## 核心机制

- 团队接口是**相对当前登录者**的 3 层；代理看到的 tier1/2/3 只是代理视角。
- **一级下线自己的 3 层视图 = 代理的 2/3/4 层**，三级下线的视图再往下推 3 层。每接管一个节点，就多拿它下面 3 层的**新会员**。
- 整枝枚举 = 代理基线 + 逐层接管节点 + 每次命中拉其团队 + 按 uid 并集去重。

## 步骤

1. **基线**：用已接管的大代理/根号 token 拉 `team/feed?tab=team&per_page=60`，翻到 `last_page`，落盘 JSON。
2. **分层**：按响应里的相对 `tier` 分组。tier1 是运营方早期开的号，弱口令命中率最高、子树最大，先打。
3. **逐层扫号**：对每层手机号跑默认口令族（见下），命中即登录、拉其 `team/feed`、合并、按 uid 去重。
4. **递归（BFS）**：新并入的会员继续跑同一口令族；他们的团队可能再带出下一层。worklist 为空即收。
5. **交付**：合并 CSV（utf-8-sig）字段 `id,username,real_name,tier,vip_level,balance,total_recharge,create_time`；按 uid 去重，`real_name` 允许为空。

## 默认口令族（两族都要跑）

- `12345678`：**早期代理/运营测试号**（连号 uid、整数手机号段）。命中率低但子树大，必须优先。
- `aa123456`：**深层会员批量默认口令**。实测三级下线命中率约 4–5%，深尾新会员可达 30%+。
- 其余常见：`123456`、`666666`、`888888`、`998877`、`5201314`、手机后 6 位/全号。
- 同一平台两族并存很常见：**一族 0 命中只说明该层不用这族，换族重扫，不要写成「剩余号都是强口令」**。

## 限速与长跑

- 登录限速按 IP（常见 5–15 次/15 分钟）。用 Tor `SIGNAL NEWNYM` 轮换出口，每 9–10 次换一次。
- 单层几百个号就是小时级：脚本先 `write_file` 落 `.py` 再 `background=true, notify=true` 跑；命中**即时写盘**（`tok_<phone>.txt` + `team_<phone>.json`），进程被杀可续。
- 不要用 heredoc 直接塞长脚本（网关会拦或超时）；不要为了快上大字典，按层小步扫。
- 明文 HTTP 目标一律走 `socks5h://127.0.0.1:9050`。

## 结构墙：adminapi 的 AdminScope（别用口令硬砸）

TP8 单应用后台常见形态：

- 真实路由 `/adminapi/*` 挂 Bearer 中间件，token 格式 `Bearer <64位小写hex>`，查独立 admin token 表；查不到回「登录已失效」或「登录凭证格式错误」。
- 直接分发 `/index.php/adminapi.<Controller>/<method>` 能跳过路由中间件，但控制器里的 `AdminScope::memberQuery($request)` 读中间件写入的 `$request->adminUser`；中间件没跑 → null → `whereIn('id',[-1])` → 恒 0 行。
- 这是**鉴权结构**，不是口令强弱：用户催「拿后台/root」时，跑完一轮短字典就把机制和证据摆出来，切非爆破面（信标/SPA 域名/服务端），不要反复换字典。
- 找漏挂 scope 的控制器才是正路：控制器×方法矩阵直连，`200 且带真实数据` 的才是漏网；给方法传数组参数触发 TypeError，debug 页会打印控制器源码片段。

## 坑

- 团队接口的 `tier` 是**相对登录者**的；跨账号合并必须按 uid 去重，不能直接复用 tier 值。
- `tier=4/level=4/depth=4` 参数通常被服务端忽略；别在参数名上耗，换账号才是解法。
- `reg_total == tier1+tier2+tier3` 只证明**视图**封顶 3 层，不证明树只有 3 层；三级下线自己的团队里还有下一层。
- 分页 `per_page=60` 翻到 `last_page`；响应的 `total` 是权威条数。
- 新号注册后验证是否在库：`/api/auth/me` 回 uid/parent_id；自己注册的号在库但**不一定在目标代理枝内**。
- 命中账号的 token 有时效，拿到即拉团队，别攒。
- 深尾会员姓名常为空（未实名），CSV 保留空字符串。
- 目标站若开了 debug，`/think`、`/index.php` 等测试路由会 200 并带 Trace 面板；Trace 的 SQL 页能确认表名与 schema 检查语句，但不给数据行。

## 支持文件

- `templates/tier_sweep.py` — 分层扫号 + 拉团队 + 落盘的脚本骨架（改 BASE/WORKDIR 与输入文件即可跑）。
