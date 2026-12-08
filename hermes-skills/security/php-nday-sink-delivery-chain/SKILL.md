---
name: php-nday-sink-delivery-chain
aliases: ["补丁差分找到点了能不能真打", "nday那个sink能不能利用", "diff出来的调用点能触发吗", "这个补丁能反推利用路径吗"]
description: "Use when 补丁差分找到 sink 要判能不能真打。"
---

# PHP N-day Sink → 投递链三段闸

> 触发补充：补丁差分、unserialize sink、ionCube 加密源码、投递链、WHMCS、商业 PHP 应用 N-day、“只差一步打不通”。
> 面向「只有补丁 / 源码被加密 / 无公开 PoC」的商业 PHP 应用(WHMCS、商业 Laravel、发卡后台、SaaS 后台)。
> 目标：把「补丁差分找到 sink」变成「到底能不能真打」的**可证伪结论**，而不是拍脑袋写"应该可以利用"。

## 0. 三条铁律

1. **sink 可触发 ≠ 可利用。** 必须独立判三段：**① sink 可达 ② 未认证入口可达 ③ 投递可达**(攻击者可控数据能进 sink 的输入)。
2. 三段缺任意一段 ⇒ 定性为**纵深防御型修复**，报告写"当前不宣称可打通"，**禁止写"应可打通/大概率能打/只差一步"**。
3. 每个**负结论必须附原始输出**(调用栈 / 探针日志 / 响应字节数 / grep 计数)，否则不算穷尽。**负结果的证据价值等于正结果。**

## 1. 定位 sink：加密源码也能做

### 1.1 补丁包差分(首选，完全不依赖源码)
- 解包补丁 zip，**先只列变更文件清单 + 每文件字节数变化** —— 商业应用的安全补丁通常只含 3~5 个文件(其余是版本号/常规文件)。
- 重点看核心 lib(如 `vendor/<vendor>/<pkg>/lib/*.php`)。
- **方法表(反射) + 字符串字面量**两版比对：若完全一致 ⇒ 修复是**纯代码结构改动**(换函数 / 加检查)，不是新增方法。
- 文件名 + 微增字节(如 +459B)正是「一行 `unserialize` → `safe_unserialize`」的证据形态。
- 官方 changelog 的内部工单号(如 `WHMCS-27923`)与差分结果对上 = 闭环。

### 1.2 用「同库安全写法」反证漏网点(最强静态判据)
```bash
grep -rn "safe_unserialize" . | wc -l   # 同库几十处安全调用
grep -rn "unserialize(" .               # 只剩 1~2 处裸调用 ⇒ 就是它
```
通用形态：`safe_*` / `Secure*` / `Verified*` 封装**早已存在**而某处仍用裸函数 ⇒ 历史遗漏点。补丁干的就是「把最后一处也换成 safe 版」。

### 1.3 引用点全集表
grep 目标键名(如 `cartccdetail`)→ 逐条分类成表：

| 位置 | 作用 |
|---|---|
| `cart.php:1800` | **唯一写入点**(读表单 → 加密 → 写 session) |
| `Invoice.php:302` | **sink：裸 `unserialize`** |
| `InvoiceController.php:343/347/517/646` | 读点(全 `safe_unserialize`) |
| `stripe.php:257/373/384` | 仅读/删 |

⇒ 立刻能回答「**谁能写这个值**」。写入点唯一 ⇒ 投递链就只有那一条路，攻它。

## 2. 差分执行：确证 sink 的决定性证据(必做)

- 取 A 版(旧，sink 在)与 B 版(新，**只替换一个文件**)，用**同一伪造输入**打**同一路径**。
- 探针命中 A、不命中 B ⇒ 修复点**实测确认**，比"读代码推断"高一个证据等级。
- 配上官方 changelog 工单号 ⇒ 报告 L2 级结论。

## 3. 探针工具(白盒证实 sink / 穷举写入原语)

