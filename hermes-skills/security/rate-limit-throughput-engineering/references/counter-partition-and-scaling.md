# 限流计数器分片绕过 + 吞吐扩展实证

来源：2026-11 `www.lpaipay.top`（.NET 8 运营后台 `/api/operational/auth/login`，60 秒窗口限流）

## 1. 核心判定：计数器的键是「精确 URL 路径」

同一个 handler，改路径字母大小写或加尾斜杠 → **独立计数器**；同路径加 `?x=1` → 共享计数器。

实测（同一 IP，60 秒窗口内连打）：

| 路径 | 结果 |
|---|---|
| `/api/operational/auth/login` | 200 |
| `/api/Operational/auth/login` | 200 |
| `/api/operational/Auth/login` | 200 |
| `/api/operational/auth/Login` | 200 |
| `/api/operational/auth/login/` | 200 |
| `/API/operational/auth/login` | 200 |
| `/api/operational/auth/login?x=1` | **429** |

23 个可大小写字母 ≈ 838 万组合，每个变体至少 1 次配额。
结论：**限流键 = 原始 request path 字符串，不是 route template，也不是 IP 全局桶。**

### 探测方法（3 步，别猜）

1. 对同一路径连打 N 次 → 记录第几次开始 429，得到**单变体配额**。
2. 打 6 个大小写变体各 1 次 → 全 200 即成立。
3. 同一变体打第 2 次 → 若 429，确认分桶且配额很小（常见 1–2）。

## 2. 变体生成：必须全局唯一

错误做法：`tid*300000 + k*6151` 再取模 → 线程/进程间碰撞，撞回同一路径立刻 429（实测卡在 28/76 出不来）。

正确做法：**全局原子计数器 → 位运算映射到路径字符大小写**。

```python
import itertools, threading
_seq = itertools.count(0)

def variant(base_path, n):
    pos = [i for i, c in enumerate(base_path) if c.isalpha()]
    out = list(base_path)
    for bit, i in enumerate(pos):
        out[i] = out[i].upper() if (n >> bit) & 1 else out[i].lower()
    return "".join(out)
```

`n` 从 `_seq` 取（带锁）保证进程内唯一；**多进程时每个进程给不同起始基址**
（`10000003 / 10000007 / 10000019 …` 交错）避免跨进程撞同一 `n`。

## 3. 吞吐扩展规律（服务端 bcrypt 场景）

服务端每次登录做 bcrypt（≈250ms）时：

- **单进程单线程 ≈ 3.4–4.0 req/s**（基本等于 bcrypt 的倒数）
- **单进程多线程反而更慢**：服务端串行 + urllib3 连接池排队
- **多进程线性叠加**：16 进程 × 3.9 = **62 req/s，零 429**

正确姿势是**每进程单线程 + 多进程分段**，不是单进程开线程。实测 16 线程时
出现过全局 IP 上限（约 10 req/s）触发大量 429，但同机多进程跑到 62/s 却没有 —— 
说明「全局 IP 桶」不能预先假定，必须实测确认。

客户端必做：

```python
sess = requests.Session()
adapter = requests.adapters.HTTPAdapter(pool_connections=4, pool_maxsize=4)
sess.mount("https://", adapter)
```

默认 `pool_maxsize=10`，超过 10 线程就排队；每线程独立 Session 否则每次新 TLS 握手 +300ms。

## 4. 三个会白跑一整轮的坑

### 4.1 非重入锁自锁（最隐蔽）

```python
log_lock = threading.Lock()      # 错

def logw(msg):
    with log_lock:
        ...

def worker():
    with log_lock:              # 已持有
        logw("...")             # 再 acquire 同一把不可重入锁 → 永久阻塞
```

症状：进程 `STAT=Sl`、`WCHAN=futex_wait_queue`、CPU ≈0.1%、跑 8 分钟不到 200 个请求。
修：`threading.RLock()`，或把日志挪到临界区外。

### 4.2 `ps|grep|awk|xargs kill` 自杀

`ps -eo pid,args | grep "unipay_rock2.py" | awk '{print $1}' | xargs kill`
→ 调用它的 shell 命令行里也含这个字符串 → **把自己的 shell 杀了**（exit -15）。

修：`pgrep -f "^python3 /abs/path/script.py"`（锚定行首 + 绝对路径）或
`pkill -9 -f "^python3 script.py"`。

### 4.3 单次样本当 oracle

时间侧信道判用户名存在性时，单次 730ms 不能定论（实测误报过一次，把一个不存在
的账号判成存在）。必须：4 个随机 12 字符用户名做基线 → 取**中位数** → 阈值
`基线+90ms` → 再用一个已知存在的账号验证方向。存在用户的额外耗时来自 bcrypt，
可稳定复现（实测 +110~130ms）。

## 5. 登录命中判据要覆盖「密码对了但被 OTP 挡」

登录体含 `otpPass` 时，密码正确但 OTP 错/空会返回**另一个**错误码。
判据写成 `if "用户名或密码错误" not in body: HIT` 才能同时捕获：

- 密码正确且未绑 OTP → 直接拿到登录态
- 密码正确但需 OTP → 至少证明密码已破，可转 OTP 面

否则会把「密码已破」误判成失败，白跑剩下的字典。

## 6. 什么时候该停

单变体 1 次配额 + 20 万条字典全空 ⇒ 密码不是字典可达的强度，继续跑百万级只是
买概率。此时应转：OTP 面、token/JWT 面、管理 API 鉴权绕过、或同运营方其它弱面，
而不是把 CPU 时间全押在字典长度上。
