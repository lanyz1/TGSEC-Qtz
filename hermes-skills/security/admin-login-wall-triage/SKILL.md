---
name: admin-login-wall-triage
aliases: ["登录口有WAF拦着", "验证码识别过不去", "登录请求直接被拦", "一提交就被挡回来"]
description: Use when an admin login is blocked by WAF or captcha.
---

# 登录面「墙」分诊（admin-login-wall-triage）

**触发**：后台登不进、密码错误但不知道是不是被拦、弱口令打不进、WAF 拦登录、验证码过不去、
用户名是否存在、登录响应总是同一句、爆破没反应、要确认 admin 账号存不存在。
**专卡**：完整凭据猎取 → `admin-credential-hunt`（用户自有）；找后台 → `admin-console-discovery`；
验证码 OCR → `captcha-ocr`；IP 门禁/信任头 → `trusted-ip-header`。

目标：在把时间花到字典之前，先弄清楚**请求到底走到哪一层**：WAF → 验证码 → 账号存在性 → 凭据。
每一层都有独立判据，混在一起就会把「被 WAF 拦」误读成「口令错」。

## 0. 三句话判层

1. 用**强口令**打一枪（`Zz@2026#Test`）。回应用 JSON = 走到了应用；回自定义 WAF 页 = 被前置拦。
2. 应用回的那句话，**对所有非法输入是否一致**？一致 → 需要时间侧信道区分账号存在性。
3. 验证码是不是一次性的？复用 `captcha_id` 再提一次即可判定。

## 1. WAF「弱口令拦截」——最容易被误判成口令错

典型文案：`您的登录所使用的密码为弱密码，已被管理员拦截`，页面 title `网站防火墙`。
实测（2026-10，国产打包后台）：请求体里出现弱口令直接 **403 自定义页**，请求根本没到应用。

诊断动作（按顺序）：

1. 强口令 vs 弱口令 各打一枪，比对是 JSON 还是 WAF 页。
2. **摸清 WAF 检查哪个键**：弱口令塞进 `pwd` 能过、塞进 `passwd` 被拦 → WAF 只看
   `password`/`passwd`。但再试一次只带 `pwd`（不带 `password`），应用回 `400 参数错误`
   → **换键不是绕过**，只是确认了检查面。
3. **唯一实测有效的绕过：换 Content-Type 走私请求体**
   ```
   Content-Type: application/json   → 403 自定义 WAF 页
   Content-Type: text/plain         → {"code":400,"msg":"验证码错误"}   ← 已经到应用层
   ```
   WAF 只对 `application/json` 与 `x-www-form-urlencoded` 的**请求体**做规则匹配；Go/gin 的
   `ShouldBindJSON` **不看 Content-Type**，照样把体当成 JSON 解析。`application/xml`、
   `application/octet-stream`、甚至删掉整个头，效果相同。弱口令由此恢复可测（一次就验）。
   判据：拿一条已知会被拦的弱口令换头再打一枪，看响应是否从 WAF 页变成应用 JSON。
4. 以下绕过在本类 WAF 上**实测无效**（别花时间）：
   - JSON `\uXXXX` 转义（WAF 会解码后匹配）
   - 重复键换类型（对象、数组、数字在前，全被拦）
   - 全角字符（能过 WAF，但应用不归一化，等于错口令）
   - 表单体 `application/x-www-form-urlencoded`（照拦）
   - 路径变体 `//login` `/./login` `%6cogin` `;.js` `login/`（404 或同策略）
5. 只有连 text/plain 都被拦（少数 WAF 做全量体扫描）时，才写「此入口无法测试弱口令」，转
   「时间侧信道确认用户名」+「换投递面」。

## 2. bcrypt 时间侧信道确认用户名存在

应用对存在/不存在用户回同一句 `用户名或密码错误` 时，用耗时区分：bcrypt 只对**存在的用户**
做哈希校验，多约 100ms。

```text
各测 4 次取中位（每次都新取验证码，400 的样本丢弃）：
  存在的 admin        0.31–0.37s
  随机串 nonexist123  0.21–0.25s
  → admin 存在
```

单次噪声大（网络抖动可达 1s+），只取**中位**、只比**同一时段**的两个样本。
确认用户名后只上**场景化短字典**：品牌名/项目名 + 年份 + 大小写数字符号（几十个量级），
不上大字典；中不了就换面，不要扩字典。

## 3. 验证码层

