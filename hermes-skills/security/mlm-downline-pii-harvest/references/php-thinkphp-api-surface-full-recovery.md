# php/ThinkPHP 会员盘：从 61 个 chunk 还原完整 API 契约（2026-11 中国梦实战）

目标形态：Vue3 + Vite H5（`https://<cdn>/h5/`）+ PHP 7.3.33 + ThinkPHP 风格后端，
鉴权头 `Token: <uuid>`，全部端点 `POST /api/{controller}/{action}`。

## 1. 入口与 chunk

```
入口    /h5/js/index-61b3aaed.js（约 438KB）
懒加载  /h5/js/<name>-<hash>.js   共 61 个
路由    /h5/#/<path>
API     https://<cdn>/api/{controller}/{action}，body JSON，头 Token
```

- `/h5/assets/<chunk>.js` **全部 404**，真实目录是 `/h5/js/`。
- 并发下载会触发限流（61 个里约 55 个回 403）；串行或 15 并发 + 重试即全部 200。
- 路由→chunk 映射靠 `path:"/xxx"` 之后最近的 `import("./<chunk>.js")`。

### 实测路由→chunk（节选）

| 路由 | chunk | 用途 |
|---|---|---|
| /team | index-764fa5c4 | 团队/下级 |
| /turnover | index-593ce786 | 流水 |
| /starCaptain | index-0001bb83 | 星团长 |
| /compensation | index-08fb9d1b | 确权补偿 |
| /myHoldings | index-b9e877f0 | 持仓 |
| /bindCardRealname/bankCard/add | add-524c3c96 | 绑卡表单（参数源） |
| /withdraw | index-041a7bae | 提现表单 |
| /changePassword/login \| /payment | login-57f71c1f \| payment-*.js | 改密 |
| /lottery \| /lottery/record | index-9d632fcc \| record-f58d25a6 | 抽奖 |

## 2. 完整端点表（27 控制器 / 111 端点，去掉 MIME 误判后约 90 个真实端点）

```
login     login register logout forget* smsLogin codeLogin mobileLogin bindPhone changePhone ...(37 个方法全存在,除 login/register 外全 401)
user      userInfo updateRealInfo editLoginPassword editPayPassword check_pay_password
          (user/update 不存在 → mass assignment 无入口)
team      team_info users_list search_detail(死接口:12 种参数恒 total:0,bundle 内无调用点)
active    category goods_list goods_list_new my_level1_users my_level1_users_new receive_goods(_new) my_level
asset_pack buy category order product
quota_asset catalog holds logs sell
star_leader index product_detail my_downlines my_received_products order dispatch dispatch_log buy
star_rights log my submit
moneylog  list asset gczjlog
recharge  recharge rechargeList
withdraw  withdraw withdrawCashList
userbank  bankadd bankdel default getuserbank
xchb      info log save_in check_out
xdb       sell planInfo recordList
sign      sign signInfo sign_history app_stay activateSign activate fast icons
Video     video_list video_time               ← 大小写不敏感,未授权
turntable config lists lottery lotteryList order_me
common    config notice recent recent_detail banner news upload getCaptchaImg
payapi    payList notify
hongbao   switch_config(404)   third about(404)
```

## 3. 参数结构（从 chunk 源码直接读出，非猜测）

```js
// 绑卡 /bindCardRealname/bankCard/add
{nickname, card, bank, account, phone, type:"1|2|4", code, code_id}
// type: 1=银行卡 2=支付宝 4=纷享生活

// 改登录密码（实测确认）
{old_password, new_password}          // 错旧密码 → 「旧密码不正确」

// 登录/注册信封（CryptoJS AES passphrase, EVP_BytesToKey）
{"sign": "{\"ct\":\"<b64>\",\"iv\":\"<hex>\",\"s\":\"<hex>\"}"}
// 注册外层再加 invitation / paypassword / code_id / code
// 判别器：形状错 → 「参数错误」；形状对凭证错 → 「账号或密码错误」
```

## 4. 负结果矩阵（同盘同变体，别重复烧轮次）

| 攻击面 | 结论 | 依据 |
|---|---|---|
| 管理后台 | 不存在 | 20+ 控制器 × 10 方法 × 大小写变体全 404（ThinkPHP 异常页 5156B） |
| `.git`/`.env`/备份 | 不存在 | SPA fallback 200 55B；20+ 备份路径全 404 |
| SQL 注入 | 无 | sqlmap(BEUST,level5) + 手测 6 注入点；`id` 强转 int |
| SSRF | 无 | `id_card_image` 不下载，beacon 零命中 |
| 路径穿越 | 无 | nginx 规范化 |
| 上传 getshell | 无 | magic bytes 内容检测，SVG 伪装被拒；文件名强制 `<md5>.png` |
| 越权（10 接口 × 5 参数名） | 全 self-scoped | 参数名全被忽略 |
| 越权改密 | 无 | `user_id/id/uid/mobile/username/phone/account` 全忽略，只改自己 |
| JWT | 不适用 | 主站是 UUID session 不是 JWT（客服 SaaS 那边的 JWT 密钥 rockyou 14M + 135 候选全灭） |
| 硬编码凭据 | 无 | 61 chunk + 4 dex + 19MB libapp.so 全扫，零命中 |
| 客户端 | 无业务逻辑 | Android×2/Linux/Windows/macOS/iOS 全是 SafeW（Telegram 改名版） |
| 源站 IP | 公网无解 | 4 主域全 CDN；测绘 5 平台只有 Quake 可用且结果全是边缘节点 |

## 5. 三条掩码/占位判据

1. **终端显示打码 ≠ 服务端打码**：响应原文 base64 后解码，明文留存；解出来仍是 `138****9898` 才是真服务端掩码。
2. **同值掩码 = 系统占位**：两个账号 `agent_phone` 完全相同 → 不是真实账号，别枚举。
3. **`username` 与 `nickname` 的掩码方向可能相反**：`team/users_list` 里 `mobile/username` 明文，`active/my_level1_users_new` 里 `username` 打码但 `nickname` 明文。抓字段别只认一个键名。

## 6. 关联资产（同一运营方，非主目标）

```
客服 SaaS   cvsqxemu.nzxwqk.com  customer-api/*  （18 租户 / 17 坐席）
              /chat?positionID=<租户>  ← 正式入口,要排队（18 位）
              /customer-demo/chat?...  ← 演示入口,自动接入但坐席不看
全球通      m.dahong6.com / m.zhilidewo.com / p7eztgcc.sydongjukj.com（JWT，登录也要 token）
直播桶      oss.zbqxym.com（阿里云深圳） / zxixob.com（旧）→ GetObject 全开、ListBucket 403
配置桶      oss.jnzuche.com（AWS S3 ap-southeast-1）→ 仅 cfg/endpoint.bin 公开
```

`cfg/endpoint.bin` 结构：`OC` + ver + nonce[3:15] + ct + tag(16B) + sig(64B)，188B，
Ed25519 验签通过后 AES-256-GCM 解出 `{"v":1,"h":"<host>","hosts":[...]}`；
私钥不在客户端，**投毒路线不可行**，但同一 SDK 同 keyVersion 的其它盘口 endpoint.bin 可直接解。
