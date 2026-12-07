---
name: registration-wall-contract-mining
aliases: ["卡在注册墙怎么往下走", "验证码挡住怎么摸接口", "接口契约怎么扒出来", "注册流程走不通继续挖"]
description: Use when a registration or captcha wall blocks the flow. 口语：接口契约怎么摸出来继续往下走
version: 1.0.0
platforms: [linux]
---

# 注册/上传墙契约挖掘（Registration & Upload Wall）

## 何时用

- 目标开放注册但一直「验证码错误」「参数错误」「图片异常」，换 OCR 换字典都没用
- 需要注册落号才能进业务面（IDOR/资金面/上传），而注册/实名上传卡住
- 已有账号但 upload 类接口一律报「请上传完整信息」/「姓名不一致」
- 要判定某验证码到底是「识别不准」还是「契约根本不对」

## 铁律

1. **域/会话绑定优先于 OCR。** 图形码识别率再高也没用 —— 若 `GET /captcha/{id}` 与 `POST /reg` 落到不同域/session，服务端永远找不到那张图。实测同一目标：CDN 域取图 + 高防 IP 提交 → 35 次全「验证码错误」；换到同一域 → **第一次就过**。
2. **字段名必须从 bundle 读，不能猜。** 验证码字段常不叫 `code`，可能叫 `yzm`/`verify`/`captcha_code`；还常带一个前端生成、必须原样回传的时间戳参数（`yzmid`/`uuid`/`captchaId`）。
3. **错误文案变化 = 闸门位置。** 「验证码错误」→「请填写完整信息」说明**码已通过**，只是业务字段缺；此时补字段，别重试码。
4. **上传字段名同理**（`sfzz_image` 不是 `sfzz`）；且业务校验顺序（姓名一致性 → 扩展名 → 图片魔数 → 落盘改名）决定哪一层可以绕过。
5. **注册能通 ≠ 能做后续动作。** 注册完立即测：token 能否跨域复用、上传是否要求实名、是否落库。

## 排查流程（按性价比）

```
验证码/注册一直失败
  1. grep bundle: captchaSrc / getSafeApiDomain / apiPing / baseURLList 的回落分支 → 定「取图域」
  2. 确认取图与提交用的是同一个 n 变量；不是 → 同域重放
  3. grep 注册页 `form:{...}` / `data:function(){return{...}}` → 拿真字段名与必填集
  4. 把验证码图交给视觉模型读「深色那 4 个字符」
  5. 仍失败 → 看错误阶梯定位缺哪层；不要继续调 OCR 参数
```

### 域回落是隐形的

SPA 常用「测速回退」：

```js
n = window.__BASE_URL_LIST__[0]
fetch(n + "/api/index/ping") → if (msg !== "+PONG") n = window.highDefenseApi
window.getSafeApiDomain = () => n
```

⇒ 浏览器里真实生效的是**高防 IP:8088**，而 `__BASE_URL_LIST__` 里的 CDN 域名只是候选。脚本若用 CDN 域取图、再用 IP 提交，两边 session 天然不同。**把两个请求都钉死在同域，并保持同一个 `requests.Session()`。**

### 时间戳参数

```js
getYzm: function(){ this.form.yzmid = (new Date).getTime() + "" + 100*Math.random() }
captchaSrc = getSafeApiDomain() + "/captcha/" + this.form.yzmid
```

必须**原样**回传同一个浮点串；自己拼整数 ts 或两次生成不同的值 = 必错。

### 彩色噪点验证码

130×40、满屏浅色干扰字母数字 + 4 个深色真字符：

- ddddocr 原始图 35 次连试 **0 命中**
- 固定阈值颜色分离把图弄干净了，但 ddddocr 仍读不出（字符带抗锯齿、非纯色）
- **有效**：放大 4-5×（LANCZOS）→ 视觉模型，提示词：「只有 4 个字符是深色的，其余都是浅色干扰，读出那 4 个深色字符」→ 单次准确
- 仍报错时先回头查域/字段（铁律 1/2），不要怀疑眼睛

## 上传墙：字段名与校验层

实名/头像/凭证类上传的典型契约（从 `pages-mine-realName.*.js` 这类页面挖）：

```
POST /api/user/authadd   multipart
files:      sfzz_image, sfzf_image      ← 不是 sfzz/sfzf
formData:   token, site, realname, cardno, phone, country, address
```

校验层顺序与绕过点：

| 层 | 现象 | 应对 |
|---|---|---|
| 业务一致性 | 「姓名与注册姓名不一致」 | realname 必须等于注册值；先注册再传 |
| 重复提交 | 「已实名」 | 换未实名新号；一账号只能传一次 |
| 扩展名白名单 | `.phtml/.php5/.PhP` →「图片异常」 | 只能 `.jpg/.png` |
| 图片魔数 | 假 JPEG 头 →「图片异常」 | **真图 + `<?php ...?>` 尾** 可通过（头部校验只看前 12 字节） |
| 落盘改名 | 返回 `/uploads/{YYYYMMDD}/{md5}.jpg` | 原文件名不可控，穿越文件名无效 |
| 可读性 | 主站 404/SPA fallback | 换 admin 域读；用 Content-Type + 字节数判断是否真落地 |

**执行点清单**（上传成功后的全部尝试）：`xxx.jpg/.php`→403、`.phar`→404、`%00`→400、`..%2f`→404、`.user.ini`/`.htaccess` 同样被扩展名白名单拦。上传通 ≠ RCE，差一个包含/解析点。

## 错误阶梯对照（注册）

| 返回 | 含义 |
|---|---|
| 验证码错误 | yzm 错 / 域不对 / ts 不是原值 |
| 请填写完整信息 | **码已通过**，缺必填业务字段 |
| 邀请码无效 | share_code 不属于该盘（邀请码按盘独立） |
| `{"code":1,"data":{"token":"...","is_auth":0}}` | 成功，且未实名（可继续传证） |

## 成功后立即做

1. 保存 token + is_auth 状态（未实名 = 上传通道还开着）
2. 测 token 能否跨域/跨盘复用（多盘共库时常见「用户库共享、session 独立」）
3. 用新号测 lower_user / team / wallet 等数据面，记下遮罩层级
4. 实名后立刻试 upload 契约（字段名 + 真图 + PHP 尾）

## 详细案例

xx6/relieves.org 家族完整实测（域回退、8 盘 center AES-GCM 解密、anti-blocking debug 泄露、XFF 破域名门）：
`references/captcha-domain-binding-and-upload-contract.md`。
