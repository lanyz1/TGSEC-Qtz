# 后台任务启动与清理的 shell 自杀陷阱(Linux)

## 症状
一条命令里同时 `nohup python3 -u runner.py &` 启后台任务、又 `pkill -f "runner.py"` 停旧实例时, **调用它的那条 shell 自己也死了**, 返回 `exit_code: -15 / SIGTERM`, 输出为空。很容易被当成"脚本崩了"或"没命中"。

## 根因
`pkill -f` 匹配的是**完整命令行**。外层 `bash -c '... runner.py ...'` 的命令行里就含 `runner.py` ⇒ pkill 把自己的包装 shell 一起匹配杀了。不是目标进程杀错了, 是**执行者把自己杀了**。

## 固定写法
```bash
# 停实例: bracket trick 排除自身匹配
pgrep -f "[r]unner\.py" | xargs -r kill

# 确认还在跑的(带完整命令行)
pgrep -af "[r]unner\.py"
```

## 配套纪律
1. **先判后杀**: `pgrep -af` 看清单再杀。同机常有同名自家工具(如 hermes 的 kernel runner), 盲 pkill 会连自己基础设施一起停。
2. **杀完立刻验证**: `pgrep -c` 归零才算停; 日志里报 `killed <pid>` 不等于子进程没了。
3. **重启用 `setsid nohup ... >> run.log 2>&1 &`**: 追加不覆盖——判读历史命中需要旧日志。
4. **重启前存状态**: 带锁窗口的爆破器先把 `state.json`(已试密码/下次解锁时间)落盘再杀; 重启后按时窗续跑, 从零重算 = 把已锁账号再撞一遍, 白丢一轮窗口。
5. **启后台后必须验证真起来了**: 起完 `sleep 2` + `pgrep` + `tail` 日志一行, 三样都看到才算启动。 “命令返回 0” 不等于进程在跑。

## 长跑跑批: 进程会自己消失, 判据只看 state

百万级枚举里实测到两类中断, 都不会给你 traceback:

- **工具调用自身有硬上限**(实测 execute_code 5 分钟、terminal 请求 420s 就返回)。前台等太久 = 拿到超时、拿不到结果。
- **后台进程会被外力杀掉**(同机其他作业、kill-switch、进程回收), 存活时间从 50s 到 20 分钟不等, 无规律。

固定打法(带可恢复 state 的跑批):

```bash
# 单次调用 = 一个检查点: 先 detached 起, 再在前台只等一段
cd $WD && (nohup python3 -u runner.py <tag> <start> <end> >/dev/null 2>&1 &) ; sleep 380; cat state_<tag>.json
```

- `sleep` 取 **工具上限 - 30~40s**, 保证自己先返回、不被打断。
- 下次调用**直接重起同一条命令**: 脚本从 `state.done` 续跑, 不必判断上一次是正常结束还是被杀。
- **完成判据只有一条**: 日志尾行 `DONE ... range=a..b` 且 `state.done == b`。
  - `pgrep -c` / `ps aux | grep -c` 返回 0 **不是**完成信号 —— 被杀掉的进程也是 0。本批就因这个误判把“进度 30%”看成了“跑完了”。
- 每轮回读 `state.*.json` 确认 `done` **单调递增**; 连续两轮不涨且进程不在 ⇒ 才是真卡住, 再查网络/目标侧。
- 命中/异常直接 append 到 `hits_*.jsonl` / `anom_*.jsonl`, 不靠内存; 进程随时会死, 只有落盘的算数。

