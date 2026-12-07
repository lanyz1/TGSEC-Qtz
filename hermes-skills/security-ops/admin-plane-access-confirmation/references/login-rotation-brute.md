# 限流登录门：每请求换出口（per-request NEWNYM）

前提：`X-Forwarded-For` 等 7 个身份头全无效、换 Host/换端口不换计数、无验证码；已实测存在「N 次后锁窗口」的限流。不满足就别用本配方。

核心结论（实测）：限流键是**出口 socket IP**，且每次请求前 `SIGNAL NEWNYM` 换一个出口即可**完全绕过**——连续 10 发错密 0 次触发 `操作太频繁`。而**被锁挡回的请求不会校验密码**，所以「打了 N 万次」若不区分锁回，实际覆盖可能接近 0。

## 1. 起隔离 tor（每 worker 一个实例）

```bash
for i in 0 1 2 3 4 5; do
  d=/tmp/torinst$i; mkdir -p $d; chmod 700 $d
  cat > $d/torrc <<EOF
SocksPort 906$i
ControlPort 916$i
DataDirectory $d
CookieAuthentication 1
MaxCircuitDirtiness 30
NewCircuitPeriod 30
EOF
  tor -f $d/torrc > $d/log 2>&1 &
done
sleep 12; for i in 0 1 2 3 4 5; do ss -ltn | grep -c ":906$i "; done
```

`CookieAuthentication 1` 的实例：客户端必须发 `AUTHENTICATE <control_auth_cookie 的 hex>`（`<DataDirectory>/control_auth_cookie`）。不带 cookie 的裸 `AUTHENTICATE` 会被拒，随后的 `SIGNAL NEWNYM` **静默不执行**，出口从头到尾没变。

## 2. 先跑 10 发探针证明绕过成立

对同一路径连发 10 次错密，**每发之前**在控制口用 cookie 认证再 NEWNYM：读 `<d>/control_auth_cookie` 的 hex，发 `AUTHENTICATE <hex>\r\nSIGNAL NEWNYM\r\nQUIT\r\n`，然后 sleep ≈4s 再发。**探针必须跑在战役实际要用的那类隔离实例上**——主实例常允许空认证，拿它探 10/10 全过，换成 `CookieAuthentication 1` 的隔离实例后整轮锁死；探针通过 ≠ 轮换可用。

- 10/10 回 `账号或密码错误`、0 次 `操作太频繁` → 限流已绕过，进第 3 步。开跑前再验一次出口 IP 真的变了（`api.ipify.org` 换前/换后对比）；`250 OK` 回执不算证据。
- 仍出现锁 → 出口复用（sleep 太短 / 该出口已被烧），加大 sleep 或换新实例；别急着判定「限流不可绕」。

## 3. Worker 循环（每请求换出口，不做「每出口 N 次预算」）

```
for (user, pwd) in 队列:
    NEWNYM(ctrl_port); sleep 4.0
    POST 登录
      · code:0 / 返回 token   → 保存完整响应，置 stop，全员退出
      · 操作太频繁            → 视为未测：换新出口重试同一条（3-4 次封顶），不计数
      · 账号或密码错误        → 计为「1 次真实校验」，写 done
    每 50 条打印 progress（真实校验数/总数）
```

- **并行**：N 个线程/进程，各用自己的 socks 口 + control 口；同一控制口并发会互相踢掉电路。
- **真实吞吐**：6 路 ≈ 1.0 次真实校验/秒（不是 2.5–2.9——那个数字里混了锁回）；10 路实测 **1.67 次/秒**，近似线性，10,000 条 ≈ 1.7 小时。要提速加实例，不改 sleep。
- **端口不许重叠**：一个 worker 独占一对 (SocksPort, ControlPort)。多个爆破脚本并跑时先 `ss -ltn` 数空闲实例再分配——两个线程共用一个 control 口并发 NEWNYM 会互相踢电路，表现为超时暴增、命中率骤降。
- **tor 实例按 PID 收**（`setsid tor -f ...` 起、`ps -eo pid,cmd | grep torinst` 定位），别 `pkill -f tor` 把主实例一起带走。
- **覆盖口径**：报进度只报「真实校验数」，锁回数单独记；「N 万次尝试」必须注明其中多少是真校验，否则是假阴性。
- 命中后保存完整响应体（token/role/username），再打一次 `/adminapi/*` 验证 token 有效才报。

## 4. 候选集

优先「运营方定制」再上通用表，两者都要跑满真实覆盖才有资格下结论：

- 品牌/站名变体：`<brand>`、`<brand>123/888/666/2025/2026/@123`、拼音全拼、缩写。
- 运营方已知值：代理真名拼音、代理手机号段、收款钱包前缀、商户号、套件厂商标识、兄弟站品牌。
- 通用：中文 top-N 字典（`/opt/wordlists/SecLists/Passwords/Common-Credentials/Language-Specific/Chinese-common-*-top-10000.txt`，用 `glob.glob()` 解析，启动前打印条数）、键盘序、年份、`admin/root` 系列。

用户名同样要猜：`admin` 为默认首选，其余按站名/老板/`root`/真实手机号排列；响应统一为「账号或密码错误」，**没有用户名枚举**，只能靠时序差或命中。

## 5. 停止与清理

- 按 PID 或 `^python3 -u <script>` 精确 pkill：`pkill -f <script名>` 会匹配到当前 shell 的命令行，把自己 kill 掉（exit -15）。
- tor 实例按 PID 收，别留 `/tmp/torinst*`。
- done 文件按 `user|pwd` 去重，可断点续跑；换会话先读 done 再补队列。
