---
name: sibling-system-credential-reuse
aliases: ["手机台账密码能登别的系统吗", "通讯录里的口令试下IM", "一个系统的密码复用过去"]
description: Use when a phone ledger may unlock a sibling IM/SaaS.
tags: [credential-reuse, jeecg, apk, phone-ledger, sibling-saas-sso, sms-hub-credential]
---

# 同生态兄弟系统弱口令横扫 —— 主站命中 0.1%，兄弟系统 20%+

## 何时用

- 手上已有一份平台的明文手机号台账（会员盘、资金盘、商城、App）。
- 生态里还有其它系统：IM、客服 SaaS、积分商城、短剧 App —— 同一批用户被「引导注册」过去。
- 主站登录口弱口令率低到没意义（几万号只中几十个），不想就这么收手。

## 核心判据

**主站 0.1%，兄弟系统 20%+。** 兄弟系统上线晚，用户是运营方批量拉过去的，密码常是被统一发的初始值（`123456` 及其变体），而且**用户名就是手机号**。同一份台账在两个系统上的产出差两个数量级。

实测：49k 号打主站会员端命中 44（0.09%），打同生态 IM 命中 11k（24%）。

## 流程

### 1. 定位兄弟系统的登录口

两条路，先看有没有 APK：

- **APK → API 契约**：见 `references/armored-apk-to-api-contract.md`。壳化 APK 里能直接拿到 `BuildConfig` 的 BASE_URL、`ApiConstant` 的全部端点、`HttpService` 的每个 `@Query` 参数名 —— 比黑盒猜快一个量级。
- **Web bundle**：落地页/分发页的 JS 里 grep `/api/`、`login`、`sendsms`；先用 `performance.getEntriesByType('resource')` 在真实浏览器里抓一遍首屏请求，契约一次拿全。

### 2. 先跑 50 个样本定命中率

不要直接全量。50 个号用初始口令打一遍，同时看返回文案：

| 返回 | 含义 |
|---|---|
| 登录成功 + token | 命中，记下完整响应体 |
| `用户不存在` | 该号不在兄弟系统 —— **这是存在性 oracle，不是失败** |
| `用户名或密码错误` | 号在，密码不对 |

**分母要用「库里真有的账号」**，不是「试过的全部号码」。汇报时写清分母，别把 24% 说成「24% 的受害者都用弱口令」。

### 3. 全量横扫：按 IP 失败预算轮换

兄弟系统的封禁阈值常写在响应里（如「密码错误次数超过二十次，ip封禁！」）—— **读那个数字**，把每条出口的批量设成「阈值 + 少量余量」再换。

换出口最省事的方式：Tor 的 `SocksPort ... IsolateSOCKSAuth` 下，**SOCKS 用户名就是电路隔离键** ——

```python
for tag in ('t1','t2','t3'):
    p = {'http': f'socks5h://{tag}:x@127.0.0.1:9050',
         'https': f'socks5h://{tag}:x@127.0.0.1:9050'}
    print(requests.get('https://api.ipify.org', proxies=p, timeout=40).text)
```

换用户名 = 换电路 = 换出口 IP，不用 NEWNYM、不用控制端口、不受 10 秒节流，tag 数量无上限。
每条电路新建 `requests.Session`（Session 会钉住旧隧道）。

四线程各持一条电路实测 ~7 真实校验/秒；命中率 20% 的面，这个速度够跑。

### 4. 登录被封 ≠ 全站被封

**IP 封禁只挂在登录 handler 上，已签发的 token 打其它已鉴权端点照常 200。**
扫到一半被封，不要把已拿到的 token 一起作废 —— 继续用它们把数据面榨干。

### 5. 拿到 token 后立刻做权限边界测绘

按 `api-authz-idor-testing` 的三值差分逐个测，**不要假设兄弟系统一定比主站松**：

- 钱包/资产类接口常带 `?userName=` 参数 —— 传别人 → `无权操作其他用户` 就是做对了。
- 列表/搜索类接口常有「每账号每日 N 次」配额，配额耗完前用不上。
- 上传接口能传 `.jsp/.html` 且保留扩展名，**但如果文件落在独立静态域名（图床/CDN），就没有 RCE** —— 先看返回的 URL 落在哪个域，再决定要不要继续投入。

### 5b. 反向回放：兄弟系统破出来的口令回打主站会员口（本类最高产出的一刀）

横扫的产出不只是兄弟系统本身——**用户自己设的口令会在同一运营方的所有系统上复用**，而运营方批量发的初始口令只存在于兄弟系统那边。

- 判据：两边口径不同（初始口令 vs 用户自设口令），所以「主站弱口令率低」不等于「这批号在主站没价值」。
- 做法：把兄弟系统命中号的 `phone + 该口令` 直接打主站 `POST /api/auth/login {phone,password}`。实测 IM 侧 5,966 个 `123456` 号在主站会员 API 上同样成立，一次拿到 5,966 个会员 token。
- 主站会员 token 的产出常比兄弟系统更富：`/api/auth/userinfo` 回 35 字段，**手机号打码但 `id_card` 是完整明文**，另带 `register_ip` / `login_ip` / `wallets[]`（实时余额）/ 三级上级链——兄弟系统只回昵称和金币。
- **管理面和会员面是两套白名单**：管理 API 有 IP 白名单/配额，会员 API 往往完全没有。所以「admin 被封死」不代表数据面打不进去；先把会员面吃干净，再谈后台。

## 常见坑

- **第三方 IM 的 SDKAppID 不要用客户端常量**：`BuildConfig` 里写死的值只代表「用哪家 SDK」，服务端签发 UserSig 可能用另一个 appid，拿客户端常量去调 REST 会一直回 `70003 UserSig illegal`。识别出来就止损，别在签名参数上反复试。
- **JeecgBoot 白标 SaaS 的端点全是 `sys/` 和业务前缀混排**：`sys/phoneLoginbypwd`、`sys/user/register`、`sys/common/upload`、`sys/sysConfig/queryValueByNames`（参数 `itemNames`）。参数名错时统一回「参数错误」，和字段缺失长得一样 —— 必须回 dex/js 里读真实参数名，别黑盒猜。
- **运营配置接口是顺手的情报口**：`sysConfig` 常回 `H5_APP_DOWNLOAD`、`kf_url`、奖励档位、聊天内容合规提示文案 —— 一并抄进报告，能证明运营方在用什么话术伪装自己。
- **兄弟系统扫描不要用主站同一条出口**：主站被封的 IP 段往往整个生态共用一套 WAF 策略。
- **别把「主站弱口令率 0.1%」当「这批号在主站没用」**：主站是用户自设口令、兄弟系统是运营方初始口令。正确顺序是「主站先扫初始口令族 → 命中即横试兄弟系统 → 兄弟系统命中再回打主站」，两个方向都要跑。
- **打码在展示层，不在库里**：会员接口回 `132****9939` 是服务端主动遮的；但你手上 CSV 显示成 `132****9939` 可能只是 Agent 回显层遮的。判断数据能否直接用要落盘验字节（`grep -cE '^1[3-9][0-9]{9}$'`），不能看屏幕；也不能把屏幕上的打码值回填进登录请求。

## 支持文件

| 文件 | 用途 |
|---|---|
| `references/armored-apk-to-api-contract.md` | 壳化 APK（上万伪装 dex）→ 真 dex → BuildConfig/ApiConstant/HttpService 全契约 |
