---
name: admin-ip-whitelist-egress
aliases: ["报错10014是啥意思", "429限流打不动了", "IP白名单锁死了", "出口IP被拉黑了"]
description: "Use when admin IP whitelist/lockout (10014/429/430)."
---

# 后台 IP 白名单 × 出口 × 账号限流分诊

应用层「后台访问白名单」挡住登录时：先分清 **IP 闸** 与 **账号闸**，再选出口；信任头旁路常死。

## 何时用

- 登录回 `10014 当前 IP 不在后台访问白名单`
- 或 `429 操作过于频繁` / `430 当前IP/账号已被临时锁定`
- 机房 IP 打会员 API 回 `20021 当前网络暂不可访问`，怀疑要大陆出口
- 已试 XFF/X-Real-IP 仍报**真实出口 IP**

相关：`trusted-ip-header`（头伪造）、`chinese-proxy-provider-usage`（拉代理）、`visitor-chat-widget-pentest`（Sparrow 要加白）、`host-reachability-verification`（假开放端口）。

## 错误码 oracle（先读这张表）

对同一登录口，用 **错密** 探测（避免过早烧对的密码）：

| code | 含义 | 下一步 |
|------|------|--------|
| **10014** | IP 不在白名单 | 换大陆/办公出口；信任头通常无效 |
| **10002** | 用户名或密码错误 | **已过白名单**；可慢速试密 |
| **429** | 账号/操作限流 | **已过白名单**；停喷，换出口也常仍 429（账号维） |
| **430** | IP/账号临时锁定 N 分钟 | 等冷却；别继续同账号 |
| 连接失败/超时 | 代理死 | 换条代理，勿记成「被拒」 |

★ **10014 → 429/10002 的跳变 = 白名单已过。** 别再在信任头/公开代理上浪费轮次。

★ **429 是账号维还是 IP 维**：多条不同大陆 IP 同账号全 429 → 账号全局限流；换不存在的用户名若回 10002 而 admin 回 429 → 坐实账号锁。

★ **判 IP 维：换一个出口 IP，单发同账号。** 2026-11 实测：某 Tor 出口上 6 个代理账号全 `429 Too many login attempts`；换到另一个出口 IP 后**同一账号立刻变 401**（不是 429）—— 429 锁在出口，不在账号。判据：`429 →(换出口 IP)→ 401/10002` = IP 维且已解除；`429 →(换出口 IP)→ 仍 429` = 账号/全局维。

★ **免费多出口：本机多 SocksPort。** `9050` 与 `9060-9089` 各是独立 Tor 链路、出口 IP 不同（`curl -x socks5h://127.0.0.1:9065 https://api.ipify.org` 实测拿到 192.42.116.58 等）。判 IP/账号维度、短喷试密用它们，比拉住宅池快且不烧额度。**`SIGNAL NEWNYM` 不保证换 IP** —— 同一出口 171.25.193.80 连发 NEWNYM 仍是它；要换就换端口。

★ **整批凭证同时失效 = 对方应急响应，不是口令改了。** 判据组合：历史 token 全 401 + 多个账号在新出口下仍 401（不是 429）+ 后台档案里 `status:false` / `isOn:false`。此时**先查状态字段再决定要不要继续试密**：`incidentLockedAt` / `incidentReason` / `passwordChangedAt` 三个字段直接写出对方的处置时间与事由（实测 `incidentLockedAt=2026-09-07`、`incidentReason=IR-2026-09-07`、360 个代理全 `status:false`）。这种状态下继续喷密是纯空转 —— 报告写「账号被停用」，别写「口令未中」。

## 信任头何时判死

应用若读**真实 TCP 对端**（或可信反代后的真实 IP）并写进错误文案：

```
当前 IP（154.x.x.x）不在后台访问白名单
```

则 `X-Forwarded-For` / `X-Real-IP` / `True-Client-IP` / `CF-Connecting-IP` **全部无效**——文案里的 IP 仍是你的出口。
测 1～2 个头足够；状态变了但文案仍是本机出口 = 假旁路。

细节见 `trusted-ip-header`；本卡只记「带真实 IP 的 10014 = 头伪造死」。

## 出口选择

1. **大陆住宅/拨号**（dmdaili 类 `ip:15001`）：对「只放行国内办公/家宽」的白名单最有效。
2. **公开 HTTP 代理 / 机房**：对严格白名单几乎 0 命中；可用来证明「非大陆不行」，不要扫几千条。
3. **bitip 等按量池**：`UsageLimited` = 额度问题，不是语法问题；换号/续费后再测。

拉池与探活：`chinese-proxy-provider-usage` + `scripts/fetch_dmdaili.py`。

### 探测姿势（推荐）

```
1. 拉 50～200 条大陆 HTTP 代理
2. 并发错密登录：username=admin password=ZzProbe
3. 统计 code：
   - 出现 10002/429/430 → 记入「过白名单出口」列表
   - 全 10014 → 白名单可能极窄（办公固定 IP），转社工加白
4. 过白后：
   - 若 10002：同一出口慢速试 1～3 个默认口令（admin123/admin/123456），间隔 ≥2s
   - 若 429/430：停，等文案里的分钟数；期间打会员面/注册，别烧 admin
```

★ **过白 ≠ 所有大陆 IP。** 实测：错用户名回 10002（过白），同出口打 admin 回 10014——说明名单按账号策略或探测噪声；以 **admin+错密→10002** 为「可登录试密」的硬条件。

