# ThinkPHP6 商业分发平台：黑盒神谕、第二源站、API 层打通

案例：来财内测 / 99内测 / 来财分发（`www.<目标>.cn`，产品族 = 「ThinkPHP 自适应 APP 分发平台系统 商业版源码」）。
无源码、无后台、主站挂 EdgeOne 的场景下，靠本文件这套把 `app/api` 整层打通。

---

## 1. 三层存在性神谕（必须按层读，否则误判）

TP6 的异常页就是一张完整的路由表 oracle，但**鉴权可能跑在方法解析之前**，
混着读会把「被鉴权拦住」当成「路由不存在」。

| 层 | 请求形态 | 响应原文 | 含义 |
|---|---|---|---|
| 应用 | `/index.php/{x}/index/index` | `应用不存在:{x}` | 无此应用 |
| 应用 | 同上 | `控制器不存在:app\controller\{X}Controller` | 该段被降级成**默认应用**的控制器名 → 应用不存在 |
| 控制器 | `/index.php/{app}/{Ctrl}/index` | `控制器不存在:app\{app}\controller\{Ctrl}Controller` | **应用存在**（前缀变了就是证据），控制器不存在 |
| 方法 | 同上 | `方法不存在:...->{act}()` | 控制器存在，方法不存在 |
| 鉴权 | 任意 | `{"code":8000,"msg":"登录令牌缺失"}` | **路由存在**，且鉴权先于方法解析 |
| 鉴权 | 任意 | `{"code":8100,"msg":"登录令牌失效"}` | 路由存在，token 有但过期 |
| 控制器 | JSON API | `{"code":5000,"msg":"controller not exists:app\api\controller\XController"}` | API 层的控制器神谕（纯 JSON，最好解析） |

**读法纪律**：

- `app\controller\XxxController`（单前缀）= 落回默认应用 → 该 app 不存在。
- `app\{app}\controller\XxxController`（双前缀）= app 确实存在。**只差这一层前缀，结论完全相反。**
- HTML 错误页和 JSON 错误页的文案不同，两套都要匹配；JSON 那套更稳（不会因模板改版失效）。

---

## 2. JSON API 层：鉴权先于方法解析时的唯一打法

实测 `app/api` 只有 6 个控制器（`index` / `login` / `user` / `article` / `captcha` / `upload` 之外全无）。
未带 token 时**所有方法恒回 8000**，方法名神谕完全失效 —— 此时别继续爆方法名，改做两件事：

### 2.1 找白名单粒度

白名单是 **(控制器, 方法)** 粒度的，不是控制器粒度。实测同一个 `index` 控制器下：

```
GET /index.php/api/index/index     → 200  文章列表（公开）
GET /index.php/api/index/config    → 200  全站配置（公开）
GET /index.php/api/captcha/index   → 200  图形码 PNG（公开）
POST /index.php/api/login/login    → 公开
POST /index.php/api/login/register → 公开
GET /index.php/api/index/sendSms   → 公开（见 §2.3）
其余                                → 8000
```

⇒ 把「方法名 × 控制器名」做二维笛卡尔积，只记录**非 8000/8100** 的格子。100 个方法 × 6 个控制器 = 600 发，一次跑完。

### 2.2 拿 token 后才是干净的方法 oracle

```
POST /index.php/api/login/login
{"scene":"account","account":"<acct>","password":"<pwd>"}
→ {"code":0,"msg":"获取成功","data":{"token":"<32位hex>"}}
```

- **token 头名必须字面 `token`**（小写或首字母大写均可）。`Authorization: Bearer`、`X-Token`、`access-token` 全部无效，且无效时回的是 8000 而不是 401 —— 很容易误判成「token 不对」。
- 拿到 token 后方法神谕变成 `{"code":5200,"msg":"方法名不存在"}`，这才是可用的信号。
- **token 短命**（实测几分钟级就 8100）。`login → 立即 dump` 必须在同一个进程里做完，不要落盘 token 隔一轮再用。

### 2.3 `scene` 是字符串枚举，不是数字

服务端报错直接吐全集：

```
{"code":5100,"msg":"scene不能为空"}   ← 说明缺参
→ 喂数字 scene（0..12）全部通过校验、进到下一步
→ 用字符串才命中：scene ∈ {account, mobile, wx, oa, ba}
```

**教训**：报「不能为空」不代表参数是标量；先用字符串枚举撞一遍（channel / scene / type / platform / terminal 这类参数在国产 SaaS 里普遍是**字符串枚举**），再考虑数字。

### 2.4 无鉴权短信网关（同族产品通病）

```
POST /index.php/api/index/sendSms
{"scene": 1, "mobile": "199XXXXXXXX"}  →  {"code":0,"msg":"操作成功"}
```

- 不要 token、不要图形码、**无频率限制**（同号连发 3 次全成功）。
- `scene` 只要是个数字就行（0–12 全过），不做业务校验 —— 说明服务端只把 scene 当短信模板 ID。
- 校验顺序固定四步：`scene 空 → scene 必须数字 → mobile 空 → mobile 格式不符 → 操作成功`。
  摸清这四步就能用「回包停在第几层」反推参数契约，不必真发短信。

---

## 3. 第二源站：多 A 记录要逐 IP 判 WAF

