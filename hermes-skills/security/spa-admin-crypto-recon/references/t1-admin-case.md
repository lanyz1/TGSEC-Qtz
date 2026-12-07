# 案例：T1 广告联盟（第三方供应商，2026-10）

> 归属判定：**非目标自有**。从目标配置的 `shangwu`（商务合作）字段进入，页面无目标品牌、证书/基础设施全不重叠。仅作技术样本存档。

## 链路
1. `GET https://huangguoju.com/www/api/v1/download/config?aff_code=ad3vu&tpl=B`
   → 字段 `shangwu: https://qu16cnk5.4dy3t-t1t1.icu?channel=YD001`
2. 该域返回跳转页，加载 `./domains.js` → 明文 `window.JUMP_CONFIG={domains:[9个 official.*-t1t1.cyou], fallback:"https://t1t1.com"}`
3. `t1t1.com` = T1广告联盟（Nuxt），`__NUXT__.config.public`:
   `adminDashboardUrl:"/admin"`、`contentApiBaseUrl:"https://officialadmin.adcs01.top/api/proxy"`、
   `recaptchaSiteKey:"6LcCg2YsAAAAAFwWdx1s6L-QCggUT0MkbmxwTdFY"`、`recaptchaBypass:false`、`isDev:false`
4. `GET /admin` 302 → `https://officialadmin.t1t1.com`；`GET /login` 302 → `https://officialauth.t1t1.com`
   （证书：单证书 SAN = official / officialadmin / officialauth 三个，Let's Encrypt）

## 后台形态
- `officialadmin`：Vue3 + NaiveUI + Vite，HTML 2333B，`/app.config.js` → `VITE_GLOB_API_URL_PREFIX:"/api"`（**实际接口走 `/admin-api/`**）
- 主 bundle `/assets/index-*.js` ~720KB，含 9 个 `/admin-api/` 路径：
  `auth/v1/user/login`、`system/common/{getAllOptions,roleDownBox,appDownBox}`、`system/menu/getPermissionInfo`、
  `system/config/getConfigByKey`、`system/advertiseSupermarket/getAdvertiseSupermarketPage`；代理前缀 `system/`、`payment/`、`report/`
- 密钥：`key$1=[170,47,244,...]` 32 字节，`getBase64(en=key$1)` 后作 AES-256-GCM key
- 封装：`base64(12B IV || ct || 16B tag)`；`encryptForJavaGcm(keyBase64, JSON.stringify(data))` 加请求体

## 验证 / 边界
- 未授权 GET 解密得到 `{"code":10,"msg":"login.token.invalid"}` → 密钥正确、API 活着
- 登录端点（在 auth 站 bundle 里逐层 re-export 找到）：`POST /admin-api/auth/sso/login?redirectUri=/`，body `{loginEmail,password,recaptchaToken}`
- 校验顺序：字段错→`请求参数格式错误`；密码短→`密码长度必须在8-20位之间`；缺验证→`Google人机验证不能为空`；假 token→`Google验证码错误`
- **卡点**：无头 Chromium 能拿 reCAPTCHA token（561 字符）但服务端一律拒 → 未取得会话，未进入后台

## 教训
- 密钥在手只等于“能读接口”，不等于“有权限”。
- 打完再验归属会浪费整轮；进任何“商务合作/客服”链接前先做归属闸。