### 3.1 unserialize 探针(带调用栈)
在框架钩子目录(`includes/hooks/`、plugin、addon、middleware)塞探针：
- 设 `unserialize_callback_func` / 注册回调，命中即把**调用栈 + 时间 + 片段**落日志。
- 产出形态(**PHP 8.3.33 实测输出**，`scripts/unserialize_probe.php` 已验证)：
```
[..] probe_loaded uri=/modules/gateways/callback/tco.php?x_invoice_num=1 ini=__up_cb
[..] uri=/modules/gateways/callback/tco.php?x_invoice_num=1 class=ZzzProbePOC123
#1 unserialize() at /app/vendor/whmcs/whmcs-foundation/lib/Invoice.php:302
#2 WHMCS\Invoice->getGatewayInvoiceParams() at includes/gatewayfunctions.php:1234
#3 getGatewayVariables() at .../CallbackRequestHelper.php:5
#4 CallbackRequestHelper->__construct() at modules/gateways/callback/tco.php:9
```
**#1 就是 sink 行号**；按 `#2/#3` 往上，**Gateway 回调那一帧 = 未认证入口**(callback 目录通常免登录)。
- 探针必须**未命中也留痕**，否则事后无法区分「没跑到」和「跑了没写」。

### 3.2 session 写入探针(穷举写入原语的唯一可靠办法)
- 钩子里注册 shutdown / `fastcgi_finish_request` 回调：快照 `$_SESSION` → 请求结束 diff → 记 `URI + 变更键 + 值长度`。
- **先做灵敏度自校验**：连 `captchaData` / `flash` / `loginPostRedirectUri` 这类小变更都要能记到，才敢用它报负结论。
- 用它跑全站广度扫描(150+ URL = 客户区全动作 + 结账/购物车全流程 + 顶层 PHP + **全部网关回调**)，再过滤目标键。
- 输出形态(**实测**：`GET /clientarea.php | (no session change)`、`POST /cart.php?a=checkout | ~flash 3->3, +cartccdetail len=19 ★TARGET, -uid`)：
  「核心程序对 `<key>` **零写入**；日志中 3 条写入全部来自我方 PoC 脚本」⇒ 该键**无 HTTP 写入原语**(强负结论)。
- 现成脚本：`scripts/session_diff_hook.php`、`scripts/unserialize_probe.php`。

## 4. 投递可达性：写入原语穷尽表(逐项实测，禁止推断)

> 入口可达 + sink 命中，只是链的**两端**；中间那段「可控数据 → sink 输入」才是全部分量。
> 下表按可行性排序，逐项实测，每项都要留原始输出。

| # | 方向 | 测法 | 常见判定 |
|---|---|---|---|
| 1 | 全库引用点 | grep 键名 | 唯一写入点恒经加密/不可控 |
| 2 | 真实业务流程(游客) | 无登录走完整结账/提交 + 探针 | 明文恒为 `a:11:{...字符串...}` ⇒ 反序列化只得数组 |
| 3 | payload 截断/转义 | 把 `O:14:"X":0:{}` 灌进可入库字段 | 框架把 `"` 转 `&quot;` 或截成 `O:14:`；**长度前缀与实际一致 ⇒ 无脱同步** |
| 4 | 请求参数直写 session | 15 类：同名参数、`k[]`、`obj[k]`、ajax、各回调、dologin… | 不落值；全库「请求→session」写入点只个位数且自带白名单 |
| 5 | PHP session 序列化注入 | 手构 `s:38:"..."` 长度前缀 | 前缀一致 + 值被实体转义 ⇒ 不透；`$name` 常硬编码 |
| 6 | DB session handler | 看 read/write 实现 | base64(标准 PHP 会话格式) ⇒ 同样不透 |
| 7 | 客户区/全站爬取 | 32+ 流程带探针 | 只写框架自己的键(`*orderby`/`cart`) |
| 8 | 快照 / 缓存表 | 多种 version + JSON 形态注入 | 常**不是** sink(零命中) |
| 9 | 文件下载 / PDF 渲染路径 | 模板名等参数注入 | 参数被忽略(响应字节数同长 = 判据)；调用点硬编码 |
| 10 | 定时任务(cron 渲染 PDF/邮件) | 查是否读库中可写字段 | **存储型触发的正路**，需单独靶场验证 |
| 11 | mass assignment | POST 同名参数 | 不落 session |
| 12 | 定制 hook / addon / 插件 | 读第三方代码 | 若第三方写了该键 ⇒ 投递原语成立 |

