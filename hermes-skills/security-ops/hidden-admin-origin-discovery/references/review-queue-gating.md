# Review-queue gating on CN member platforms

Before spending hours arming an admin-review XSS trap, prove the queue the trap feeds is still being worked. On CN fund/scam platforms every queue has a cheap state probe.

## Queue-viability table

| Queue | Probe | Reading |
|---|---|---|
| Withdrawal | `POST /api/withdraw/create {number:1, coin:X, second_password, address_id}` per coin from the platform's withdraw config | 「提现维护中」= coin closed; 「资金统筹期」= platform frozen; 「提现单笔最小100」= channel open, needs balance; 「安全密码错误」= password gate only |
| Deposit | `POST /api/deposit2/create {}` then with fields | 「无可用支付方式」= no deposit channel, no deposit review traffic |
| Second password | `POST /api/account/update {second_password:...}` | 「更新成功」= settable with no old password; not a gate at all |
| Showcase/audit | `POST /api/showcase/update {status:N}` on a throwaway id | 3 = pending (audit queue); 4 = accepted but terminal and not public — never convert a pending trap to it |
| Free-text sink | `POST /api/bankcard/create {open_bank: 'A'*N}` | 200 chars accepted = usable render sink candidate |

## Phase reading (exit-scam detection)

- All withdraw coins returning 提现维护中 / 资金统筹期 / 股权回购申请阶段, and deposit channels empty, means the operator has frozen the money surface. New withdrawal proofs stop arriving, so the withdrawal-review queue stops being rendered — an XSS trap placed there will not trigger.
- Commission coins (推荐佣金 family) are sometimes the last channel left open, usually with 单笔最小 100. If every controlled account shows 0 on that coin, the withdrawal queue cannot receive a record at all; report the queue as structurally unreachable, not as "password not cracked".
- On a frozen platform the only queues still likely rendered are KYC and the content/audit queues. Put traps there rather than in money queues.

## Trap hygiene

- Never test status mass-assignment on a record you need to keep pending — the accepted-but-terminal value is a one-way door.
- Re-read every planted record through a client endpoint that echoes it (content length, status) before calling the trap armed.
- Collector must be reachable from CN: self-host `sslip.io` + Let's Encrypt + a local logger, and verify with a self-test request before deploying payloads.