**不要只取 DNS 的第一条 A**。同一个名字多线解析会吐出电信 / 联通 / CDN 多组 IP，
它们**前面挂的防护可以完全不同**。

```bash
dig +short www.<target>        # 实测一次给 3 个：218.x / 61.x / 123.x
```

逐 IP 做两发判据：

| 探测 | 结果 | 结论 |
|---|---|---|
| 带白名单 `Host:` 打 HTTPS | 200 / 与 CDN 后同长度 | 这台能直接出站 |
| 随意一个不存在的 `Host:` | **统一 418 + `Server: Lego Server`** | 这台前面有 EdgeOne（或同族边缘） |
| 随意一个不存在的 `Host:` | **TP6 异常页 / 403 nginx 页** | **这台没有边缘 WAF**，只有 nginx 层 |

实测结论：一台 418 封死，另一台（`123.139.193.51`）带白名单 Host 直接 200 / 35,656B，
一个字节的边缘清洗都没有 —— 之前被 CDN 边缘挡掉的 payload 在这里可以复现。

**但别期待换源站能改攻击面结构**：同一套代码，应用名/控制器名神谕结果与 CDN 后**完全一致**
（admin 族第三次全否）。收益是「拿到一个无边缘过滤的复现环境」，不是「多出后台」。

**同批 DNS 里另一类高价值发现**：`ws.<api-domain>` 常解析到**不在任何 CDN 上的裸 IP**
（实测 `ws.<目标IM>.xyz → 203.168.131.145`，22/80/443 开）。带 Host 打回 `502 No Resolver Found`
= nginx 反代后端已死，说明这台是**运营方自己的机器**而不是 CDN，可以进资产盘点。

---

## 4. 跨栈常用：Laravel Sanctum 的 419

同一场战役里常常一半 TP6 一半 Laravel，两种 CSRF 机制别混：

```python
S.get(ROOT + "/sanctum/csrf-cookie")      # 可能回 404，但会 Set-Cookie: XSRF-TOKEN
h["X-XSRF-TOKEN"] = urllib.parse.unquote(S.cookies.get("XSRF-TOKEN"))
```

- cookie 是 URL-encoded 的，**必须 unquote 再放进头**，否则恒 419。
- `GET /sanctum/csrf-cookie` 返 404 **不代表这条不通** —— 看 `Set-Cookie` 有没有 `XSRF-TOKEN`，有就够了。
- 对照：TP6 那边**没有**这层，POST 直接发即可；把 Sanctum 那套套到 TP6 上是白折腾。

---

## 5. 两个会虚报战果的解析陷阱

### 5.1 `grep -A N "=== <section>"` 会串段

枚举脚本按控制器分段输出，用 `grep -A200 "=== upload"` 抓这一段，
**200 行里混进了下一个控制器的内容** → 把 `article/lists` 的 4,268B 战果误记成 `upload/lists`，
后续为这个不存在的接口白烧一轮（重新登录、重放、又得 5200 才发现）。

正确做法：按 section header 切分后归属，例如

```python
sec = None; out = {}
for line in log:
    if line.startswith("=== "):
        sec = line[4:].strip(); out[sec] = []
    elif sec:
        out[sec].append(line)
```

**判据**：任何「某控制器下出现了语义不搭的方法」（`upload` 下有 `login`/`register`/`lists`）
先怀疑串段，不要先怀疑发现。

### 5.2 匿名占位词污染实名统计

社区/团队流的 `description` 形如 `"<姓名>加入了社区"`，但**部分社区做了脱名**，
返回的是 `"社区成员加入了社区"` —— 它不是人名，是占位符。

实测 11,577 条事件里 1,324 条是占位（11%）。不剔除会把「唯一姓名」虚报，
更会把新增人数算错。

```python
PLACE = {"社区成员", "成员", "用户", "新成员", "社区新成员"}
real = [n for n in names if n not in PLACE]
```

**口径纪律**：报「新增实名 N 人」前必须先扣占位，再与既有 uid 库做集合差，两个数都报（真名总数 / 净新增）。

---

## 6. 本轮钉死的死路（避免重复投入）

| 面 | 实测结论 |
|---|---|
| `/storage/logs/laravel.log`、`.env`、`telescope`、`_ignition` | 全 404，web 根在 `public/` |
| `/v3/orders` 15 组参数（user_id/uid/team_id/partner_id…） | 全忽略，恒 `total:0`，无 IDOR |
| `user/info` 的 id/uid/account/sn | 全忽略，恒回自己 |
| token 可预测性 | 32 位随机 hex，md5(id/account/nick) 全不匹配 |
| 分发平台 API 控制器 | 仅 6 个，无 order/pay/recharge 控制器 |
| 地址/收货类端点 24 条 | 全 404，无独立地址簿接口 |
| 后台（87 应用 + 120 控制器名） | admin 族全否，三次独立证据 → 后台独立部署 |

**会员侧手机号封闭口径**：`/me` 的 account 走 Model accessor 打码，`/me/profile/*` 只写不读，
`activity` / `orders` / `wallet` 全无号码。**唯一还没打穿且确定存在的面 = 团队订单**
（`/v3/teams/{id}/orders`，门槛「每位成员至少 7 爱心值」，`POST /me/checkin` 每日 +1 不可刷）。