**判据模板**：响应字节数相同 ⇒ 参数被忽略；探针无命中 + 扫描日志留痕 ⇒ 该路径没触发；写入日志只命中自家 PoC ⇒ 无外部原语。

## 5. 自定义加密函数：拿到密钥也未必够

商业 PHP 应用常用自研 `encrypt()/decrypt()`：
```php
$key = md5(md5($cc_encryption_hash)) . md5($cc_encryption_hash);
$hash_key = _hash($key);  $iv = _generate_iv($cc_encryption_hash);
```
- 特征：**密钥完全由配置里单个 secret 派生**、IV 也是派生(**无随机 IV**)、**无 MAC/完整性校验**(XOR 流)。
- ⇒ **只要 secret 可读/为空，即可离线伪造任意密文**(有已知明文-密文对还能还原 keystream)。
- **但这只是 (a)。** 要打还需要 **(b) 把伪造密文写进服务端 session/存储的原语** —— 见 §4。(b) 常不存在 ⇒ (a) 白给。
- 报告里必须把 (a)/(b) 分开写，**别把"可伪造密文"写成"可 RCE"**。

## 6. phar:// 与 PHP 版本前提(必查，否则整轮白做)

- `phar://` 元数据反序列化**只在 PHP 7.x**；PHP 8 已移除该行为。目标/靶场 PHP 版本必先定。
- 靶场 PHP 8.x 复现不了 phar 路线 ⇒ 换 **PHP 7.4 靶场**(PHP 7.2–7.4 是多数 8.x 商业应用的支持区间)。
- 真站版本指纹：响应头 / 报错页 / PHP 特有行为；拿不到就写"未知"，**不要用靶场版本代替真站版本**。
- 补丁里若**新增路由中间件**(如 `EncodedPathGuard` / `RoutableRequestUri`)，暗示载荷走 **URL 路径/查询串且被编码** ⇒ 往 `phar://` 路径注入方向找。

## 7. 真站无源码探测纪律

- 端点可达性用**最省写入**的请求：一个 GET/POST 拿状态码。`500 "Gateway Module xxx Not Activated"` = 端点存在但未启用；**无 session 同样响应 = 未认证可达**。
- 建单/落库类操作会产生**真实业务对象**(发票 ID 等)，发前先估残留与可逆性，报告里列已创建对象 ID。
- 自定义字段「页面显示用户原值」≠「已入库」—— 必须去详情页/库/导出复核，**别把前端回显当落库证据**。
- 入口往往**不唯一**：任何调同一个 `getGatewayVariables($gw,$invoiceId)` 的网关回调(所有 CC 网关)都到同一 sink ⇒ **只测一个网关就判"入口死"是错的**。
- 补丁里多个变更文件可能对应**不同 CVE**(如 `tco.php` 是另一个数据泄露洞)，别把某个入口文件猜成本漏洞的修复点——以官方 advisory 逐文件对应为准。

## 8. 报告要素：三段闸表(交付落地)

| 环节 | 结论 | 证据 |
|---|---|---|
| sink | 裸 `unserialize` @ `Invoice.php:302` | **差分执行**：8.13.6 命中 / 8.13.7 不命中 |
| 入口 | 网关回调 `getGatewayVariables()`(未认证) | 靶场调用栈 + 真站端点可达 |
| 投递 | **可观测范围内不存在** | 12 类方向全部实测阴性(§4) |
| 修复确认 | 官方 changelog `WHMCS-27923 = CVE-2026-67399` | 与差分结果一致 |

→ 措辞：「sink 真实且锋利，但单独不能远程打通；厂商修复属**纵深防御**」。每一行都要能指到原始输出文件。

## 9. 投递缺失时的现实利用前提(按可行性排序，报告结尾必给)

