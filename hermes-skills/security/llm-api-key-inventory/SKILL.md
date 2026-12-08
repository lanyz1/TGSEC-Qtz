---
name: llm-api-key-inventory
aliases: ["这些key还有没有额度", "批量查key余额", "一堆key哪些还能用", "key是不是被封了"]
description: Use when checking LLM API key balances and validity.
---

# LLM API Key 库存与余额盘点

## 触发

- 用户一次丢来多个 `sk-...`，问「还有多少额度」「这些都有多少」。
- 更换 key 池、排查配额、判断某个 key 是失效、欠费还是余额为零。
- 盘点一个供应商的 key 库存，给可用合计与异常清单。

这是**只读盘点**，不是故障转移；池内切换、429/5xx 退避见 `llm-key-pool-failover`。

## 铁律

1. **不要用 chat/completions 试探余额**。那会消耗额度，还会把「401 无效」「余额 0」「欠费」混成同一种失败。直接打供应商的余额端点。
2. **默认只显示掩码；用户明确要求「每个 key 完整输出」或做来源审计时，按用户要求列出完整值**。完整值只从程序变量或源文件读取，不手抄、不写日志/技能卡/仓库；其余场景仍只显示 `sk-4bf...0d59`。
3. **每个 key 单独归类**，不要用总额掩盖坏 key；可用合计只加正余额的可用 key。
4. **实时查询**。余额会随调用小幅变化，以本次响应的 `checked_at` 为准；不要拿旧缓存回答。
5. **多币种分开加**。CNY 与 USD 不能直接相加；逐币种给合计。
6. **超时和 5xx 不是余额结论**。记为 `transient/unknown`，重试一轮后再下结论，不能当成 0。
7. **「每一个 key」按全库存理解**：同时扫活跃配置、`*keybak*`、`*.bak-*`、`profiles/*/config.yaml*` 和备份 `.env`；只扫活跃配置会漏掉旧 key。每个 key 必须带来源文件与行号，并标明“活跃使用 / 仅备份”。
8. **身份用完整值 + SHA256，不用前缀后缀**。同一 `sk-e82...5ad1` 前后缀可能对应不同 key；完整值必须程序化生成，禁止手抄。DeepSeek key 发请求前先校验 `len(key) == 35`；少一位就是 401，不是余额问题。

## 1. 先分类，再算钱

| 状态 | 判据 | 处理 |
|---|---|---|
| `usable` | HTTP 200，`is_available:true`，正余额 | 计入可用合计 |
| `debt` | HTTP 200，`is_available:false`，`total_balance` 为负 | key 有效但欠费，**不可用**；单列，不算 0、不算失效 |
| `empty` | HTTP 200，`is_available:false`，余额为 0 | key 有效但无额度；单列 |
| `invalid` | HTTP 401，正文 `authentication_error` / `api key ... is invalid` | 失效或已删；不要重试 |
| `transient` | HTTP 429、5xx、超时、连接重置 | 退避重试；仍失败就报 unknown |
| `unknown` | 200 但响应缺少 `balance_infos`，或端点不匹配 | 不猜余额，报响应原文摘要 |

`is_available:false` 不等于 `invalid`：欠费/零额度仍是有效 key；401 才是失效。

## 2. DeepSeek 余额端点

```bash
curl -sS --max-time 20 \
  -H "Authorization: Bearer $KEY" \
  -H 'Accept: application/json' \
  https://api.deepseek.com/user/balance
```

`/v1/user/balance` 也返回同一结构。响应：

```json
{"is_available":true,"balance_infos":[{"currency":"CNY","total_balance":"124.78","granted_balance":"0.00","topped_up_balance":"124.78"}]}
```

判读：

- `total_balance` 是总余额；`granted_balance` 是赠送；`topped_up_balance` 是充值。
- 200 + `is_available:true` + 正数 = 可用。
- 200 + `is_available:false` + 负数（实测 `-0.60`）= 欠费；报 `debt`。
- 401 正文形如 `Authentication Fails, Your api key: ****6630 is invalid` = `invalid`。
- 其他 401/403/404 不硬判余额；先确认端点是否对应该供应商。

## 3. 批量与交付格式

对每个 key 单独请求；小批量顺序请求即可，大批量再限并发，避免触发供应商限流。结果按用户给的顺序输出：

