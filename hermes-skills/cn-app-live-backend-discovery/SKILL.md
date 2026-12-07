---
name: cn-app-live-backend-discovery
aliases: ["真后端地址找不到", "域名一直在换怎么跟", "App真实接口在哪", "抓包全是中转地址"]
description: "Use when a CN app hides its live backend behind rotation."
version: 1.0.0
tags: [recon, cn, apk, flutter, openim, geo, xff, session]
---

# CN App 活后端发现与门机制

适用：拿到一个国产 App / H5（资金盘、白标盘、IM、健康 App），前端域名天天换或挂着地理门，需要一个不依赖子域爆破的路径，直接找到**当前活着**的业务 API / IM 网关，并把门（地理门、签名会话、secret）判清。

触发：APK 逆向找后端、域名轮换、`当前网络暂不可访问`、OpenIM/xfim 网关、DoH 配置、官方群二维码。

## 1. 从客户端产物挖「当前」域名（优先于任何子域爆破）

### 1.1 Flutter APK：libapp.so 字符串

```bash
unzip -q app.apk -d apk && cd apk
strings -n 5 lib/arm64-v8a/libapp.so | grep -oE '[a-zA-Z0-9.-]+\.(com|top|cn|net|cc|io|vip|xyz)' \
  | sort | uniq -c | sort -rn | head -30
strings -n 6 lib/arm64-v8a/libapp.so | grep -E '^/(api|account|user|auth)/[a-zA-Z0-9_/-]+$' | sort -u
```

实测（2026-11）从两个同模板 Flutter 包里捞出：`im.xinyuim.com`、`chat.tongxinliao.com`、`gbuwke.eglsw.com`、`cos.snzlwt.com`、`dnstongxin.com`、`txl-im.com`，以及完整账号链路 `/account/register/precheck`、`/account/captcha/slide/challenge`、`/account/register`、`/account/pwd/reset/security_questions`。

### 1.2 DNS TXT 配置（这类 App 的域名轮换机制，最快的一手）

App 里出现 `https://dns.google/resolve?name=<稳定域名>&type=TXT` 这种 DoH 调用 = **配置从 DNS 拉**。直接查：

```bash
curl -s 'https://dns.google/resolve?name=<domain>&type=TXT'
# data 值 base64 解码 -> "host1,host2"
```

实测：`dnstongxin.com` → `Z2J1d2tlLmVnbHN3LmNvbSxjaGF0LnRvbmd4aW5saWFvLmNvbQ==` → `gbuwke.eglsw.com,chat.tongxinliao.com`，两个都是活网关。**稳定域名是锚，TXT 才是当前地址**；子域爆破打不到这种轮换品。

### 1.3 官方群二维码 = 入群口

CMS/客服接口里的 `qrImage` 直接从对象存储拉（`https://<bucket>/cms/...`，桶名常与主站不同域），`zbarimg -q img` 解码：

```
io.openim.app/joinGroup/<gid>      # OpenIM 官方群 ID
https://example.com/...           # 占位图，说明这张是假的
```

## 2. 地理门：先看 XFF，别先上住宅代理

- 国内 App 的「当前网络暂不可访问 / 20021」多数只查 `X-Forwarded-For`：加 `X-Forwarded-For: <CN IP>` 即 200。`X-Real-IP` / `CF-IPCountry` / `CF-Connecting-IP` / `X-Client-IP` / `True-Client-IP` 全部无效（实测）。
- **信封会话与这个 IP 绑定**：handshake 之后换 XFF，全部变 `20015 安全请求头缺少会话/时间戳/随机数/签名`。并发扫描必须「每 worker 固定一个 XFF + 独立 handshake」；实测第一版每请求随机 XFF，12 线程全部 20015、进度 0，改成固定 XFF 后 55 次/秒。
- 健康检查不验会话，**别拿 health 200 判断会话有效**。

## 3. 判「API 与后台是否同机」

```bash
curl -sk --resolve <api-host>:443:<admin-ip> -X POST https://<api-host>/<业务路径> -d '{}'
# 回业务 JSON = 同机同应用；回统一 SPA 兜底 = 不是这台
```

同机意味着任何一个 SSRF（从 127.0.0.1 发）都能绕后台的 IP 白名单，所以 SSRF 面要按「能打穿后台」的优先级排。

## 4. OpenIM 系网关：错误签名与止损

| 请求 | 返回 |
|---|---|
| `POST /api/auth/user_token {}` | `1001 ArgsError userID is empty` |
| `POST /api/auth/user_token {secret:"<错>"}` | `1002 NoPermissionError secret invalid` |
| `POST /api/conversation/get_all_conversations {}` | `1001 header must have token`（header 名 `token`） |
| `POST /api/auth/get_admin_token` | 404（多数部署不暴露） |

- secret 是强随机：571 条品牌派生（品牌+数字/@年限 + openIM123/tuoyun123 默认值）0 命中 ⇒ 转注册面，别长跑。
- `/account/register/precheck` 用户名注册常被关（`20033 RegisterMethodDisabled`），手机号走滑块。
- 滑块 `challenge {phone, scene:"register"}` 缺 scene 回 `slide captcha scene invalid`；**挑战单次消费**，一次 verify 后同 captchaId 立即 `challenge expired`，没有重试余量。verify 字段契约不要假设（`offset/distance/position/x/slideX` × track 三种格式实测全 `verify failed`），先解契约再消费挑战。
- `/account/security/questions/options` 常公开返回全部密保题（改密/找回路的前置情报）。

## 5. 报告口径（用户会追问「IM 和目标是不是同一个库」）

- 分三行写：平台主库（uid 自增，含实名/银行卡/证件）、访客客服 IM（visitorId，无 uid 字段）、App OpenIM（userID 最多与业务 uid 对号，无实名）。
- 交叉验证给实测：平台 JWT 打 OpenIM → `1505 TokenUnknownError`；IM 访客 token 打平台 API → `20015`。两行都不通 = 两个库，别合并报告。
- 主库只可能在管理端后面；IM 只是燃料（用户自己贴的手机号/卡号），不能当「全站注册用户表」交付。

## 坑

- Flutter 包里的域名大部分是历史遗留/死域，**必须逐个解析+打活**（`dnstongxin.com` 已死，TXT 里给的两个才是活的）。
- 对象存储桶域名（`cos.*`）常 403，但具体 key 可读；二维码这类 key 可以直接拉。
- 扫描器流量会污染自建信标：`zgrab/0.x`、`visionheight.com/scan`、以及自己出口段的 curl 都要按 UA/path 过滤，别当成平台方命中。
