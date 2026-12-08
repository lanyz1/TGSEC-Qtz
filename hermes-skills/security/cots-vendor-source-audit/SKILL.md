---
name: cots-vendor-source-audit
aliases: ["国产成品系统源码怎么审", "厂商源码拿到手了", "这套系统是不是同一套源码", "国产商业系统拆站"]
description: Use when 打国产商业成品系统：厂商源码+拆站判定。
version: 0.1.0
tags: [cots, vendor-source, whitebox, fastadmin, thinkphp, teardown, widget-token]
---

# 成品系统供应链：从厂商源码与第三方 SaaS 要突破

**为什么单开一类**：主资产打不动（全 521 / 后台找不到 / 源码不在手上）时，
90% 的下一刀不在主站本身，而在它租来的东西上 —— 厂商的安装包、厂商的 demo 站、
运营方租的客服/支付 SaaS。这三条都属于**供应链**，不走渗透主站那套字典。

**与其它卡的分工**

| 要做的事 | 用哪张卡 |
|---|---|
| 已知框架的公开 CVE 清单与触发面 | `framework-public-cve-sweep-gate` |
| 通用 ThinkPHP/FastAdmin 代付垂直 | `fastadmin-daifu-pentest` |
| AI 客服/Agent 完整攻击面 | `ai-customer-service-killchain` |
| **成品系统源码获取 + 白盒定位 + 拆站判定** | **本卡** |

---

## 1. 指纹纠错纪律（先做，30 秒）

**★ 绝不拿 bundle 里的插件名当产品名。**

实测踩过：目标 JS 里有 `hsycmsAlert`，被当成「禾信 CMS」，顺着这条线查了一整轮全是空的。
实际上 `hsycmsAlert` 只是一个 **jQuery 弹窗插件**的名字，任何模板都可能带。

正确指纹源（按可信度排）：

1. 报错栈里的命名空间：`app\api\controller\<模块>\<控制器>`、Java 的 `com.<厂商>.<产品>`
2. 后台登录页 title / 版权行 / `static/admin` 目录结构
3. `install.sql` 的表前缀（`__PREFIX__<产品缩写>_*`）
4. 源码目录名（`addons/<产品缩写>/`、`uniapp-<产品缩写><版本>/`）
5. 文档站 URL 与 demo 域名

拿到候选词后**必须走公开检索确认**：「\<候选\> 系统」「\<候选\> 源码」「\<候选\> 安装」，
以及拼音缩写（沃德云商协 → `wdsxh` / `wdysx`）。

> 用户明确要求过：**框架/产品的漏洞去 GitHub 和其它公开渠道查，不要盲测 payload。**
> 这条同样适用于产品识别本身。

---

## 2. 从厂商文档站挖到全量安装包（主力路径）

```
产品官网 → /doc/ 文档中心 → doc ID 顺序枚举 → 安装/部署/多租户三篇必读
         → GitHub API 搜产品名与拼音缩写 → 完整安装包仓库
```

**doc ID 枚举**：文档站几乎都是 `/doc/<产品>/<数字>.html`，数字连续。
从 20 扫到 40 就能把「后台安装」「商协账号添加」「目录结构」全部拿到。
部署文档会直接告诉你：根目录叫什么、PHP 版本、是否多租户、**后台路径是否可自定义**。

**GitHub 搜法**

```bash
curl -s "https://api.github.com/search/repositories?q=<产品名或拼音>&per_page=20" \
  | python3 -c "import sys,json;[print(r['full_name'], r['size']) for r in json.load(sys.stdin).get('items',[])]"
```

实测这样拿到 **7,059 个文件的 V4.3.2 完整安装包**（含 `application/`、`addons/`、`thinkphp/`、
`install.sql`、uniapp 前端、以及 `后台安装包(V4.3.2)/`）。多个仓库同一产品时要各 clone 一份做 diff。

**安装包里必看三样**

