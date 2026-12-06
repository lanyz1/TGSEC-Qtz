---
name: saved-session-revalidation
aliases: ["之前存的token失效了", "上次的会话不能用了", "cookie过期怎么续", "保存的凭证重新验一下"]
description: Use when saved tokens from a prior run stop working.
tags: [session, token, triage]
---

# 存量会话/令牌失效归因（Saved Session Revalidation）

长线作业里案卷存着几十上百个 token。下一轮开工**先把它们批量打一遍**，但真正的产出不是「几个活」，而是**失效原因**——归错因会直接把整条线索判死或白刷一轮口令。

## 1. 批量复测（一条命令出分布）

挑一个**确定需要身份**的轻量 GET（如 `/wallets?page=1&pageSize=3`、`/system/user/profile`），遍历所有 `session_*.json` / `HIT_*token*`，按**回包文案**分组，不要只统计 200/401：

```python
for f, tok in saved.items():
    r = get(probe_url, headers={'Authorization': 'Bearer ' + tok})
    if r.status_code == 200: live.append(f)
    else: buckets[r.text[:80]] += 1        # ← 按文案分桶才是关键
```

先看桶的分布再下判断。全量同一个文案 = 系统级事件；文案分散 = 单个账号问题。

## 2. 归因表（背下来）

| 回包 | 含义 | 处置 |
|---|---|---|
| `invalid signature`（**全部**令牌，含今天刚签的） | 服务端**轮换了签名密钥**；历史令牌一次性作废，与账号状态无关 | 回登录面；旧 token 全部丢弃 |
| `jwt expired` / `TokenExpiredError` | 单纯过期 | 用存的口令重登 |
| `Not authorized, no token` | 请求没带上 Authorization（前缀/头名/大小写错） | 先修请求，不是令牌问题 |
| `invalid algorithm` | **令牌类别不对**：同一 API 上客户令牌 HS512、代理/员工令牌 HS256，两条守卫各认一种 | 换对类别的令牌；不是权限不足，别去刷权限 |
| `账号未授权或验证` / `status:false` / `live:false` | 真的号被停用 | 才可以把账号判死 |
| 200 空 body（不是 401） | 鉴权通过，是数据范围/序列化问题 | 换 export 或换账号，别当令牌失效 |
| `登录状态失效，请重新登录`（刚从未端拿的 token） | **token 格式错**：localStorage 里存的是**带引号的 JSON 字符串** | `.strip('"')` 后再拼 Bearer，不用重登（yuety2026 实测） |
| 整批请求**超时** + 偶发 401（旧 token） | **API 域名轮换了**，不是令牌过期 | 从浏览器 localStorage 重读 `dynamic_domain`，刷 BASE 后重试 |

## 2.5 动态 API 域（token 没死，BASE 死了）

中国会员盘/资金盘常见的反爬机制：**每次登录服务端下发一个新的随机子域**（如 `11074776sslpxacq.yuety2026web.mom`），旧域立即失效或持续超时。
后果：脚本里写死 BASE，整轮请求全是超时/401，看起来像“账号全死”“接口挂了”，实际令牌完全有效。

**归因三连**（按顺序，不要跳）：

1. `requests` 报 `ReadTimeout` 而不是 401 → 先怀疑域名，不是令牌；
2. 回登一次，从响应或浏览器 `localStorage.dynamic_domain` 拿新域；
3. 用新域 + 旧 token 打一发 `/user/userInfo`；如果 `code:0` 就是域名问题，**令牌不用重签**。

```python
# 刷新 BASE（Playwright/CDP 场景）
BASE = page.evaluate("localStorage.getItem('dynamic_domain')")
TOKEN = page.evaluate("localStorage.getItem('__SXH_TOKEN__')").strip('"')
api.set_base(BASE)
```

同类盘 token 键名不同（`__SXH_TOKEN__` / `token` / `access_token`），但模式一致：**先列出 localStorage 所有 key，再取值，不要猜**。

## 4. 两个必须避开的误判

## 3. 轮换判定链（最关键的一步）

1. **今天刚签的令牌也 `invalid signature`** ⇒ 一定是轮换，不是个例、不是封号。
2. 拿数据库侧的时间戳跟**你自己的动作时刻**对齐：`passwordChangedAt` / `updatedAt` / `lastLoginAt` / `lastLoginIp`。
   - 本案实测：07:10 用 A88mu 登录成功（Tor 出口），07:48 该记录 `updatedAt` 变化，此后全站 `invalid signature` —— 对方在被打后做了**应急响应：签名密钥 + 代理口令双换**。
3. 轮换后再验证一次「旧口令还能不能登」。若口令也被批量改过，**这条线整条判死**，别在旧 token 或旧口令上反复重试。

## 4. 两个必须避开的误判

- ❌ 「全部 401 ⇒ N 个账号全被停用」。本案一度得出「360 个代理全停用」，实际是密钥轮换打掉 66 个存量令牌（含当天的），账号 `live:true` 依旧。**先归因到令牌，再归因到账号。**
- ❌ 用「历史令牌还能不能用」反推「账号还在不在」。令牌存活与否由密钥+过期决定；账号存活看 `status/live/isOn` 字段或重新登录的回包。
- ❌ 把「域名轮换」当成「令牌失效」。写死 BASE 的脚本会在旧域上拿到满屏 ReadTimeout，有人据此重新登录/重签 token 白烧一轮。**遇到超时先验域名。**

## 5. 案卷卫生（下次少踩）

- 每个 token 文件带 `{account, minted_at, source_route, tokenClass}`；没有 mint 时间的令牌等于废纸。
- 复测结果写回案卷：`live: [...]` + `dead_buckets: {invalid signature: 66}`，下一轮直接读结论，不重跑。
- 账号状态字段（`live/status/isOn/twoFAEnabled/passwordChangedAt/incidentLockedAt`）与令牌分开记——它们是两套互不隶属的证据。
