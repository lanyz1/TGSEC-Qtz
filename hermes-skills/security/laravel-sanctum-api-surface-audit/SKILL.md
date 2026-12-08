---
name: laravel-sanctum-api-surface-audit
aliases: ["sanctum接口越权测一遍", "会员api能不能查别人订单", "换个id能不能看到别人数据", "接口面怎么先摸清楚"]
description: Laravel/Sanctum 会员 API 面测绘与越权审计时用。
---

# Laravel / Sanctum 会员 API 面测绘与审计

目标跑 Laravel（`/api/*` + Sanctum Bearer）时，90% 的「全 404 / 全 500 / 无越权」结论是**判据污染**，不是目标硬。按下面顺序把判据洗干净，再谈漏洞。

## 0. 口径先定死

- 每个判定都要能回答：**这条 404 是谁给的**（nginx？Laravel？还是上游死了）。
- 保存原始响应体的前 200 字节 + `Server` 头；只存状态码等于没证据。
- 端点清单三个来源合一：APK/H5 bundle 静态抽取、POST 词表 fuzz、嵌套路径 fuzz。三者交集才是真路由。

## 1. 先钉 vhost，再判 404/502

同一 IP 上，不带 `Host` 时 Laravel 可能整站 502（upstream 绑定域名）。**先钉 Host 再跑任何词表**，否则一整轮结果作废：

```bash
curl -s -o /dev/null -w "%{http_code} %{size_download}\n" \
  -H 'Host: api.example.com' http://IP:PORT/api/services/config
```

判据：
- 带 Host → `/admin` 回 **Laravel 404 页** = 应用在答，管理面确实不存在于本机。
- 不带 Host → 502/000 = 边缘或 upstream 没选中，**不是负结果**。

## 2. 方法感知路由 oracle（最省钱的打面方法）

Laravel 对「路由存在但方法不对」回 **405**，对「路由不存在」回 **404**。所以：

| 请求 | 响应 | 结论 |
|---|---|---|
| `POST /api/x` | nginx 404（HTML 短页） | 路由不存在 |
| `GET /api/x` | Laravel 405 页（长 HTML/JSON） | **路由存在**，只收 POST |
| `GET /api/x` | 502 | 上游未命中，重钉 Host |

跑两遍同一个词表（一遍 POST 一遍 GET），差集就是隐藏的写接口。此法在 3105 组合里捞出 22 条真路由，比盲打 payload 有效得多。

`scripts/method_route_oracle.py` 直接跑，输出 `POST_ONLY / BOTH / NONE` 三分类。

## 3. 报错驱动源码泄露（APP_DEBUG=true 的 Laravel）

`ValidationException` 在 debug 模式下渲染 Whoops 页，**栈帧里带控制器与中间件的完整源码行**。

触发方式：给一个**有必填参数**的路由发空 body + 合法 token。

```bash
curl -s -X POST http://IP:PORT/api/user/invite/detail \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{}'
```

从 500 页里抠三样东西，价值排序：
1. **中间件源码** —— 鉴权怎么做的、有没有反扫、token 存哪、解密怎么做。
2. **控制器源码** —— 表名、字段名、`where` 条件（直接给出 IDOR 参数名）。
3. **框架版本** —— `laravel/framework v12.57.0` 这种字符串，决定 CVE 面。

```python
import re
d = open("err.html", encoding="utf-8").read()
for m in set(re.findall(r"App\\Http\\[A-Za-z\\]+->\w+\(\):\d+", d)):
    print(m)
```

注意：新版本 Whoops **不再渲染 `$_ENV` 面板**，`DB_PASSWORD` / `APP_KEY` 不在页面里，别在这上面耗时间。

**触发面比想象的窄**：只有**未捕获的**异常（`ValidationException` / `QueryException`）才渲染 Whoops。拿 14 种类型混淆 body（`{"phone":[]}` / `{"id":{"$ne":1}}` / `{"page":[]}` …）打 113 个端点，全被 validation 层接住 → 只回 405/200，**一个源码帧都没多**。要源码就找「声明了必填参数但没 try/catch」的路由（本案例只有 `invite/detail`、`invite/config` 两条），不是乱塞畸形类型。

