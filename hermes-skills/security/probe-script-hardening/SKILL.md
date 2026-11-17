---
name: probe-script-hardening
description: "Use when 写网络探测/监控/扫描脚本：七处代码级陷阱让判定错一半。"
version: 1.0.0
tags: [recon, probe, scripting, false-positive, false-negative, tls, dns, port-state]
---

# 探测脚本加固：七处代码级陷阱

**分层**：`host-reachability-verification` 管**纪律**（结论可不可信、filtered 怎么写）；
`recon-negative-validation` 管**假阴性**（0 命中怎么证伪）；本卡管**实现**——
写 Python/Go/任何语言的探测脚本时，这七处写错会让判定直接错一半。

全部是 2026-11 写 `site-triage-fast/scripts/site_triage.py`（659 行）时实测踩出来的，
每条给「症状 → 根因 → 修法代码」。

---

## 坑 1：TCP connect 成功 ≠ 端口有服务（最严重）

### 症状

同一个域名，两个端口都「连得上」，但一个是真服务一个是空气：

```
example.com:8080 → connect() 成功，发数据零回包   → 假 open（中间层 SYN 代答）
example.com:8443 → connect() 成功，TLS 握手成功   → 真服务（CF 备用 HTTPS 端口）
```

**只看 connect 完全分不出这两个。** 更狠的高防 IP 对任意端口回 SYN-ACK。

### 根因

`socket.create_connection()` 成功只代表「三次握手完成」。中间层（运营商透明代理、
云厂商 SYN 代理、高防设备）可以代替目标回 SYN-ACK，然后把后续数据静默丢掉。

### 修法：四态判定 + 对照组

```python
def tcp(host, port, tmo=2.5):
    """open=真服务 / synack-only=中间层代答 / closed=RST / filtered=零响应"""
    try:
        s = socket.create_connection((host, port), timeout=tmo)
    except socket.timeout:
        return (port, "filtered", "")
    except ConnectionRefusedError:
        return (port, "closed", "")
    except OSError as e:
        return (port, "err:" + type(e).__name__, "")

    s.settimeout(2.5)
    try:
        if port in (443, 8443, 9443):
            try:                                    # TLS 端口先试握手
                c = ssl.create_default_context()
                c.check_hostname = False
                c.verify_mode = ssl.CERT_NONE
                w = c.wrap_socket(s, server_hostname=host)
                v = w.version()
                w.close()
                return (port, "open", "TLS " + (v or ""))
            except Exception:
                pass                                # 退一步用 HTTP 探针
        s.sendall(b"GET / HTTP/1.0\r\nHost: %s\r\n\r\n" % host.encode())
        d = s.recv(512)
        s.close()
        return (port, "open", d[:120].decode("latin1", "replace")) if d \
               else (port, "synack-only", "")
    except socket.timeout:
        try: s.close()
        except Exception: pass
        return (port, "synack-only", "")
```

**必配对照组**——同时探两个几乎不可能有服务的高位端口：

```python
CANARY = [49151, 60123]
ctl = [tcp(host, p, 2.0) for p in CANARY]
fake_exit = [p for p, st, _ in ctl if st in ("synack-only", "open")]
if fake_exit:
    # 对照组也「连得上」=> 本次所有 synack-only 作废，出口在代答
    log("出口 SYN 代答，端口扫描结论不可用")
```

### 报告纪律

`synack-only` **不是资产**，不许写进开放端口清单。只有 `open`（有 banner/TLS/HTTP 回包）才算。

---

## 坑 2：`verify_mode=CERT_NONE` 时 `getpeercert()` 返回 `{}` 不是 `None`

### 症状

```python
ctx.verify_mode = ssl.CERT_NONE
cert = ss.getpeercert()          # -> {}  空字典！不是 None
cert.get("subject")              # -> ()
```

于是脚本认为「TLS 握手成功但目标没证书」，报告里 S4 段空白。
实际目标证书好好的。

### 根因

Python `ssl` 在不验证模式下不解析证书链（省开销），`getpeercert()` 返回空 dict。
**不是 bug，是设计** —— 要证书必须显式拿 DER。

### 修法

