# 平台级控制面与轮换池（2026-11 实测）

## A. 防封调度系统 = `<siteCode>.<vendor>`

实测目标：`xx8.jmcnzb.cn`（xx8 = 资金盘家族「致富中国」的 siteCode）。项目路径 `anti-blocking-system`，PHP 自研框架（Illuminate 风格 DB）。

```
GET /?code=xx8   → 200 {"status":true,"data":{"data":"<b64>"}}
GET /?code=xx99  → 400 {"message":"站點不存在"}
GET /            → 200 "column is required [Input Value : "Null"]"
GET /?code[]=1   → PHP Warning + 绝对路径 /www/wwwroot/anti-blocking-system/System/Core/Entity/VerifyResult.php
GET /.git/config → 403
GET /runtime/log → 403
GET /admin.php   → "File not found."
```

盘口枚举结果（15 个请求）：

```
xx1 200  xx3 200  xx4 200  xx5 200
xx6 200  xx7 200  xx8 200
xx0/xx2/xx9/xx10/xx11/test/admin  → 站點不存在
```

密文特征：base64url，解码后 925B（不同盘略异），每次请求都变，熵 7.77，`925 mod 16 = 13`，开头 19 字节跨请求恒定 → **非块对齐 + 固定前缀 = 流密码或前缀 XOR**，不是 AES-CBC/ECB。

注入测试：`code=xx8'` / `xx8"` / `xx8 and 1=1` / `xx8%00` 全部 → 「站點不存在」。

## B. SPA shell 里挖轮换池

`admin.zgmf-y.xyz` / `manage.zgmf-y.xyz` / `houtai.zgmf-y.xyz` 三个都回 200 + 2857B 玩家端 SPA shell，`<title>` 与主站一致，但内嵌：

```js
window.__BASE_URL_LIST__ = [...];   // 当前轮换 API 域
window.accountAuthDomain = '...';   // 账号认证域
window.highDefenseApi    = '...';   // 高防后端
```

从 shell 里拿到的两个域（`v7gi277o5.mrcxx8a.top`、`efaknmry2.mrcxx8a.top`）在 75 个前端 chunk 里一次都没出现过 —— 轮换池是后端下发、前端只缓存一部分。

判定表：

| 响应 | 含义 |
|---|---|
| 200 + ~2.8KB + 品牌 title | 真绑定，可继续扒 window 变量 |
| 200 + 5KB+ 「发生错误」/ 「系统维护」 | CDN 回源失败或不存在的 vhost |
| 503 + 23KB HTML | XCDN 回源失败页（目标端口本身就是网关）|

## C. 同集群的伴生面（同一轮摸到的）

- 管理后台 `admin-prod.<random>.com`：ThinkPHP6，`/Common/login` 是唯一入口，回 `{"code":10001}` 后再 POST 才吐真实语义「网页登录已关闭，请使用后台安全客户端登录」——是**功能开关**，不是 IP 白名单。控制器/方法枚举判据见主卡 §3。
- 回调实例 `<brand>notfscv.<host>`：同代码第二部署，配置接口字段数与主站完全一致（267）→ 判同源不用看页面，比配置字段数。
- 源站 vs CDN 节点：扫出的「新 IP」先看 **53 端口**，开着就是 CDN 的 DNS 节点（`mars.cn.ddos58.com`），别当源站打。
