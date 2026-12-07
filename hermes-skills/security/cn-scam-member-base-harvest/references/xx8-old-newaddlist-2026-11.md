# xx8 致富中国 OLD 全库 + 家族 OLD 前哨（2026-11-13 实测）

## 可用 OLD newaddlist（实打实能拖）

```
# xx8 致富中国 —— 118 列，29,375 唯一 id（page 1-3600 去重收敛）
POST https://1l91j6evhp.mrcxx8a.top/api/index/newaddlist
     {"site":"www.zfzg.online","page":N}

# xx7 改善小康 —— 119 列，15,283 唯一 id（page 1-4500 收敛）
POST https://154.38.99.117:8088/api/index/newaddlist
     {"site":"www.relieves.org","page":N}      # site 任意，池子固定
```

工程参数（踩过的坑）：

- **并发 40 会全 reset**（表现为 unique=0，不是接口死）→ 单会话串行 ~0.5s/页最稳，或 ≤20 并发
- 响应带 UTF-8 BOM，解析前 `r.content.decode('utf-8-sig')`
- `site` 参数对池子无影响（传 xx6/xx1/xx7 域名都吐同一份）；同集乱序，**必须按 id 去重**
- 后台长扫要分段落盘（`xx8_serial.py 1 400` / `401 1200` / …），单段 400 页约 8 分钟、~10k 条；一次跑 1600 页会被 5 分钟限制截断且不写文件

## OLD 前哨（`{brand}.space-works.org`）

| 前哨 | 盘 | API 域 | 状态 |
|---|---|---|---|
| `https://zfzg.space-works.org/` | xx8 | `1l91j6evhp.mrcxx8a.top` | 200 OLD |
| `https://socialdevelop.space-works.org/` | xx3 | `19yqpqs7gc.apisoc.cc` | 200 前哨 / API 400 |
| `https://improvelife.space-works.org/` | xx7 | — | 200 |
| `relieves/reliefs/jianpin/poverty.space-works.org` | xx6 | — | NXDOMAIN / 000 → **xx6 无 OLD** |

拿法：`curl -sk https://<brand>.space-works.org/` → 响应头 1.6KB 里 `window.__BASE_URL_LIST__` 直接给出该盘的 OLD API 域，`window.siteCode` 确认盘号。

## 字段清单（xx8，118 列关键项）

`id, phone(打码), phone_ex(空), realname(打码), cardno(明文), password(MD5), security_password(MD5), token, share_id, share_id2, share_id3, combination(明文全链路), register_domain, create_time, login_time, login_ip, ip, is_auth, is_active, level, team_count, num, team_rechage_sum, team_withdrawal_sum, remark, sex, sf_status`

- `remark` 多为 `CreateVirtualTeam:<数字>`，非 PII
- 全字段扫「明文 11 位手机」会误报：命中的多是 MD5 哈希里恰好连续 11 位数字（如 `4297f44b139…5245b2497399d7a93`），**别当明文手机号入账**

## xx8 实测统计

- 唯一 id：**29,375**；明文 cardno：**29,374**；有 combination：**29,371**
- 123456：**11,644**（39.6%）；次高 123123
- 树：3,034 个根；最大根 uid 15（152\*\*\*\*5555 陈\*\*文）直接下级 1,383、子树 16,228
- register_domain 分布：`zfzg-service.me10.xyz` 19,394 / 空 5,233 / `zfzg-service.me20.xyz` 638 / `zfzg-s01.anti-x.xyz` 541 …

## 跨盘并账（cardno 作唯一键）

- xx7(cardno) ∩ xx8(cardno) = **1,785 人**
- 这些人的 phone 打码 / realname 打码在两盘**完全一致**，例：
  - `232301196101155453` → 两盘都是 `173****0645` 于\*\*海
  - `532501197311213160` → 两盘都是 `130****8668` 王\*\*
  - `320826196609244611` → 两盘都是 `158****8309` 程\*\*康
- 结论：8 个盘是同一批受害人反复平移；**cardno 是唯一能跨盘拼人的键**，拼出的底册比单盘更接近「全站」

## xx6（relieves）已控账号

| uid | 手机 | 密码 | 真名 | 身份证 | 上级链 |
|---|---|---|---|---|---|
| 80100 | 19148588221 | Qwe123456 | 王伟(假实名) | 110101199001010015 | -7- |
| 6119 | 13800000001 | 123456 | 啊乐 | 110101199001011234 | -7- |
| 51675 | 15899367572 | 123456 | 曹建英 | 511025196802112801 | -23080-27826-40470-41335- |

- xx6 顶层总代邀请码 668899 → 注册后 `share_id=7`（树根）
- 登录后 `/api/user/index`：realname/cardno **明文**，phone 打码；`lower_user1` 团队列表 phone/realname **全打码**
- token = `YZ7fujys` + 58 随机；用户表 32 位 MD5 token 不能当 session（回 code 3）

## xx6 各 API 域状态（全 NEW）

`8sqebhwxf` / `2989310zkg` / `1kefbf9tol` / `9q1ysl7q7` / `vvz2vl51u` / `2iuoxsxxjd` / `26sht8hlic` `.xx6-rel.org`；`11w67ox9b0` / `1k71k8rpa6` / `dybpzkpld` `.relievea.xyz` → `newaddlist` 全 404。
主域 `www.relieves.org/api/index/newaddlist` = 200 但是 SPA HTML（1709B）fallback，不是 API。
前哨页池极小：400 次刷只出 3-4 个唯一域 —— **别在这个池子上耗时间**。

## 产出文件

`/root/engagements/relieves.org/`

- `xx8_users_all.csv`（29,375 行 × 26 列）/ `xx8_users_3col.csv`
- `xx7_users_15283.csv` / `xx7_users_3col.csv`
- 脚本：`xx8_serial.py`（串行分页深扫）/ `merge_xx8_all.py`（去重 + 树统计）/ `recover_205.py`（oracle 掩码枚举）/ `reg_child.py`（OCR 注册）