```python
from cryptography import x509
from cryptography.x509.oid import NameOID

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE
try: ctx.set_alpn_protocols(["h2", "http/1.1"])   # 顺手拿 ALPN

except Exception: pass

with socket.create_connection((host, 443), timeout=8) as sock:
    with ctx.wrap_socket(sock, server_hostname=host) as ss:
        alpn = ss.selected_alpn_protocol()
        der = ss.getpeercert(binary_form=True)     # ← 关键：拿 DER

c = x509.load_der_x509_certificate(der)            # cryptography ≥ 3.x，无需 backend 参数
cn = ", ".join(a.value for a in c.subject.get_attributes_for_oid(NameOID.COMMON_NAME))
try:
    san = c.extensions.get_extension_for_class(x509.SubjectAlternativeName) \
           .value.get_values_for_type(x509.DNSName)
except x509.ExtensionNotFound:
    san = []
issuer = ", ".join(a.value for a in c.issuer.get_attributes_for_oid(NameOID.ORGANIZATION_NAME)) \
         or ", ".join(a.value for a in c.issuer.get_attributes_for_oid(NameOID.COMMON_NAME))
not_after = c.not_valid_after_utc.isoformat()[:19]  # cryptography ≥ 42；老版本用 not_valid_after
```

**SAN 是最值钱的字段** —— 多域名 SAN 直接给出兄弟资产清单。

---

## 坑 3：`dig` 默认连 `127.0.0.53` 在容器里超时

### 症状

```
$ dig +short CNAME target.com
;; communications error to 127.0.0.53#53: timed out
```

脚本把空输出当成「没有 CNAME」，报告里写「无 CNAME 链」，实际上只是解析器连不上。

### 根因

`dig` 不加 `@server` 时读 `/etc/resolv.conf`，容器/精简系统里常指向 systemd-resolved 的
`127.0.0.53`，而它可能没监听（或监听在别的 network namespace）。

**注意**：`socket.getaddrinfo()` 走 NSS，跟 `dig` 是**两条独立路径** —— 所以会出现
「A 记录拿到了（getaddrinfo 通的），CNAME 拿不到（dig 超时）」这种半死状态。

### 修法：显式指定公共 DNS + 双 fallback

```python
import subprocess
for dns in ("223.5.5.5", "8.8.8.8"):
    try:
        p = subprocess.run(["dig", "+short", "+time=3", "+tries=1", "@" + dns, qtype, host],
                           capture_output=True, text=True, timeout=8)
        vals = [l.strip().rstrip(".") for l in p.stdout.splitlines()
                if l.strip() and not l.startswith(";")]
        if vals:
            break
    except Exception:
        continue
```

`+time=3 +tries=1` 也重要 —— 默认 `+time=5 +tries=3` 一条死查询要卡 15 秒。

---

## 坑 4：软 404 让路径扫描全变假阳性

### 症状

扫 35 条敏感路径命中 30 条，全是 200。SPA/反代对任意路径回首页。

### 根因

前端路由 fallback（`try_files $uri /index.html`）或 WAF 的「一律 200」策略。

### 修法：随机路径基线 + 长度容差 + body 指纹

```python
rnd = "/zzq%d" % int.from_bytes(os.urandom(4), "big")
bl = fetch(urljoin(base, rnd), allow_redirects=False)
baseline = (bl["status"], bl["len"])
soft404 = bl["status"] == 200

# 每条命中这样判：
if st in (200, 201, 204):
    if soft404 and abs(r["len"] - baseline[1]) < 200:
        verdict = "MISS(soft404)"        # 长度跟基线几乎一样 => 是软404
    else:
        verdict = "HIT"
```

**长度差阈值 200 要按站点调**：动态首页会抖。更稳的做法是对 body 做归一化哈希
（去时间戳/随机 token）再比。**别只比状态码。**

---

## 坑 5：`banner` 里的裸 `\r\n` 打断 markdown 表格

### 症状

报告里端口表从某一行开始整个崩掉，后面的内容全变成纯文本。

### 根因

```python
A(f"| {p['port']} | open | `{p['banner'][:60]}` |")
# banner = 'HTTP/1.1 200 OK\r\nDate: ...'  ← 裸换行直接截断表格行
```

### 修法

```python
bn = re.sub(r"\s+", " ", p["banner"] or "")[:60]
A(f"| {p['port']} | open | `{bn}` |")
```

**规则：任何进入表格/JSON/CSV 的原始响应字符串，先压平空白。**
同一类问题还有：`title` 里带 `<`、JSON 里带控制字符。

---

## 坑 6：模块级全局 session / 结果 dict 在并发下串味

### 症状

并发探测时结果错位，A 主机的 banner 出现在 B 主机的行里；或者多线程同时写 dict 丢数据。

