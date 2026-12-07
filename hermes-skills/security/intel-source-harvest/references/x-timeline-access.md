# X/Twitter 全量时间线 — 通道实测与可用路径（2026-11-01）

结论先行：**免登录拿不到全量**。要按日期回溯，必须带登录态（自己的号）或 App-Only Bearer。
下面是当次实测的硬指标，不是推测。

## 一、实测矩阵

| 通道 | 结果 |
|---|---|
| `x.com/<handle>` 直连 | 403 `Access to x.com was denied` |
| 免费代理打 `x.com` | 563 条里 42 条可过 200，但 166 KB 只是 JS 外壳：`scripts: 0`、无 `UserTweets` |
| `syndication.twitter.com/srv/timeline-profile/screen-name/<h>` | 3/5 号返回 **200 / 2,227 B 空壳**（正文 `timeline unavailable`）；另 2 号给 259–358 KB 但是冻结缓存（最新停在 2026-07-13 / 2025-11-14） |
| `cdn.syndication.twimg.com/timeline/profile` | 200 / **0 字节** |
| 免登录 GraphQL（guest token + `UserTweets`） | 全部 `TimelineTerminateTimeline`，**第 1 页即终止**；能返回的号也只有 100 条且**按热度排序**（日期跨到 2015 年） |
| v2 API + guest token | `Unsupported Authentication` |
| nitter 公开实例 | 12 个实例 **alive 0** |
| RSSHub 镜像 | 5 个 → 000/403/503 |
| `1.1/statuses/user_timeline.json` | `{"errors":[{"message":"Sorry, that page does not exist","code":34}]}` |

要点：guest token 能正常签发（`POST /1.1/guest/activate.json`）——**能签 token ≠ 能读时间线**。

## 二、路径 A：本人账号 Cookie（最快）

1. 浏览器登录 `x.com`，确认首页时间线能刷出来。
2. `F12` → **Network** → 过滤 `graphql` → 任选一条 `UserTweets`/`Viewer` 请求 → **Headers → Request Headers → `cookie:`** 整行复制。
3. 整串交给脚本，脚本自己拆 `auth_token` + `ct0`。

关键：`auth_token` 是 **HttpOnly**，控制台 `document.cookie` 读不到，必须走 Network 面板或 Application → Cookies。

```bash
X_AUTH_TOKEN='...' X_CT0='...' python3 /root/.hermes/scripts/x_full_pull.py
```

脚本按 `next_token` 翻页（最多 40 页 × 100 条），翻到早于目标日期自动停，结果落 `/root/x_pull_out/<handle>.json`；验收三件套：**total / ≥窗口日期条数 / 日期区间**。

## 三、路径 B：App-Only Bearer（最稳）

X API v2 `GET /2/users/:id/tweets?max_results=100&next_token=...`，不碰账号、不受登录墙影响；前提是开发者项目的 bearer（付费档）。在脚本里加一条 header 分支即可复用同一套翻页逻辑。

## 四、路径 C：小号登录（用户不用动手）

headless Chrome + CDP 登录：`--remote-debugging-port=9222`，`Runtime.evaluate` 填表提交；弹邮箱/短信码时让用户给一次码。登录后直接 `Network.getCookies` 取明文 `auth_token`/`ct0`（比解 Chrome 的加密 Cookie 库省事）。

## 五、纪律

- Cookie 等于账号登录态：只走**用户本人浏览器自取**，不代取、不从本机残留 profile 扒别人的号；用环境变量传，不落盘、不回显。
- 别把"免登录只有最近 5–6 条"说成"抓不到"：是**不登录给不了时间线**，登录后完全可回溯。
- 汇报给硬指标（状态码 + 字节数 + 终止标志），不要只说"抓不到"。
