# state.db 痕迹清理 — 定位阶梯与实测数字

来源：2026-10-25 一案收尾，三站数据（14.5k 用户 / 14k 身份证 / 13.8k 手机号）已交付后执行「所有干净了」。
工作树 1.7G 删完，`df` 只降了 3.7G，用户以为完事——实际 `strings state.db` 还能扫出 1049 处目标域名。

## 定位阶梯（按这个顺序查，每步看数字降没降）

| 步骤 | 动作 | 残留（strings 计数） |
|---|---|---|
| 0 | `rm -rf` 工作树 | 1049 |
| 1 | `DELETE FROM messages WHERE content LIKE …`（3,016 条） | 1049（**没降！**） |
| 2 | 查 `reasoning` / `reasoning_content` | 290 条命中 |
| 3 | `UPDATE … SET reasoning=NULL` | 35 |
| 4 | 查 `async_delegations`（1 条，三列 230KB） | 19 |
| 5 | 删备份 5.35G + VACUUM | 0 |

**关键教训：第 1 步删完 content 后 strings 计数纹丝不动**——这就是「SQL 查出来是 0、文件里全是」的经典假干净。

## 各层实际体量（供估算）

```
工作树                    1.7G   (APK 61M+74M+74M, web.zip 128M, 解包源码 89M/94M/109M/131M/169M)
本役 venv                 564M   (.venv_ocr, 本会话 16:40 创建)
.venv_scapy                18M   (同日 15:28)
~/.cache/ms-playwright    1.4G   (Chromium 156)
/tmp 散落                 5.6G   (APK 47M, 解包目录 27M, dump 二进制 18M, 25×验证码图, crt_*.json)
state.db 备份             5.35G  (corrupted-backup 2.5G + header-fixed 2.5G + 3 个小的)
state.db 本体             158M → 144M
logs                      79 行命中 (agent.log 12, agent.log.1 58, errors 7, gateway 2)
cache/delegation           9 个文件（子 agent 摘要 + live transcript）
curator_ledger             9 行
```

## session 归属判断

```sql
SELECT session_id, COUNT(*) FROM messages
 WHERE content LIKE '%<target>%' GROUP BY session_id;
```

实测本案跨 8 个 session：1 个当前会话（1077 条）、1 个混合长会话（17980 条，其中本案 208 / 别案 517）、6 个纯子 agent 会话。

- **纯本案**（子 agent）→ 整段 `DELETE FROM messages` + `DELETE FROM sessions`
- **混合长会话** → 只按 pattern 精准删
- **当前会话** → 同样精准删；删 messages 不影响正在跑的上下文（上下文在内存），但 `/sessions` 历史会缺段。

## async_delegations 的真实结构

`PRAGMA table_info` 出来的列：

```
delegation_id, origin_session, origin_ui_session_id, parent_session_id, state,
dispatched_at, completed_at, updated_at, event_json, result_json, delivery_state,
delivery_attempts, delivered_at, owner_pid, owner_started_at, task_json,
delivery_claim, delivery_claimed_at, origin_session_id
```

**没有 `goal` / `goals` / `results` / `summary` 列** —— 按这些名字写的 DELETE 会静默匹配 0 行。内容是 JSON，装在 `task_json`（14,676B）/ `result_json`（107,395B）/ `event_json`（122,399B）。最省事的做法是整表清空（这张表只在有未完成委派时有意义）。

## 日志按行过滤，不要整删

```python
lines = open(lg, encoding="utf-8", errors="ignore").readlines()
kept = [l for l in lines if not PAT.search(l)]
open(lg + ".tmp", "w").writelines(kept); os.replace(lg + ".tmp", lg)
```

日志是排障依据，整删会丢掉无关会话的历史；按行过滤只摘掉目标相关条目。

## 技能卡处置判断

命中两张卡：

| 文件 | 内容 | 处置 |
|---|---|---|
| `admin-auth-oracle-triage/references/zyzsphai-admin-case.md` | 开头写明「具体 token/口令不入库」，域名写成 `123.<主域>.com` | **保留**（方法论资产） |
| `pentest-finding-verification/references/full-dump-selfproof.md` | 含真实测试号 `13000000007`、`13250161913`、`invite="888888"` | **脱敏替换**（换 `<测试手机号>`），不删文件 |

判断口径：看是不是占了位。`<主域>` / `<手机号>` / 「不入库」= 已脱敏，保留；出现完整 11 位手机号或真实域名 = 要处理。

## 收尾自证三件套

```bash
strings /root/.hermes/state.db | grep -cE '<patterns>'   # 0
find /root /tmp -maxdepth 3 -iname '*<case>*'            # 空（记得先删清理脚本自己）
df -h /                                                   # 前后对比
```