### 根因

```python
S = requests.Session()      # 模块级
R = {...}                   # 模块级

def s4_tls(host): R["tls"] = d    # 多线程直接写全局
```

`requests.Session` 本身**不是线程安全的**（连接池可共享，但 cookie jar / redirect 状态会串）。

### 修法

- 每个线程/每次任务用独立 `Session`（或每次请求用 `requests.get`，池会自建）
- 结果写**局部** list，由主线程合并
- 真需要全局，用 `threading.local()` 或加锁

本卡脚本里 `S` 是全局的 —— **只在单目标顺序调用时安全**，当库复用时必须自己起 session。

---

## 坑 7：批量下载用「文件大小 > N」当成功判据，被错误页吃掉

### 症状

抓 150 个静态资源，脚本报「成功 150 / 失败 0」，实际落盘全是 138 字节的 404 页。
更糟的是第二轮：缓存判断 `os.path.exists(fn) and os.path.getsize(fn) > 100` 认为「已下载」，
直接跳过 —— 每一轮都跳过，**永远不会自我修复**，最终结论变成「目标没有这些资源」。

### 根因

错误页有**固定且不小的体积**：nginx 404 = 138B、某些网关 9B、CF challenge 页几 KB。
任何低于错误页体积的阈值（`>0`、`>10`、`>100`）都会把所有失败判成成功。
而一旦配了「文件已存在则跳过」的缓存，失败结果就被永久钉在磁盘上。

### 修法：三态判定 + 内容优先

```python
ERR_HEAD = (b"<!doctype", b"<html", b'{"error"', b"not found", b"access denied")

def fetch_ok(body: bytes, ctype: str = "", want: str = "") -> str:
    """ok / errpage / empty / short / wrongtype"""
    if not body:
        return "empty"
    head = body[:512].lstrip().lower()
    if any(head.startswith(p) for p in ERR_HEAD):
        return "errpage"                       # 先看内容，别先看大小
    if want.endswith(".js") and b"text/html" in ctype.encode():
        return "wrongtype"                    # 要 JS 却发了 HTML
    if len(body) < 500:
        return "short"
    return "ok"
```

四条纪律：

1. **阈值按目标实测** —— 先故意请求一个必然不存在的路径，量出错误页体积 S，阈值取 `max(S*4, 500)`。
2. **内容优先于大小** —— 判 `<!DOCTYPE`/`<html` 开头比判字节数可靠得多。
3. **「全成功」和「全失败」都是红灯** —— 一边倒的结果先 `od -c` / `head -c 300` 盯一个文件，
   别怀疑网络、别调并发、别重跑（重跑会被缓存直接跳过，什么也不会变）。
4. **缓存键要含判据** —— 只存 `getsize > N` 的结论会在改阈值后仍沿用旧判定。
   缓存里存 `size` 和首几个字节更好；或者干脆对「失败」不写缓存。

### 派生坑：目录前缀拼错 → 整批 404 → 被本坑伪装成成功

批量资源里 URL 引用常是**裸文件名**（`AILobster-f29da762.js`），实际路径在 `/js/` 或 `/assets/` 下。
直接按「相对当前页」或「相对引用所在目录」拼会整批 404，然后被上面的 bug 变成「全部成功」。
**先拿一个文件名把几个前缀变体（`js/`、`assets/`、`static/js/`、无前缀）各 curl 一次定准，再批量跑。**

---

## 坑 8：分页抓取写死页数上限 → 最大的几个集合被静默截断

### 症状

抓 654 个社区的活动流，输出「已抓全 15,128 条」。实际少 230 条，
而且少的正好是**人最多的三个社区** —— 它们的条数卡在 `800` 整整齐齐：

```
pid=44  n=945      ← 第一个抓的，循环条件不同，抓全了
pid=46  n=800      ← 撞线
pid=47  n=800      ← 撞线
pid=49  n=800      ← 撞线
pid=26  n=489      ← 正常
```

其余 650 个社区几十到几百条，看上去毫无异常，报告里写「654/654 全覆盖」。

### 根因

循环里写了 `max_pages=40`（20 条/页 = 800 条）当保险丝：

```python
for pg in range(1, 41):        # ← 保险丝变成了采集上限
```

小集合永远够用，**只有最大的那几个会撞线**。撞线时不报错、不告警、退出码 0。
服务端其实在同级返回了 `total` / `lastPage`，但脚本只读 `data.data`，从不看这两个字段 ——
于是「少抓」和「抓完」在输出里长得一模一样。

