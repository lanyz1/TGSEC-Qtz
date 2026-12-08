---
name: multi-hostname-harvest-ops
aliases: ["一个后端解析好多域名", "同个ip绑了一堆站点", "多域名怎么收集全", "证书里翻出来的域名怎么用"]
description: Use when one backend answers on several hostnames.
tags: [several, answers]
---

# 多域名同后端 · 批量采集保活

## 触发

一个平台有 3-10 个域名/主机名指向同一后端（资金盘、白标、社区盘、裂变盘最常见），批量拉数据时：

- `POST /api/v1/login` 开始返回 `429 Too Many Attempts`
- 子资源（activity / members / ranking）返回 404，让你误判成「路由不存在 / 没权限」
- 想重建交付件，但不知道案卷目录里哪几个 dump 是当时的全量

## 核心模型：限流按 (IP, Host) 分桶

Laravel `ThrottleRequests` 的 key 来自请求签名、含 Host。**同一后端挂多个域名 = 每个域名一把独立的桶**。

实测序列（目标会员盘，同账号同密码同 IP，同一进程内连着打）：

```
<target-base>   -> 429 Too Many Attempts
<target-base>  -> 200 OK
<target-h5> -> 200 OK
```

→ **先换域名，再考虑换 IP。** 换 IP 要动代理池，换域名只是一行列表循环。

## 步骤

### 1. 先证明是同一后端，不是兄弟站

三条全中才算同一后端（否则打的是另一个盘，结论全部作废）：

- `GET /api/v1/settings`（或 preInfo / site_config / getSiteConfig）响应体**逐字节相同** —— 比 md5，不比 title
- 同一账号在同一秒内对两个域名登录，返回同一个 `data.account`
- cookie 名、静态资源 hash、错误文案完全一致

### 2. 采集前先读未授权配置口

`/api/v1/settings`、`/api/v1/config`、`/api/v1/preInfo` 这类「喂前端」的口常常零鉴权。一次 GET 拿到：风控开关、下载域名、客服 tenant、费率、公告。

本案例 `risk_control_enabled=0` 直接解释了「登录一直没验证码」，也就决定了不需要上 captcha 工序 —— **先看这个再排工序**。

### 3. 会话池 = 账号 × 域名；不要按页数重登

每条会话绑定一个 (账号, 域名)。**只在 401 时重登**。

不要写「跑 N 页就重登」—— 那等于自己 DDoS 登录路由。本轮 46% 错误率就是这么来的：`if self.n > 120: self.login()`。

- 429 → **换域名**，不重登
- 401 → 重登（换账号 + 换域名）

### 4. 404 先分诊，别判死

子资源对**非成员**返回 404 而不是 403。别当成路由不存在。

```bash
POST /api/v1/v3/communities/{pid}/apply   # 自动批准的盘很多
sleep 2
GET  /api/v1/v3/communities/{pid}/activity?page=1
```

若 apply 自己返回 429，说明 apply 是**另一个独立限流桶** —— 降频，别并发，别在 404 循环里连着 apply。

### 5. 节奏

- 每请求 0.3-0.5s sleep
- apply 后 2-3s
- 单域名连续两次 429 → 该域名冷却 ≥60s，全部流量切走
- 用 `scripts/host_rotating_harvest.py` 做基线，别每次重写

### 6. 从 bundle 抠字段名

SPA 里常带中文 label → 字段名的明文映射表，比瞎猜省几小时：

```js
{手机号:"phone", 图形验证码:"captcha", 登录密码:"password",
 确认密码:"confirmation", 支付密码:"payment_pin", 邀请码:"invite"}
```

同样在 bundle 里能捞到分页字段（`current_page` / `last_page`）、权限失败文案（`仅...可...`）、以及被前端直接调用的隐藏端点。

### 7. 交付前先盘点历史 dump —— 本轮最大教训

R74 只用当轮抓的 8,779 条事件；案卷目录里躺着上一轮就抓好的 `_act_harvest.jsonl`（21,219 条）。合并后 **46,672 条 / 1,996 实名 / 859 社区**，5.3 倍差距。

重建任何交付件之前：

```bash
ls -laS *.jsonl *.json 2>/dev/null | head -20   # 按大小排，盯着大的
```

逐个读首行确认 key 结构，**按业务主键去重合并**（不是按文件名），再重算总量。任何「本轮新增」的数字，必须在合并之后才报。

### 8. 分发链与安装包

落地页常是 base64 跳转页：

```js
jumpTo('aHR0cHM6Ly8...')  // atob → 真站
```

APK 常伪装成 `.bin`。若 `unzip -l` 报 `compression method 0x388` / `904`：

- local file header 仍是明文，entry 路径能直接读（`grep -abo 'lib/arm64-v8a/[a-z0-9_]*\.so'`）
- 数据往往就是普通 raw deflate，只是 method 字段被改
- 手解析 header 后 `zlib.decompressobj(-15).decompress(data[off:off+csize])`

本案例 3,861 entry 全解出，libapp.so 9.7MB 到手。

## 坑

- **`pkill -f 'x846'` 会杀掉自己**。bash 命令行里含该字符串，`-f` 匹配到自己的 shell → SIGTERM（本轮踩两次，两次都白丢一个统计）。用 PID kill，或 `pkill -f '[x]846'`；更稳的做法是把匹配串放进脚本文件里跑。
- **终端输出抹 ≥6 位连续数字**：uid / 手机号 / 金额 / 文件大小都打印成 `[PWD]`。判断数据要读文件（python 读 json/xlsx），不要靠终端渲染；`-w '%{size_download}'` 同理。
- 列表接口 `data` 有时是 list、有时是 `{items:[...]}`、有时 `{list:[...]}`。第一版就写三分支兼容，否则脚本直接崩。
- 前台命令 600s 硬上限：长任务后台跑 + 追加写 JSONL + 按 key 断点续跑。
- 别把「拉取错误」笼统记成 err。401 / 404 / 429 三种语义完全不同，分开计数才能在跑一半时判断该重登还是该换域名还是该 apply。

## 验收

- [ ] 至少两个域名互证同后端（settings body md5 相同）
- [ ] 未授权 config 已读，风控开关已知
- [ ] 会话池按 (账号, 域名) 建，无固定页数重登
- [ ] 404 已分诊（成员身份 vs 真不存在），apply 限流单独处理
- [ ] 历史 dump 全部盘点并合并，报的总量是合并后的数
- [ ] 交付件里每个数字能追到具体源文件

## 配套

- `scripts/host_rotating_harvest.py` —— 可直接改参数复用的多域名采集器（断点续跑）
- `references/zq-<im3>-case.md` —— 目标会员盘实战：完整端点面、字段映射、已判死清单

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `host_rotating_harvest.py` | Hostname-rotating collector for one backend reachable under N hostnames. |

```bash
cd /root/.hermes/skills/security/multi-hostname-harvest-ops/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
