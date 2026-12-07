# STATE 交接模板 + 压缩协议 + 故障矩阵

来源：sapper-v2 commander SKILL.md §5/§6（MIT）。这是让一个上下文有限的 agent 连续调度 8 小时不糊涂的核心机制。

## 为什么需要
8 小时战役里指挥官经历多次上下文压缩。每次感知压力就重写一份交接文档，压缩后第一动作重读——**这是它能连续调度 8 小时不糊涂的秘密**。

## STATE 模板（<150 行，密集表格，无散文）

```
ITERATIONS: 17
DEADLINE: <clock time>  |  CAPS: instances x/3, panes y/8

## Allocation
| code | status | panes | next move | notes |
|------|--------|-------|-----------|-------|
| e01  | attacking | -w1 | escalate to w2 | found LFI, privesc pending |

## Parked (closed, do not reopen without new intel)
- f2-03: no entry after 40min

## Intel log (confirmed, transferable)
- e-series: WAF bypass `<payload>` works

## Queue (easiest untouched next)
- e05, e07
```

字段含义：
- `status`: untouched / scouting / attacking / parked / done
- `panes`: `g`=将军 `w`=士兵（谁在跑决定可用的升级手段）
- `next move`: **一句话**，压缩后照这个继续，不许重新推演
- `Intel log`: 只放**已确认可迁移**的技巧（含确切 payload），这是横传的弹药库
- `Parked`: 必须写死因（试过什么/缺什么），否则 endgame 无法判断「阻塞是否已解除」

## 85/90 压缩协议

- **~85% 满的触发条件**（任一即可）：出现上下文告警 / 迭代数到 8 轮 / 发现早期细节开始模糊
- 触发即：**本轮停掉其它工作**，全量重写 STATE——分配表、parked、情报日志、队列、下一步。**没写下来的洞察等于死掉的洞察**
- **~90%**：交给系统自动压缩，agent 自己不许手动 compact
- 压缩后（信号：记忆缺失、突然像新会话、崩溃后新会话）：**第一动作读 STATE → 第二动作读板 → 从 Allocation 的 next move 继续**
- **永不从零重建策略**
- 任何大决策（派单/停放/关闭）后立即重写 STATE，不等 85%

## 故障矩阵（原文 §6 全量）

| 现象 | 处置 |
|---|---|
| 兵 pane 死 | 看门狗 `--continue` 同 cwd 重启（每 pane 最多 3 次）。看到以为在干活的兵其实刚重启 → msg 一段话重简报 + hint 进图 |
| provider 额度/鉴权错 | 看门狗轮换 key 重启 pane。预期会突然重启，**别慌着补人** |
| `-p` pane idle/exited | 正常完成：peek → 收成果 → kill |
| 派单 exit 3（实例上限） | 挑最低价值开放目标：先杀全部 pane → `--close`（守卫会跳过有活 pane 的 close）→ 重试一次 |
| 派单 exit 4（并发上限） | 杀最低产 pane，重试一次 |
| pane 行为怪 | 先 peek 再决定；本轮没 peek 过的兵不许杀 |
| 半场（预算剩一半） | 查将军用量；< 认真打过的目标数 20% ⇒ 囤弹药，立刻给 2–3 个最有希望的目标派将军 |
| endgame（最后 1/4） | 重开 parked 中「阻塞已解除」的 1–2 个（将军）；<20 min 停派单只对账 |
| 不知道做什么 | 读板 → 重读主循环 → 做能增加已交付成果数的最小动作 |

## 看板心跳（每轮必读的两个数）
- `budget_left` = 战争时钟（真实剩余预算，不许自估）
- `generals` = 高配脑普查（已投入多少最高战力）

**每轮都必须能脱口而出：我剩多少时间、剩多少火力。** 做不到就是这一轮白跑。