- **一次性判定**：同一个 `captcha_id` + 同一个正确 code 连提两次；第二次回「验证码错误」= 一次性。
- **校验顺序**：先验码后验凭据（错码 400、对码错密 401）。脚本必须「取码→识别→提交，失败重来」，
  不能缓存码复用。
- **一次性 ≠ 不可并发：验证码竞态（本类实测最值钱的一招）**。校验与删除通常不是原子操作——
  同一个 `captcha_id` + 同一个正确 code **同时**发 20 个请求，**8~13 个能过校验**，其余回
  `请求过于频繁`。并发压到 5 左右既稳定又不触发限速，于是**一次 OCR 可换 5~10 次口令尝试**，
  吞吐从 ~0.7/s 提到 ~2.6/s。实现：线程池同发、同 cid、同 code、不同口令。
  先跑一轮 20 并发确认竞态存在（数一数有几个响应不是「验证码错误」），再定并发数。
- 4 位字母数字图形码用 ddddocr，命中约 1/3；先 `convert("L")` + `ImageOps.autocontrast` +
  **3 倍 LANCZOS 放大**再识别，实测升到 **55~60%**。写 5–6 次重试循环，码错就换码重来。
- **目标自己跑 OCR 服务时先白嫖它的**：不少面板站同机挂着 `/image/getcode`（FastAPI+ddddocr 之类）识别接口；把验证码图 base64 直接 POST 过去，命中率常高于本地模型。实测同一批 5/5 全对、下一批全错也会出现，所以仍必须带「码错换码重打同一口令」的循环，不能因为某次全对就以为稳定。
- **数组参数不是验证码绕过，但会泄露版本**：`code[]=x` 这类数组参数在 TP 上抛 TypeError → 500 调试页（页脚/堆栈带框架版本，实测由此拿到 `ThinkPHP 8.1.4`）；校验照样不过，别当绕过，但把版本捡走。
- 现成实现：`scripts/captcha_race_bruteforce.py`（换头 + 竞态 + OCR + 断点续跑，参数化）。
- 滑块/AJ-Captcha 走 `captcha-ocr` / `gocaptcha-automation`。

## 3.5 响应形态：AJAX 头决定你能看见什么

ThinkPHP 后台的登录页是 `$.ajax(...dataType:'json')`；**不带 `X-Requested-With: XMLHttpRequest` 时，服务端走模板分支，任何失败（验证码错 / 口令错）都回同一个 HTML 登录页**——爆破脚本分不清是码错了还是密码错了，整轮字典等于空跑。

```
缺 XHR 头 → 200 text/html（登录页）      ← 无法判层
带 XHR 头 → 200 {"code":-1,"msg":"验证码错误"} / {"code":-1,"msg":"用户名或密码错误"}
```

- 每次尝试的**自证**：拿到 `用户名或密码错误` 才说明这一发真的验到了密码；拿到 `验证码错误` 或 HTML 就换码重打同一口令（实测 OCR 时好时坏，同一服务连续 5 个全对、下一批全错都出现过）。
- **成功判据从页面 JS 里抄**，不要假设 302。本案页面 `if(data.code==0){location.href='/admin'}` —— 成功是 `{"code":0}` + 200，按 302 判会漏掉所有命中。
- 小字典（几百条）必须带「验证码错就重试」循环；不带重试时 226 条里可能一半是码错，等于只测了 100 多条。

## 4. IP 白名单层（另一类墙）

回包是 `当前IP不在登录白名单中`（或其他固定中文）时：
- 该判断在**凭据之前**，换任何用户名/口令都不会有差别 —— 别浪费请求。
- XFF / X-Real-IP / True-Client-IP / CF-Connecting-IP / Forwarded、路径变体、`Host:` 变体
  全部实测无效（应用取 socket IP 或 nginx 覆盖后的头）。
- 真正的破法只有两条：拿到白名单内的出口 IP，或拿到同机 shell 后从 localhost 打。

## 4.5 SPA 壳开着、API 在另一个域（umi 远程 baseURL）

管理页 200 + 全路径同一份 HTML fallback 时，**先从 bundle 抽 `UMI_APP_API_URL` / `baseURL.concat(host,"/api")`**，再对那个 host 做登录。
别在 SPA 原点上 POST `/api/login` 浪费轮次。

两种 403 不要混：

| 响应 | 意思 |
|---|---|
| SPA POST → 自定义防火墙 HTML / 405 | SPA 静态或 SPA 侧 WAF，不是真 API |
| API host 全路径 nginx `403` len≈146 | **出口/地域类门**；换国内住宅（或对方允许类）后应出现应用 JSON |