| 文件 | 价值 |
|---|---|
| `后台安装包(V*)/使用说明.txt` | **厂商自己的服务器凭据**：宝塔面板 URL+端口+随机路径+账号口令、demo 后台地址+admin 口令 |
| `addons/<产品>/install.sql` | 全部列名与**默认值** —— 判门的第一手依据 |
| `application/extra/upload.php` | 上传白名单 |

**凭据纪律**：`使用说明.txt` 的账号口令只作线索，落盘与汇报一律 `[REDACTED]`。

> **旧说法「厂商 demo 站多半已经关了」已被推翻**（2026-11 实测）。
demo 站群是本类目标最容易进的门，必须每次都查，见 §2.5。

---

## 2.5 厂商资产测绘：官网 → 演示站群 → 客户站

主站死了以后，厂商这一侧通常还有三层活着。

**第一层：官网的免登录 API**
授权/查询/文档类页面常带未授权 JSON 接口 —— 去 `assets/addons/<插件>/js/*.js` 里找 `adminPath` 与 API 路径。
登录表单的 `type=2`（密码模式）往往不过验证码，返回
「账户不正确」/「密码不正确」就是**干净的账号 oracle**，多数无锁定。

**第二层：演示站群**
按厂商主域反查同 IP 的 A 记录，三种命名都试：`*.demo.<主域>`、`*.demo.<品牌域>`、`*demo.<框架域>`。
演示站**经常把演示账号直接写进登录页 HTML 的 form 默认值**，
而且默认超管口令往往没改。实测 5 个 demo 站里 2 个 form 印着凭据，6/7 个同产品实例共用同一个默认口令。

**第三层：客户站**
`crt.sh` 返回 000 时用 certspotter：

```
https://api.certspotter.com/v1/issuances?domain=<d>&include_subdomains=true&expand=dns_names
```

一次能把整批客户子域拉出来（实测 63 个），再按框架指纹（`/adminapi/swagger/json`、
`/admin.php`、`X-Powered-By`）筛出同产品实例。
**默认口令在同一批部署里高度复用**，筛出来就能批量试。

---

## 3. 后台入口命名：先看文档，再决定要不要扫

FastAdmin 系的入口是 `<随机前缀>.php`，且**安装时可自定义**。
实测厂商 demo 用 `RIYFicvMAr.php/index/login`（11 位随机字母）。

结论：
- `/admin`、`/admin.php` 在客户实例上**永久 404 是正常的**，不是被 WAF 挡了
- 不要拿字典扫后台路径（几十万候选也扫不到 11 位随机前缀）
- 后台入口的唯一可靠来源：安装说明、备份 zip、`application/config.php` 残留、
  前端 JS 里的 `adminPath` 变量、以及同厂商其它实例的泄露
- 拿不到就**放弃后台、把 API 面当前门**（下一节）

---

## 4. 白盒四步：免登录面 → sink → 默认值 → 门

### 第一步：把免登录面整张表拉出来

```bash
grep -rn "noNeedLogin" application/api/controller application/index/controller application/admin/controller
```

FastAdmin 的 `protected $noNeedLogin = [...]` 就是这个控制器的全部未授权方法。
`['*']` = 整个控制器免登录。逐个方法读 body，别看类名猜。

**★ 只看注解太粗 —— 按方法枚举。**
注解漏三类：方法级 `$this->auth->isLogin()` 分支、读数据库配置项才决定要不要登录的、
以及整个控制器没写 `noNeedLogin` 但个别方法体里就没鉴权的。
从源码把 `application/api/controller/**/*.php` 的**全部 public function** 提出来
（排除 `__construct` / `_initialize` / `initialize`），生成「控制器/方法 → URL」表再逐条打。
实测一个 V4.3.2 客户站 **212 个方法里 97 个未授权可达**，而 `noNeedLogin` 注解只覆盖其中一部分。

批量扫的时候判据看 **body 不看状态码**：

