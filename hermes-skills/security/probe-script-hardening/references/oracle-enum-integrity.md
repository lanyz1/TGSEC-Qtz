# 神谕枚举脚本完整性（oracle enum integrity）

适用：手机号存在性 / 账号存在性 / 注册态 这类「三态判定」枚举，靠响应标记区分 命中 / 未命中 / 未知。

## 1. 先把 oracle 判据写成三态，不许只有两态

```python
def verdict(resp):
    body = resp[0]
    if '已经被注册' in body or '"code":0' in body:  return 'HIT'
    if '"code":1' in body:                          return 'MISS'
    return 'UNKNOWN'          # 502 / 超时 / 空体 / HTML 网关页
```

铁律：**UNKNOWN 绝不并入 MISS**。502 风暴下把 UNKNOWN 当 MISS，整批漏号且无人察觉。
UNKNOWN → 重试（3 次，间隔 0.4s），仍 UNKNOWN 才落 `unknowns.json` 另跑，不计入已完成。

## 2. 开跑前先做 burst 容量标定，不要凭感觉定并发

```python
# 200 次同构请求 / 给定并发 → 记录 {状态码: 次数, 'req/s': x}
# 结论只有三种：
#   全 200 且 >=20 req/s   → 并发可用
#   混入 502/超时          → 并发砍半，直到 502 率 <1%
#   全 200 但 <5 req/s     → 服务端 DB 慢，改并发无益，只能接受慢
```

实测样本：40 并发 → 200/200 全 200、30 req/s；调到 400 并发 → 502 风暴 + 本机 fail2ban。
**先测后跑**，5 分钟标定省掉一夜假阴性。

## 3. ckpt 与目标文件格式变更要一起迁移

`TARGETS` 从 dict 列表换成纯字符串列表时，恢复点里的下标必须同步；否则：
`TypeError: string indices must be integers, not 'str'` —— 兼容写法：

```python
TARGETS = {x: {"phone": x} for x in _raw} if isinstance(_raw[0], str) else {x["id"]: x for x in _raw}
```

## 4. pkill 会杀掉自己这条 shell

`pkill -f "enum_shard.py 0 1"` 的正则同时匹配到**执行它的 shell 命令行**，命令自杀（exit -1 / 无输出）。
用括号正则打断自匹配：`pkill -f "[e]num_shard.py 0 1"`；复检同理 `pgrep -af "[e]num_shard"`。

## 5. 工具回显脱敏会污染写入

带 `password` 字面量的行在工具回显里变成 `[PWD]`；直接拿回显去 patch/写文件会把 `[PWD]` 落盘。
对策：patch 锚点避开该词（只取前后不含它的片段），或按行号整行重写。

## 6. 后台长跑：包装进程 exit ≠ 任务死

`terminal(background=True)` 的 wrapper 会在 5 分钟后报 `exited (None)`，`pgrep` 仍能看到 python 活着。
先用 `ps -o etime= -p <pid>` 看真实存活时长，别急着重启（重启丢当前目标的部分进度）。

## 7. 命中即写盘，进度按「目标」而不是按「请求」打印

单目标 10k 次请求 / 5 分钟，日志只打目标级进度，否则日志量爆炸；命中立刻 append 落盘，进程被 kill 也不丢。

## 8. 密码 = 手机号本身 这类弱口令要并进口令表

老盘口会员大量用手机号/后 6 位当密码。命中号码后，口令表追加 `cand`（号码本身）与 `cand[-6:]`，成本 1 次请求，收益高。