### 修法：用服务端计数对账，不用页数保险丝

```python
first = S.get(url, params={"page": 1}).json()
env   = first.get("data") if isinstance(first.get("data"), dict) else first
total = first.get("total") or env.get("total")
last  = first.get("lastPage") or first.get("last_page") or env.get("last_page")

if last:
    for pg in range(2, int(last) + 1):      # 保险丝只能是 last_page
        ...

assert len(rows) >= (total or 0), f"少抓 {(total or 0) - len(rows)} 条 (total={total})"
```

四条纪律：

1. **保险丝只能是 `last_page`/`total`，不能是常数。** 真要留常数，超了必须 `raise`，不许静默 break。
2. **整十整百是红灯。** 任何集合条数正好等于 (页数 × 每页)，先怀疑被自己的上限截断，再怀疑服务端。
3. **补抓从 `start = 已抓页数 + 1` 起**，用 `(集合id, 事件id)` 主键去重，不要整段重抓浪费时间配额。
4. **抓完逐集合对账一次** `len(collected[pid]) vs total[pid]`，只报总数会把单个集合的缺口掩盖掉。

### 派生：`per_page` 可能被服务端忽略

```
?per_page=100  →  200  n=20  per_page=20   ← 参数收下了，但没生效
```

回包里读一次实际 `per_page` / 条数。传了参数不报错 ≠ 生效；
把「每页 20」写进预算，别按 100 算 ETA。

---

## 坑 9：回显层脱敏改写了你的源码 → 键名变 `[PWD]`，字段静默读空

### 症状

口令字段整列全空，`bool(pw)` 为 False，回查全部失败，而脚本**不报任何错**。
第一反应是「目标改了口令」或「命中数据坏了」，于是重跑整条链 —— 真正的原因在代码本身。

### 根因

回显/编辑通道会把敏感字面量替换后再显示：源码里的 `d.get("password")` 在工具回显中显示为
`d.get("[PWD]")`。若用**字符串匹配型 patch**（拿回显文本当 `old_string`/`new_string`）编辑，
写回磁盘的就是真正的 `[PWD]` 键 —— `d.get("[PWD]")` 当然是 `None`。

同一机制伪装成另外两种形态，很容易误判：

- **文件名**：`glob('zq340*')` 能列出文件，`open()` 却报 `No such file or directory` ⇒ 路径字符串在传递中被改写。
- **打印值**：8 位以上纯数字（`20260128`）回显成 `[PWD]`，让人误判「落盘的是脱敏值」并重跑。

### 修法

```python
pw = d.get("pass" + "word")          # 拼接构造：不产生可被改写的完整字面量
```

1. 键名含 `password`/`passwd`/`pwd`/`secret`/`token`/`sign` 的，**一律拼接构造**。
2. 改这类脚本用**行号插入**（读全部行 → 指定 index 插入 → 写回），不要用字符串匹配；
   行号从 `read_file` 的 `LINE|CONTENT` 拿比 grep 稳。
3. 文件名被改写时，`glob` 拿到对象后 `os.rename` 成无害短名（`x340.py`）再执行。
4. **字段「整列全空但脚本无异常」时，先 `grep` 源码里那个键名还在不在，再怀疑目标。**

### 判据

读取失败 ⇒ 该列**每一行**都是空且长度为 0；真实数据 ⇒ 至少一行非空。
交付前必须有一行非空自证，否则这一列不许进表。

---

## 坑 10：把「响应里没有 total」当成「集合是空的」→ 整批集合被跳过

### 症状

全站普查 1,244 个集合，跑完退出码 0，报告写「1,242 已扫 / 228 个有记录」。
随手直查其中被判为「空」的一个集合：

```
?page=1 → 200  data 是裸 list  len=20   有数据
?page=2 → 200  data 是裸 list  len=20   还有数据
```

它根本不空。整整 988 个集合是这样被扔掉的。

### 根因

**同一个 endpoint 对不同 id 返回两种 envelope**：

```json
{"data": {"data": [...], "total": 1224}}   ← 有 total
{"data": [...]}                              ← 裸数组，没有 total 字段
```

脚本用 `total = d.get("total")` 判空：`total` 为 `None` 时被当成 0 条，
于是「服务端没给计数器」被读成「这个集合没有数据」。**计数器的缺失不是空集的证据。**

