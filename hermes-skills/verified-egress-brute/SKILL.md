---
name: verified-egress-brute
aliases: ["换代理池爆破登录", "出口IP轮换着撞库", "爆破怎么确认代理没死", "代理挂了还能接着撞吗"]
description: Use when brute-forcing a login through rotating egress.
tags: [brute, tor, rate-limit, egress, auth]
---

# Verified Egress Brute — 先证明换出口真的生效，再数尝试次数

## 何时用

- 登录面有按 IP 的限流（4 次/15 分钟、429、"操作太频繁"），计划用 Tor NEWNYM / 代理池轮换绕过。
- 之前的爆破「跑了两万次没命中」——在重跑之前，**先证明每一次都真的校验了密码**。

## 核心判据

**限流响应 = 没测**。"操作太频繁" / 429 说明这次请求没有进入密码校验，不能计入尝试数，也不能当作该密码已排除。

## 流程

### 1. 先定限流键

同一出口连续 4–6 次错误登录：

- 出现锁定 → 键是出口 IP（或 IP+用户名）。
- 只对同一用户名锁、换用户名不锁 → 键还含用户名。
- 从响应文案读出锁定窗口（15 分钟 / 1 小时 / 1 天）。

### 2. 起隔离 Tor 实例

每个实例独立 `SocksPort` / `ControlPort` / `DataDirectory`，`CookieAuthentication 1`，`MaxCircuitDirtiness 30`，`NewCircuitPeriod 30`。6–10 个并行，一个实例一个 worker。

实测 5 实例并行 ≈ **70 次真实校验/分钟**（每电路打满目标单出口额度再 NEWNYM、sleep 6s 等电路建立）；吞吐随实例数近似线性，瓶颈是电路建立不是请求本身。额度是 5 发/出口时每电路打满 5 发再换——4 发就换浪费 20% 额度，第 6 发必撞锁。

### 2b. 代理池路线（免费 HTTP 代理 / 住宅代理，非 Tor）

- **验活只用无鉴权 GET**：挑一个便宜、且**不动锁定计数**的端点当探针（本站是 `/api/admin/public-config`，回带 `site_name` 的 JSON）。**绝不能用登录 POST 验代理**——每发都是一次失败尝试，既污染「IP+账号」锁定计数，又把自己往目标的 IP 黑名单里推。
- **探针必须匹配应用契约**：判据是 `200` + 含固定字段的 JSON，不是「有响应就行」。
- **假出口 / 蜜罐代理**：免费池里会混进返回伪造页的代理，特征是把你自己的请求元数据回显出来（`REMOTE_ADDR = <该代理IP>\r REQUEST_URI = ...` 这类 `$_SERVER` dump，或任何不是目标应用响应格式的 HTML）。这种响应不是目标答的，直接判该出口不可用并丢弃；**没验过的出口不要送真口令**。
- **建池并发做**：200 线程扫 3–5k 条候选，约 50 秒筛出 ~120 条可用，落盘 `validated_proxies.txt` 复用；开打前仍要现场复验，免费出口掉线极快。
- **先算成功率再定字典大小**：实测有效响应率 ~20%（390 发任务只有 80 发真的落到应用），所以「任务数」和「真实校验数」差 5 倍。汇报给真实校验数。
- **一条出口要按「你真正要打的入口」分别验活。** 同一 IP 可能被 CDN 边缘整段拦掉（回 403 的 HTML 挑战页），却对源站直连完全可用（回 200 + 应用 JSON）——CDN 按 ASN/国家/信誉分拦，源站按自己的白名单拦，两层策略不同。只验 CDN 就判这条出口废掉，会漏掉唯一能进源站的出口；验活矩阵要覆盖计划使用的每个入口（CDN 域名、源站 IP:端口、兄弟域名）。

### 3. NEWNYM 必须带 cookie（最容易踩死的一步）

```python
cookie = open("/tmp/torinst0/control_auth_cookie", "rb").read().hex()
s = socket.create_connection(("127.0.0.1", 9160), timeout=8)
s.sendall(f"AUTHENTICATE {cookie}\r\nSIGNAL NEWNYM\r\nQUIT\r\n".encode())
s.recv(256); s.close()
```

裸 `AUTHENTICATE`（不带 cookie）在 `CookieAuthentication 1` 下被拒，**调用方看不到错误**：NEWNYM 静默失败、出口 IP 从不改变、每个出口 4 次后必然锁。脚本的进度计数器照样往上涨，看起来跑了几千次，实际几乎全是锁响应。

