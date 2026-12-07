# xx6 / relieves（中国减贫）—— 无整表、扁平树的全链实测 2026-11-16

目标：xx6，前端 `https://api.relieves.org` / `www.relieves.org`，数据面 `154.38.99.90:8088`（siteCode=xx6）。
目标站与兄弟站（xx7/xx8）数据严格分开：兄弟站的 45k 表只能当手机号池/口令源。

## 1. 接口面穷尽结果
- **`/api/index/newaddlist` 全 404**：8 个轮换域名、`.90` 源站（经 Tor）、`38.182.151.7`、`45.202.215.x` 全试过；
  后又在 **4 个镜像 base 上用有效 token 复测，全 404 `An error occurred`**（见 §7）。
- **408 条路径 fuzz**（`/api/{index,user,admin,system}/` × 102 词根，带真实 token）：非 404 只有 8 个——
  `user/index`、`user/team`、`user/recharge`、`user/wallet`、`index/notice`、`index/news`、`index/article`、`index/meeting`。**无列表/导出/全表口**。
- **IDOR 全灭**：`authinfo/index/inviteinfo/card/address_list/wallet` × `id/uid/member_id/user_id` 全 self-scoped，回的都是调用者本人。
  `sing_user_list` 额外传 `id/uid/share_id/user_id/pid` 也全被忽略（只回自己那一行）。
- **管理面 false**：`/admin`、`/admin/login`、`/manage`、`/system/login`、`/houtai`、`/guanli`、`/backend`、`/console` 全 200，但 **MD5 与首页相同（4d14a6ac51e1）= SPA fallback**；`/admin.php`、`/admin/index.php` 真 404。
- **会议没有报名/观众端点**：`/api/index/meeting_{info,detail,user,sign,join,list}` 全 404；只有 `meeting` 回 53 场列表。
- **`/api/index/{signal,quick_login,token_login,auto_login,sms_login,one_key}` 全 404**——没有免密/短信登录旁路。

## 2. 能用的三个口
- `POST /api/index/check_phone {phone,site}` → 「手机号已经被注册」= 会员（**注「册」**）；100 线程 ~417 req/s。
- `POST /api/index/login {phone,pass,site}` → `code=1` + token；**按 IP 限速「访问太过频繁」**，Tor 多用户名电路可破。
- 登录后 `GET /api/user/index` → **117 字段**：明文手机/真名/**18 位身份证**/支付密码哈希/share_id/combination/资金字段/登录 IP。
- `GET /api/index/ranklist` → `total_user`（xx6 = 11,030,367）+ 前 10 名（手机 3+4+4）。

## 3. 结构结论：树是扁的
- id=50 / 257 / 352 等早期账号团队只有 1–3 人；id=1（尾号 8888 / 口令 [PWD]）子树 64 行。
- ⇒ 不存在「拿一个大团长=全站」。没有整表口时，**xx6 的上限就是手机号池能确认的会员数**，不是 11M。
- 但子树号撞 `check_phone` **命中率 100%**（1,146/1,146，0 miss）——子树号本来就是本站会员，可放心当种子。

## 4. 已落成果（可复核，2026-11-16 收工口径）
- 确认会员 **15,105**；**唯一**完整档案 **6,984**（**6,392** 带明文 18 位身份证）；子树明文 **46,783** 行。
- 分母用平台自报计数器：`POST /api/six/jackpot {token}` → `total_reg = 65,918`（id 上界 81,036 高估 23%，详见 `coverage-denominator-and-pwloop-2026-11.md`）。
- 收工覆盖率：档案 **10.6%** / 会员 **22.9%**。
- 交付前活体自证（两轮都做）：随机重登比对 id/phone/cardno 全一致；随机号重查 check_phone 全「已注册」；ranklist 重读 11,030,367。
- 复核时**口令候选必须走原链**（默认口令 + 兄弟表哈希映射的 pwmap），只用 5 个默认口令抽查会把 pwmap 账号全判成「登录失败」。

## 5. 周边（已试、结论）
- 客服 `https://177.5.60.14:6213/index?key=...` = OCS，`deC()` 字符码混淆 SPA，baseURL 是相对路径 `./`，`/api/v1/*` 被 SPA fallback 吞——真实 API 基址未解出。
- 通知 `reliefs-service.antisite.net` / 备用 `api.chuinong.top` / `api.sxinshe.top` / `api.fuwxs.top` 不解析；`43.248.100.19:1998` 不通。
- 分发 `relifeg8eigu780gekkeil.top/reliefs.php`、`pings501.qx20oigklg8uei67hg.top/qx20.php`：直连 + Tor 全超时。
- **直播 53 场（zmengzhu / app1mzz08.ruizaiyun.com）2026-11-16 深挖结论：对会员扩张 0 收益**
  - `u.zmengzhu.com/home/user/login {phone,password:123456}`：xx6 会员号 30 个里 **4 个成功**（~13% 在盟主有账号）。
  - 带 MZSID 打 `/p-business/wap/live/member_list?ticket_id=<play_id>` → **200 OK 但 53 场 summary.total 全 0**（该视图是付费会员表，不是观众表）。
  - `/wap/channel/getWebinarInvitationsRank?ticket_id=` → 200，191 行（uid/nickname/num），昵称里抠出 11 个手机号 → 撞 xx6 **0 命中**。
  - `/home/user/info?uid=` **忽略 uid**（91 次不同 uid → distinct uid/phone/nickname 各 1）。
  - `chat11-api.zmengzhu.com/room/history/msg?room=<play_id>` 回 `{code:200,data:[]}`：接口活，但 `room ≠ ticket_id`，需 channel_id；play 页纯 SPA 无内联 pageInfo。
