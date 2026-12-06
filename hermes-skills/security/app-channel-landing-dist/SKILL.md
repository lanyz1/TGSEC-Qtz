---
name: app-channel-landing-dist
aliases: ["渠道落地页怎么找", "appdl那个桶能列吗", "COS桶的AppId在哪", "loading跳转页后面是啥"]
description: >-
  APP 渠道落地页与云分发桶：loading 跳转、分片 base64、/appdl/ KV、
  腾讯云 COS AppId、S3 website、CloudFront iOS 中继、libdingyigtrsia 加壳通讯 APP。
  触发：渠道落地、qudaoceshi、appdl、同城papa、VALID_TOKEN、instatll、
  dingyigtrsia、Beego Powered by beego、loading/YYYYMMDD.html。
  鼎易 SO 加壳 ≠ dingyi.io 白标博彩 API。
---

# APP 渠道落地页与云分发桶

目标须在 `config/scope*.json`。授权内默认打到 **L2**：解出真实落地域 + 抽出下载 KV / 云桶标识。  
脱壳拿 API/云钥、读 `.env`、写桶才算 L3。先问只剩：覆盖生产对象、改原超管密。

| 档 | 成立 | 不算 |
|----|------|------|
| L1 | 解出跳转落地域，或认出 `/appdl/` / Beego / dingyi SO | 只看到 loading |
| L2 | merchant KV 出下载 URL，或 COS AppId / 可 List S3，或 JS 硬编码 token/回退域 | 只下到加密图 |
| L3 | 脱壳 DEX 抽出可打 API/云钥，或读到配置，或桶可写 | 只保存了 APK |

## 立刻跑

```bash
python3 tools/ops/app_channel_landing_probe.py drive --base https://授权站 --case <案>
python3 tools/ops/app_channel_landing_probe.py kv --base https://落地域 --case <案>
python3 tools/ops/app_channel_landing_probe.py decode --b64 '<拼接后的base64>'
```

产物：`测绘/app_channel/surface.json`。

## 八步

```text
① 跟 /loading/*.html，拼完分片 atob 再跳
② JS 抽 VALID_TOKEN / merchant / 回退域 / 追踪 IP
③ 下载域、回退域、追踪 IP 静默扩权（CDN 桶域名不进 targets）
④ GET /appdl/{merchant}{android|ios|pc} 枚举
⑤ 拆 COS AppId、S3 List、CloudFront iOS 链
⑥ COS 分区：403=该区有桶
⑦ APK strings 为空 + dingyi SO → 加壳，Frida dump，禁止当 dingyi.io 打
⑧ 有身份填对象矩阵；专卡阴性回表
```

## 桶内落地页（S3/OSS/R2 公共桶当跳板）

公共桶的 `index.html` 常不是官网，而是「系统兼容提示 / 系统版本过低，请在浏览器打开」壳页：配 `ios.jpg`/`android.jpg` 引导图，**真实跳转目标写在内联 JS 的 charCode 数组里**。

1. 取 `index.html` → 抽内联 `<script>` → 找 `String.fromCharCode(...)` 的数组 → 本地跑一遍还原 URL（常是 `https://<域>/register?inviteCode=<6位>`）。
2. 还原后**先查目标域死活**：`dig +short`/CT 无解析 = 该渠道已弃用，只作历史链路证据；活域才进下一步。
3. 引导图只是配图，跳转逻辑在 JS —— 别对 jpg 做 OCR 找线索。

## Next.js / RSC 落地页：一条正则抓全分发生态

`tato.im/<32hex>`、`<品牌>.im/<id>` 这类短链常落到 Next.js 落地页（`self.__next_f` 流式分片）。不用渲染，直接抓 HTML 全外链：

```bash
curl -sL -A 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)' 'https://<landing>' -o /tmp/land.html
grep -oE 'https?://[a-zA-Z0-9._~:/?#@!$&()*+,;=%-]+' /tmp/land.html | sort -u \
  | grep -viE 'nextjs|vercel|w3\.org|schema\.org|gstatic'
```

一次拿全：Android APK / Windows MSI / macOS DMG / TestFlight 邀请 / 自有 API 域 / OAuth 域 / 头像 CDN / 客服台。每个域按设施归账（客服 → `support-chat-platform-pentest`，APK → `apk-recon`）。

分发包两条判据：
- 桶根 `/` 回 `403 AccessDenied` 是常态，**精确对象路径照样能下**（`200 application/vnd.android.package-archive`，几十到几百 MB）。
- 反过来 `200` + `text/html` + 几 KB = **SPA fallback，不是包**；别拿同一 URL 模板反复猜版本号。

## 交接

| 认到 | 走 |
|------|-----|
| `/api/core/member/frontend` + megagw | `dingyi-whitelabel-gambling-pentest` |
| 加壳 DEX / 0 URL | `apk-recon`（strings 空是预期） |
| `.git` / `.env` / Index of | `sensitive-dir-dump` |
| STS / 上传钥 | `apk-jni-sign-oss-sts` |
| 无专用栈 API | `strike-probe` |

## 真源

- 手法：`docs/playbooks/APP渠道落地页与云分发桶手法.md`
- 探针：`tools/ops/app_channel_landing_probe.py`
- 种子案：`exports/bot-recovery/bayy_shop/`