### 3b. 换出口只允许一个共享 helper（控制命令必须能失败出声）

别把控制逻辑塞进 `python3 -c` 一行再丢给 `subprocess.run(..., capture_output=True)`：

```python
# 坏：import 语法错 → 子进程非零退出 → traceback 被 capture_output 吞掉
subprocess.run(['python3','-c','import stem.control,stem.Signal as S;c=stem.control.Controller.from_port(port=9051);c.authenticate();c.signal(S.NEWNYM)'], capture_output=True)
```

`import stem.control,stem.Signal as S` 是语法错。子进程退出码非零，`capture_output=True` 把 traceback 全吞了，调用方只看到「跑完了」。这种坏片段一旦被复制进多个脚本，整轮 NEWNYM 一次都没生效，出口 IP 从头到尾是同一个，几十次「您的 IP 已被禁止访问」被误判成「目标把这些 IP 全封了」——**结论方向都会错**。

- 轮换只能调一个共享 helper（`from egress import newnym`），禁止每个脚本内联重写；重写一次就多一处静默失败点。
- helper 要 `check=True` 或显式判 `returncode`，失败把 stderr 打出来；不要 `capture_output=True` 之后不看结果。
- 默认实例（非隔离实例）NEWNYM 有约 10s 服务端节流：间隔 <10s 的第二次 NEWNYM 被静默忽略、出口不变。间隔取 11s；隔离实例按 §2 的 3.5–5s 走。

### 4. 开跑前强制验证轮换（闸门）

```python
before = requests.get("https://api.ipify.org", proxies=P, timeout=15).text
after  = requests.get("https://api.ipify.org", proxies=P, timeout=15).text  # NEWNYM 之后
assert before != after
```

每个要用的实例都验一遍；`scripts/verify_rotation.py` 一次跑完全部实例。不通过就不要启动爆破。

### 5. 只计真实校验

每次尝试：NEWNYM → sleep 11s（默认实例）/ 3.5–5s（隔离实例）→ **探针** → 干净才发登录 → 五分类：

| 响应 | 处理 |
|---|---|
| 成功 | 保存凭据 + token，停 |
| 账号或密码错误 | **真实尝试 +1** |
| `403 您的 IP 已被禁止访问` | **出口脏，未测**：立刻换出口重试同一密码，不消耗尝试数 |
| 操作太频繁 / 429 | **未测**：换出口重试同一密码，最多 3–4 次；仍锁则跳过并标记未测 |
| 连接错误/超时 | 换出口重试，不计 |

**探针（发登录前必做）**：先对一个不动锁定计数、不需凭据的端点发 GET（`/api/admin/auth/me`、`/api/admin/public-config` 这类），只有它不回「IP 已被禁止访问」才允许把这一发用在密码上。省下的是账号额度不是时间——脏出口上打 5 发等于白锁一个号。

汇报时给「真实校验数」，不给循环下标。**锁掉的密码不算已排除**——这是从零重跑的依据。

### 6. 用户名维度先验真：时序侧信道

在把 10k 字典砸向一个猜的用户名之前，先确认用户名存在：

- 用户名不存在 → 登录提前返回（不做哈希校验）。
- 用户名存在 → 走 bcrypt/argon 校验，多 ~100–500ms。

做法：每个候选 ≥6 个样本，每样本换出口，带 2 个随机基线用户名；**比中位数**，差距稳定 ≥300ms 才算存在。Tor 抖动 ±300ms 以上，单样本无意义。

## 供应商 demo 默认口令

买来的 kit/白标源码，销售帖和 README 里的演示账号就是安装默认值的第一顺位候选：常见形态是 **用户名 = 密码 = 手机号**（帖子常把中间位打码成 `151****1111`）。

- 先在运营方自己泄露的手机号上试「号码/同号」。
- 中国手机号打码成 `188****6666` 时：前 3 + 后 4 已知，中间 4 位 10k 组合；先跑靓号（8888/6666/9999/1234/520/1314/1688…），再跑全量。

## 常见坑

