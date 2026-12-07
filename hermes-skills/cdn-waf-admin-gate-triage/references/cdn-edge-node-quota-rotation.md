# 同厂商多边缘节点 = 独立请求配额

后台登录面能打通、但同一主机上的其它 `/api/admin/*` 一律回
`{"status_code":403,"message":"您的 IP: <x.x.x.x> 已被禁止访问"}` 时，
先判断那个 IP 是谁：它通常是 **CDN 回源 IP**，不是你的出口 IP。

## 判据

1. **封禁文案里的 IP 每次请求都在变，且落在一个窄段里。**
   连续请求实测报过 `43.146.70.125` / `43.146.71.103` / `43.152.128.59`
   / `140.249.104.22` / `1.71.147.34` / `182.40.225.246` —— 这是 CDN 回源地址池
   （腾讯云、移动、联通各一段），不是客户端出口。
2. **伪造客户端 IP 头只改动那个 IP 的末位。**
   `X-Forwarded-For` / `X-Real-IP` / `True-Client-IP` / `Client-IP` / `CF-Connecting-IP`
   / `Forwarded` 全部试过：`14.0.41.74` → `14.0.41.75`，只跳一个数。说明 IP 取自 CDN
   写入的真实回源地址，客户端头被丢弃 —— 这条路是错层，别再投入。
3. **`/api/admin/auth/login` 常常是唯一豁免白名单的路由。**
   同一主机：登录 POST 回业务 JSON（`账号或密码错误`），
   `/api/admin/auth/me`、`/api/admin/users`、`/api/admin/settings` 全部回 IP 封禁。
   含义很关键：**登录口开着 ≠ 拿到 token 有用**，token 出来以后照样被 origin-IP
   白名单挡在别的前缀外。先确认豁免面到底有多宽，再决定要不要烧字典。
4. **豁免面是路由级的，不是前缀级的。** 对 `/api/admin/users` 试 `auth/login/../users`、
   `/api/admin/./users`、`//users`、`users/`、`users%2f`、`users;`、`users.json`、
   `/api/Admin/users`、`/api/v1|v2|internal|legacy/admin/users`、`?_method=GET` 全部
   仍回封禁文案或 404 —— 线性变体穷举在这一层没有产出，别在上面耗预算。

## 节点枚举：ECS 子网是主力，dig 多解析器是补充

**核心事实：CDN 的 DNS 应答由解析器所在位置决定，而 `edns_client_subnet`（ECS）
可以把「解析器所在位置」伪造到任意 ISP/省份。** 直接对公开 DoH 带 ECS 查询，
一次能拿到的节点数远多于从本机 `dig` 多解析器。

```python
# 同一域名，用不同 ECS 子网问同一家 DoH，会拿到完全不同的边缘节点
SUBNETS = ['120.196.0.0/16','211.136.0.0/16','221.176.0.0/16','117.136.0.0/16',
           '112.90.0.0/16','218.104.0.0/16','58.247.0.0/16','202.96.0.0/16',
           '61.139.0.0/16','222.186.0.0/16','1.180.0.0/16','183.60.0.0/16',
           '36.110.0.0/16','39.156.0.0/16','140.249.0.0/16']
for sn in SUBNETS:
    for doh in ['https://dns.google/resolve','https://dns.alidns.com/resolve']:
        url = '%s?name=%s&type=A&edns_client_subnet=%s' % (doh, HOST, sn)
        requests.get(url, headers={'Accept':'application/dns-json'}, verify=False)
```

实测同一时刻：本机多解析器只给出 **2 个**节点（且都已拉黑），
ECS 扫一轮出 **20+ 个**互不相同的节点，落在移动/联通/电信各省段
（`182.40.68.224`、`119.147.114.212`、`183.232.189.184`、`221.11.190.210`、
`101.71.107.24`、`171.214.24.88`、`223.215.161.222` …）。

补充手法（无 ECS 时）：多解析器
`dig +short <host> @8.8.8.8|1.1.1.1|223.5.5.5|114.114.114.114|119.29.29.29|9.9.9.9|180.76.76.76`。

## 节点分类：先解码 JSON，再匹配关键词

**`'账号或密码错误' in r.text` 在中文 API 上会静默失效。** Laravel 等框架把中文
序列化成 `\u8d26\u53f7\u6216\u5bc6\u7801\u9519\u8bef`，字符串包含判断永远为
False，于是「有配额的节点」被逐个判成不可用。本次实测因此把 **18 个可用节点
报成 0 个**，白跑一轮。

```python
def classify(resp):
    try:
        j = json.loads(resp.text)          # 先解析
        sc, msg = j.get('status_code'), j.get('message','')
    except Exception:
        sc, msg = None, resp.text
    if sc == 200 and 'token' in resp.text: return 'HIT'
    if '禁止访问' in msg:                    return 'BAN'
    if sc == 400 and '账号或密码错误' in msg: return 'OK_QUOTA'
    if '频繁' in msg or resp.status_code == 429: return 'THROTTLED'
    return 'UNKNOWN'
```

或退一步用数字判据：`"status_code":400` = 有配额，`"status_code":403` = 已拉黑。
**任何按中文文案分流的分支，都必须走 `json.loads` 之后的 `message` 字段。**

逐节点打一发明显错误的登录探针（`Host:` 头直连）：

```python
url = 'https://%s/api/admin/auth/login' % node_ip
h = {'Host': HOST, 'Origin': 'https://' + HOST,
     'Content-Type': 'application/json', 'Accept': 'application/json'}
requests.post(url, json={'username':'probe','password':'x'}, headers=h, verify=False)
```

⚠️ **分类探针本身要计入配额。** 每个节点被探过一发之后，可用预算就少一发。

## 配额纪律：节点越多，每节点越少 —— 别写死固定值

**单节点配额不是常数，且可以远低于早期观察值。** 早期单节点实测跑到 900 发才封；
但当节点池达到十几个、并发 12 打不同用户名时，**每个节点只用掉 9–30 发就回封禁**，
18 个节点合计 **227 发**全部耗尽。合理推断是服务端在按「短时间窗内跨多个出口的
大量失败登录」做行为聚合，而不是单纯按 IP 计数。

由此的纪律修正：

- **不要写死「每节点 2500 发」。** 先拿 1/10 预算做小样：给 2–3 个节点各打 20 发，
  看是否已经出现封禁，再决定整池预算。
- **宁可少节点、深字典，不要多节点、浅字典。** 20 个节点 × 20 发 = 400 次，
  连一个 1000 条的定制字典都跑不完；同样的 400 次压在 2 个干净节点上信息量更大。
- **一出现封禁文案立刻把该节点移出池**，不要重试同一个节点。
- **并发不宜过高**（≤12）：高并发 + 多节点正是触发行为检测的组合。
- 只有业务错误体 / token 计入真实比对（`502`/`405`/挑战页/429 一律不计）。

## 什么时候停

节点池全部分类完、每个都只剩封禁文案，就是这一层打穿了。
下一步换攻击面（会员面 / 公开内容面 / 共享 storage），不要在节点 IP 上继续扩。

**并且记住：登录口豁免往往只覆盖登录这一条路由。** 就算靠节点池把口令打出来、
拿到 admin token，其它 `/api/admin/*` 仍会被 origin-IP 白名单挡在门外 ——
节点池的价值上限是「多拿几次比对机会」，不是「打开后台」。
在决定烧大字典前，先用这个上限校准投入产出。
