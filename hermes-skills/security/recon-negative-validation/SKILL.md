---
name: recon-negative-validation
aliases: ["扫了半天一个洞没有", "零结果是不是真没有", "探针本身是不是坏的", "0命中先验证脚本"]
description: "Use when a scan returns 0 hits: validate the probe first."
version: 1.0.0
license: MIT
---

# 假阴性闸：拿到「0 命中」先证伪探针

## When to Use

任一条命中就进来：

- 批量枚举/目录扫描/路由 fuzz 输出 **总计 0**、**无命中**
- 扫出来的端口/路径数量远低于直觉（比如“唯一洞口是宝塔面板”）
- 准备把「不存在 / 全关着 / 无路可走」写进报告之前
- 上一次批量扫描跑到一半被目标拉黑、超时、换过出口
- 代理/relay/边缘回「200+完整正文」，要判它是**活窗**还是**缓存复读旧窗口**（→ §K2）

> **要正着来（最快拿到站点）走 `site-triage-fast`**：DNS/端口/HTTP/TLS/指纹/WAF/路径/登录口/JS 一条命令 23s 出报告。
> 本卡管的是它的反面 —— 出了「0 命中」时怎么证伪。

**核心纪律：一个假阴性会让你换目标、写错结论、再回头改口。**
假阳性最多多花几个请求，假阴性会直接毁掉整条路径。

> **三层对照铁律（2026-11 补）**：每个「0 命中」必须同时有三层证据才准落档 ——
> ① **探针层**：已知阳性目标命中（脚本链路活）；
> ② **路径层**：死端口/不存在路径有正确回显（中间层没撒谎）；
> ③ **本地层**：`conntrack` / 句柄 / 端口未耗尽（内核没丢包）。
> 缺任一层，结论降级为「未测」。命令与判据见 `connectivity-exhaustion-proof`
> → `references/transport-layer-false-negatives.md` §8 与 `scripts/conn_matrix.py`。

---


## 全文导航（已拆分）

主卡保留前 1 节；其余 9 节在 `references/full.md`：

- 1. 三类假阴性源（全部实测）
- 2. 纪律：每批枚举都塞「已知阳性自检」
- 3. ground truth 优先：能拿源码就拿
- 4. 顺带：路径签名拦截下的路由存在性 oracle
- 4b. 反面：签名先于路由时，泛化 5xx 无存在性信息（`references/status-code-does-not-prove-route.md`）
- 5. 节流（throttle）key 判定与出口轮换
- Response and Error-Page Discriminators
- Pitfalls
- 关联
- References

加载：`skill_view(name='recon-negative-validation', file_path='references/full.md')`

> **本地盘上的「0 命中」同样是假阴性源**（探针不存在 / 索引表缺失 / 输出被吞）：
> `references/local-search-false-negatives.md`（实测：`rg` 不在 PATH + `2>/dev/null` 吞掉 127，
> 差点把「档案还在」答成「没了」；`session_search` 缺 `messages_fts` 时直连 `state.db`）

> **工具链里的「0 行输出」比目标不通更常见**（2026-11-21 实测，一次踩两个）：
> ① **httpx 只打了个 ASCII banner 就 exit 0、零行结果** —— 不是目标挂了，是真 PD httpx
> **不接位置参数 URL，必须 stdin 喂**（`printf "%s\n" url | httpx -silent`）。而且本机
> `which -a httpx` 出来的可能四个路径全是 Python 的 httpx 库，跑 `-silent` 直接报
> `No such option '-s'`；判据 `httpx -h 2>&1 | grep -c -- '-tech-detect'`，0 就是假货。
> ② **检索返回几张“看着相关”的无关卡** —— 查询串里 `产品:版本,平台` 被当成单个 token，
> 库里不存在 → 整条查询退化成 idf 兜底，分数 200 上下看着像有相关性，实际是基线分。
> 详见 `references/toolchain-zero-output-falsenegatives.md`。
> **纪律：`工具出声` 与 `目标有响应` 是两件事，必须分开证明（先 curl 对照，再下结论）。**

> **API 探针的两道必检闸**（同时错位时，整轮「全站 0 泄露」会是纯粹的假阴性）：
> ① **鉴权承载头名**——登录 200、JWT `exp` 未到、却所有端点回同一个 `401 INVALID_TOKEN` ⇒ 是头名错（`token:` vs `Authorization:`），不是票错；
> ② **参数作用域**——参数「生效」不等于「全局」，失败关闭式过滤（`WHERE parent_id=? AND 你在我的树里`）会让你把自有团队当成全站。
> ③ **参数矩阵的基线**——基线本身是 5xx/业务错误码时，整张参数矩阵跑出来的「参数全被忽略」是纯假阴性（错误分支在参数校验前就返回了）。修正基线后再重跑，否则整轮作废。
> 详见 `references/api-probe-validity-gates.md`；③ 的完整判据与实证：`references/param-matrix-baseline-gate.md`。

> **批量口令/凭据喷洒的「0 命中」同样是假阴性源**（2026-11-03 实证）：
> ① **字典缺省**——3,971 号 × 8 口令全 miss，随机 40 号单打平台默认 `123456` 却中 29（72.5%）：0 不代表「这批不吃弱口令」，只代表「表里没那个口令」。判据：先拿 40 个随机目标打已知默认值做**正对照**，再用已知可登录号判 oracle 是否整体死了（限频/封 IP）。
> ② **限频被写成负面结果**——批量跑到一半撞 `访问太过频繁/风险`，脚本把它当「失败」落进 done 集，后半段全部变假阴性（本案 455 个号被永久标成已试）。done 只允许终态：成功 / 口令错 / 未注册。
> 完整实证：`member-ato-pii-harvest` §3l 与 `references/xx7-imp-mirror-20261103-case.md`。

> **主机层也存在「假阳性当结论」的对偶坑**：泛解析 zone 下子域**九连全解析**，每个都 200，但这不代表任何一个存在。判定必须用「不存在的随机子域做对照 + body 指纹去重」，否则会把 9 个假后台写进战报。
> 详见 `references/wildcard-dns-host-existence.md`。

> 全文较大（24986 字符），已分 2 片：`references/parts/index.md`（每片约 12KB）。整包仍可读 `references/full.md`。