```text
sk-46a...6630 | invalid    | 401 authentication_error
sk-378...01c8 | debt       | CNY -0.60 | is_available=false
sk-59b...41eb | usable     | CNY 65.60
sk-d43...7db1 | usable     | CNY 1834.52
```

末尾给三行：

```text
可用：5 个 / CNY 3146.94
欠费：1 个 / CNY -0.60
无效：2 个 / 401
```

不要只报一个「总额」把无效和欠费吞掉；用户要的是每个 key 的状态和总额。

## 3.5 全量 key 与来源审计

当用户说「每一个 key」或追问「key N 哪里来的」时，执行全库存扫描，而不是只看当前 `config.yaml`：

- 活跃配置：`/root/.hermes/config.yaml`、`.env`、`auth.json`、`profiles/*/config.yaml`
- 备份：`config.yaml.keybak-*`、`config.yaml.bak-*`、`.env.allkeybak-*`、`profiles/*/config.yaml.keybak-*`
- `state.db` 只作为历史记录线索；不要把当前会话自己的输出当来源，排除当前 session 后再查。

提取：按 `sk-[A-Za-z0-9]{20,}` 收集，**按完整值去重**，再补 `sha256`、长度、来源文件和行号。输出格式：

```text
Key9 | len=35 | 来源: .../config.yaml.keybak-...:21 | 仅备份 | CNY 601.12 | usable
```

工具输出可能把 `sk-...` 自动掩成 `sk-...`，导致无法核对完整值。需要看完整值时，用分片打印再程序拼接，禁止手抄：

```python
print('|'.join([k[:2], k[2:8], k[8:16], k[16:24], k[24:]]))
```

最后必须用**完整 key 原值**再打一次余额端点；如果只有掩码或长度不对，不能当成有效 key 报给用户。

## 3.6 切换后的余额复核

每次 fleet key rotation 完成后，不要拿切换前的账本回答「现在还有多少」；立即重新跑全库存：

- 同一把 key 在切换前后都打一次余额端点，记录两个时间点的数值。
- 共享 key 会被多个 bot/本机/ARTEX 同时消耗；本案例 Key7 从 `1834.52` 在 31/60 上线后降到 `1615.92`，同轮 Key6 从 `243.47` 掉到 `-1.37`。
- 重新分类全部 key；可用合计只加正余额的 `usable`，负余额单列，不要把切换前读数当当前值。
- 报告里分别写清「切换成功」和「当前剩余」，并指出备用 key，避免用户误以为切过去就还有完整额度。

## 4. 其他供应商

- **OpenAI-compatible**：`/v1/models` 只能验证 key 是否被接受，**不返回余额**；别拿它推断额度。
- **Anthropic / 其他**：优先用供应商文档里的 organization billing/usage 端点；没有公开余额端点时，明确写「端点不提供余额」，不要用 chat 试探。
- 先把 key 与供应商配对：把 DeepSeek key 打到 OpenAI 端点得到的 401，不是 key 失效。

## 5. Pitfalls

- 401 当成「余额 0」→ 实际是 key 失效，处理方式完全不同。
- 负数余额当成 0 → 欠费 key 仍是有效 key，只是不能出流量。
- 只报总额、不报逐 key 状态 → 用户无法定位坏 key。
- 用 chat completion 测额度 → 烧钱且结果混淆。
- 多币种直接相加 → 数字错误。
- 把完整 `sk-...` 写进报告或技能卡 → 泄露凭据。
- 把 429/超时写成「没额度」→ 实际是瞬时故障，重试后可能恢复。

## 6. 脚本

`scripts/check_llm_key_balances.py`：读取命令行或 stdin 的 key，逐个打 DeepSeek 余额端点，输出脱敏逐 key 结果与按币种合计；带 `--json` 可给程序消费。

```bash
python3 scripts/check_llm_key_balances.py sk-... sk-...
cat keys.txt | python3 scripts/check_llm_key_balances.py --stdin
```

## 7. 相关

- `llm-key-pool-failover`：池内轮换、健康度、429/5xx 退避与熔断；本卡只做库存与余额。
- `references/deepseek-key-source-audit.md`：备份 key 来源追踪、完整值输出校验与同前后缀碰撞的实战细节。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `check_llm_key_balances.py` | Read-only DeepSeek API key balance audit. |

```bash
cd /root/.hermes/skills/security/llm-api-key-inventory/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