## 4. 反扫中间件 → token 批量撤销 → 采集器必须自动重登

会员盘常见中间件长这样（源码泄露里能直接读到）：

```
normalizePath($request->path()) → shouldMonitor($path)
  → recordAndDetectSweep($memberId, $path)
  → SanctumAuthCacheService::forgetAllTokensForMember($memberId)
```

后果：一个账号短时间扫多个路径 → **它的全部 token 被清空**。抽样 40 个账号可能只有一半活着，看起来像「token 过期」，实际是被自己的扫描打死的。

采集器硬要求：所有请求走一个 wrapper，遇到 `code == 3`（token 失效）**用留存口令重登换新 token 再重试一次**，而不是把这个号记成失败。

```python
def rcj(path, body, st):
    r = rpcj(path, body, st["tok"])
    if isinstance(r, dict) and r.get("code") == 3:
        r2 = rpcj("/api/auth/login", {"phone": st["phone"], "password": st["pw"]}, "")
        nt = ((r2.get("data") or {}).get("token")) or ""
        if nt:
            st["tok"] = nt
            r = rpcj(path, body, nt)
    return r
```

另一条副作用：**打面阶段别用高价值账号**。用专门的低价值号去打，主采集号只做单条顺序读取。

### 4.1 token 回包自带 `Bearer ` 前缀（最容易误判的一条）

登录回包 `data.token` 常常是 **`"Bearer 96218|xxxx"` 整串**（`96218` 就是 member_id——不用解 JWT 就知道这 token 属于谁）。再拼一次 `"Bearer " + token` → 双前缀 → **全部 `code:3`**，和「被反扫打死」的表现一模一样。

```python
t = (j.get("data") or {}).get("token") or ""
t = t[7:] if t.startswith("Bearer ") else t
```

判据：拿**同一个** token 单条打 `/api/user/info`。单条通、批量全 code:3 → 先怀疑前缀/采集器，再怀疑反扫。

### 4.2 反扫预算 = 路径多样性，不是请求数

实测：单 token 打 **14 条不同路径 × 210 请求 → 立刻全灭**；每账号只打自己那 1~2 条固定路径 → 稳定存活。所以限速不解决问题，**换路径的宽度**才是开关。

- **打面**（宽路径）：一条路径一个号，或用完即弃。
- **采集**（固定 3~5 条路径）：遇 `code==3` 换池里**下一个号**再重登，而不是原地重登（原地重登往往撑不过下一轮）。

`scripts/token_pool.py` 是成品：账号池 + 自动换号 + 自动剥 `Bearer` + `call()` 遇 code:3 重试。

## 5. 数据通道排序：互转记录 > 团队树

树/团队接口为了防爬，姓名与手机号多是打码（`陈**`、`176****1558`）。**互转记录（`/api/user/transfer/record`）经常把对手方给成完整 11 位 + 真名**，因为它是给用户对账用的。

实测产出比：58 条互转记录捞出 17 个团队树里没有的新全号。

数据组合的正确姿势：
```
info/real   → 本人真名(打码) + uid
invite/team → uid → 打码号
transfer/record → uid + 全号 + 真名   ← 用 uid 把打码记录替换成明文
```
同一 uid 出现多个全号时不要 break——**一个手机号可能对应多人**。

## 6. 掩码真伪必须用码点验，不能看终端渲染

终端/工具输出会把 11 位数字打码显示，导致两种误判：
- 真全号看着像 `176****1558` → 被当成打码丢掉；
- 真打码看着像数字 → 被当成全号入库。

**只在 Python 里用码点判定**，不要用肉眼或用渲染后的文本跑正则：

```python
ph = str(x)
full = len(ph) == 11 and ph[0] == "1" and all(48 <= ord(c) <= 57 for c in ph)
masked = "*" in ph or any(ord(c) > 127 for c in ph[8:])
```

同理：拿 `"*" in ph` 判断时，先确认 `ph` 是从 JSON 里来的原始字符串，不是打印出来的。

## 7. 版本 → CVE：先看 guard，再看版本号

Laravel 12.57.0 < 12.68.0 命中 GHSA-f9x3-7vq9-cph6（TokenGuard 类型混淆，CVSS 9.2）：`api_token` 传非字符串（`0` / `true` / `[]`）在 MySQL 上落到别人账号。

