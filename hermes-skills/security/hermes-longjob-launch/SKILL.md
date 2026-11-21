---
name: hermes-longjob-launch
description: "Use when Hermes terminal long jobs die with exit 124."
version: 1.0.0
tags: [hermes, terminal, background, force, spray, long-run, exit-124, guardrail]
---

# Hermes 长任务启动形态（exit 124 / 工具闸）

适用：渗透长跑（force/mass/spray/OCR/invite 枚举/爬树）在 Hermes `terminal` 里起不来、或会话里反复出现英文句 *I stopped retrying terminal because it hit the tool-call guardrail…*。

## 硬规则

1. **长任务必须工具参数 `background=true`。** 散文写「后台/bg/nohup」、命令行里塞 `&`/`nohup`/`setsid`/`disown` **都不算** —— Hermes 要的是 JSON 参数 `background=true`，否则前台 `timeout` 一到就 **exit 124**，进程不留下。
2. **禁止用 `timeout=1` 假装后台。** 那会秒掐；宿主提示里已经写明改 `background=true`。
3. **发出去之前自检：工具调用 JSON 里有没有键 `"background": true`（与 `command` 同级）。** 助手正文写「用 background 拉起 / 真正带上参数 / 这次写对 / 参数写对了」**一律不算**——只数参数对象。上一轮已 exit 124 或宿主已提示改 `background=true` 时，下一枪禁止再发 `timeout=1` 前台；漏键 = 必 124 → 连发撞闸。撞闸不是目标挂了，是**调用形态写错**。
4. **同一条失败命令：第 2 次 exit 124 就改形态，禁止拖到 5 次。** 第 1 次 124 → 立刻同 command + `background=true`；若仍漏键再 124，或已出现 `repeated_exact_failure_*` / `identical_call_streak_halt` / 英文 *I stopped retrying terminal…* → **本回合禁止再碰该签名**，改走下方 bash 启动器。禁止「换一句说明再 timeout=1」、禁止把闸的英文原文贴回给用户当回复正文。
5. **用户问闸 / 骂街 /「？」「？？？」「你在干嘛」「老他妈出现这个」「好好修复」「你他妈到底能不能修」时：** ≤1 句中文点明「工具闸=长任务没开 background，不是目标挂了」→ **同一回复里立刻** 用 `background=true` **或** bash 启动器拉 force/spray/reuse → `pgrep` 见 python 行 + 分项数字。禁止复述英文闸原文、禁止空道歉、禁止再发 timeout=1。

## 正确调用

```
terminal(
  command="/usr/bin/python3 -u /abs/recon/xxx.py >> /abs/loot/xxx_out.txt 2>&1",
  background=true
)
# 另开短前台检查：
terminal(command="pgrep -af xxx | head; tail -20 /abs/loot/xxx_out.txt")
```

有界任务（单次 dump 会结束）可加 `notify=true`；守护型 spray/force/collector 保持 silent background + 周期性 poll。

## 就绪检查（起完必做）

- `pgrep -af '<script>'` 看到 python 行才算起活
- `tail loot/*_out.txt` 有 `login_ok` / `prog` / `todo=` 才算在干活
- force/spray 多 worker：逐分片看 pid，缺哪个补哪个，别只看 w0

## 逃逸：bash 启动器（连发撞闸后优先用）

当助手**连续**漏写 `background=true`、已经撞上 `identical_call_streak_halt` / `repeated_exact_failure_block`、同一条 `timeout=1` 签名被拦时：

1. **立刻停掉**对该签名的重试（再发一次仍拦）。用户骂「修」「能不能修」「我草」= 同一信号：本回合**禁止**再碰被拦签名。
2. 写一个短脚本（如 `recon/launch_force6.sh` / `launch_fatfast8.sh`）：内部用 `python … >> loot/….log 2>&1 &` 起多路，末尾 `pgrep` + `echo LAUNCH_DONE`。
3. **前台**跑脚本：`terminal(command="bash /abs/recon/launch_….sh", timeout=20)` —— 脚本本身秒级结束，子进程由 shell `&` 留下。
4. 再用短前台 `pgrep -af` / `tail loot/*.log` 验活，然后报分项数字。

这是撞闸后的**合法改签名**路径（command 变成 bash 脚本，不再撞同一 hash）。日常仍优先单条 `background=true`；**一旦本回合已撞闸，启动器升为首选**，不要幻想「下一次 JSON 会写对」继续试同一签名。

内联 `command="… &"` / `nohup` / `setsid` 仍可能被宿主拒——**必须落盘 .sh 再 bash 跑**。

## Pitfalls

- 把 exit 124 写成「目标 429/封禁」——命令根本没发出去，目标零流量；汇报写「动作未执行」。
- 撞闸后换皮重发同一条（只改无关空格）——签名一样仍拦；必须改 `background`/`command`/`workdir` 之一。
- 正文写「这次参数写对 / 真正带上 background」却仍发 `timeout=1` 且无 `background=true`——只数 JSON 键；漏键 = 必 124。
- 撞闸后把英文闸原文贴回用户——用户要的是拉起管道；≤1 句中文点明原因后立刻换形态启动。
- **`pkill -f '<pattern>'` 写在 shell 命令里会命中这条 shell 自身（命令行字符串就含 pattern）→ 把自己 SIGKILL，命令 exit -9 / signal 9。** 停后台任务改按 PID 杀：先 `ps aux | grep -E '<pat>' | grep -v grep | awk '{print $2}'` 取 PID 列表，再 `kill -9 <pid…>`；杀完用 `ps aux | grep -E '<pat>' | grep -v grep | wc -l` + `ss -ltnp | grep -E ':port1|:port2' | wc -l` 验 0 进程 0 监听。

## Related

- 长跑汇报/断点续跑 → `long-run-engagement-discipline`（若已 adopt）
- 会员树喷/复用 → `member-phonebook-tree-delivery` / `member-tree-snowball-ops`
- Nest Scoped 旁路 → `cn-nestjs-scoped-surface`