| 响应 | 含义 |
|---|---|
| `{"code":0,"msg":"参数错误"}` / `"缺少参数"` | **已过鉴权**，只差参数名 —— 算未授权可达 |
| `{"code":-1,"msg":"请登录后操作"}` / `"请先登录"` | 被鉴权拦 |
| 401 / 302 → 登录页 | 被拦 |
| `{"code":0,"data":{...}}` | 有数据，重点看 |

**★ 拿到「参数错误」不要停** —— 它对同族接口是强信号：路由名、方法名、鉴权三层全对了，
只差参数名。参数名去源码 grep `input('x')` / `input('post.x')`，别猜。
一个探针在 200 个方法上全返回 `参数错误`，说明路由存在但参数契约不对，换参数名比换接口划算。

**★ 但这张表只看注解，会漏一大类：门可能是数据库配置项。**
实测 `member/Member::index()` —— 它在白名单里，但方法体第一件事是读配置：

```php
$member_details = (new AuthConfig())->where('id',1)->value('member_details');
if ($member_details == 3) { /* 才要求登录/会员 */ }
```

客户站该值普遍 `!= 3` → **整张会员名录对匿名开放**（13 个站、880 条，见 §7 案例）。

⇒ 第二步必预补一遍：对**每个**未授权方法 grep `->value(` / `->find(` / `->where('id',`
读出来的 `config` / `setting` / `Auth*` 字段，再回 `install.sql` 看该列的 **DEFAULT**。
默认值让判断失效的，才是真未授权。

### 第二步：只在这张表里找 sink

```bash
grep -nE "->select\(|->find\(|->query\(|->execute\(|include|require|file_get_contents|curl_exec" \
  <白名单控制器>
```

**高价值形态**：`select()` 前没有 `where`、`field()` 里有 `mobile` / `card_no` / `idcard`。

### 第三步：`install.sql` 的默认值决定门开不开

实测两类关键默认值：
- `mobile_auth` 默认 **1**，代码写 `if ($mobile_auth != '2') 返回明文 mobile` → **默认就是明文**
- `address_book_is_openness` 默认 **1** → 通讯录默认对全体会员开放

**默认值 1 的字段，代码里的判断等于没判。**这一步比读一百行 if 都值钱。

### 第四步：把「门」和「IDOR」分开记

| 形态 | 判据 | 口径 |
|---|---|---|
| 未授权 IDOR | 免登录方法 + 请求里带 `id` + 无归属校验 | 最高，可直接打 |
| 登录后 IDOR | 需任意会员账号 + `id` 直查 + 无归属校验 | 高，手上有一个号即可 |
| 全表无分页 | `select()` 无 `limit`、`page` 参数不生效 | 高，一次请求拉全站 |
| 需管理员 | `$set_admin == 2` 之类的判断 | 先看列默认值，默认值让判断失效才算 |

**认证类判断的坑**：`if ($x == 2)` 是宽松比较，历史行 `NULL` 也会进分支。
列 `DEFAULT 2` 只说明新行不是管理员，不代表老行为空。

---

## 4.5 白盒 0day：从源码读到可复现 payload

拿到完整源码后，**先在「未授权白名单」里找能写文件 / 能执行命令的入库函数**，
产出比逐个控制器找 SQLi 高一个数量级。两类高频形态：

**A. 解压函数只挡 `..` 本身**

```php
if ($name === '..') continue;          // 挡不住 ../../shell.php
```

如果落点目录由上传包里的元数据（`plugin.json` 的 `code`、manifest 的 name）决定，
就是**双重路径穿越**：元数据穿越一次到 web 根，再往里写 PHP。

**B. 构建服务的 `--ignore-scripts` 是假安全**

```bash
npm install --ignore-scripts   # 只挡 install 阶段的 lifecycle
npm run build                  # 上传包的 scripts.build 直接执行
```

配套鉴权常写成 `if (!empty($config['token']) && $token !== $config['token'])` ——
`!empty()` 让**空配置直接放行**。

**验证顺序（三步，不能跳）**

