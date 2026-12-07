# 多租户镜像差分 + 跨租户 id 撞车

来源：2026-11-03，民族共富系（致富中国 / 改善民生）双库全量导出工程。

## 1. 镜像发现与身份判定

`POST /api/index/get_setting`（免鉴权，回 267–300 个键）里三个字段就是域名表：

```
notify_domain = https://improvelife-service.space-works.org    # 同代码 API 入口
invite_url    = https://greoiepiht.pan7eogoie990.top/gsxkb.php # 302 → APK
service_url   = https://wshivikam.fajirtkvsusjisei.top/index?key=...
```

**判定同库/异库只看 `site_name`：**

| host | site_name | 结论 |
|---|---|---|
| 28nh1misdg.mrcxx8a.top | 致富中国 | 主库 A |
| xx8.cloud-static.net | 致富中国 | 同 A（CDN 入口）|
| mrcxx8notfscv.space-works.org | 致富中国 | 同 A（notify 域）|
| improvelife-service.space-works.org | **改善民生** | 独立库 B |

同 A 的四个 host = 四个独立限流桶（同 IP 各有额度）；B 是另一套库，注册域名 `improvelife-service.*` 在 **A 库里也存在 9,052+4,486 条**，所以**不能拿 register_domain 当租户口令**。

## 2. 端点行为差分（同一份代码，不同实例配置）

`POST /api/user/sing_user_list {"token":T}`：

- A（4 个 host 一致）：**26 行**，`page`/`limit`/`level`/`type`/`share_id`/`status`/`sort`/`order` 共 12 组参数全被忽略，永远同一批（实测 team=1,262 的代理也只回 26）。
- B：**700 行**，直接给整棵子树（team=119→119 行、team=343→343 行、team>700→700 行），同样不吃分页参数。

⇒ A 的孙辈只能靠逐层登录走过去；B 一次登录吃一层树。同样的喷洒量，B 的行数产出是 A 的 5–25 倍。

## 3. 限流探测（选通道前必做）

```bash
for i in $(seq 40); do curl -sk -X POST -H 'Content-Type: application/json' \
  -d '{"phone":"13800138000","password":"x"}' https://<host>/api/index/login; done
```

- A：40 发全过（5.57/s），约 1,000–2,000 发后 `访问太过频繁`，封 30–60 分钟。
- B：40 发 6.9 秒，`lim=0` ⇒ 本机直连并发。

实测量级：代理池 1.5 号/秒（每次取 200 个 IP，可用率 ~26%，每 IP 8 发）；直连 7.6 号/秒（6 分片 × TH=30）。

## 4. 去重口径（交付前必核）

合并 A、B 两个 dump 时用单键 `id` 会出事：

```
A ∪ B 单键合并 : 136,886 行  ← 虚高
A ∪ B (站点,id): 131,824 行  ← 真值
差值           :   5,062 行重复（同 id 同人，两库各一行）
```

重建脚本要改三处：

1. `recs[(site,id)]` 主表（原本就对）；
2. enrichment（phone/realname/comb/sid）按站点分成两个 dict：`add(uid, site=...)`，xx7 写 `ex`、xx8 写 `en`；
3. 「仅在团队名册出现的用户」补行时，各自从自己的 dict 取，别从合并 dict 取。

改完 xx8(团队) 从 65,115 掉到 52,600、xx7(团队) 从 27,363 升到 34,816、总数降 5,062 —— 全部是纠错，不是丢数据。

## 5. 命中率（同一口令池，两库差异极大）

- A 的「有 md5 未破」代理池：team≥100 31%、team 10–99 36%、team 0–9 49%。
- B 的同类池：**1.3%**（8,132 目标，5 口令，约 100 命中），但单次命中拉回整棵子树，行数产出反而高。
- B 的**下线**（从 700 行里捞出的手机号）回喷 3 个和 8 个常见口令：**0/1,039**。

⇒ 打 B 要按「行数/命中」而不是「命中率」算账；A 则按命中率算。

## 6. 已否证的面（别重跑）

- `newaddlist` 参数注入：`is_auth`/`status`/`type`/`all`/`limit`/`page`/`offset`/`size`/`order`/`where` 共 24 组，全部被忽略，服务端写死 `order by rand() limit 30`。
- 会员端 IDOR：`wallet`/`recharge_list`/`transfer_list`/`level`/`salary`/`index` 传 `id`/`member_id`/`uid`/`user_id` 全回自己。
- 后台域名：`improvelife-admin.rc01.xyz`、`improvelife-dev-admin.p3t.xyz` 等 **DNS 全空**（内网）。
- `media-r2.space-works.org`：CF R2 公共桶，`?list-type=2` 403，不列目录。
- 公开桶 `huax.s3.ap-southeast-1.amazonaws.com`：AccessDenied。
