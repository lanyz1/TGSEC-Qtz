# 中国梦盘（cdn.tyyxj431.com）资金面 + OpenIM 契约实录 2026-11

## 目标指纹
- H5 `https://cdn.tyyxj431.com/h5/`，title「中国梦」，Vue3 + Vite，入口 `js/index-<hash>.js` 约 438 KB
- API `https://cdn.tyyxj431.com/api/{controller}/{action}`，`PHP/7.3.33`，响应 `{"code":N,"msg":"...","time":<unix>,"data":...}`
- 认证头 **`Token`**；axios `baseURL = location.origin + "/api"`
- CDN `cdn.<domain>.gccdn.net`，节点响应头 `x-req-id: <hex>_PS-JFK-04VGd122_...`（网宿纽约）；证书 Let's Encrypt `CN=cdn.<domain>`
- 主域已停放（域名出售页），只有 cdn 子域活着 = 死域复活盘

## 入口 bundle vs 路由 chunk（本族最大盲区）
入口 `index-<hash>.js` 只有 **57** 个显式 `Hv.post("x/y")`：
```
login/login, login/register, user/userInfo,
common/{config,notice,news,recent,recent_detail,upload,getCaptchaImg},
team/{team_info,users_list,search_detail},
active/{category,goods_list,goods_list_new,my_level1_users,my_level1_users_new,receive_goods,receive_goods_new},
asset_pack/{buy,category,order,product},
quota_asset/{catalog,holds,logs,sell}, moneylog/gczjlog,
sign/{sign,activateSign,app_stay,signInfo,sign_history},
star_leader/{buy,dispatch,dispatch_log,index,my_downlines,my_received_products,order,product_detail},
star_rights/{log,my,submit}, xchb/{check_out,info,log,save_in},
xdb/{planInfo,recordList,sell}, video/{config,current_time}, Video/{video_list,video_time}
```
按路由拆出来的 `api.mine-<hash>.js`（998 B）另有 **20** 个，入口里一个都没有：
```
moneylog/asset, moneylog/list
recharge/recharge, recharge/rechargeList
withdraw/withdraw, withdraw/withdrawCashList
user/updateRealInfo, user/check_pay_password, user/editLoginPassword, user/editPayPassword
userbank/bankadd, userbank/bankdel, userbank/default, userbank/getuserbank
turntable/config, turntable/lists, turntable/lottery, turntable/lotteryList, turntable/order_me
```
提取法：
```bash
grep -o 'import("\./[^"]*\.js")' js/index-*.js | sed 's/.*"\.\///;s/"//' | sort -u
# 全量下载每个 chunk 后
grep -oE '\.(post|get)\("[^"]+"' chunk.js | sort -u
grep -oE 'url:"[^"]+"' chunk.js | sort -u
```
**只看入口 bundle 会漏掉整个提现/充值/银行/转盘面。**

## `/payapi/...` 是 `/api` 下的子路径，不是独立模块
```js
const a = axios.create({baseURL: location.origin + "/api"});
a({url: "/payapi/payList", method: "post", data: {type}});   // 真实 = POST /api/payapi/payList
```
- 直接打 `/payapi/payList` → ThinkPHP 5156B 异常页（误判「模块不存在」）
- 正确路径需要携带用户 Token
```json
POST /api/payapi/payList {}
{"code":1,"data":[
 {"id":98,"type":9,"title":"纷享生活","biaoshi":"P1pay","min":"100","max":"50000"},
 {"id":101,"type":11,"title":"Hpay(RSA)","biaoshi":"Hpay","min":"1","max":"10000"}]}
```
- `/api/payapi/notify` 免鉴权可达；任意 body（`{order_no,money}`、`{out_trade_no,amount,sign}`、`{orderid,price,sign}`）统一回纯文本 `error` → 回调口在，签名格式未解，未验证可伪造入账

## 实名链（字段与状态机）
```json
POST /api/user/updateRealInfo
{"nickname":"张三","sf_type":1,"id_card":"110101199003074477",
 "sfaddress":"北京市东城区","phone":"191...",
 "id_card_image":"/uploads/<Ymd>/<md5>.png,/uploads/<Ymd>/<md5>.png"}
→ {"code":1,"msg":"更新成功"}
```
- `id_card_image` = 正面 URL + `,` + 反面 URL（前端 `front.imgUrl + "," + back.imgUrl`）
- 身份证号需 ISO 7064 MOD 11-2 校验位合法（权重 `7 9 10 5 8 4 2 1 6 3 7 9 10 5 8 4 2`，表 `10X98765432`）
- 提交后 `sfz_status=1`（人工待审，`sfz_audit_admin_id=0`），`isshiming=0`；`recharge/recharge`、`asset_pack/buy`、`withdraw/withdraw` 仍回「请先完成实名」
- mass assignment 无效：同 body 塞 `sfz_status:2` / `isshiming:1` / `is_shiming:1` / `sfz_audit_admin_id:1` 一律被忽略
- 图片走 `common/upload`（字段 `file`，内容 magic 校验，落盘 `<md5>.<ext>`）⇒ **路径不可枚举，拿不到别人的证件图**

## 客服 OpenIM：`operationID` 头被前置规则吃掉
客服 SPA 配置：`chatApiUrl = ${origin}/customer-api`，`wsUrl = wss://host/msg_gateway`，`apiUrl = ${origin}/api`。

| 请求 | 结果 |
|---|---|
| `POST /customer-api/auth/get_admin_token`，**无** operationID | `200 {"errCode":1001,"errMsg":"ArgsError","errDlt":"header must have operationID"}`（路由存在） |
| 同上，**带** `operationID: <任意值>` | `404 page not found`（Go 默认 404，转发到不接 REST 的 upstream） |
| `operationID` 小写 / 全大写 / 空值 / `operationID;` 重复头 / query 传 / HTTP/1.0 | 全部 404 或回到 ArgsError，**无一打通** |
| `POST /msg_gateway` 无参 | `200 {"errCode":1602,"errMsg":"args err, need token, sendID, platformID"}`（WS 网关活着） |

口径：写「OpenIM 路由存在，被前置对 `operationID` 头的规则挡住」，**不要写「不存在」**。

## 源站溯源死路（本族别重复烧）
| 手段 | 结果 |
|---|---|
| `api.hackertarget.com/hostsearch?q=<domain>` | 回 CDN 节点（`61.110.221.16`、`175.41.0.131`），Host 打过去直接回 H5/API |
| `api.hackertarget.com/dnslookup` | A 记录同样落在 CDN |
| `api.subdomain.center` / `rapiddns.io` | 只回裸域 + `www`，cdn 都不一定列 |
| `crt.sh` / `certspotter` | 仅 `*.domain` 通配符，无管理端子域 |
| CDN 节点 3306/6379「开放」 | 连接被 reset，是端口映射假象 |
| 源站 IP Host 矩阵（admin/manage/houtai/…） | 全 404，源站不在 DNS 里 |

结论：这类 gccdn/网宿前置的盘，公网拿不到源站；全表只能靠数据库凭据或管理端域名。

## 交付口径
管理面确认表按「管理前端 / 管理 API / 管理子域 / 用户端 API / 未授权面」分行，每行 true/false + 计数 + 一句 HTTP 证据；支付渠道、IM、APK、提现属旁线，单列不充管理面。用户要「全部注册用户」时先给 self-scoped 证据 + 自增 uid 规模，再说「全表只在 DB / 管理端」。
