# Xcdn 多租户盘：全表口三条件 + 源站封禁旁路（2026-11-16 实测）

## 背景
xx 系（xx1–xx8 国家战略盘）农场。目标要「整个库」，只有 Web API。
当天两件事同时发生：xx7 全表口拿下 15,507 行；随后千级账号登录把源站 /24 打成全端口 timeout，靠域名前置继续作业。

## 一、全表口三条件（关键，错一个就是 403/404）

```
POST https://<api-base>/api/index/newaddlist
body (form-urlencoded): site=https://<站点域名>&page=<随机数>
headers: Origin: https://<站点域名>
         Referer: https://<站点域名>/
         User-Agent: Mozilla/5.0
```

- `site` **必须是站点域名**（从前哨页里取，如 `https://c5triiap8.mrcxx8f.top`），不是 `__BASE_URL_LIST__` 的 API base，也不是 IP。
  - 传 API base → **403 且 body 长度 0**（无任何错误文案，最容易误判成「该盘没有全表口」）。
  - 传 IP → 404 `An error occurred`。
- 缺 `Origin`/`Referer` → 同样 403 空 body（Xcdn 按 Origin 做 CORS 白名单）。
- 有了域名+CORS 头：200，**118–119 列全字段**，30 行/页，无 total。

## 二、免 token 的盘

xx8 的 `newaddlist` 在域名前置下**不需要 token**：任意 page 直接吐 30 行 × 118 列（含 `cardno` 明文、MD5 密码、团队资金列）。
xx7 也有免鉴权镜像（`2f2rnuiin7.ixx7mprove.cc`，数据同 15,507 池）。
→ 遇到新盘，先裸打一次 `newaddlist`，别假设一定要 token。

## 三、随机窗口饱和（同 api-bulk-table-dump §3.5）

- 30 行/页、`page` 当随机种子、同 page 两次结果不同。
- 24 线程 27 页/s；xx8 从 0 到 29,733 约 18 分钟（9,800 页，末段 2,000 页零新增 = SATURATED）。
- 判全量：增量窗口连续 2,000 页为 0。
- 当日口径：xx7=15,507 / xx8=29,733 → 合并 45,240，唯一身份证 43,365（交集 1,818）。

## 四、源站封禁后的旁路

症状：`154.38.99.0/24` 全部 10 台、8088 与 22 全部 timeout；Cloudflare/域名前置仍 200。

可用手法：
1. **staticCdn 当 API 网关**：`https://cdnf.xx7-imp-api.org/api/index/newaddlist` 正常返全字段（`Server: Xcdn`，CORS 回 `Access-Control-Allow-Origin: <站点域名>`）。
2. **前哨页每次刷新换 API base**：`__BASE_URL_LIST__` 每请求一变，取最新的即可。
3. **center 配置服务解全部站域名**（见下）。

不可用：直连源站、SSH、任何非 443/80 的端口。

## 五、center 配置服务（一次拿全部站域名/IP）

```
GET https://<center>/index/index?code=xxN
Host: <任一站点域名>        # 域名门，缺了回 "Please access via the domain name"
→ {"status":true,"data":{"data":"<base64url>"}}
AES-GCM key=94389aeb39036c75d014d4f9fb940277  iv=825ae5d814da
→ {"center_domain":[19 条],"site_domain":[N 条]}
```

- 活节点：`149.104.34.141/142`（154.38.99.115 同服务但常被封）。
- xx1/3/4/5/6/7/8 七个站全有；xx2/xx9 无。
- 解出的 IP 含新集群 `38.182.151.3/.6/.7:8088`、`45.202.215.202/203`（直连常 timeout，靠域名前置）。

## 六、版本矩阵（同日实测）

| 站 | newaddlist 形态 |
|---|---|
| xx7 | 119 列全字段（.117 / 域名前置 / 免鉴权镜像） |
| xx8 | 118 列全字段（免 token，域名前置即可） |
| xx5 | 4 列 MID（realname/phone/num/message） |
| xx1 / xx3 / xx4 / xx6 | 404（该版本无此路由） |

## 七、打码与还原现状

- 全表口 phone/realname 恒 3+4+4 打码；换 XFF / UA / site 值 / 调用者等级全部无效。
- `sing_user_list` 同盘 **明文**（702/702）——逐端点判，不要用一个端点的打码推全盘。
- 免费先手：明文池前缀+后缀匹配（本案 11,351 池 → 只还原 2,920/15,507，两盘人群几乎不重叠）。
- 离线 `MD5(候选号)==库内哈希` 只中 37/15,507，别当主路。
- 主路：`check_phone` oracle 10^4 扫描。**开扫前每台 host 用 19999999998 自证**：8 台里 7 台恒回「已被注册」= 假阳性。
- 吞吐：100 线程 353 req/s；200 线程反而 81 req/s（限流反噬）。