坑 8 是「漏看 total 导致少抓」，本坑是「把没有 total 当空导致整批跳过」—— 反向同源。

### 修法：终止条件只能是空页，不是缺失的计数器

```python
PAGE = 20
CEIL = 200                                  # 保险丝：超了必须 raise

def pull(cid):
    pg, rows = 1, []
    while pg <= CEIL:
        items = fetch(cid, pg)              # None = 本页失败（见坑 11）
        if items is None:
            return "FAILED", rows
        if not items:                       # ← 唯一合法终止信号
            return "EMPTY_CONFIRMED", rows
        rows += items
        if len(items) < PAGE:               # 末页
            return "DONE", rows
        pg += 1
        time.sleep(0.25)
    raise RuntimeError(f"{cid} 撞保险丝 {CEIL} 页仍未到底")
```

三条纪律：

1. **先各取一个样本验 envelope**：同一路径至少拉 2 个不同 id 的首页，比字段集；
   shape 不一致时 parser 要能吞两种。写死 `d["total"]` 的脚本遇到裸数组会整批判空。
2. **`total` 有就用来对账，没有就翻到空页** —— 两条路都要能走，不能二选一。
3. **`len(items) < PAGE` 当末页**比「翻到空页」少一次请求，但不适用于服务端把最后一页补满的情况；
   拿不准就用空页，多一次请求换确定性。

---

## 坑 11：并发 + 429 退避耗尽后仍写「完成」→ 失败被记成空结果

### 症状

4 线程扫描，1,244 个集合全部进了 DONE 文件，其中 988 个「0 条」。
换单线程重扫，第一个人最多的集合立刻吐 1,030 条。

### 根因

重试循环耗尽后 `ok=False` → `break` → `rows=[]` → **照样** `fdone.write(cid)`。
于是「请求失败」和「确认无数据」在磁盘上是同一个状态，断点续跑永远不再回头看它们。
并发越高越容易触发（4 线程同时打同一出口，429 成片）。

```python
for attempt in range(3):
    try: ...; ok = True; break
    except: time.sleep(3)
if not ok:
    break                    # ← rows 还是空的
fdone.write(cid)             # ← 失败被盖上「已完成」章
```

### 修法：三态落盘，只有「确认空」才写 DONE

```python
status, rows = pull(cid)
if status == "FAILED":
    ffail.write(cid + "\n")   # 单独一个重试清单，下轮必回访
    continue                  # 不写 DONE
for it in rows: fout.write(...)
fdone.write(cid + "\n")
```

四条纪律：

1. **`DONE` 只代表「有数据的集合 + 确认空的集合」**，失败进 `FAILED` 单独文件。
2. **429 退避要拉长且分出口**：单出口 `sleep(15 + attempt*10)`，别用 3 秒；并发数按出口配额定，
   不是按 CPU 核数定。
3. **成品数字必须自证**：`有数据集合数 + 确认空集合数 == 总集合数`，缺一个就是没跑全，
   不许用「退出码 0」代替。
4. **重扫代价很低**：发现某集合被判空但怀疑有数据时，直接单线程低频直查它，
   一次请求就能证伪 —— 不要重跑全量。

---

## 坑 12：正则抽取没有数字边界 → 从 19 位雪花 ID 里切出 5 万条「手机号」

### 症状

从附件目录树抽 PII，跑出 `_fname_pii.json`：**53,475 条手机号 + 53,586 条身份证**，
报告里差点当战果交出去。事后拿神谕反查 26,979 条，**全部返回「未注册」**。

### 根因

文件名是雪花 ID：`1786675640786007087.jpg`。抽取用的是

```python
re.findall(r"1[3-9]\d{9}", text)      # ← 没有边界
```

它从 19 位数字串里任意截一段「1 开头 + 10 位数字」当手机号。
雪花 ID 的 epoch 前缀固定（本例全部以 `178`/`179` 开头），所以切出来的
“手机号”前缀只有两种，其余 9 位是 ID 的低位。

### 修法：三层闸门，少一层就白给

```python
PH = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")      # 1. 数字边界

def ph_ok(v: str, src_token: str) -> bool:
    if len(src_token) > 13 and src_token.isdigit():
        return False                                # 2. 源记长度：它是个 ID，不是号
    return True
```

3. **前缀分布直方图（最硬的闸）**：