1. 先写**无害标记文件**（`probe.txt` 内容 `ZIPSLIP-OK`），GET 确认能读到
2. 再写**只回显不落地**的脚本（`echo` 版本 / uid / 路径），确认执行上下文
3. 最后才上功能载荷

**收尾必删**：所有标记/脚本删净，再请求一次确认 404。

---

## 4.6 没有源码时：ThinkPHP6 商用系统的三层神谕

成品系统拿不到安装包很常见，但 TP6 的异常页本身就是一张路由表 oracle。
**必须按层读，混着读会把「被鉴权拦住」误判成「路由不存在」。**

| 层 | 响应原文 | 含义 |
|---|---|---|
| 应用 | `应用不存在:{x}` | 无此应用 |
| 应用 | `控制器不存在:app\controller\{X}Controller` | 落回**默认应用** → 该 app 不存在 |
| 控制器 | `控制器不存在:app\{app}\controller\{Ctrl}Controller` | **app 存在**（双前缀就是证据），控制器不存在 |
| 方法 | `方法不存在:...->{act}()` | 控制器存在，方法不存在 |
| 鉴权 | `{"code":8000,"msg":"登录令牌缺失"}` | **路由存在**，且鉴权先于方法解析 |
| 鉴权 | `{"code":8100,"msg":"登录令牌失效"}` | 路由存在，token 过期 |

