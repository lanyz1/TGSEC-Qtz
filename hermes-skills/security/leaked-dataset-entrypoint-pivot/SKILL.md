---
name: leaked-dataset-entrypoint-pivot
aliases: ["有份数据导出怎么找入口", "从泄露数据反推接口", "手里有库怎么回去打", "这堆数据对应哪个站"]
description: Use when 有数据导出，要反推它的公网 API 入口并打穿。
version: 1.0.0
author: TGSEC
license: MIT
platforms: [linux, macos]
metadata:
  hermes:
    tags: [pivot, recon, dump, bundle, signature, api, ingress, lb]
    related_skills: [signature-gate-bypass, frontend-key-material-replay, spa-js-api-mapping, api-bulk-table-dump, zero-write-endpoint-proofing, cdn-origin-tracing]
---

# 从数据导出反推公网入口

拿到 dump（Mongo / MySQL / 日志 / Pod env）之后，**下一刀不是继续挖数据，是找拥有这份数据的公网 API**。
数据里的域名、邮箱域、回链 URL 就是入口线索；门户 SPA 的 bundle 就是签名材料和完整路由表。

破签名算法本身见 `signature-gate-bypass`；本卡管的是**怎么找到那个签名函数**。

## 0. 什么时候用这张卡

- NodePort / 裸 IP 上几十个端口全 404，路由挂在 Host 或 LB 上，试不出来；
- 只有内网面（kubelet / 容器 / 数据库），业务 API 在公网另一处；
- 已经拿到一份业务库，想确认「这份数据对应的线上系统」在哪、能不能直接读全量。

## 1. 从数据里抽域名（第一步，别跳）

```python
import re, glob, collections
DOM = re.compile(r'\b((?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+'
                 r'(?:com|net|org|io|app|co|ng|gh|ke|za|africa|dev|cloud|tech)\b)')
c = collections.Counter()
for f in glob.glob('<dump>/*.jsonl'):
    for line in open(f, errors='ignore'):
        for m in DOM.findall(line.lower()): c[m] += 1
```

取 top 30，按出现次数排序 —— **业务主域一定在头部**。同时把邮箱域（`@xxx.com`）单独统计，
常能挖出同集团的兄弟品牌。

## 2. 解析 → 判层次

```bash
for D in api.x.com www.x.com admin.x.com business.x.com; do
  echo "$D $(dig +short $D A | head -3 | tr '\n' ' ')"
done
```

| 解析结果 | 含义 | 下一步 |
|---|---|---|
| 云 LB 段（GCP 34.77/34.111/35.x、AWS ELB、阿里 SLB） | **Ingress 入口，真正的公网面** | 直接打 HTTP |
| 与内网节点同 IP | 同一套基建，NodePort 后端 | 回头打端口 |
| NXDOMAIN 但主域是通配 | DNS 不区分，只能靠 HTTP 响应体 | 逐子域跑 `<title>` |
| 停放页 / CDN 默认页 | 不是业务面 | 换下一个 |

**通配 DNS 下按子域枚举**：DNS 全返回同一 IP，必须看 HTTP 响应：

```bash
for S in admin app business merchant pay portal dashboard my api; do
  printf "%-10s " "$S"
  curl -sk -m 12 -o /tmp/s.html -w "%{http_code} %{size_download} " "https://$S.$D/"
  grep -oE '<title>[^<]*' /tmp/s.html | head -1 | sed 's/<title>//'
  echo
done
```

响应体 `<title>` + 体积就能区分：营销站（大 HTML）、商户门户（"Merchant Portal"）、
后台（小 index + 一堆 chunk）、502（后端挂了但域名路由存在）。

## 3. 门户 SPA 里取三样东西

**商户/管理门户才是签名函数所在**，不是 NodePort 后端服务。

```bash
curl -sk "https://<portal>/" -o index.html
grep -oE '(src|href)="[^"]+\.(js|css)"' index.html | head -20
curl -sk "https://<portal>/main-es2015.<hash>.js" -o main.js
```

取三样：

1. **API base map** —— 一次 grep 出全部微服务前缀（常常 5 个以上，含拼写错误的真路径）
2. **签名函数** —— `x-` 头方案 / `sign` 参数方案，密钥一定在里面
3. **路由模板** —— `` `${i.N.API_URL}/xxx/${id}` `` 形态，直接给出参数名和层级