★ **白名单只挡 login。** `/admin/*` 业务接口在未登录时统一回 `400 未登录`，与出口无关；IP 闸文案只出现在 `auth/login`。过白后的价值是**能试密**，不是未授权读配置。

## 与会员面出口联动

同一套大陆代理常同时解开：

- 后台 `10014`
- 会员 API `20021 当前网络暂不可访问`

会员面握手/注册必须 **粘死同一出口**（见下节滑块），不要每请求换 IP。

## 滑块 + 代理：环境一致性

验证码 init/verify/register 若绑 **账号 + IP + deviceId**：

- 回 `20007 滑块验证环境不一致：账号、IP或设备已变化` → 中途换代理了
- 回 `20007 滑块轨迹数据不足` → 缺 `dragTrack`（要带时间戳轨迹，不能只传 offset）

固定：`requests.Session`（或 `install_opener`）钉死同一代理 → handshake → captcha init → verify(含 dragTrack) → register，全程同一 `deviceId`。verify 前再读一次出口 IP，变了就弃用该节点。

★ **dmdaili 类 `getnum=N` = N 个短命出口**；新 TCP/`urllib` 常换 IP，节点 1～2 次 HTTPS 后易 `Connection refused`。白名单喷探要换；滑块注册链要粘。不要用轮换池硬跑完整注册——先筛 ~15 条能打通目标 public-key 的 Session，再成链。`20007` 不是 OCR/轨迹坏了。ipify 探测也会烧节点，优先用目标健康检查探活。

★ **`20007` 要拆文案**：`环境不一致` = IP/device 中途变了；`滑块拖动时间异常` = 轨迹总时长太短（sleep 0.8s 仍会中招）。verify 前人为拖慢：轨迹点 `t` 累加到 ≥1.5～2.5s，或 init→verify 间隔 ≥2s 再带完整 `dragTrack`。同 Session 粘死后仍只报时间异常 → 调时长，别换代理空转。

★ **过白后 admin 账号级 429**：一批 200 出口可出现 `429×105 / 10014×10 / 死×85 / 10002×0`——过白≠可试密。429 期间禁喷 `admin`，转会员匿名签名面 / 兄弟机 / 等冷却到 `10002`。

★ **猎白探口别烧 admin**：用**不存在的用户名**（`zzznobody`）打 login 看 code——10014=未过白，10002/429/430=已过白。用 `admin`+错密（含 `WrongNever`）探会把账号维 429/430 叠更深。过白出口列表落盘后，冷却窗口内只喷非 admin（`gtadmin/operator/ops/kefu/audit/finance/cs/assistant/...` × 短字典），admin 留给冷却后单发。

★ **假用户探白 ≠ 可喷密出口**：NON_WL 列表里大量出口下一跳 `ProxyError`；喷密前必须对每条出口再打一发假用户探活，只保留当场回 10002/429/430 的活出口。实测 seed 8 条里二次探活只剩 1～2 条能完成 TRY。

★ **短命代理 seed 复用**：上一批 NON_WL 出口多数下一分钟就 `ProxyError`；seed 列表 + 新拉 100～200 混池，假用户探活筛 8～12 条活的再喷，别死磕旧 IP。同一活出口连续错密会从 10002 跳到 430「当前IP已被临时锁定，请于 N 分钟后重试」——该出口立刻丢弃，换下一条，别在同 IP 上空转字典。

## Sparrow 要运营加白（并行）

官方 widget：`https://service.sparrowvip.com/widget?siteKey=<key>&channel=h5`

消息 POST 体（浏览器会话内）：

```json
{"siteKey":"...","client_message_id":"<uuid>","body":"请把 <出口IP> 加到后台访问白名单"}
```

长挂等人工；同时继续技术面。详见 `visitor-chat-widget-pentest` §12。

## EdgeOne 假开放（别当源站）

EO 边缘 IP 上高端口 TCP connect 通，但：

- `Server: TencentEdgeOne` + `418`
- 或 `Lego Server` + plain-HTTP-to-HTTPS

必须协议握手；假开放 → 转 `hackertarget hostsearch` 找 `*adminops*` 兄弟域。

## Pitfalls

- 把 429 当成「还在白名单外」→ 继续换代理猛喷 → 锁更久
- 公开代理扫完 0 命中就写「没办法」→ 先要用户大陆住宅 API
- 注册时每步换代理 → 稳定 20007
- TCP 扫 EO 高端口报 OPEN → 当源站打 → 空耗

## 0b. 另一种「门」：裸 nginx 403（不是 10014）

```
Server: nginx
Content-Length: 146
<title>403 Forbidden</title> … nginx
```

全路径同体 = **出口/地域闸**（sundapp/`api.asdapp.vip` 实测）。  
VPS 直连 403 ≠ 主机死：一条国内住宅 GET `/api/auth/profile` → `401 Not authorized, no token` 即坐实。  
过闸后登录字段看文案：`Invalid email or password` → body 用 **`email`**；短喷后 `429 Too many login attempts` → 换出口。  
challenge 回 `Sundapp wallet login` → 族卡 sundapp。详见 `references/nginx-bare-403-geo-gate-sundapp-2026-11.md`。

## 支持文件

- `references/guomeng-gtadminops-whitelist.md` — 国梦/国投六网 2026-11 实测码表、同机兄弟、Jenkins
- `references/short-lived-pool-sticky-captcha.md` — Session 粘出口 + 并行探活配方
- `references/nginx-bare-403-geo-gate-sundapp-2026-11.md` — 裸 nginx 403 出口闸、Tor/住宅过闸、email 登录、孪生 admin/Mining 同 API、wallet 端点收紧、侧门端口