- **进度条撒谎**：计数器在请求循环里自增，锁响应也算「attempt」→ 跑了几千次其实没测几条。日志必须分列 real / locked。
- **requests + SOCKS**：写 `socks5h://`（远端 DNS），timeout ≥20s；ConnectTimeout 是出口坏了，不是密码错。
- **脏出口**：跑过一轮的实例先 NEWNYM+验证再用；目标可能已把该出口段拉黑。
- **别用裸 AUTHENTICATE 猜「主实例能用」**：不同实例的 torrc 不同，主实例上有效的写法，换到隔离实例就静默失败。
- **`requests.Session` 钉住旧电路**：Session 的 SOCKS 连接池会复用已建隧道，NEWNYM 只换下一条电路——同一 Session 连发，整批全落在旧出口，现象是「NEWNYM 回 250 OK 但出口没变、第 5 发就被锁」。每个电路新建 Session，开打前先读 `api.ipify.org` 断言与上一电路不同。
- **账号锁 ≠ 出口锁，而且账号锁是永久的**：换全新出口仍回「账号已被锁定，请联系管理员解锁」= `locked_at` 已落库，只有管理员手工 unlock 才解；settings 里写的「锁定时长 30 分钟」实测不生效（自有实例造测试号打满 10 次，55 分钟后仍锁，见 `references/lock-semantics-lab.md`）。响应文案里的「临时锁定」「请 30 分钟后再试」只是话术，不算会自解的证据。判成账号锁就**放弃该账号**，把字典排给未锁账号，别等冷却。
- **锁定计数是「IP + 账号」双维度，方向反直觉**：同一账号换 2000 个出口各打几发，砸 15000 条字典都不会锁；同一出口连打 10 次，锁的是**账号**（永久）。所以轮换出口既能无限喷一个账号，也能一分钟内把它打死——开跑前先把「每出口每账号 ≤5 发」写死，并用单发响应对每个账号做「锁 / 未锁」分诊。
- **锁语义要实测，别读配置**：拿自有/克隆实例造一次性测试账号，打满阈值 → 读管理端 `locked_at` → 等过配置窗口 → 再登一次。三步就能把「永久锁 / 冷却锁 / IP锁」分开，成本 2 分钟。
- **停 fleet 别把自己一起杀了**：`bash -lic` 包装的命令行里带着脚本名，`pkill -9 -f <script>.py` 会把调用它的 shell 一起 SIGKILL（命令以 exit -9 结束）；用 `pgrep -f 'python3 .*<script>\\.py' | xargs -r kill -9`。

## 无限测试面：先确认这面到底锁不锁

不是每个登录面都会封 IP。同一套代码的兄弟部署上实测过：连发 465 次错口令，全程只回 `422 Invalid username or password` —— 不封 IP、不锁账号、无验证码。这种面可以无成本穷举，值得把整份候选表砸进去，也不必为它起 Tor fleet。

判据（开打前 20 发就能定）：同一账号连发 20 次错口令，看四样 —— 封禁码 / 锁定文案 / 验证码 / 延迟是否上升。四样都没有 ⇒ 无限面，直接最高并发跑；出现任意一样 ⇒ 回到 §1 定限流键。

反过来也成立：同一批用户名在主站 8 个账号全 400，兄弟盘 `admin/admin123` 一发就进 —— **口令是分实例的**。别用 A 站的失败否定 B 站，也别用 B 站的成功认定 A 站。

## 命中之后：先确认「中的是哪一个」

脱敏输出会让所有口令长得一模一样。爆破日志里胜出的那行只会显示 `admin / [PWD] -> 200`；按肉眼把它对上候选表的**第一个**，就会拿错的密码去开下一个站，白烧一轮锁定预算。

- 胜出候选从**循环下标**回算（`tested` 计数器、`enumerate` 的 i），不从脱敏后的日志行读。
- 拿到命中立刻用该候选**重登一次**，确认 200 且 token 可回读数据，再往下走。
- 报告写「第 N 个候选命中」，不写脱敏后的字面值。

## 支持文件

| 文件 | 用途 |
|---|---|
| `scripts/verify_rotation.py` | 批量验证每个 Tor 实例 NEWNYM 后出口 IP 是否真的改变 |
| `references/lock-semantics-lab.md` | 三步测出「永久账号锁 / 冷却 IP 锁 / 静态黑名单」，含判读矩阵 |

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `verify_rotation.py` | Verify each Tor instance actually rotates its exit IP on NEWNYM. |

```bash
cd /root/.hermes/skills/verified-egress-brute/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
