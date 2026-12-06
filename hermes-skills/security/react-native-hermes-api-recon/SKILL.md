---
name: react-native-hermes-api-recon
aliases: ["RN做的App接口按地区藏了", "Hermes字节码里找接口", "App里接口地址找不到", "接口按区域限制怎么绕"]
description: Use when a React Native app hides its region-gated API. 口语：RN 做的 App 把接口按地区藏起来了
---

# React Native (Hermes) 客户端 → 区域网关后端

适用：拿到一个 RN/Android 包（`assets/index.android.bundle` 为 Hermes 字节码），要复原可调用的后端 API 面；且目标 API 对来源 IP/国家做了白名单。

## 1. 取 APK：直链，不走 JS 墙

```bash
curl -sSL "https://d.apkpure.net/b/APK/<package>?version=latest" -o app.apk
file app.apk   # Android package 即完整
```
302 → `data.winudf.com/APK/...` 带短期 token 的直链。`apkpure.com` / `apkcombo.com` / `apk.support` 的下载页是 JS/Cloudflare 墙且常被网络掐断，不在 HTML 上耗时间。

## 2. Hermes v96+：`strings` 不可用，hbctool 不够新

- 裸 `strings bundle` 会把字符串表粘成**一条无分隔垃圾**——不要用它抽 URL/路径。
- hbctool 只到 v76：`AssertionError: The HBC version (96) is not supported.`
- 用 hermes-dec（`python3 -m pip install hermes-dec`）：

```python
from hermes_dec.parsers.hbc_file_parser import HBCReader
with open('assets/index.android.bundle','rb') as fd:
    r = HBCReader(); r.read_whole_file(fd)
open('strs.txt','w').write('\n'.join(f"{i}\t{s}" for i,s in enumerate(r.strings)))
```

实测 14 万+ 条干净字符串，`grep -a -- '-service/'`、`https://`、`baseUrl`、`Authorization`、`localStorage` 直接出接口面。

- `assets/*.bic`（CodePush 资源）是高熵加密块，不是 Hermes/JS；无密钥跳过，别反复 `strings`。
- 包内常只有 path 常量（`/chat-service/v1/app/...`），base 与请求体在运行时拼接 —— 去 Web 端拿。

## 3. 双端交叉：App 给路径，Web 给契约

同一产品的管理/商城 Web 端（Next.js 常见）chunks 里能直接读到：

- `baseUrl = "https://api.<domain>"`
- `Authorization: Bearer <token>` + localStorage 键（如 `droppii-token` / `*-refresh-token` / `*-user-id`）
- 登录路径与 body（如 `POST /identity-service/v1/identity/get-token` body `{username,password}`）
- 自定义 header 名（`x-<brand>-traceid` 等）

一条 regex 抽全量端点：`"/[a-z0-9-]+-service/[^"]+"` → 200–300 条真调用（实测 284 条、12 个微服务）。比字典爆破快两个数量级。

## 4. 区域 IP 网关：403 全站 = 白名单

| 现象 | 结论 |
|---|---|
| 同一 IP 上**所有 Host、所有 path** 都 403（小 nginx 页） | source-range allowlist（k8s ingress `allow` 段），不是路径问题 |
| 不带 User-Agent → 403；带 UA → 401 | 两层：UA bot filter + 应用鉴权。**先补 UA 再判** |
| 换目标国住宅代理后 403 → **401** | 路由存在、鉴权在应用层；代理就是突破口 |
| 换代理后仍 **404**（0 字节） | 该 ingress 没有这个 host/path 路由（服务没挂这个入口） |
| 全 path **500 且 0 字节** | 网关/服务端对坏输入解析崩（非法 UUID、异常 header），不是「接口不存在」 |

- TLS 假证书 `Kubernetes Ingress Controller Fake Certificate` = k8s ingress，403 几乎必是 source-range 白名单。
- 代理池源：`https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/countries/<CC>/data.txt`。用「目标已知路径返回 401/200」做健康检查，落盘 working 集合，每请求轮换 + 2–3 次重试。
- 免费代理约 5–6% 可用，半天内死一半；单请求 8–12s 超时，先算吞吐再决定要不要拿它跑万级任务。

## 5. 认证面：无错误锁 ≠ 可爆破

- 先读响应头：`X-Rate-Limit-Limit: 1m` + `X-Rate-Limit-Remaining: 59` + `Reset` = **60 次/分/IP**。28 个出口 ≈ 28/s：6 位 OTP（10^6）≈ 10 小时——放弃；4 位（10^4）≈ 6 分钟才值得试。
- 连发多次仍回同一错误码 = **没有错误次数锁**；IP 限速才是真闸。判据是 429 与 `Remaining` 递减，不是错误文案。
- 存在性 oracle 可以筛人、不能枚举：`forgot-password {username:<phone>}` 回 `206`=不存在；`/public/user/sponsor?phoneOrUsername=` 回 `405`=不存在。手机号空间 10^9，没有清单就别开爆。
- 登录用户名=手机号时，`dialCode` 常只收本国号段（+86 被格式校验直接拒）；没有目标国号码，就不在注册/OTP 路线上投入。

## 6. 其他高频闸

- 公开详情接口只吃 UUID：非法格式 500、合法格式未命中 404 → 不可枚举。找 UUID 泄漏点（支付链接、邮件跟踪、聊天记录）比猜快。
- 上传服务给任意 blob 名签读 SAS（`GET /uploader-service/v1/uploader/permanently/<name>` → 302 `...?sp=r&sr=b&sig=...`）是实洞，但**没有 blob 名清单=零数据**；带 `/` 的路径被路由拒、`..%2f` 400，别在签名接口上试穿越。
- `Scoped` / `auth.scoped` 一律是 Grafana 系网关的 401 文案，不是应用错误。

## 支持文件

- `references/droppii-case-2026-11.md` — droppii.com 实录：105 子域、12 微服务、284 端点、VN 网关判定、限流头实测、SAS oracle 边界。
