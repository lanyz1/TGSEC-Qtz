---
name: scan-false-positive-gate
aliases: ["批量扫出来几百条告警", "扫出来的洞是真是假", "告警太多要人工核", "怎么证明这个洞真的"]
description: "Use when a batch scan shows hits: prove they are real. 口语：批量扫出来几百条告警"
version: 1.0.0
license: MIT
platforms: [linux, macos, windows]
---

# 批量扫描假阳性闸

> 扫描的「命中」和「阴性」都必须先证明探针能区分。本卡管**假阳性**（把噪声当发现）；
> 假阴性（0 命中先证伪探针）见 `recon-negative-validation`，判层细节见 `api-probe-layer-triage`。

## 触发

- 目录爆破 / 路由 fuzz / 端口扫描 / 子域枚举输出了一批「命中」，准备写进结论
- 扫描过程中响应形态突然变了（200 → 502、200 → 0B、正常 → 超时）
- 准备对用户说「找到 N 个接口 / N 条路径 / N 个子域」

## 1. 先建三态判别器，再扫

| 态 | 例（Spring Boot 3 + nginx） | 能不能用 |
|---|---|---|
| 已知存在 | `/apis/user/info` → 200 + 业务 JSON | 阳性基准 |
| 未知路径特征串 | `/apis/zzz_not_exist` → `{"msg":"No static resource zzz_not_exist ..."}` | 可判「不存在」 |
| 网关错误 | 502 / 503 / 504 的 nginx·openresty HTML | **丢弃** |

扫描前先用**一个已知存在** + **一个必然不存在**的路径各打一发，确认两档可区分。
两档同体（例如未授权时全部回同一句「未能读取到有效 token」）⇒ 判别器不成立，**先解决鉴权再扫**：
带上有效 token 后，未知路径才会露出 `No static resource` 这类真实 404 语义。

**第四态：CDN 挑战页**。`cf-mitigated: challenge` / `<title>Just a moment...</title>`（Cloudflare）或阿里云 ACW 混淆页 = 你还没进站，此状态下所有路径读数无效。用真实浏览器（Playwright 有头 + `xvfb-run` + 桌面 Chrome UA）过挑战后再扫。Playwright 版本与本地 chromium 缓存不匹配（`Executable doesn't exist at .../chromium-1243/...`）时，用 `launch(executable_path='/root/.cache/ms-playwright/chromium-XXXX/chrome-linux64/chrome')` 指向已有二进制，不要重下。

**同一台机的多个端口先比 MD5**：两个端口响应体 `md5sum` 相同 = 同一个 vhost（常见于宝塔默认站同时绑 80 和面板备用端口），不要再对第二个端口重复爆破。

## 2. 502 / 503 / 504 一律不算命中

上游被打挂或 CDN 限流时，**任意**未知路径都会回 502。

- 并发 5–10 封顶；25 并发扫几千条足以把源站打挂
- 扫描中 502 占比一升高，立刻停手
- 停手后用**已知正常接口**做健康检查（`curl -sk -o /dev/null -w '%{http_code}'`），确认源站活着
- 恢复后降并发重扫，或换时间窗

代价实例：一次 7000 条字典扫描产出「188 条命中」，逐条看全是 502 —— 每个都是自己打出来的，不是发现。

## 3. 「命中」必须能过自证

- **ID 不是规模**：自增主键值（如 `userId=34853`）只代表「第 N 个注册号」，中间可能跳号/删号/多租户/测试号，**不等于表行数**。计数只认两种来源：接口显式 `total` 字段，或自己实际拉到的行数；推断值必须标「推断」。
- **IP 不是目标**：错误页里的「访问来源 / your IP / client IP」回显的是**你自己**的出口 IP；CDN 的 `Via`/`X-Cache`/`X-Amz-Cf-Pop` 只给边缘节点。判据：`curl -s https://api.ipify.org` 比对。拿回显 IP 当源站去扫 = 打自己的机器。
- **随机前缀不是字典词**：已知子域是 `p9x3mt` / `g6wj2f` 这类随机串时，字典爆破注定 0 命中（实测 2 万次 0 结果）。判据：①先测通配（随机子域是否解析），②再看已知子域形态；随机串就放弃字典，改从证书透明度 / 原包字符串 / JS 里找。
- **错误页只信变量字段**：`410 资源不可用` 这类模板页的正文是固定文案，只有 `Request ID` 和回显 IP 是变量。

## 4. 用类型错误反推 `@PathVariable` 路由

未知路径回**框架的类型错误**时，不是「不存在」，而是「路由存在但参数绑错」——这是最强的存在性正证据：

```
GET /apis/fm/app/news/detail
→ {"msg":"请求参数类型不匹配，参数[id]要求类型为：'java.lang.Long'，但输入值为：'detail'"}
```

⇒ 真实路由是 `/{id}`：`detail` 被当成 id 绑进去了。一次请求直接拿到**路径参数名 + 类型**。

- 拿到后按 `/{id}` 打 1..N；内容型资源（新闻/公告/政策）常无鉴权，可遍历
- 同理：向基础类型参数塞数组/对象/超长数值，报错里的 `参数[xxx]要求类型为` 直接白送参数名和类型
- 反向用法：要证明某路径**不存在**，必须看到 `No static resource <path>`；只看到类型错误说明路由是别名，真实路径在别处

## Pitfalls

- **把 `No static resource` 当「路由存在」**：它是 Spring Boot 3 的静态资源兜底 **404**，语义正好相反，是最好用的「不存在」判别器。
- **整批同体还硬扫**：未授权时所有 `/apis/*` 回同一句鉴权失败，此时扫多少条都是噪声，先拿票。
- **扫完不补已知阳性**：任何「0 命中」和「全命中」的批次，最后都补一发已知存在路径，确认探测器没坏。

## 相关

- 双态 oracle 的构建方式：手机号存在性、身份证是否在库、`401 vs 404` 枚举 id —— 见 `member-kyc-wall-triage` 与 `recon-negative-validation`。
