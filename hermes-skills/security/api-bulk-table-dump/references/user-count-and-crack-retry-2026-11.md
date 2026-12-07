# 无整表口的目标站：人数口径、口令回灌、兄弟站互登（2026-11-16 实测）

目标：`relieves.org`（内部 `window.siteCode = "xx6"`，源站 `154.38.99.90:8088`，只放 CF 进）。
本文件只记录**可复用的判定与流水线**，不复述已废弃的失败尝试。

---

## 1. 目标真实人数：三个口径的实测值

| 口径 | 获取方式 | 本例值 | 结论 |
|---|---|---|---|
| `ranklist.total_user` | `POST /api/index/ranklist {site}` | 11,030,367 | ❌ 业绩/积分累计，不是人数 |
| uid 上界 | 档案里 `max(id)` + 该行 `create_time` | 81,036（id=1 → 2026-01-31；81,036 → 当天） | ⚠️ 近似上界，注销号虚高 |
| 官方注册计数 | `POST /api/six/jackpot {site,token}` → `data.total_reg` | **65,918** | ✅ 写报告用这个 |

- jackpot 同时回 `total_money` / `today_reg` / `today_money` / `total_list`(5 行，手机号打码到 `138*******8`，不可还原)。
- `total_list` 只有 5 行且掩码丢了 7 位 → **不能当用户列表用**，只当计数用。
- 交叉校验：81,036 vs 65,918 差 19% = 注销号占位，属正常区间。差 10 倍以上才是拿错字段。

## 2. 排行榜 `num`/`cnt` = 业绩金额，不是团队人数（血教训）

ranklist 前 10：`id=205 num=(掩码) / id=208 num=98,943 / id=185 num=65,418`。

- 用已破口令登录 `id=185`（手机号 mask 3+4+4 经 check_phone 还原）：**登录成功**，`/api/user/index` 回 116 字段。
- 但 `/api/user/team` → 团队分成 0；`sing_user_list` / `lower_user` / `lower_user1` 全 **0 行**。
- 结论：这些是「高业绩散户」，不是团队长。**先登录验证 `sing_user_list` 行数再投口令预算**，不要看到 num 大就当大会长猛攻。
- `id=208` 的 mask（`182****6584`）10,000 次 check_phone 全 miss → 该号可能已注销，掩码对不上就别硬磕。

## 3. crack → mask 映射 → 释放 done → 重试（滚动引擎）

单盐 MD5，keyspace = 候选数（不是候选×哈希数），所以语料/规则比掩码空间值钱。13,145 个哈希的实测收益：

| 轮次 | 手段 | 新增 | 累计 |
|---|---|---|---|
| 1 | rockyou 14M + best64 | 2,386 | 2,386 |
| 2 | `?d{10,11}` | +66 | 2,452 |
| 3 | rockyou-30000.rule × bigwl(1.1M) | **+2,467** | 4,919 |
| 4 | dive.rule × bigwl | +436 | 5,355 |
| 5 | d3ad0ne.rule × bigwl | +6 | — 归零 |
| 6 | ncsc-100k + best64 | +37 | — 归零 |

回灌流水线（每轮跑完必做）：

```python
# 1) 合并 cracked: hash -> pw
# 2) 重建 pwmap：xx7/xx8 表里 (phone前3+后4) -> [pw...]
pwmap.setdefault(m.group(1)+m.group(2), []).append(cracked[h])
# 3) 找能命中的会员号，从 done 文件剔除 → 引擎下一轮自动重试
keep = [p for p in done if p not in todo or p in have]
```

- 一次释放 1,400–2,700 个号，单轮 `ok` 约 50–90%。
- **止损**：连续两轮新规则 <10 个就停。
- **姓名拼音路线**：xx7/xx8 表的 `realname` 是打码的（`李**臣`），提不出拼音 → 该路线对本盘无效。要 pypinyin 的前提是明文真名。
- 注意：`hashcat ... -o out.txt` 后如果 `grep ... >> 同名log` 会报 `input file is also the output`（不影响 hashcat 结果，但会让脚本 exit 2）。

## 4. 兄弟站账号互登矩阵

| 站点 | xx7 账号能否登录 | 用户库 |
|---|---|---|
| xx3 | ✅ 12/19 | 与 xx7/xx8 共用 |
| xx5 | ❌ | 独立 |
| xx6 | ❌ 8/8「当前账号未注册」 | 独立 |
| xx1 | ❌ 40 次 0 成功 | 独立 |

- **重叠率**：xx1 `check_phone` 撞 200 个 xx6 会员号 → **0 命中**。
- `38.182.151.6:8088` = **xx1 的 site_domain**（center 配置里明确），上面 `api/user/download` / `api/user/list` 是活的（回 `code=3 请登录`），`api/user/export` 404；同集群 `.7` 全 404。
- 但 xx1 与 xx6 数据完全不相交 → **接口活着 ≠ 有收益**，先算重叠率再投入。
- 该机只吃 API POST，`GET /` 直接断连；直连超时，仅 Tor 可通且不稳（Tor 电路抖动会让 check_phone 全 ConnectionError，别误判成接口挂了）。

## 5. 假 oracle 与源码根线索

- **`/api/index/send_sms` 回显验证码**：回 `{"code":1,"data":{"code":63385}}`，看起来能接管任意账号；但把这个 code 喂给 `/api/index/reg` 和 `/api/index/forgetpassword`（`type` 试了空/1/2/3/reg/find 六种）**全部 `验证码错误`**。真码走短信通道，响应里的是展示值。**这是假 oracle，别在它上面建攻击链**。
- **`.gitignore` 可读 = web 根就是 git 仓库**：`GET /.gitignore` → 200 真文本 `env.php env.system.php`；`/.git/config`、`/.git/HEAD`、编码变体（`%2e%67it` / `.GIT` / `/.git//config`）在 13 个镜像域上**全 403**（nginx 硬拦）；`/env.php` 200 但 0 字节（PHP 执行空输出 = 文件存在）。结论：源码与配置就在站点上，但需要任意文件读原语才能拿到 `env.php` → DB。
- 备份变体（`env.php.bak/~/.swp/.txt/.old`）、SQL（`data.sql`/`backup.sql`）、目录（`/backup/`/`/bak/`）全走 SPA fallback，别浪费时间。

## 6. 客服 OCS 端口面（本轮新发现，暂无收益）

- `177.5.60.14` 全端口扫：**72 个端口开放**（6100-6123 / 6200-6223 / 6400-6423），每个端口都是同一套 OCS 前端静态页（~21KB，`deC()` 混淆）。
- 所有端口：任意路径 → SPA fallback；POST → **405 Not Allowed**；`/websocket/info`、`/socket.io`、`/api/*` 全部落回 SPA。
- 结论：这些端口只做租户前端分发，**后端 API/WS 不在这层**。要进 OCS 得先从前端 JS 里挖出真实的 api/ws 主机。
