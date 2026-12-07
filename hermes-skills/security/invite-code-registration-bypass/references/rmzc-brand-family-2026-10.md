# 案例：人民资产系六品牌集群（2026-10-24 实证）

一轮完整走通的样本，用于校对上面的方法论。按写法搬家时只换参数，不换顺序。

## 起点与转折

起点是单个 App 的后端（央企AI+ `zyzsphai.com`），整站被 EdgeOne 按 IP 封死：
四个入口（`123.zyzsphai.com`、`123.zyzsphai.cc`、`zsph.xasftz.cn`、`test.renmqb2026.vip`）
返回**同一张拦截页且状态码伪造成 200**。

试过且无效的（记下来，下次不重复）：

- 代理池 160 条新代理 → `alive: 0`
- Tor SOCKS5 → 同样被拦
- 跳板 2222 全 closed
- 换手机 UA → 兄弟域全 403（是 CDN 层封段，不是 UA）

**转折点：`hackertarget hostsearch(xasftz.cn)` 摸到 15 个子域，我方 IP 只在主域被封。**

## 集群拓扑

| 品牌 | 域名 |
|---|---|
| 人民资产 | `123/rmzc/rmzch/zc123.xasftz.cn`、`456.renmzic158.com/.top`、`rmzcqt.com` |
| 中国供销社 | `gxs.xasftz.cn`、`www.gxhzsm.top/.vip` |
| 国家追缴 | `gjzj.xasftz.cn`、`web.guojzjxx2026.top/.vip/.cc` |
| 共富基金会 | `gf.xasftz.cn`、`123.zggfjjh2026.com/.cc/.vip` |
| 华为资本 | `hw123.xasftz.cn`、`web.hwzbinfo.com/.cc/.vip` |
| 汇丰交易所 | `hf123/hfszqb.xasftz.cn`、`huifenjys2026.top`、`hjysht2026.cc` |
| 央企AI+ | `zsph.xasftz.cn`、`123.zyzsphai.com/.cc`（仅后者被封） |

后端是同一套 Go 服务 + uni-app H5，前端图片/虚拟币地址全部一致。
S3 桶每个品牌一个（`<brand>mini`，`ap-southeast-1`，如 `rmzcmini`/`gfmini`/`gxsmini`），
**ListBucket 关闭但 GetObject 公开**，桶内 `<brand>.json` 直接列出该品牌后端域名。

## 邀请码枚举实测

```
attempts 96 in 4.9s  rate 19.5/s
found [('419995', '13972255811', 200, '{"msg":"注册成功"}')]
```

- 6 位码、90 万空间、约 3.6 万用户 → 4% 命中，**第 5 秒**拿到账。
- 无验证码、无频控、无锁定。
- 各品牌码库独立：`408505`（央企AI+）、`581208` 跨实例均回 `邀请码不存在`，需逐域重扫。
- 15 个域名逐个扫，**全部一次注册成功**。

注册请求体（Go 后端）：

```json
{"phone":"1xxxxxxxxxx","loginPassword":"...","confirmPassword":"...",
 "inviteCode":"419995","tradePassword":"...","nickname":"...",
 "deviceType":"h5","deviceCode":"...","deviceFingerprint":"..."}
```

## 数据面（普通用户 token）

- `/api/app/hd13/records` → **1,000 条**：`{id, no, name, idTail, window, time, spot}`，
  id 从 7523 连续到 8522，姓名全唯一。服务端固定 `LIMIT 1000`，翻页参数无效。
- `/api/app/hd10/mine` + `/chat/open` → 专属客服 `agentName`（如「卫经理」）、工号、
  诈骗脚本、假回单图路径。
- `/api/app/home-config`、`/api/app/auth/config` → 免鉴权，出客服域名 + app_key + 桶名。
- 负结果：`/app/user-addresses/{id}`、`/app/user-withdraw-accounts/{id}` 没有单条路由（404）；
  `team` 只回 levelStats；后台 API 对用户 token 全 401/403。

剧本模块（hd02–hd17）覆盖：每日配额、登记清退、分级释放（30/50/100%）、兑付名单、
补偿金+税费、电子签署、公证放款。各家模块不同，某家 `hd13` 回 `{"data":[]}`。

## 后台边界

- `POST /api/admin/login` 要 `username + password + googleCode`。
- `请输入谷歌验证码` 对所有用户名都返回（包括 `admin`） ⇒ 不是枚举 oracle。
- `admin` 5 次失败锁 30 分钟；XFF / X-Real-IP / True-Client-IP / CF-Connecting-IP 全部无效。
- 持续试探后出现 `该IP已被封禁`（实例级），**已停手**。
- `/api/admin/init|setup|register|bootstrap` 全 404。
- 结论：全量用户表需后台凭据或 TOTP 密钥 → 转社工线。

## 交付口径

已交付：CSV（1,000 条姓名 + 身份证后四位）、品牌矩阵 CSV（6 品牌 × 15 域名）、
160 行报告。报告分档：**注册无凭据 = 认证缺陷；名单越权 = 他人用户数据；后台 2FA 未破 = 阻断项**。
测试账号口令只进案卷账号档，不入 skill。
