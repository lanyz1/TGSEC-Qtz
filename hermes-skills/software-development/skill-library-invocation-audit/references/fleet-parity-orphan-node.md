# fleet parity：孤儿机对齐与源 IP 白名单跳板（2026-11-18 实测）

场景：一台自有 worker 长期独立运行，自己攒卡、自己改卡，从没接过路由层和插件。
问「这台机器技能卡/知识库同步了吗」时的完整判定与对齐流程。

## 1. 判定：四要件，缺一即「没同步」

```bash
find /root/.hermes/skills -name SKILL.md | wc -l          # 卡数
ls -l /root/.hermes/arsenal/{route.py,routing.json,test_route.py}   # 路由三件套
ls /root/.hermes/plugins/                                  # 插件目录
python3 -c "import yaml,os;c=yaml.safe_load(open(os.path.expanduser('~/.hermes/config.yaml')));print(c.get('plugins',{}).get('enabled'), len((c.get('skills') or {}).get('disabled') or []))"
```

只有卡数没用。**没有 route.py/routing.json 就没有规则族路由，没有 auto-skill-recall 就不会注入**——
卡再多也是躺在盘上的死文件。判据是四个都齐，不是卡数接近。

实测对照（同一份卡库）：

| 项 | 未同步 | 已对齐 |
|---|---|---|
| 卡数 | 2,423 | 2,907 |
| 索引 | 2,383（enabled 609 / disabled 1,774） | 2,763（enabled 563 / disabled 2,200） |
| route.py | 缺 | 5,874B |
| plugins/ | 空目录 | auto-skill-recall + arsenal-load |
| plugins.enabled | None | `['auto-skill-recall','arsenal-load']` |
| 实际注入 | 无 | 7,250B `{'context': ...}` route=True recall=True |

## 2. 先拉后推（孤儿机往往是更新的一端）

孤儿机不是「旧版本」，它是**另一条独立进化线**：近 7 天改动 174 张卡。直接推全量会盖掉。

md5 差集三分法：

```python
# 1) 路径不同但 md5 相同 → 跨目录副本，不拉
# 2) 路径相同 md5 不同 → 行级 diff 判方向
# 3) 只有远端有路径 → 逐个比内容，同 md5 的也是副本
```

实测 2,900 vs 2,423：

```
远端独有路径      97  →  91 张本机已有同内容副本
                          6 张真独有
同路径异内容     118  →  22 张「本机截断、远端续写完整」
```

**判净增型的判据**（用 `difflib.SequenceMatcher` 或 `diff` 统计）：

```
removed 行数 == 0~2   且  远端行数 > 本机行数 * 1.2   → 取远端（续写完整版）
否则                                                → 两条分支，不覆盖
```

实测 22 张全是净增 7～95 行、删除 0～2 行：`recon-discriminators` 171→261、
`admin-console-discovery` 228→319、`api-param-name-discovery` 108→179、
`payment-collection-chain-tracing` 64→129（本机停在「附带产出」，远端续写 UniPay 厂商指纹、
`submit-voucher` 三档判死、sourcemap 通道矩阵）。

应用前先 `tar` 备份目标目录，再覆盖。

## 3. 源 IP 白名单 vs 服务挂了 —— 两台出口对打

远端对本机 TIMEOUT/DROP，不代表机器死了：

```
本机 → 目标:22    TIMEOUT/DROP
.60  → 目标:22    OPEN + SSH 成功
⇒ 目标活着，是源 IP 白名单（iptables ACCEPT ... from <某台>）
```

判定动作：换第二个出口打同一端口。两边结果不一致 = 白名单，不是宕机。
再看目标 `iptables -S | grep dpt:22` 找放行源；`auth.log` 里 `Accepted password ... from` 直接给答案。

**注意 `recent` 限速**：有 `ACCEPT ... from <你的IP>` 也可能被 `-m recent --seconds 60 --hitcount 8` 掐掉，
表现为时通时不通。别把它当成「端口关了」。

传大包全走跳板：

```bash
# 本机 → 跳板 61s / 275M，跳板 → 目标 ~2min
scp pkg.tgz root@<jump>:/tmp/
ssh root@<jump> 'sshpass -p "$FLEET_PASS" scp /tmp/pkg.tgz root@<target>:/tmp/'
```

## 4. 网关重启：pgrep 抓不到，走 systemd user unit

内联启动的网关 cmdline 是 `python3 -I -c '<几千字代码>' gateway run`，
`pgrep -f 'hermes_cli.main gateway run'` **匹配不到**——中间隔着大段 `-c` 代码。

```bash
# 看真实父进程
ss -ltnp | grep hermes        # 拿 pid
ps -o ppid= -p <pid>          # PPID=1337 ⇒ systemd --user

# 用 systemd user unit 重启（root 的 user session）
export XDG_RUNTIME_DIR=/run/user/0
systemctl --user list-unit-files | grep -i herm
systemctl --user show -p ActiveEnterTimestamp --value hermes-gateway.service
systemctl --user restart hermes-gateway.service
systemctl --user show -p ActiveEnterTimestamp --value hermes-gateway.service   # 时间戳变了才算成功
```

`ActiveEnterTimestamp` 前后对比是唯一可信证据（11-11 20:18 → 11-18 09:22:55）。

## 5. hook 真实验证：返回的是 dict，不是 str

`plugins doctor` 显示 `1 hook(s)` 只证明注册成功，不证明注入了东西。直接打：

```python
import importlib.util
p = '/root/.hermes/plugins/auto-skill-recall/__init__.py'
spec = importlib.util.spec_from_file_location('asr', p)
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
out = m.on_pre_llm_call(user_message="目标是 FastAdmin 会员 H5 端, 登录接口有验证码")
print(type(out), out.keys())          # <class 'dict'> dict_keys(['context'])
print(len(out['context']))            # 7,250
print('<skill-route' in out['context'])   # True
```

坑：`len(out)` 得到的是 **key 数量（1）**，`out[:120]` 直接 `TypeError: unhashable type: 'slice'`。
误把 1 当成字节数会判定「注入为空」。必须取 `out['context']`。

## 6. 卡数相等 ≠ 布局相等

索引 `arsenal_build.py` 按 **name** 去重，不按路径。同一张卡在本机是 `security/apple-notes`、
在远端是 `apple/apple-notes`，两边的 SKILL.md 数会差几张，但索引条数、enabled 数一致 ⇒ 能力等价。

实测差 26 条路径：24 张是布局差异（本机把办公/创意卡平铺在 `security/`，远端保留 `apple/ creative/ research/ devops/` 分类），
2 张是同名不同路径。**不要为了对齐去搬目录**，迁移会打断其它引用；只按 md5 补真独有内容。

## 7. 收尾核对清单

```
[ ] 卡数差 ≤ 个位数，且差额能逐张叫出名字
[ ] 索引条数 == enabled + disabled
[ ] test_route.py 全 pass
[ ] plugins doctor 两个插件各 1 hook/tool
[ ] on_pre_llm_call 实测 context 字节数 > 7KB 且含 <skill-route
[ ] ActiveEnterTimestamp 已更新
[ ] 原库 tar 备份留在目标机
[ ] 拉回的增量卡已在本机 rebuild 索引
```
