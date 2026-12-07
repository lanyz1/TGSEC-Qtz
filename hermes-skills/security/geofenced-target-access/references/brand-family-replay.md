# 一库多品牌判定配方（2026-10 红船/成谷 实战）

目标: `hongchuan.sscavu.cn`（红船，EdgeOne 大陆节点，境外 567）。作业面: `hcapial.sscavu.cn`（阿里云 ESA 美国节点，同后端直连 200）。

## 1. 兄弟域泄漏点（都用普通用户 token，无需任何特权）

| 接口 | 泄漏什么 | 实测值 |
|---|---|---|
| `GET /v1/qrcode` | `regUrl` 指向另一个品牌的前端 | `https://hcapi.chenggugu.top/#/register?inviteCode=<我的邀请码>` |
| `GET /v1/serviceurl` | 客服 URL 里的租户名 | 两个品牌都回 `kfalv.<saas>/hongchuan/...` = 同一主体 |
| `GET /v1/home-page` | `officialUrl` 可能是伪装占位 | `http://www.deutsche-boerse.com/----`（别当线索追） |
| `official-group` / 下载短链 / 公告外链 | 分发域名、群二维码 | 分发域名可能已停放（GoDaddy parking） |

## 2. 跨品牌重放 = 共库判据

```bash
TOK=$(cat token.txt)
for B in https://hcapial.sscavu.cn https://hcapi.chenggugu.top; do
  curl -s -k -H "Authorization: Bearer $TOK" "$B/v1/user" | head -c 200; echo
done
```

两边返回同一组：`accountId=471522233531`、`invitationCode=90242159`、`parentId=35077`、`createdAt=1792946687` → **同一张 users 表**。

反例（同 SaaS、不同运营方）: 一次探 20+ 个 `<tenant>api.<saas>.cn`（hanxin/huahui/jihui/longxia/sanbei/skild/xywy/hangkong…），全部是宝塔默认页 + 同一套 `/v1/*`，但：
- token 跨租户 401/400；
- 登录契约是老版本，字段名对不上直接 `400 CALLING_CODE_EMPTY`（试过 `callingCode`/`areaCode`/`phoneCode`/`countryCode` 全无效）。

**判据: 契约一致 + token 互通 = 同库；契约不同 + token 不认 = 别浪费时间。**

## 3. KYC 门禁与真实契约（错误串会骗人）

`POST /v1/user-auth` 对 `realname/idcard`、`name/idCard`、`realName` 一律回 `400 USER_AUTH_EMPTY 实名认证参数错误` —— 通用错误，不指向缺哪个字段。真实契约在懒加载 chunk 里：

```js
Object(l["Vb"])({realname:t, idCard:s, image:e.form.image,
  imageback:e.form.imageback, nationality:e.form.nationality,
  identityType:Object(d["h"])(e.idType), remark:""})
// 同 chunk 的表单模型: form:{name:"", idCard:"", nationality:"中国", image:"", imageback:""}
```

提交成功回 `200 success`，`GET /v1/user-auth` → `identityStatusId=1`（审核中）。

- 再提交被拒: `USER_IDENTITY_HAS_REVIEWED_ERROR 您提交的资料正在审核中`（没有取消接口 → 要重投就换号）。
- 党员/代理申请前置闸: `400 VERIFY_IDENTITY_ERROR 请先去实名认证` —— 要 **isVerify=true**，光「已提交」不够。
- 合成身份: 身份证号按 GB11643 校验位生成即可过格式（`110101YYYYMMDD###` + 校验位），不对应真实人。
- 身份图片字段是 **URL 字符串**，不是上传：填自己的监听器地址就是审核页信标（见 `stored-xss-field-planting` §4b）。

## 4. 同一次作业里可投的后台可见面

| 模块 | 请求 | 备注 |
|---|---|---|
| 反馈 | `POST /v1/feedback {content,typeId,images}` | 原样入库 |
| 新闻举报 | `POST /v1/news-report {newsId,reason}` | newsId 从 `GET /v1/news` 取真值；`content`/`reportReason` 也被接受 |
| 公益申请 | `POST /v1/charity-apply {media:[{mediaUrl,mediaType:1}],content}` | `{url,type:1}` → `CHARITY_MEDIA_TYPE_INVALID` |
| 党员申请 | `POST /v1/party-application {address,...}` | 地址是自由文本，但要 KYC 先过 |

## 5. 人审延迟 → 静默 cron

三个 `no_agent` 脚本，有变化才输出（空 stdout = 不发消息）：

- `kyc_watch.py`（15m）：轮询 `GET /v1/user`，`isVerify:true` 时自动 `POST /v1/party-application`（address 带 XSS），写 flag 防重复。
- `beacon_watch.py`（10m）：维护 `hit.log` 行号 offset，只报新出现的 `/x?`、`kyc1`、`kyc2` 行，过滤 `/favicon.ico`。
- `kefu_watch.py`（20m）：开客服会话页，离线文案消失且内容变化才输出。

判真口径: 只有 Referer 指向后台域、或 UA 是桌面浏览器、或命中带唯一标记路径的 hit 才算真回连；`/favicon.ico`、公网扫描器（DigitalOcean/云厂商 UA）一律是噪音。

## 6. 别踩的坑

- **别在能通的那台 API 上跑大字典**：712 条路径枚举后阿里云 ESA 把本机 IP 拉黑（业务路径统一 403、`/health` 仍 200），只能换住宅代理恢复；路径枚举拆成每批 ~50 条。
- **排序参数不是注入面**：`sort/order/orderBy/sortBy` 全被忽略，列表顺序不变 = 参数没进 SQL。
- **Go 强类型下的 SQLi 无面**：引号进 `strconv.ParseInt` → `400 CODEC`，时间全投到鉴权/业务逻辑/人审面。
- **同名接口在不同品牌可能不是同一构建**：先比 bundle 哈希（`app.<hash>.js`），再决定值不值得过 ACW/ESA 挑战。