1. **共享主机 / 同机攻击者**：PHP 文件会话在 `/var/lib/php/sessions` 或 `/tmp`，同机可写 ⇒ 直接写伪造会话文件(配合 secret 可读/为空)⇒ RCE。**这是本类 CVE 最现实的打通方式。**
2. **任何能写会话存储(文件/DB/Redis)的前置漏洞**：LFI 读 `configuration.php` 取 secret、任意文件写、SSRF 打内网 session 存储。
3. **定制 hook / addon / 插件写了该 session 键**(第三方代码不在核心 grep 范围内)。
4. 新版新增的、**加密代码中读不到的**写入路径(需解码版，或对加密文件做行为探测)。

⇒ 不要让「打不通」变成「没结论」；把下一步收敛到这 4 条。

## 10. 实战案例：WHMCS CVE-2026-67399(8.13.6 → 8.13.7)

- **sink**：`Invoice.php:302` 对 session 键 `cartccdetail` 裸 `unserialize(base64_decode(decrypt(...)))`；同库 `InvoiceController.php` 已用 `safe_unserialize` ⇒ §1.2 反证命中。
- **差分差分**：补丁 `p8137.zip` 只 4 个变更文件，`Invoice.php` 153709 → 154168 B(+459B)，方法表/字符串字面量两版一致 ⇒ 纯结构改动。
- **sink 实证**：钩子探针记录 `unserialize()` @ Invoice.php → 对象被实例化；`phpggc Monolog/RCE1`(441B) 真命令回显(`id`/`whoami` 写入 `/root/lab/RCE_PROOF.txt`)。
- **未认证入口**：`POST /modules/gateways/callback/tco.php?x_invoice_num=1`(免登录) → `getGatewayVariables()` → sink；`Standard::callback()` 的哈希校验 **仅当 `secretword` 非空才做** ⇒ 留空则完全跳过。
- **投递失败（关键）**：`cartccdetail` 全库 12 处引用，唯一写入点 `cart.php:1800` **恒经 encrypt()**；游客真实结账实测明文恒为 `a:11:{…}`(11 元素全 string)，`O:14:"…` payload 被序列化前截断成 `O:14:` 且长度前缀一致 ⇒ **无对象注入、无脱同步**。
- **修正**：原以为入口=tco，实际 `tco.php` = **CVE-2026-67398**(数据泄露)，与本洞无关(§7)。
- **定性**：三段闸只有 sink ✅ + 入口 ✅，投递 ❌ ⇒ 纵深防御型修复；真站当前不可打通。
- 报告全文(已归档，md5 与原件一致)：`references/whmcs-cve-2026-67399-report.md`(含 9 类写入方向全阴性原始输出)。

## 11. Pitfalls

- **别把入口当投递**：入口可达 + sink 命中只是两端；中间那段才是全部分量。
- **别用靶场版本替代真站版本**，尤其 PHP 大小版本决定 phar 路线生死。
- **别忽略 `"` 转义/长度前缀**：PHP 序列化注入先验长度前缀是否一致，不一致才是可利用的脱同步。
- **负结果也要留证据**：探针日志、响应字节数、grep 计数逐条附上，否则复核时等于没做。
- **加密源码不阻差分**：补丁包文件清单 + 字节数 + 方法表比对足以定位 sink，不必先求解码版。
- **探针必须先自校验灵敏度**：记不到 `flash` / `captchaData` 这种小变更的探针，用它报「零写入」是假阴性。
- **报告不吹**：靶场 RCE 回显 ≠ 真站可打；两者在报告里必须分栏写清。

## 关联
- `patch-diff-exploit`(二进制补丁差分)、`ghsa-diff-unauth-mining`(版本差分)、`web-deserialization`(反序列化入口/gadget 家族)、`php-security-audit`、`admin-backend-source-audit`、`probe-script-authoring`、`object-matrix-authz`。
- 脚本：`scripts/session_diff_hook.php`、`scripts/unserialize_probe.php`(均在 PHP 8.3.33 实跑验证)。
- 案例全文：`references/whmcs-cve-2026-67399-report.md`。

---

## 脚本清单

本卡自带 2 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `session_diff_hook.php` |  |
| `unserialize_probe.php` |  |

```bash
cd /root/.hermes/skills/security/php-nday-sink-delivery-chain/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