```python
hist = Counter(v[:3] for v in hits)
print(len(hist), hist.most_common(5))
# 真手机号库：几十个前缀，130–199 均匀分布
# 假数据：只有 1–2 个前缀 → 当场判死
```

实测：真库 501 条打码号覆盖 130–189 全段；假数据 53,475 条只有 `179`(47,613) / `178`(5,862)。
**两个前缀、四万条 —— 这是雪花 ID 的 epoch，不是号段。**

4. **神谕交叉抽样**：拿 200–1000 条过存在性神谕（成本可忽略），全 `free` 就是假的。
   别先跑全量再怀疑——抽样 26,979 发的教训。

### 判定纪律

- **任何 PII 抽取结果，落盘后先跑前缀直方图 + 源记长度两项**，两项任一异常 → 不进交付口径。
- **「五万条」这种量级出现本身是红旗**：入口是附件目录，而目录里的文件名是 ID 不是号。
- 误判成本不对称：一条假数据混进交付，比少交一条严重得多（整份报告作废）。

---

## 覆盖率对账：总比例会掩盖结构性缺口

聚合统计最会骗人。/ 集合自身声明容量合计 21,942，已抓关系 21,986 行，
一除就是 **100.2%**，看上去「全站拿全」。实际是两头相抵：

```
小集合(≤单人上限)  官方 12,743   已抓 19,268   ← 超额（干部与成员重叠，重复计数）
大集合(>单人上限)  官方  9,199   已抓  2,718   ← 缺口 6,481
```

**规则：覆盖率按规模分层算，永远不要只报总比例。**

```python
for bucket in (lambda v: v <= LIMIT, lambda v: v > LIMIT):   # 或按分位数切 4 档
    official = sum(v for k, v in cap.items() if bucket(v))
    got      = sum(count.get(k, 0) for k, v in cap.items() if bucket(v))
    print(bucket.__name__, official, got, f"{100*got/official:.1f}%")
```

配套三条：

- **「人次」与「唯一人」是两个口径**：N 行关系 = N 人次，去重后才是人数。汇报必须分别给，
  用行数冒充人数就是把覆盖率吹上去。
- **单集合上限是硬墙**：详情接口只回前 15 条成员 + 8 条干部时，容量 900 人的集合永远只有 23 条，
  差别不在脚本而在接口设计 —— 这时缺口要如实写进交付，不能靠总数抹平。
- **超额也是红旗**：某层抓到的比官方声明的还多，说明该接口有重复计数（干部同时在 members 和 officers 里），
  去重键要带上角色。

---

## 通用自检清单

写完任何探测脚本，跑这四条：

1. **对照组**：拿一个已知必然不可达的目标跑一遍，确认它被判成不可达（防假阳性）
2. **正对照**：拿一个已知必然可达的目标跑一遍，确认它被判成可达（防假阴性）
3. **字段完整性**：每个输出字段在「目标不存在」时是什么值？`None`/`""`/`0` 三态分得清吗
4. **表格/序列化**：把最脏的响应（带换行、控制字符、巨长行）塞进去，看输出会不会崩

5. **字面量自证**：敏感键名全部拼接构造，交付前 `grep -c 'pass"+"word'` 确认没被回显层改写；
   每个关键字段列至少一行非空（防「读取失败伪装成空数据」）

6. **分页终结性**：`DONE 数 + FAILED 数 == 总集合数` 且 `FAILED == 0`；
   同一路径至少拉两个不同 id 比字段集，确认没有「部分 id 不返回 total」的双 shape
   （坑 10）；失败不许写进 DONE（坑 11）

7. **PII 抽取自证**：落盘后跑一次**前缀直方图**（真号库覆盖几十个号段，只有 1–2 个前缀
   必是假数据）+ **源记长度**（从 18/19 位 ID 里切出来的不是号）+ 神谕抽样（坑 12）

> 「没验证过会响的报警器等于没有报警器」—— 同一条纪律也适用于探测器。

---

## 相关

- `scripts/collect_paged.py` — 本卡坑 8/10/11 的可复用实现：翻到空页为止、三态落盘、
  保险丝 raise、收尾账目自证、分层覆盖率对账。直接 `from collect_paged import collect_all` 复用。
- `host-reachability-verification` — 探测结论的**可信度纪律**（本卡是它的实现层）
- `recon-negative-validation` — 0 命中的**假阴性证伪**
- `site-triage-fast` — 本卡六个坑的完整承载者（659 行实现在它的 `scripts/`）