**但 Sanctum 不在影响面**：Sanctum Guard 只认 `Bearer id|random`，不读 `api_token`。判定顺序：
1. 请求头 `Authorization` 里是不是 `数字|随机串` → Sanctum。
2. 无 token 时回 `{"code":3,"msg":"请先登录"}` 这类自定义码 → 业务中间件包了 Sanctum。
3. 只有确认走 `token` driver（`api_token` 查询参数能过）才去试那个 PoC。

十组 `api_token=0/true/[]/{"x":0}` + `Bearer 0/1/[]` 全回 `code:3` → 直接判「不在影响面」，写进报告，别浪费第二轮。

## 8. 长跑采集器：目标池必须落盘

`targets_new` 只放内存 → 进程一重启，新发现的目标全丢（本会话踩过：重启后 `新目标183` 归零）。

- 发现新目标**立刻 append 到 `data/targets_new.json`**，启动时读回。
- 进度 checkpoint 与目标池分开落盘：`ckpt_check_<shard>.json` / `targets_new.json`。
- 数值全号优先于打码号排序：全号 1 次探测，打码号 1 万次，ETA 差 4 个数量级。

## 9. 阴性结论要自证，不要只写「无」

- **IDOR**：19 端点 × `uid/user_id/id/member_id` 指向 B 账号 × 双账号差分，去掉 `time` 后**逐字节比较**，相同才写阴性。
- **SQLi**：`id=1'` 仍回 id=1（强转 int）+ `sleep(3)` 实测 1.06s 双证。
- **ORDER BY 注入**：GET 打 POST-only 路由回 405 长 HTML，而采集器 120 并发在跑时 405 要 3~5s —— **会被读成「时间盲注命中」**。测法：只发 POST + 每端点先跑 `{}` 基线 + 只认 500/报错文本，不认耗时。14 端点 × 5 参数名（sort/order/orderBy/sortField/direction）× `(select sleep(2))` 全部 200 且与基线同耗时 → 参数被忽略，阴性。
- **头信任**：`X-User-Id` / `X-Uid` / `user-id` / `X-Member-Id` 逐个发，全部同响应才算阴性。
- **上传穿越**：`filename=../../x.png` 落地仍是随机名 → 阴性。

## 10. 接口全图：空参矩阵（「搞清楚每个接口干什么」的交付形态）

别逐条手写描述。**空参调用 + 记回包形状**，一次跑完全部端点：

- 每个端点 POST `{}`（带 token），记 `code` / 顶层 `data` 的 keys / 首行字段名
- `code=1` 才是活接口（本案例 **67/113**）；`code=0` 要参数；非 JSON = 405/nginx
- 出表分组：认证 / 公共 / 服务 / 商品 / 政策福利 / 会员，一行一条：`路径 | 鉴权 | code | 用途 | 关键字段`
- 用途列按路径语义补全（`receive-account/*` = 入档状态机、`Cmank` = 建充值单、`transfer/record` = 互转对账）

副产品：`/api/services/check/level` 原样回显 `host` + `real_ip` —— 目标自己把探测方出口 IP 告诉你。

**资金盘零提现定性**：抽 30 个账号，`recharge/record.total` 全 >0、`withdrawal/record.total` 全 =0 → 只进不出，直接写进报告。比任何「疑似资金盘」措辞都硬。注意提现/流水的分页器把行放在 `data.data`（外层还有 `total/current_page/last_page/per_page`），只读 `data` 会误判成 0 条。

## 参考

- `references/laravel12-sanctum-case-2026-11.md` —— 完整案例数据（端点矩阵、中间件符号、探测数值）。
- `scripts/method_route_oracle.py` —— 方法感知路由 oracle。
- `scripts/token_pool.py` —— 账号池 + 自动剥 `Bearer` + code:3 自动换号重登。

---

## 脚本清单

本卡自带 2 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `method_route_oracle.py` | Method-aware route oracle for Laravel-style APIs. |
| `token_pool.py` | Rotating account pool for Laravel/Sanctum member APIs. |

```bash
cd /root/.hermes/skills/security/laravel-sanctum-api-surface-audit/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
