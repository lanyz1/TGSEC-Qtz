# 业务站 v3 面：社区/团队成员身份门（<目标IM>云枢 2026-11 实测）

## 路由 × 身份态对照

| 路径 | 未加入 | 已加入 | 备注 |
|---|---|---|---|
| `GET /api/v1/v3/communities?page=` | 200 | 200 | 全站社区列表 + 每社区会员数 |
| `GET /api/v1/v3/communities/{id}` | **404 `{"message":""}`** | 200 | officers / members(≤15) / 聚合人数 |
| `POST /api/v1/v3/communities/{id}/apply` | 200 | 200 | **自动秒批**，无人工审核 |
| `POST /api/v1/v3/communities/{id}/invitation` | 200 | 200 | 邀请信息，无需成员身份 |
| `GET /api/v1/v3/communities/{id}/activity?page=` | 404 | 200 | 全量分页，事件带真实姓名 |
| `GET /api/v1/v3/communities/{id}/investment-ranking` | — | 200 | 只有姓名+金额，无 uid/手机号 |
| `GET /api/v1/v3/communities/{id}/investment-records` | 403 | 403 | 发起人门 |
| `GET /api/v1/v3/communities/{id}/role-candidates` | 403 | 403 | 发起人门 |
| `POST /api/v1/v3/communities` | — | 403 | `建立社区权益未激活或已到期` |
| `GET /api/v1/v3/teams/browse?page=&q=` | 200 | 200 | founder_name / member_count / join_code |
| `POST /api/v1/v3/teams/join` | — | — | 需 6 位数字 join_code |
| `GET /api/v1/v3/me` | 200 | 200 | membership + personalQuota |

## 错误文案 oracle

- `The route api/v1/activity could not be found.` → 路由已在当前版本删除，不是权限问题
- `{"message":""}` + 404 → 路由在，模型/可见性失败 → **缺成员身份**
- `{"message":"建立社区权益未激活或已到期"}` + 403 → 业务权益门（资金），不是技术门
- 429 → 按源 IP 计，与账号无关

## 字段形态

- `officers`: `{uid, name, role}` —— 社区干部，人数少但 uid+真名齐全
- `members`: `[{id, name}]` 固定 15 条；`page`/`limit` 被**忽略**（不是被拒），无分页
- `activity` 事件：`{描述文本, 时间}`；加入事件形如「张宇阳加入了社区」，姓名在文本里
- `join_code`：6 位数字，与主站 `inviteCode` 不同源，别混用

## 覆盖率与产出（1,446 社区 / 32,802 会员）

- 214 社区 → 42.9% 会员覆盖；769 社区 → 72.1%；全量约 2.5 小时（10 社区/分钟）
- 16,738 条成员记录 / 18,181 条加入事件 / 3,822 个 uid↔姓名
- 同一 uid 会在多社区重复 → 交付按 uid 去重，报「实名 N 人」不报行数
- 采集中断点：`_h_state.json`(done 集合) + `_h_uids.jsonl` + `_h_activity.jsonl`，重启只补未 done 的社区