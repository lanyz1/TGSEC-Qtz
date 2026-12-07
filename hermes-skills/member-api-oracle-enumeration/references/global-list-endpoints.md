# 全局列表型接口清单（会员站）

per-user 接口只回调用者自己的数据时，别急着下「不能批量」的结论——同站常有一组列表接口，任何有效 token 都能读全站。

## 常见端点（ThinkPHP/FastAdmin 会员站）

| 端点 | 内容 | 备注 |
|---|---|---|
| `/api/user/signlist` | 全站签到榜 `{name, money}` | 名字打码、量大；`page`+`page_size`。真实路径在 `/api/user/` 下，`/api/index/signlist` 一般 404 |
| `/api/index/ranklist` | 排行榜 | 手机号打码（前 3 后 4），可作 oracle 目标 |
| `/api/user/happyprizelist` | 中奖名单 | 需登录 |
| `/api/user/cjreward`、`/api/user/signreward` | 自己的中奖记录 | 响应内嵌 `realname` + `phone` |
| `/api/user/messagelist` | 站内消息 | 可能是管理员广播，也可能是自家测试残留 |
| `/api/index/noticelist`、`/api/index/newslist` | 公告/新闻 | 内容常只有图片 |

## BOLA 测试法

1. 任意有效 token 打 per-user 接口，记下返回的 `member_id`。
2. 同一请求加/换 `member_id`、`uid`、`id` 参数成别人的 ID，重打。
3. 响应仍是自己的数据 ⇒ 参数被忽略，无 BOLA；变成别人的 ⇒ 直接批量。
4. 即使参数被忽略，响应里若带 `realname`+`phone`，说明 DB 字段存在——可验证字段结构，或与 oracle 命中交叉核对。

## 翻页

- `page` + `page_size`/`limit` 都试，100/页常见。
- 大翻页必须后台化 + 逐页落盘（见 SKILL.md 步骤 5）。