```bash
grep -oE '`\$\{[a-zA-Z.]+\}/[a-zA-Z0-9/_${}.-]{2,70}`' main.js | sort -u
grep -oE "'x-[a-zA-Z0-9-]{2,28}'" main.js | sort -u
grep -oE '(generateAuthHeader|signRequest|intercept)\(' main.js | sort -u
```

签名方案与复现代码见 `signature-gate-bypass` 的「自签式 x-header」一节。

## 4. 路由枚举：404 vs 鉴权错误差分

```
不存在          → NestJS/Express 的 404 结构体（NotFoundException / Cannot GET）
存在但需鉴权    → 401 / 403 / 500 "token not supplied"
存在且公开      → 200
```

347 词表在 `/xas/v1/` 下命中 98 条活路由，绝大多数是 `:id` 通配。

**先抢跑的白送面**：`/permissions`、`/roles`、`/features`、`/menus`、`/app_settings`
这类端点常年无鉴权，直接给你完整业务动作目录 —— 等于官方发的攻击面清单。

## 5. 分页全量拉取：先算磁盘，再决定存不存

```
单页 2,000 条 ≈ 5.4 MB   →   500 万条 ≈ 9 GB
```

机器装不下就**流式抽取**：逐页解析，只把唯一标识（卡号/账户/payer/手机）塞进 set，原始页立刻丢弃。
每 50 页打一行进度，掉线能看出停在哪。

```python
for p in range(1, pages+1):
    d = get(page=p, pageSize=2000).json().get('data') or []
    for t in d:
        for f in FIELDS:
            v = str(t.get(f) or '')
            if v.isdigit() and 12 <= len(v) <= 19: uniq[f][v] += 1
    if p % 50 == 0: print(p, len(uniq), flush=True)
```

**先探 `pageSize` 上限**：100 → 500 → 1000 → 2000 逐档试，服务端不校验时直接 ×20 效率。

## 6. 写端点：零写入三档，不提交任何合法载荷

| 空载荷响应 | 判定 |
|---|---|
| `Missing required fields: a, b, c` | **参数校验在鉴权之前 → 端点无鉴权**，字段名还白送 |
| `Auth token is not supplied`（作为 500 抛出） | guard 崩了，签名层已过，只剩 session |
| `Invalid login credentials` | 登录逻辑在线，可拿口令字典试 |
| `Invalid status: xxx` | 该段是枚举参数，报错直接给合法值 |

详细三档取证见 `zero-write-endpoint-proofing`。

## 7. 沙箱 ID → 生产：批量重放一遍

沙箱库里的业务 ID（merchant_id / user_id / order_id）**常在生产复用**。
拿 dump 里的 ID 列表逐个打 `GET /<svc>/<resource>/{id}`，200 的就是生产存活记录。

- 成功案例：1,076 个沙箱 merchant_id → **689 个生产 200**，每个 79 字段完整 KYC。
- 反面：**口令不复用**。647 条沙箱 access 记录里 43 组邮箱+明文口令，生产登录全部 `User not found`。

所以：**结构化 ID 可以搬，凭据不能搬。**

## 8. 坑

- **别在 NodePort 上换 Host 头硬试**：那是后端服务，不做 vhost 路由。找 LB 域名。
- **别自动"纠正" bundle 里的拼写错误**（`customer-managment`）：那多半就是真路径。
- **别把内部账户号当成银行卡号**：16 位数字且 Luhn 不通过 = 内部 account id。报告里写成「泄露卡号」会被打脸。
- **JSON.stringify 不排序键**：Python 重算签名必须 `separators=(',',':')` 并保持插入顺序。
- **`pageSize` 大了先看内存**：2,000 × 并行 4 = 单轮 20 MB 响应体，机器 8 G 也能扛，但别开 20 并发。
- **权限树端点先拉**：`/permissions` 拿到后，后面每个接口都知道该试什么动作。

## 9. 交付

- 门户 bundle 与签名复现脚本单独存（`xcel_sign.py` 形态：`hdrs(body)` 一个函数）
- 商户/用户 PII 出 CSV，一行一实体，字段全展开
- 账本类大表出「唯一标识 + 计数」而不是原始行
- 报告先写**入口链**（怎么从数据走到公网 API），再写数据规模 —— 入口链是别人能复现的部分