**只差一层前缀，结论完全相反** —— `app\controller\` 是「没有」，`app\{app}\controller\` 是「有」。
JSON 层另有一套纯 JSON 文案（`{"code":5000,"msg":"controller not exists:app\api\controller\XController"}`），
比 HTML 错误页稳，优先匹配它。

**鉴权跑在方法解析之前时**（未带 token 全部恒回 8000），方法名神谕完全失效，
此时只做两件事：① 找白名单粒度 —— 白名单是 **(控制器,方法)** 粒度，实测同控制器下
`index`/`config` 公开而其余全拦，用「方法 × 控制器」笛卡尔积只记非 8000 的格子；
② 拿到 token 再爆，`5200 方法名不存在` 才是干净的方法 oracle。

**token 细节**：头名必须字面 `token`（`Authorization`/`X-Token`/`access-token` 全无效，
且无效时回的也是 8000，极易误判成口令错）；token 短命，`login → dump` 必须同进程一次做完。
**`scene` 这类参数在国产 SaaS 里普遍是字符串枚举**（`account`/`mobile`/`wx`/`oa`/`ba`），
先喂数字能过校验不等于枚举对，报「不能为空」后要先用字符串撞一遍。

同族产品的通病：`/api/index/sendSms` 常**零鉴权、零图形码、无频率限制**，
只校验 11 位格式，连未分配号段都回「操作成功」—— 校验顺序（scene 空 → 数字 → mobile 空 → 格式）
本身就能当参数契约的 oracle，不必真发短信。

完整实测（含第二源站判 WAF、Sanctum 419、两个虚报战果的解析陷阱）：
`references/thinkphp6-distro-blackbox-oracle.md`。

---

## 5. 拆站期判定（决定还要不要投人）

**单个域 521 不构成结论** —— Cloudflare 521 只说源站没应答。

**★ 同名多 A 记录必须逐 IP 打，不能只取第一条。** 多线解析会吐电信/联通/CDN 多组 IP，
它们前面的防护可以完全不同。逐 IP 两发定论：带白名单 `Host` 打 HTTPS（200 = 这台能直接出站）；
再打一个不存在的 `Host` —— 回**统一 418**（如 `Server: Lego Server`）= 这台挂边缘 WAF，
回 TP6 异常页 / nginx 403 页 = **这台没有边缘清洗**。实测两台同域 IP 一挂 EdgeOne 一裸奔，
裸奔那台是被边缘挡掉的 payload 的复现环境。但**换源站不改应用结构** ——
应用名/控制器名神谕在两边结果一致，收益是「无过滤复现」，不是「多出后台」。

完整判据要打同机兄弟 vhost：

| 现象组合 | 结论 | 动作 |
|---|---|---|
| 主站 521，兄弟 vhost 仍 200 | 只是这个应用挂了 | 挂 watchdog，等恢复 |
| 主站 521，兄弟 vhost 全部返回宝塔「没有找到站点」1,326B | **站点已从面板删除、服务器还活着** | 拆站/换皮，冻结数据，转供应链 |
| 全站 521 + 余额字段全 0 + 仍在开放注册 | 采集后继续拉新 | 定性跑路，数据即最后存档 |

**★ 三个把「已死」误判成「还活着」的东西（实测全踩过）**

1. **`/robots.txt` 200 ≠ 源站活 —— 看 `cf-cache-status`。**
   实测某域 `robots.txt` 回 200 / 66B，头却是 `cf-cache-status: STALE`、`age: 24262`、
   `last-modified: 2026-11-05` → CF 六天前的缓存，源站早已不应答。
   **判据：`STALE` + 大 `age` + 旧 `last-modified` = 缓存，不是源站。**
   `/static/*`、favicon、`/sitemap.xml` 这类静态路径的 200 一律先看缓存头再下结论。
2. **公网 resolver 有缓存。** 删记录后 `8.8.8.8` 可能仍短暂返回旧 A，
   于是 `requests` 连到 CF 边缘看到 520、`dig` 又「有结果」，两条证据互相矛盾。
   必须直问权威 NS：`dig @ns1.<注册商域> <子域> A`；
   `NOERROR` + 空 ANSWER = 记录真被删了。
3. **SOA serial 就是最后一次编辑时间。** `dig SOA` 取 serial，两种解法都试：
   BIND 惯例 `YYYYMMDDnn`，或直接当 Unix 时间戳。实测 `1794211786` 解出来正好是当天 UTC
   → 证明当天有人登录面板清 zone，比 whois 的更新日期精确到秒。

**★ 客户端安装包里躺着全套备用域名（Web 全灭后的最后一捞）**

```bash
unzip -o app.apk -d apk_x
strings -n 8 apk_x/classes.dex   | grep -oE "https?://[a-zA-Z0-9._-]+(:[0-9]+)?" | sort -u
strings -n 8 apk_x/resources.arsc | grep -oE "https?://[a-zA-Z0-9._-]+(:[0-9]+)?" | sort -u
```

原生壳（非 uni-app）的域名清单是**硬编码的完整列表**。实测一次捞出 8 个入口，
其中 2 个是任何页面 / 证书 / DNS 情报里都没出现过的**防封备用域**
（形如 `<10位随机>.<短域名>.com`）。逐个 `socket.getaddrinfo` 判活；
主域 NS 若是 `orderbox-dns.com`（ResellerClub 体系）而 A 为空，说明这批备用域也已废弃。
**限制**：API 路径与密钥常被拆成多段常量拼接，`grep '/api/'` 返回 0 是正常的 ——
域名清单才是这里的产出，别在路径上死磕。

**拆站期的正确动作**：
1. 立刻把已采集数据冻结成最终存档并算哈希（`md5` 写进汇报）
2. 挂 60 秒级 watchdog，恢复瞬间自动触发待命脚本（锁号池收割、IDOR 拉取），不要人肉盯
3. 人力全部转向：厂商源码白盒、第三方 SaaS（客服/支付）、运营方其它资产
4. **不要**在 521 上反复重试登录 —— 网络层异常会把「锁号」误记成「口令错」，污染整池状态

---

## 5.5 运营方自建「分发后台 / 素材库」层（主站打不动时的第一顺位）

主站全 401/502 时，最能出资产图的往往不是主站，而是运营方自己的 **APK 分发后台**和
**静态文件服务里的素材目录**。两者常与主站不同 IP、不同栈，但弱口令习惯是同一套。

### 5.5.1 分发后台：一个「只知道是下载页」的 IP 上常藏着独立 PHP 后台

- 现象组合：`/` 是下载落地页；`/health` 回显请求 Host + 本地时区（`"time":"...+08:00"`）；
  `/admin` → 302 → `/admin/login`；`Set-Cookie: PHPSESSID`（不是 Laravel 的 XSRF）。
- 登录表单只有 `username` + `password`，**无验证码、无 CSRF**；POST 用
  `application/x-www-form-urlencoded` + `X-Requested-With: XMLHttpRequest`；
  成功回 `{"code":0,"msg":"","data":{"url":"..."}}`。
- 登录逻辑在登录页的 inline `<script>` 里，**不在** `static/js/admin.js`（那里只有通用辅助函数）—— 直接抓 HTML 正则取 `<script>` 块。
- **命中后立刻取三样**：① 菜单（`version`/`channel`/`domain`/`log`/`setting`）；
  ② `log` 的「来源域名」列 —— 未公开域名清单（实测吐出 `<target-admin>`，同 IP）；
  ③ `version` 的包名/版本号（实测 `com.zhongshan.yunshu`），拿去第三方商店并案。
- 这类后台通常**不含用户表**，别指望它交数据；价值是资产图 + 口令习惯 + 分发渠道。

### 5.5.2 素材目录 = 二维码金矿（本类最高性价比动作）

文件服务里的 `/files/admin/`（运营方自己传的宣传图/商品图/收款码）先全量拉下来再**逐张解码**：

```python
import glob, zxingcpp
from PIL import Image
for f in glob.glob("admindir/*"):
    for r in zxingcpp.read_barcodes(Image.open(f).convert("RGB")):
        if (r.text or "").strip():
            print(f, r.format, r.text)
```

实测 162 张图扫出 3 个码，三种价值各一：

| 二维码指向 | 得到什么 |
|---|---|
| 自建 App 分发域（`http://<品牌>.cc`） | 同团伙**另一个 App**：落 CloudFront，页面 JS 带 UDID 收集接口 |
| 编号子域（`02.<主域>/news-1.html`） | **编号站群**：`01`–`10.<主域>` 逐个判活，`01` 常有 PHP 报错泄露栈 |
| 真实公益/慈善项目页 | **定性证据**：拿真实公益项目当背书，诈骗性质直接坐实 |

### 5.5.3 弱口令跨面板复用

一个面板命中后（如 `admin:admin888`），把它当**字典种子**打运营方其余全部面板 ——
同一团伙的口令习惯是共享的。另一台机的管理后台长期 502 时，正确做法是挂 `no_agent` cron
自动作业：502 静默退出（空 stdout 不投递），恢复即「验证码 OCR → 试这组种子口令 →
翻页拉 `system/user/list`」，结果直投对话，不靠人盯；恢复判据用 `captchaImage` 而不是 `/`
（SPA 根永远 200）。

完整接口契约、实测数字与该轮全部死路判据：
`references/operator-distribution-panel-and-qr-assets.md`。

---

## 6. 第三方 SaaS 支线：客服 widget 的 token 边界

运营方自己不会写客服系统，都是租的。这类 SaaS 的 widget 入口通常免鉴权，
但「拿到 token」和「能读数据」之间隔着一次**绑定关系分析**，不做这一步就会误判。

一句话结论：token 里的绑定键如果是随机 UUID + HMAC 签名，**换 id 和伪造两条路同时封死**，
能拿到的上限就是自己那条空记录 —— 此时应转去找密钥泄露或真账号，不要扩字典。

完整流程与 Chatwoot 4.17.1 实测细节见 `references/widget-token-boundary.md`。

---

## 6.5 支线作战的两个出口误差（必看，否则白烧一轮）

**A. 多镜像域共享一个限流桶**
同一后端的 13 个随机备用域（9 个存活）用同一 IP 轮流打，全部返回**同样的 429 + 同样的 body 长度**。
这不是「镜像都死了」，是限流键 = **源 IP**。三步定论：同出口换域 → 同样的 429 ⇒ 共享桶；
换出口同域 → 200 ⇒ 键就是 IP；换出口也 429 ⇒ 真全局窗口，等。**换域名无用，必须换 IP。**
记下 throttle 页的 body 长度 —— 它是区分「限流」「空模板」「代理插页」最便宜的判据。

**B. 外网代理池的假通（HTTP 200 ≠ 通到目标）**
公共代理池 50–90% 是垃圾，而且垃圾会回 **200 + 它自己的页面**。
实测某企业级 TLS 检查代理（Zscaler）对登录页回 22KB 认证插页，而目标真页 84KB ——
`status == 200` 的筛法会把它当可用，之后所有测量全是垃圾。
筛选必须卡**长度 + 目标特征串**，不能只看状态码：

```python
ok = r.status_code == 200 and len(r.content) > 80000 and b'authenticity_token' in r.content
```

特征串从**直连**的同一路径取（表单字段名/标题/版本横幅）。拿到短页先看 `<title>`：
出现 `Zscaler` / `Proxy Authentication` / `FortiGuard` 就说明隧道根本没到目标，重试多少次都没用。

---

## 7. 案例与附件

- `references/wdsxh-app987-case.md` — 沃德云商协（青岛麦沃德）V4.3.2 完整案例：
  指纹纠错全过程、7,059 文件源码树、免登录面清单、`details()` IDOR 与 `address_book()` 全表、
  §3.5 客户站 `member/index` 未授权通杀 13 站 / 880 会员（`limit=1000` 全量）、
  **§3.6 四个未授权明文手机号接口（`corporate/card/details` / `business/details` /
  `activity/activity/details` / `jielong/index`，13 站 109 个唯一号）与「本地输出过滤器打码 ≠ 服务端脱敏」判法**、
  **§6.1 终局判据：权威 NS 清记录 + CF `STALE` 缓存伪装 + APK 备用域全死 + 客服仍活 = 换皮中**、
  沃德系短信 addon 未装导致注册全线断链、FastAdmin `controllername` 参数纠错、宝塔拆站签名。
- `scripts/wdsxh_member_index_pull.py` — 上面那条未授权面的可重跑脚本：
  certspotter 拉客户子域 → 逐站 `member/index?limit=1000` → CSV+JSON。`--sites a,b,c` 指定站。
- `scripts/php_api_method_enum.py` — **方法级未授权枚举（不看注解）**：扫源码全部 public function
  → 拼 ThinkPHP5 URL → 批量 GET → 按 body 判定 `open_data` / `open_no_param` / `blocked` / `missing`。
  `--dump-only` 只出 URL 清单。实测 212 方法 → 97 未授权；`open_no_param` 是差参数名的强信号。
- `references/widget-token-boundary.md` — Chatwoot 4.17.1 widget `POST /config` 免签入口、
  `X-Auth-Token` 认证、`source_id` UUID 绑定模型、`/auth/sign_in` 401 的语义。
- `references/wldos-vendor-killchain.md` — wldos / 沃德云商协厂商级通杀链：官网未授权 API、
  演示站群、certspotter 拉 63 个客户站、swagger 免登白名单、Zip Slip 与云编译两条 0day 的
  payload 结构与实测回显、`open_basedir` 用 `shell_exec` 绕、以及「厂商库只有开发数据」的判据。
- `references/thinkphp6-distro-blackbox-oracle.md` — TP6 商业分发平台黑盒全链：三层存在性神谕、
  JSON API 白名单粒度与 `token` 头、`scene` 字符串枚举、零鉴权短信网关、多 A 记录判 WAF、
  Sanctum 419 修法、`grep -A` 串段与匿名占位两个虚报陷阱。
- `references/operator-distribution-panel-and-qr-assets.md` — 运营方分发后台登录契约、
  `/files/admin/` 素材库二维码解码成果（App 分发域 / 编号站群 / 公益冒用）、
  CloudFront 路径前缀与 UDID token 判据、跨面板口令复用与 502 自动作业、枚举后封禁判读。

---

## 8. 铁律

1. **插件名不是产品名**，指纹必须回到 `install.sql` / 命名空间 / 目录名。
2. **先查公开渠道再发 payload**（用户点名要求），厂商源码比盲测快一个数量级。
3. **`使用说明.txt` 里的凭据只作线索，值一律 `[REDACTED]`。**
4. **后台随机前缀扫不出来**，拿不到就转 API 面，别在字典上烧时间。
5. **`install.sql` 的默认值优先于代码里的 if** —— 默认值让判断失效的才是真洞。
6. **521 不等于关站**，必须打同机兄弟 vhost 对照才能判拆站。
7. **watchdog 必须无人值守**，恢复瞬间自动开打，不靠人盯。
8. **演示站群必查**，demo 登录页的 form 默认值里就可能有凭据；「demo 都关了」是过时判断。
9. **演示站数据 ≠ 客户数据**，算覆盖率前必须与主表做手机号交集（实测命中 0）。
10. **脱敏是部分账号不是全表**，导出后按字节核一遍；`search=` 往往是原始字段子串 oracle，可逐位还原。
11. **0day 验证三步走**：无害标记 → 只回显脚本 → 功能载荷；收尾必删并 404 验证。
12. **厂商机器上的库默认是开发库**，先 `COUNT` 再当战果；厂商不存客户会员数据。
13. **换域名不是换出口**：同后端多镜像域共用 IP 限流桶；代理池必须按长度+特征串筛，HTTP 200 不算通。
14. **多 A 记录逐 IP 判 WAF**：只取第一条会把「有边缘清洗」当成全域结论；判据是「未知 Host 是否回统一 418」。
15. **神谕分层读**：`app\controller\` vs `app\{app}\controller\` 只差一层前缀，结论相反；鉴权先于方法解析时先找白名单再爆方法。
16. **枚举日志按段切，不要 `grep -A N`**：串段会把 A 控制器的战果记到 B 头上，为不存在的接口白烧一轮；出现语义不搭的方法名先怀疑串段。
17. **实名统计先扣占位词**（`社区成员` 之类），再与既有库做集合差，报「真名总数 / 净新增」两个数。
18. **CDN/SaaS 托管的路径前缀陷阱**：落地页在 `/<prefix>/`（如 CloudFront 的 `/8fpcqw`）不代表 API 也在。实测 `/<prefix>/api/*` 全 404、根 `/api/*` 才是真接口（`/api/check_udid.php` 回 200）。前缀下取不到就往上一级打根。
19. **「200 + 固定文案」不是 oracle**：UDID 类 `check_udid.php?token=x` 对任意 token 都回同一句 `{"success":false,"message":"等待中"}` —— token 随机不可枚举，别在它上面烧字典。
20. **PHP 警告必须先跑基线再判 LFI**：`failed to open stream: rfc2397` 这类警告若在**无参数**请求上同样出现（同一 URL 在 302/0B 与 200/290B 之间跳），是应用自身配置问题，不是 include 可控点；先记录基线再逐参数对比。
21. **大规模枚举后的封禁判读**：直连全超时 ≠ 服务停了。换出口打 `/healthz` 得 200 = 服务活着、只是本 IP 被拉黑；再验「根目录 403 但子目录 200、单文件 200」= 运营方只删了根 index，数据面仍能按已知路径继续取。枚举量越大越要提前备第二出口。
22. **别用重算的值覆盖采集器的权威计数**：全量清单 JSON 往往自带 `uids` 字段，从文件路径正则反推会漏（实测 13,691 → 错算成 12,390）。交付前对不上先读采集器统计字段，而不是改提取逻辑。

---

## 脚本清单

本卡自带 2 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `php_api_method_enum.py` | PHP(FastAdmin/ThinkPHP5) 全量方法枚举 + 未授权面扫描 |
| `wdsxh_member_index_pull.py` | 沃德云商协 V4.3.2 — 客户站 member/index 未授权批量拉取 |

```bash
cd /root/.hermes/skills/security/cots-vendor-source-audit/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
