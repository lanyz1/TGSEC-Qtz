# `appai` 会员盘「登录后白拿面」清单与四个判别技巧

> 与 `org-tree-member-harvest` 主卡 §7「已登录 token 下还有几类高价值白拿面」配套。目标族：ThinkPHP 5.1+ `/appai/` 模块（gmjj/mlzg/tzzg/ipay）。

## 1. 从 bundle 抽全表（118 个 JS → 88 条 `/appai/`）

```python
for fn in os.listdir(js_dir):
    txt = open(os.path.join(js_dir, fn), errors="ignore").read()
    for m in re.findall(r'["\'`](/appai/[a-zA-Z0-9_/-]{2,60})["\'`]', txt):
        paths[m] += 1
```

按前缀归组后逐组打：`activity/ address/ bank/ bond/ goods/ live/ lottery/ member/ oss/ recharge/ signin/ system/ taran/ transfer/ withdraw/`。

**前端没调的不等于服务端没有**：`taran/` 下前端只出现 `myTeamNewList`，但服务端同时存在 `myTeamNew` / `getUnderList` / `getPromotionUpgradeRuleList` / `applyPingZhaiTotal`。拿 token 把 41 个猜测方法名 POST 一遍，只有 4 个存在，其余回 **520B HTML 404**（注意：404 是 HTML 不是 JSON，「非 JSON」≠「无响应」，两者在脚本里必须分开判）。

## 2. 认证态分级

| 级别 | 端点 |
|---|---|
| 完全免登录（直接拿配置/运营数据） | `system/{backData,newsList,bankList,bannerList,articleDetail,serviceList,videoList,noticeList}`、`bank/bankList`、`bond/getGmfzjPlanTime`、`bond/product`、`goods/classList` |
| 需 token，但 self-scoped（只回自己） | 其余全部；无 token 统一 `{"code":201,"msg":"未登录"}` |

`system/backData` 明文字段：`enterprise_account` / `default_code`(888888) / `invite_code` / `live_code`，以及兄弟盘 `reg_url` / `h5` / `app_download` / `image_server` / `kefu` —— 这是横向找兄弟盘的入口。`enterprise_account` 拿去登录回「用户不存在」，别当账号。

## 3. 四个判别技巧（都是踩过坑总结的）

### 3.1 限速绕过 = 换 `True-Client-IP` 值，不是换代理

`X-Rate-Limit-Limit: 1`；`X-Forwarded-For` / `X-Real-IP` 无效。**被限速的表现是 `502` + 4KB HTML 错误页**（既不是 JSON 也不是 429）；看到本该回 JSON 的接口回 HTML，先换 `True-Client-IP` 值（`1.1.1.1`/`223.5.5.5`/`114.114.114.114`/`119.29.29.29`/`9.9.9.9`/`208.67.222.222` 轮换），同一个值连续用会再次 502。

### 3.2 两种 403 体积不同

- **宝塔 WAF 403 ≈ 1200B**：`<!doctype html>` + 中文提示 ⇒ WAF 不让你试。
- **nginx 原生 403 ≈ 146B**：`<html>\r\n<head><title>403 Forbidden</title>` ⇒ **文件真实存在、只是被 deny**（`.bak` / `runtime/log/` 都属这类），是路径存在性证据。

两者混为一谈会白白丢掉「文件存在」这个信号。

### 3.3 CORS 先验认证载体，再定级

反射任意 Origin + `ACAC: true` + `ACAM: GET,POST,PATCH,PUT,DELETE,OPTIONS`，`OPTIONS` 204 —— 看着高危。**去掉 token 只带 cookie 再打一发**：回 `{"code":201,"msg":"未登录"}` ⇒ cookie（`server_session_*`，HttpOnly/Secure/SameSite=Lax）不参与 API 鉴权，token 只在 body ⇒ **CORS 单独不可利用，必须配合 XSS 偷 token**。不给这个前提就写「可跨域接管账号」是误报。

### 3.4 所有 `.php` 回同一短串 = PHP 不执行

任意 `.php`（`/index.php` 除外它可能 502）都回同一段十几字节文本（实测 `tg with me jimguys`，18B，`application/octet-stream`）⇒ nginx 把 `.php` 拦成静态返回或没接 FastCGI。ThinkPHP `invokefunction` / `Request::input` / `Container` / `?s=` 全系 payload 直接作废（**不是被 WAF 拦，是根本没到框架**）。先 `curl /a.php /xxx.php /.php` 三发定性，再决定要不要花时间挖 RCE。

（顺带：CVE-2025-50706 / CNVD-2024-29981 TP5.1 `routecheck` LFI **只影响 Windows**，payload 靠反斜杠，Linux 目标连前置条件都不成立。）

## 4. 资金面字段（均 self-scoped，登录即拿）

| 端点 | 回什么 |
|---|---|
| `taran/getGmfzjWalletList` | `gmfzj_balance`（国民发展金，可提现）、`gmfzj_sf_balance`、`daily_release_rate` |
| `taran/getNationalDebtReliefList` | `debt_balance`（「国债纾困」虚拟额度，单人可达 300 万） |
| `taran/getAssistanceFundsInfo` | `signin_balance` / `assistance_funds_balance` / `is_wheel_user` |
| `taran/getVipOverview` | VIP0-9 阶梯 `expend/profit/benefit` |
| `taran/getGkCoinKlinePriceList` | GK 币 K 线（`price/open/close/time`，15KB 级） |
| `member/myAssets` | `electron_list[{title,balance,wallet}]` |
| `member/fundingDetailsList` | 流水：`order_number/trade_number/trade_amount/trade_before_balance/account_balance/balance_name/typedes/mode` |
| `goods/list` | 积分商城（1 积分=1 元；`stock_number` 常是 9998088 这类虚数） |

12 个团队长实测：发展金合计 730,404.55，国债纾困合计 10,139,100。**两类必须分开写**，别把虚拟额度当可提现资金。

## 5. 提现：参数 + 两个硬闸

从提现页 chunk（`withdraw-legacy-*.js`）反推：`{channel_id, money, drawword, withdraw_type, card_id, fiat_id}`。

1. `money` 必须整数（小数 ⇒ `code:12 金额必须是整数`）；
2. **服务时段外一律 `code:14 当前不是提现服务时间`** ⇒ 负数/竞态/越权全部测不了。**只能写「窗口未到」，不能写「提现逻辑安全」**。

`drawword` 是提现密码（与登录密码不同）；先拿 `bank/getUserBankCardList` 的 `card_id` + `withdraw/getWithdrawChannel` 的 `channel_id`，否则永远回 `请选择收款地址`。

## 6. 客服 SaaS 的 S3 上传链（预签名参数落 header）

```
POST /api/v1/v/oss/pro-sn  -> {sn, et, ul, ulw[], dir}   # dir 恒为 "c-chat"，不可控
POST https://{随机}.{ulw[0]}/api/v1/f/wj/pro-tr
     headers: sign, expTime, If-None-Match
     form:    file, cid, dir, og, fn, fg
```

- **`sign` / `expTime` 必须放 HTTP header，不是 URL 参数也不是 form 字段**；放错位置回 `404 "sign is empty"`（不是签名错）。
- `fn` 可控且接受 `../../`、`/etc/`（实测 `../../pwn.png` 与 `/etc/pwn4.png` 均 200）；扩展名只看最后一个点：`pwn10.PHP.png` 过、`pwn11.png.php` 回 `30001 文件黑名单`。
- 存储层：上传网关是自建 S3 兼容（`38.47.240.52:443`，ZeroSSL，泛解析 `{任意}.<ulw>`）；读取走 CloudFront（`ds6edrt3ams4.cloudfront.net`，`Server: AmazonS3`）。**两边桶不同步，写进去读不回**，别把写入当读权限。
- 客服 bundle 的 API 前缀是变量拼的，正则 `ADOPT\.(VU|UU|TU)[^,]{0,20},\s*"([^"]+)"` → `api/v1/v/`（访客）、`api/v1/u/`（AES 加解密）、`api/v1/t/`（翻译）。首页 `compileAssetsPath` 是**占位符**，真实资源在 `/static/js/`、`/libs/`。

## 7. 参数校验错误 = 字段名 oracle

JSR-303 校验失败会把**内部类名和字段名**吐出来：

```json
{"code":404,"data":[{"objectName":"leaveMessageParam","field":"cid","code":"NotNull"},
                   {"objectName":"quickQuestionParam","field":"cid"},
                   {"objectName":"faqLogParam","field":"conId"}]}
```

拿这串反推 body 里该传 `{cid: Long, vid: String}`，比猜参数快得多。同族回 `参数检验失败` 但 `data:null` 时，说明该接口是另一套校验（可能只要 header）。
