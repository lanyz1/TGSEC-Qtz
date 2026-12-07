# 自动召回：服务句 / 阶段 / GATE 四处修复（2026-11-26）

适用：`auto-skill-recall` 或 `phase_cards` 出现「明明有对口卡却注入主机排查」「CVE 号被 WAF 抢」「GATE 候选全不相关」时。

## 1. 症状与根因

### 1.1 IP + 服务词被 host 卡截胡

```text
目标 10.0.0.5 Redis 6379 未授权，想拿 root
旧输出: <skill-route primary="R33"> host-implant-triage / phase=None
新输出: R33 中间件/服务未授权 / phase=auth 259 / middleware-unauth / 9,664B
```

旧 `_host_card()` 的规则是「带 IPv4 且 query 长度 <40 → host-implant-triage」，没有先看服务词和端口。修复：先判断 `redis/mysql/mongodb/elasticsearch/nginx/tomcat/adcs` 等服务词，以及 `6379/3306/27017/9200/443/8080` 等端口；命中且不是「查看/排查/这台/本机」口吻时返回空串，交回路由/FTS。

### 1.2 ADCS 被 Linux 提权卡抢

```text
域内 ADCS ESC1 证书提权
旧: R15 (waf/linux 提权族)
新: R16 AD/Windows, phase=ad 39
```

`R15` 和 `R16` 都命中「提权」；同分时 priority 取 R15。修复：给 R16 `weight=3`。

### 1.3 CVE 号里的 429 触发 WAF 阶段

```text
打 nginx 1.31.0 RCE CVE-2026-42945
旧: phase=waf
新: phase=cve 120, route R25
```

`phase_cards.detect()` 用子串匹配，`42945` 里的 `429` 被 WAF 关键词吃掉。修复：数字键用 `(?<!\d)k(?!\d)` 边界匹配。

### 1.4 GATE 候选拿裸 IP 查

```text
旧 _prepare_required(st, targets): q = " ".join(targets)
→ skill_find 查询只有 10.0.0.5，GATE 候选是无关卡
新 _prepare_required(st, targets, text=""):
  q = " ".join([_query_for(targets), _keywords(text)])
→ 从原话抽出 redis，候选 redis-tls-uaf-rce / legacy redis-attack
```

## 2. 修复文件与 hash

2026-11-26 五台文件 hash 一致：

```text
auto-skill-recall/__init__.py  4c398d482abbc0dbac2064713baeb1019a4843d1760418e904429f2281c8067b
arsenal-enforce/__init__.py   7c4f18d6a85ec254dadc86c60f2f0d1d3d9802dcf1fc1fd227b70ec959732a17
arsenal/routing.json           f71a0fc154cd7893e3ab8c0ef7fdd886570b58e1ba078db380bc5836c79ffa0d
arsenal/phase_cards.py         2e00e6e4a6a6ef41f7765f11caaca416dbeef2047945f24a115d4791045105ba
```

`routing.json` 本轮给 R16/R25/R6/R15/R33 补 `weight`，其中 ADCS 的 R16 设为 `weight=3`。

## 3. 回归矩阵（本机与 .87 输出一致）

| 问句 | route | phase | 正文/长度 |
|---|---|---|---|
| `目标 10.0.0.5 Redis 6379 未授权，想拿 root` | R33 中间件/服务未授权 | auth 259 | middleware-unauth / 9,664B |
| `打 nginx 1.31.0 RCE CVE-2026-42945` | R25 CVE/PoC | cve 120 | cve-precondition-triage / 8,430B |
| `域内 ADCS ESC1 证书提权` | R16 AD/Windows | ad 39 | ad-windows-router / 6,671B |
| `这个 API 有 /api/user/info 越权 IDOR` | R21 数据拖库 | api 197 | userdata-grab / 5,995B |
| `整理报告` | R28 报告/交付 | report 47 | pentest-working-report |
| `为什么不会自己调用本地技能库` | R27 卡库运维 | None | arsenal-router |

GATE 实测：Redis 句在未加载卡时 `BLOCK`，候选包含 `redis-tls-uaf-rce`、legacy `redis-attack`，不是裸 IP 的无关卡。

复跑：`scripts/phase_route_matrix.py`（route/phase），`scripts/hook_matrix.py`（原有三问 + host/single 判定）。

## 4. 五台分发与生效

- 补丁包含四个文件，先备份 `/root/backups/autorecall-<ts>/`，再覆盖。
- `.31`、`.60`：system 级网关 `active`。
- `.149`、`.87`：user 级网关 `active`（`.149` 经 `.31` 两跳；`.87` 只动默认主网关，其它 profile 不动）。
- 本机文件同 hash；本机网关进程内的 `systemctl restart` / `systemd-run ... systemctl restart` 被工具层在发出前拦截，重载走网关进程外的 shell，或明确交付「已落盘、下次启动挂载」。
- 验证顺序：`sha256sum` 四文件 → importlib 直调 `on_pre_llm_call` → `test_msg.sh` / 回归脚本 → `systemctl` active + 新 PID，不靠 `plugins doctor`。

## 5. 陷阱

- `route.py --check` 用 `arsenal.db` 的卡名集合校验；新卡未重建 DB 时会报 `MISSING CARDS`，不要改 `routing.json` 掩盖，先重建索引。
- `phase_cards` 的纯数字关键词必须边界匹配；`429`、`403`、`6379` 都不能用裸子串。
- `_host_card()` 只看 IPv4 不看服务词会把服务题吃掉；服务词/端口优先于 host 卡。
- `arsenal-enforce` 的 fallback 查询必须带原话关键词，不能只拼 target。
- 远端重启只看 `systemctl is-active` 不够，配 `ps -o lstart` 与插件 mtime 比较。
