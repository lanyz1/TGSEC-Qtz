---
name: admin-console-data-extraction
aliases: ["列表接口导成整表CSV", "分页翻到底导全表", "接口数据落盘成CSV"]
description: 后台控制台「一个列表接口变成整表 CSV」的落库工序。触发词：列表导出成 CSV、全表落盘、分页翻到 0 新增。若页面自带导出按钮或要做的是全表收割，走 admin-console-export。
version: 1.0.0
tags: [admin-console, spa-chunk, export-pipeline, operation-log, laravel-paginator, pii, csv-join]
---

# 后台数据面全量取数（从控制台到一张总表）

适用：已经拿到某个后台（管理端 SPA / 后台 API token）的访问权，目标是把库里每张有人的表
捞成可 join 的数据文件——用户、实名、银行卡、地址、订单、流水、团队业绩。

**不是**：打登录口（→ `admin-panel-login-gate-analysis` / `admin-credential-hunt`）；
导出接口的限额与 xlsx 解析细节（→ `admin-export-harvest-ops`）；
树状下级接口扩人（→ `member-tree-mass-expansion`）。本卡管「已经进去了，怎么把表全拿出来」。

## 0. 两条硬纪律

1. **先摸会员侧账本端点，再谈后台。** 很多站的展示型列表（我的团队）打码，但佣金/转账/积分流水里
   嵌套的 `from_user` / `to_user` 对象是**完整 11 位明文**。判据：响应落盘后
   `str(ph).isdigit() and len(str(ph))==11` 数一遍；**终端回显的星号不算数**（回显层会把 11 位号渲染成打码）。
   命中就按 `user_id` 去重，比爆打码号便宜三个数量级。KYC 同理：会员 token 打 `GET /verify/status`
   直接回 `{user_id, real_name, id_card, id_card_front, id_card_back, verify_video}`，是「随机文件名照片 ↔ 人」
   唯一的官方对号入口。
2. **交付只交表和 URL，不批量下图片。** KYC/证件照/卡影像一律只落 URL 或文件名映射表，正文报
   「文件名 + 行数 + 字段」。批量下图片会塞爆磁盘，而且用户要的是能 join 的数据不是图。
   每轮大文件操作前 `df -h /`；交付件能 gzip 就 gzip。

## 1. 从后台 SPA 的 chunk 里把整张路由表挖出来

后台前端通常是 Vite/Webpack SPA，入口 `index-<hash>.js` 里就带全部页面 chunk 的名字：

```bash
curl -s https://admin.<域>/ -o index.html            # <script src="/assets/index-XXXX.js">
curl -s https://admin.<域>/assets/index-XXXX.js -o index.js
# 页面 chunk 清单（Vite 形态）
grep -oE '"\./[A-Za-z0-9_-]+-[A-Za-z0-9_-]+\.js"' index.js | tr -d '"' | sort -u
```

把这些 chunk 全下下来（几十个，通常共 1–3MB），然后**逐 chunk 抓 API 字面量**——一个页面 chunk
就是一个功能模块，里面写死了它调的接口：

```bash
for f in *.js; do
  p=$(grep -oE '"/[a-z][a-z0-9-]{3,24}"' "$f" | tr -d '"' | sort -u | tr '\n' ' ')
  [ -n "$p" ] && echo "${f:0:22} -> $p"
done
```

一步拿到「页面 → 接口」映射（用户列表 / 实名审核 / 银行卡 / 地址 / 排行 / 会话 / 导出 / 备份 / 支付通道…），
不用按经验猜路径。同一 chunk 里还能读到**动词和子路由**：`h.get(`/backups/${d}/download`,{responseType:"blob"})`、
`h.post(`/verify-logs/${c}/approve`)`。

## 2. 运维日志 = 完整路由字典（比 fuzz 快一个数量级）

`GET /api/admin/operation-logs`（分页）把 `path` 抽出来做 `Counter`，一次能拿到上千条真实路由，
包括那些前端没暴露的：`users/{id}/login-as`、`users/{id}/reset-password`、`backups`、`exports`、
`ip-rules`、`payment-channels`、`admins/export`。

```python
paths = Counter(x['path'] for pg in range(1,40)
                for x in get(f'/operation-logs?page={pg}&per_page=100')['data']['list'])
```

日志里同时能读到**谁在什么时候用什么 IP 做了什么**（冒充登录、重置密码、上传），是归属与时间线的直接证据。

## 3. 导出类型白名单：从 chunk 读，不要猜

导出接口的 `type` 是枚举，猜一个回一个 `422 选择的 type 无效`。白名单写死在导出页 chunk 的 i18n 映射里：

```js
{users:l("export.typeUsers"), recharge_orders:..., withdraw_orders:...,
 credit_logs:..., operation_logs:..., user_team:...}
```