应用层活了之后：

- 错文 `Invalid email or password` → body 用 **`email`**（不是前端 i18n 的 username 占位）
- 短喷后 `429 Too many login attempts` → 换出口，别死碰同 IP
- 无 token：`401 Not authorized, no token`；有 token 才算会话 true

详见 `admin-panel-access-gates` §7 + `references/umi-remote-api-geo-gate-2026-11.md`。

## 5. 判定表

| 现象 | 结论 | 下一步 |
|---|---|---|
| 自定义 WAF 页（弱口令） | 请求未到应用 | 强口令确认链路 → 转投递面 |
| 同句错误 + 耗时差 ~100ms | 用户名存在 | 场景化短字典 / 换面 |
| 同句错误 + 耗时无差 | 用户不存在或统一哈希假校验 | 换用户名 |
| `400 参数错误` | 字段名不对 | 去懒加载 chunk 找请求对象 |
| `验证码错误`（码正确） | 码已消费 | 每次新取码 |
| `当前IP不在登录白名单中` | IP 门禁在凭据前 | 找白名单 IP / 同机 shell |
| API 全路径 nginx 403 len≈146（VPS） | 出口类门，非口令 | 换住宅/目标国出口再打 |
| `Invalid email or password` | 字段是 email | body 改 `email`，别死用 username |
| `Too many login attempts` / 429 | 限速已触 | 换出口；停同 IP 喷 |

## 6. 吞吐与止损线

- 单 IP 现实上限约 **2.6 口令/秒**（取码 ~0.8s + 一批并发提交）。
- 换算：3k 口令 ≈ 20 分钟，7k ≈ 45 分钟，10k ≈ 65 分钟。
- **止损线**：≥5k 口令、且覆盖 ≥4 个常见用户名（admin / root / 品牌名 / superadmin）全部 401
  → 判定「随机强口令」，停止扩字典，换面（找泄露源、源码、共用用户表、业务层代理号）。
  2026-10 打包后台 7300 发全败后按此止损，省掉 10 小时无意义大字典。
- 每轮把「用户名 × 口令数 × 结果」写进案卷：**负结果本身是结论**，也是止损依据。
- 试过主站账号能否登同一后台（共用用户表的验证）—— 401 就说明不共用，别再猜。

## Pitfalls

- SPA fallback 200 全路径同一份 HTML ≠ API 在本域；先抽 `UMI_APP_API_URL`。
- VPS 上 API nginx 403 就宣布「API 死了」——先用一条住宅出口做对照。
- 别把「403 自定义页」当成「账号被锁」或「口令错」，先看页面 title/正文。
- 单条口令回 `400 参数错误`（而非 401）不是命中，多半是残余 WAF/策略校验，别当线索追。
- 别在 WAF 弱口令规则上做绕过军备竞赛：本类规则是服务端字符串匹配，编码花招基本无效。
- 用时间差判存在性时，**验证码错误会污染计时**（400 比 401 快），必须重试到拿到 401 再计时。
- 登录成功口径是**拿到可用 token/会话并能调管理 API**，不是「页面跳转了」。
- 回包一直是 HTML 登录页、换什么口令都一样 → 先补 `X-Requested-With: XMLHttpRequest` 再看 JSON，别当「口令全错」。
- 成功判据不要照抄「302 跳转」：很多国产后台成功回 `{"code":0}` 200，302 判据会把命中全漏掉。

## 支持文件

- `references/measured-2026-10.md` —— 本案实测数值：WAF 文案、各绕过结果、时间样本、图形码命中率。
- `references/packpanel-2026-10-campaign.md` —— 打包后台整役记录：换头绕过的发现过程、竞态数据、
  7300 发覆盖表与止损结论、同时排掉的其它面。
- `scripts/captcha_race_bruteforce.py` —— 换 Content-Type + 验证码竞态 + ddddocr 的通用爆破器。
- `references/cloud-tp-panel-2026-11.md` —— ThinkPHP(Cloud/TP8) 面板实测：XHR 头、JSON 成功判据、验证码 OCR 波动与重试。
- `references/umi-remote-api-geo-gate-2026-11.md` —— umi 壳 + 远程 API 出口闸速查（完整版在 admin-panel-access-gates）。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `captcha_race_bruteforce.py` | captcha_race_bruteforce.py — 图形码 + WAF 登录面通用爆破器 |

```bash
cd /root/.hermes/skills/security/admin-login-wall-triage/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