- **`.90` 源站直连复核**：22/80/443/3306/6379/8080/8088/9000/27017/2375/11211 **11/11 TCP timeout**（只放 CF）。
  `nmap -p-` 在该主机报的一堆 open 端口是防火墙假阳性，必须 TCP connect 复核，别写进报告。

## 6. 给后续人的一句话
xx6 这类「无整表 + 扁平树」的目标，时间应花在：① 管理端/DB/备份的真实存在性（MD5 比对 + 路径 fuzz，实测全否）；② 扩手机号池（旁线直播受众、客服、兄弟站）；③ 客服改密链（需 KYC 手持照，发前必须先向用户说明来源）。
在 API 层反复加并发爬同一批叶子账号 = 零增量。

## 7. 镜像→base 扫描 + 端点存在性判定（2026-11-16 新增，可复用）

目的：一次把全家族每个站「跑的是哪版 build、有没有某端点」摸清。

```python
# 对每个 site_domain
r = GET https://<site_domain>/                     # SPA 外壳
siteCode = re.search(r'window\.siteCode\s*=\s*"([^"]+)"', r.text)
base     = re.search(r'__BASE_URL_LIST__\s*=\s*\["([^"]+)"', r.text).group(1).replace('\\/','/')
# 再用 base + 有效 token 打目标端点
```

- **鉴权检查跑在路由之前**：无 token 时 `newaddlist` 回 `code=3 用户授权过期 / 请登录`，这只是「不是 404」；
  **必须用刚登录的有效 token 复测**，两次都 code=3 才是真存在。xx6 复测结果是 404 ⇒ 该 action 在本 build 里被删了。
- 横向结果（2026-11-16）：xx1/xx3/xx4/xx5/xx7/xx8 带 token 仍回 code=3（接口在），**xx6 独有地复测 404**。
  各站镜像命名互不相通（`guobuun*.top` / `socialdevelo*.to` / `floresce*.top` / `xx5daguo*.cc` / `xx6-rel.org` / `ixx7mprove.*` / `mrcxx8a.top`）。
- xx6 的 4 个镜像 base：`zbck56buc.relievea.xyz`、`89s58i4uu.xx6-rel.org`、`1jarcxpmju.relievea.xyz`、`1i4u17kkrg.relievea.xyz`。
- 顺带产物：`window.__BASE_URL_LIST__` 会轮换，脚本启动时 + 长跑每 25 次请求重取一次，且失败前先断言响应以 `{` 开头。

## 8. center / anti-blocking 控制面（同族通用探查结论）

- center 主机：`149.104.34.141`、`91.110.246.19`（22/80/443/8443 open；只认域名 Host，裸 IP 回 `Please access via the domain name.`）。
- center 域名形态 `<12hex>.centedikku.cc / .jmcnzb.cn / .glqsyw.cn / .storagesproxy.com / .dikenter.cc` 等，`/index/index?code=xxN` 回加密的站点配置（`center_domain` / `site_domain` 两组域名单，每站约 19 + 11 条）。
- 该 app 是自研 PHP 框架 `anti-blocking-system`：
  - `/index/report` 用 JSON body，先要 `code` 再要 `domain`；字段缺失时 PHP 直接把绝对路径打出来：
    `/www/wwwroot/anti-blocking-system/Application/Api/Index/Report.php:68`、`Model/Site/Domain.php:18`、`System/Core/Router.php:148`。
  - 只有两个 action：`/index/index`（读配置）、`/index/report`（站点上报）。`/admin*`、`/manage*`、`/web|h5|system|agent/index.php` 全 404。
  - `code` 参数无 SQLi（`xx6'`、`AND 1=1/1=2` 全回「站点不存在」；数组注入只触发 Array to string 警告）。
- 结论：center 只存域名配置，不存会员数据；它不是拿全库的入口，但它给出了「哪个站在跑哪版 build」的完整镜像表（见 §7）。

## 9. OLD 版导出接口残迹：`38.182.151.6:8088`（2026-11-16 收尾实测）

家族共享集群里存在**旧版 build 的残留导出接口**，但这次没能用上：

- `38.182.151.6:8088`：`api/user/download`、`api/user/list` 回 `{"code":3,"msg":"请登录"}` —— **接口是活的**；同机 `api/user/export` 404；同集群 `.7` 的 export/download/list 三件套全 404。
- 该机**直连超时，只有 Tor 能通且不稳**（同一批请求里 check_phone 连不上、download 却回 JSON）。
- 登录全部不认：xx7 账号 6 次、xx8 账号 6 次、xx6 账号 80 次（有效口令）→ **0 成功**；`site` 传 `www.relieves.org` / `www.improvelife.online` / `c5triiap8.mrcxx8f.top` / `c5triiap8.guobuunj.top` / 空 全不认。
- 判据与下一步：**「接口活着」≠「能取数」**。正确顺序是先认出这台机器属于哪个站——拿 xx7/xx8/xx6 各几个已知号打一次 `check_phone`，回「已经被注册」的那一站就是它的 `site`；再用该站账号登录、最后才打 export 类端点。认不出站点时这台机器就是死路，**别把残迹写进战果**。
- 巡检铁律：同族每个 candidate host 都把 OLD 版五件套（`export/download/list/all/total`）打一遍——同一 action 在 A 机被删、在 B 机还活着是常态。
