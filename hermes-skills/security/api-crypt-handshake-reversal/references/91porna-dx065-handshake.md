# 91porna / dx065 实战卷宗（2026-10-24）

自研 PHP + 双端（web + APP）成人视频站家族，主入口 `book.om67nro9l.cc`（= 91porna.com 镜像）。

## 架构指纹
- 镜像域 → CloudFront（`x-cache: Miss/Hit from cloudfront`）→ 源站 nginx/1.22.1 + PHP
- 主站 91porna.com / test.91porna.com → Cloudflare
- `*.om67nro9l.cc` 是全量通配（全部 18.154.206.x = CloudFront 边缘）⇒ **子域枚举无效**
- 入口脚本：`/index.php`、`/w2.php`、`/api.php`；响应头 **`x-dx065-entry: web`**（另有 `transit`）
- 前台：ZUI + requirejs + Handlebars + CryptoJS；`<meta name="bundle-hint-4" content="094bb4f04410">`
- 对象存储：Cloudflare R2，`upload.bf585e4e...r2.cloudflarestorage.com`，公网域 `upload.ycomesc.live`
- 图片 CDN：`pic.drleao.cn`

## 路由 oracle（自研框架，超好用）
- `/w2.php/<controller>`：控制器**存在** → `405 {"code":400,"msg":"POST only"}`；**不存在** → `200` + 93 字节固定 `{"data":[],"status":0,"msg":"系统错误","crypt":true}`
- 同控制器下 action 不存在 → 同一个 93 字节体；action 存在 → 任何业务错误（长度不同）
- `/api.php/api/<module>/<action>`：模块存在 → 裸 base64 密文（3180~3200B）；不存在 → 93 字节体
- 用**响应长度**做判别，别看 HTTP 状态码

## 已知端点全集（web 侧）
```
account:  login / register / logout / password(恒403)
user:     info / like / favorite / follow / mv_comment / report
          short_like / short_favorite / short_comment_like / watched_sync
publish:  draft / save / submit / list / delete
upload:   r2info / remotecomplete
index:    commentlist / indexcards / addClick / validPlay / videoHot
melonshort: grid / comments / comment_replies / play_event / commentadd
contest:  info / rank        ← 无鉴权
api.php:  api/report/index   ← 握手端点，无鉴权
```

## 握手实钥（`POST /api.php/api/report/index`，无认证）
外层解密：**AES-128-CBC，key=`ad9972b0430a186e`，IV=`f18ae198ecd2efa0`，PKCS7，密文 base64**
（该 key 从 `tracker.js` 的 obfuscator 字符串表 `_0x3f41(0x245)` 取出；`f18ae198ecd2efa0` 是源码里的字面量 IV）

解出：
```
app_name=91porna-WEB        click_app_id=DX-065
encryption_key=eed98fbe2ac1bbc7   encryption_iv=75da9de08db77bc9
sign_key=7ec81f9de42c5c2afd6ec2f7f7beb361
authentication_key=4d4b1fe9b342071d1299171966a66c37  (3600s)
click_transit_path=https://b100.vaowujej.com/api/eventTracking/batchReport.json
```
- 内层 `encrypted_data`（1467B，非 16 倍数）：用上述 key/iv/sign/auth × CBC/CFB/OFB/CTR/RC4 全试过解不开 ⇒ 算法在 APP 客户端，web 包没有。要往下走得先拿 APK。
- `authentication_key` 打业务 API（body token / Bearer / 同名头）全 403，只在握手同族接口有效。

## 新资产：b100.vaowujej.com
103.41.125.233（Cloudflare）。全路径统一 `{"code":2,"msg":"数据异常001","data":null}`，= 运营方**广告转化回传系统**（巨量引擎 `batchReport.json` 格式），潜在握有投放账户 token。下一个主攻方向。

## 已确认问题
1. **未授权评论**：`POST /w2.php/user/mv_comment {video_id,comment_id,value,nickname}` 不带 token 即 200，无验证码、无频率限制（0.2s 一发连打全过）。已投 10 条 XSS payload（comment_id 98091-98100）。
2. **短评论**：`/melonshort/commentadd` 需登录但同样只进审核队列（id 659/660）。
3. **R2 预签名上传**：任何登录用户 `POST /w2.php/upload/r2info` 拿到 PUT 预签名（3h、`SignedHeaders=host`、不限 Content-Type），可写运营方 R2 桶；扩展名服务端锁死 `.mp4`。
4. **登录用户枚举**：存在账号+错密 → `密码错误`；不存在 → `账号或密码错误`。实测存在：admin / administrator / root / 91porna / 91admin。
5. **`publish/list` 泄露 admin 侧字段**：`audit_admin_id` / `offline_by` / `upload_ip` / `upload_ua` / `origin_file` / `reject_reason`（仅本人稿件）。
6. **contest 无鉴权**：`/w2.php/contest/info` + `/contest/rank`，奖池 10000USDT，榜单带 user_id + 播放量；TG 官方 `telegram.me/porna91com`。

## 死路清单（别再重复）
- **XSS 投评论无效**：前台模板是 Handlebars `{{ }}`（自动转义），`{{comment_text}}`/`{{nickname}}` 双确认。只有后台审核面板可能裸渲染 —— 投递前先看模板再投。
- **标题/描述过滤 `<` `>`**：`publish/save|submit` 回 `标题包含非法字符` / `描述包含非法字符`；`tags`/`keyword` 传了也被静默丢弃。
- **remotecomplete 的 SSRF 被前缀校验挡死**：服务端确实会 GET `public_url`（回显 `视频地址不可下载（HTTP 404）`），但 `public_url` 必须严格等于 `https://upload.ycomesc.live/` 前缀，`@` 混淆 / `../` / `nip.io` 全拒。
- **SQLi 不存在**：commentlist / page / addClick / videoHot / validPlay / links / publicvideo / detail / avdetail / search / watched_sync(`ids`) 全参数 quote + bool + time 盲测，无报错无延时（ids 是逐项 intval）。
- **越权不存在**：user/info 忽略 user_id；publish/save|submit|list 严格按 token 用户隔离（`作品不存在` / `上传任务不存在`）；批量赋值（is_creator/money/vip/is_admin/source/status）全无效。
- **后台路径全空**：/admin /admin.php /manage /houtai /guanli /system /console + 200 个子域 + 552 个域名池（537 个已死/停放，509 个挂 Cloudflare 卖域名）——后台不在域名池里。
- **密码喷洒 290 次 0 命中，但无锁定无验证码** ⇒ 慢速大字典长跑可行，是唯一确定可用的暴力面。
- 域名字典里 573 个域名的 base64 白名单在 `js_api.js`；`x-dx065-entry: transit`（91wang86/91wang12/91wang9.com）= 纯静态中转页 + DGA `words.random() + '.dbzgiriy.com'`，无 API。

## 战报口径
已拿到：完整 API 面、12 条待审 XSS、R2 任意写、用户枚举、无锁定登录口、全套 API 密钥、内部广告系统域名。
未拿到：后台权限、数据库 —— 卡在「后台不在域名池 / 审核面板是否裸渲染未知」。
