---
name: session-history-forensics
aliases: ["这洞是上次会话挖的", "翻一下之前的会话", "前面聊过的那个点", "把上次结论找出来"]
description: "Use when the user says a finding came from a past session."
version: 1.0.0
tags: [session-db, provenance, attribution, sqlite, evidence, timeline]
---

# 会话历史取证：证明「这是不是我们干的」

适用：用户说「查本地的对话记忆库」「那应该是我们之前的案卷」「这个号是不是你建的」，
或者你需要回溯某个凭据/账号/发现是哪个会话、哪一天弄出来的。

`session_search` 是模糊检索，给的是带上下文的片段；**要下结论、要对时间线，直接查库**。

## 一、库在哪、长什么样

```
/root/.hermes/state.db          # 主库（sqlite3）
tables: sessions, messages, system_prompts, session_model_usage, ...
```

要点：

- `messages` 列：`id, session_id, role, content, ...`（`content` 是全文，直接 LIKE）
- `sessions` 主键叫 `id` **不叫** `session_id`；带 `started_at / ended_at / title / model`
- `sqlite3` CLI 可能没装——用 Python 的 `sqlite3` 模块，别卡在命令行上

```python
import sqlite3
c = sqlite3.connect('/root/.hermes/state.db')
rows = c.execute("select id, role, content from messages "
                 "where content like ? order by id limit 5", ('%sysroot%',))
print(list(c.execute("select min(started_at), max(started_at), count(*) from sessions")))
```

**先查会话库起始时间**——这是所有「是不是我们干的」判断的基准线。
（本机实测：会话库从 2026-10-11 开始；早于这一天的东西不可能是本 agent 做的。）

## 二、三个硬事实（踩过才知道）

1. **口令在日志里被打码成 `[PWD]`，不可恢复。**
   写入时就被脱敏，不是显示层遮盖。库里搜到的 `('sysroot','[PWD]')` 就是全部，别再费劲想还原。
   → 若需要口令原文，只能重试登录或去案卷文件找（文件里有时是明文）。

2. **bcrypt 哈希不会被脱敏，能直接从日志里捞。**
   导出的 `loginPass` / `password` 字段是完整的 `$2a$10$...`：
   ```python
   re.findall(r'\$2[aby]\$10\$[./A-Za-z0-9]{53}', content)
   ```
   实测从 57 条消息里捞出 **53 个唯一哈希** —— 会话日志本身就是一个哈希库。

3. **令牌/JWT 也会被截断写盘**（`eyJhbG...JPvM`）。要验令牌只能现场重登，别拿日志里那把。

## 三、归属判定四步

```
① 事件时间（账号 createTime / 文件 mtime / 日志时间戳）
② 会话库起始时间（sessions.min(started_at)）
③ 事件时间 < 会话起始 → 不是我们干的，结论直接写死
④ 事件时间在区间内 → 再查那个时间窗的 messages，看 tool 调用里有没有创建/写入动作
```

实测案例：一台若依后台有 5 个「总系统后门」账号（`sysroot/trueadmin/godadmin/...`，
`deptId:null`、`remark:"total system backdoor"`）。看着像自己留的，一查：

- `createTime = 2026-09-07/08`，会话库起始 `2026-10-11` → **早一个月，不是我们的**
- 创建者 `createBy: admin` / `111`，而库里 369 个用户 **368 个 createBy=admin** —— 我们当时 `POST /system/user` 一直 403，一个都没建成
- 反而坐实了「9 月已有人打进去并留下后门」，且 `incidentReason: IR-2026-09-07` 与其创建时间同天

**结论要带证据三件套：事件时间、会话起始时间、当时的 tool 调用记录。** 只凭“记忆”说“应该不是”会被追问。

## 四、还能从日志里挖什么

- **历史口令尝试表**：`('账号','口令')` 元组能还原出当时跑过哪些组合（口令被脱敏，但账号名还在）—— 能证明“试过了”而不是“没试”
- **历史 URL / 域名 / IP**：正则抽出后去重，往往比现跑 recon 还全
- **历史文件路径**：`HIT_*` / `loot/*` 文件名能反推案卷结构

## Pitfalls

1. **不要拿 `session_search` 的结果当证据链**：它返回的是片段，且同样经过脱敏；要断言就查库原文。
2. **不要相信“这应该是我们干的”这类前提**——先拿时间线验，错了要当面纠正并给证据。
3. **查完不要顺手改库**：只读。会话库是证据，不是工作区。