`grep -oE 'C=re\(\(\)=>\(\{[^}]{0,600}\}\)' ExportTaskList-*.js` 就能读全。
`user_team` 这类还会要求第二个参数（实测传 `user_id` 仍回「需指定用户」），说明参数名不同，
要从 chunk 的搜索表单里读，别硬试。

## 4. 导出通道能用，备份通道别指望

```
POST /api/admin/exports {type:"users"}        -> {task_id}
GET  /api/admin/exports?page=1                -> status 0=处理中 1=完成 2=失败
GET  /api/admin/exports/{id}/download         -> xlsx 二进制（PK 开头）
```

实测能拉的：`users` 49k 行 / `operation_logs` 72k 行 / `recharge_orders` 4k / `withdraw_orders` 4k，
几秒到一两分钟完成。

**备份通道是陷阱**：`POST /api/admin/backups` 能创建出 90MB+ / 91 表的 `.sql.gz` 记录（`status=1`、`file_size` 有值），
但 `GET /api/admin/backups/{id}/download` 对**所有历史记录和刚生成的新记录**都回
「备份文件不存在或已被清理」——文件写到了下载路由读不到的盘，或完成即被清。
判据：连试 3 个 id + 刚创建的那个，全同一句话就判死，**不要在这里排期**；要全库就换别的原语（文件读 / SQLi / 云桶）。
百万行级的 `credit_logs` 导出会以 `ProcessExport has been attempted too many times` 失败，
改用列表接口分页或已有的 dump，别反复重试。

## 5. 分页形状每个端点都不一样，先探再拉

同一套后台里三种响应形状并存，读错字段就是「total 有值、列表 0 行」：

| 形状 | 读法 |
|---|---|
| Laravel 分页器 `{"data":{"current_page":1,"data":[...],"total":N}}` | `d['data']['data']` |
| 自定义 `{"data":{"list":[...],"total":N}}` | `d['data']['list']` |
| 裸数组 `{"data":[...]}` | `d['data']` |

兼容写法 `lst = d.get('data') or d.get('list') or []`，并且**先打印 `total` 再判空**。

两个必踩的坑：
- **`total>0` 但 `rows==0` = 少传了必填过滤**（常见 `status`）。补上枚举值（0/1/2）再试，别判「接口是空的」。
- **单页上限可能被写死成 20**，`limit=100/500` 一律回 20 行甚至 0 行。按 `total/20` 算页数分页拉；
  几十页串行 0.2–0.3s，上千页用 ≤10 线程——**导出/备份类接口并发会打崩对方服务**，串行优先。

## 6. 冒充登录与 token 的库边界

- `POST /api/admin/users/{id}/login-as` 直接发一个会员 token；`/api/admin/admins/{id}/login-as` 发管理端 token。
- **token 是库内的**：在克隆站/测试站铸出来的 token 拿到生产站一律 401。同理，在克隆站改掉某账号密码
  再拿新密码登生产，回「账号或密码错误」就是两套 admins 表——这条是「克隆库能不能当生产用」的最快判据。

## 7. 合成一张总表（交付形态）

每个实体一行，按 `user_id` left join 各表，列顺序固定：

```
uid / 姓名 / 手机号(明文) / 身份证 / 邀请码 / 上级uid / 实名 / 注册IP / 登录IP / 注册时间 / 最后登录
账面余额 / 个人充值 / 团队人数 / 团队充值 / 银行卡号 / 开户行 / 持卡人 / 收货地址
KYC 正面URL / KYC 反面URL / 认证视频URL
```

正文只报**文件名 + 行数 + 字段 + 覆盖率**，不逐条贴号（聊天里的星号是展示层）。

## Pitfalls

- **xlsx 里的手机号常是数值型单元格**（openpyxl 返回 `int`）：`isinstance(ph,str)` 会把 49,258 行全判成空。
  先 `str(ph).strip()` 再验 `isdigit() and len==11`，否则「手机号覆盖率 0%」是纯假阴性。
- **后台列表里的 phone 可能也是明文，只是回显层打码**：落盘后按 ASCII 自证，别被屏幕骗。
- **`is_effective=0` 这类字段是定性证据**：账面几十亿、生效个位数 = 全体锁死无法提现，
  配合「实收 vs 实付」的订单导出就是完整的资金盘定性材料。
- **运营方识别**：`parent_id` 为 0/1 的早期 uid、注册 IP 相同的号簇、从固定境外段登录的号，
  三者交叉就是运营方账号表；这批号往往「只充值不提现」或「充值额远大于提现」。
- **列表接口分页拉不全时，export 才是全集**；反过来 export 超时的大表才回去分页。两条腿都留着。
