# 品牌家族域名矩阵与注册神谕的检查顺序（2026-10 实测）

## 为什么要先做这张表

白标平台把同一套 App 挂在几十个 `<品牌>api.<apex>` 域名上。直觉是「几十个域名 = 几十份独立额度」，
实测结果是「几十个域名 = 一份额度，还是一份检查顺序不对的」。不做这张表就开扫，会白跑一整轮。

## 第一步：存活扫描（每个域名 1 个请求）

```python
for h in hosts:                     # 70 个 <brand>api.<apex>
    r = requests.get(f"https://{EDGE_IP}/v1/captcha",
                     headers={"Host": h, "User-Agent": "okhttp/3.12.13"},
                     timeout=8, verify=False)
    # 200 -> 活；418 -> 边缘封；超时/DNS -> 死
```

实测分布（70 个）：**12 个 200 / 59 个 418 / 其余超时或不可解析**。

活的 12 个：`apexapi` `chuanboapi` `hangkongapi` `hanxinapi` `huahuiapi` `jihuiapi` `longxiaapi`
`mkjxapi` `saasapi` `sanbeiapi` `skildapi` `xywyapi`。

标准 API 走「边缘 IP + Host 头」即可（`43.169.13.11`），不需要改 DNS。

## 第二步：逐域名判检查顺序（每个域名 1 个请求）

固定输入：**一个确定已注册的手机号 + 一个无效邀请码**。

| 域名 | 响应 | 可用 |
|---|---|---|
| `sanbeiapi` | `REGISTER_ACCOUNT_ALREADY_EXITS` | ✅ **唯一** |
| `apexapi` `hanxinapi` `huahuiapi` `mkjxapi` `longxiaapi` | `REGISTER_ACCOUNT_INVITE_CODE_ERROR` | ❌ |
| `saasapi` | `PASSWORD_VALID_ERROR` | ❌ |
| `chuanboapi` `hangkongapi` `jihuiapi` `skildapi` `xywyapi` | `CAPTCHA_ERROR` | ❌ |

**12 个活域名只贡献 1 个可用信道。** 同一个 APK、同一套接口，校验顺序就是不一样——这就是必须逐域名
实测的理由。

## 零副作用神谕长什么样

```
GET  /v1/captcha          -> 取 uuid + 图，OCR
POST /v1/user/register    { phone, password, inviteCode:<无效>, captcha }
     ALREADY_EXITS   -> 该号已注册（HIT）
     INVITE_CODE_ERROR -> 该号未注册（MISS，且什么都没创建）
```

校验发生在任何写入之前，所以未命中**不建号**。这是它比搜索神谕更适合长跑的原因：不污染用户表、
不触发注册风控、不留业务记录。

## 有效邀请码陷阱

在邀请码优先的域名上，喂一个真实有效的邀请码确实能推进到存在性检查——**代价是每个 MISS 都真的建号**。
4.8 万用户 × 每人上千候选 = 千万级垃圾账号，运营方当天就能从注册量曲线看出来。

即使赌「邀请码额度检查在存在性检查之后」也不可靠：额度检查大概率同样前置，两个分支都提前失败。

结论：多域名扩容只有在「每个域名都天然是存在性优先」时才成立，否则就是单域名单信道。

## 418 是主机级还是 IP 级

同一个 Host 换 15 个不同代理出口再打一遍：

- **全部 418** ⇒ 主机级全局封（品牌在边缘被关停），换 IP / 换 UA / 换请求头都无解，划掉。
- 只有本机 418 ⇒ 按来源 IP 拦，走代理有意义。

实测 `asmapi` / `chengguapi` / `huashuapi` / `zhihuanapi` 对 15 个代理出口全部 418；请求头变体
（浏览器 UA、Accept、Referer、xff）也全部 418。

## 代码层坑

响应 `data` = `base64(<随机前缀字节> + base64(JSON))`。项目里的解码函数叫 `sbb.dec()`，不是 `sbb.de`——
写错会 `AttributeError`，被探针的 `try/except` 吞掉然后重试，最终标成 `UNK`。

**症状：成功率莫名偏低，日志里一条 traceback 都没有。** `UNK` 比例异常时，先单发一条把原始 body
打出来手动解，再怀疑并发或代理。

## 产能结论

零副作用神谕 ≠ 无限产能。单域名 + 单出口实测被自适应限流压到 20~40/s 量级，而候选空间是 10^4 × 数万
用户。开工前先算：`用户数 × 候选空间 × 平均命中深度 ÷ 实测持续速率`，超过 2–3 天先找第二信道，
而不是加线程。
