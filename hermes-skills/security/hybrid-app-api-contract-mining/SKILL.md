---
name: hybrid-app-api-contract-mining
aliases: ["小程序包解开看接口", "混淆的JS怎么还原接口", "APP里的接口怎么抠出来", "从安装包扒接口地址"]
description: "Use when reversing a uni-app or obfuscated JS app."
version: 1.0.0
tags: [apk, uni-app, dcloud, obfuscation, api-mining, crypto, ruoyi, cn-platform]
---

# Hybrid App API Contract Mining

APK 的入口是 `io.dcloud.PandoraEntry` / `assets/apps/__UNI__*/`（uni-app）、`CordovaActivity`、或混淆过的 SPA。业务不在 dex，全在 JS；直接 grep 域名一条都搜不到，因为字符串被 javascript-obfuscator 加密成了数组。目标：把 API 契约和加密 key 挖出来，再打后端。

## Step 1 — 解包，先定位业务 JS

```bash
unzip -o app.apk -d apk                 # 先别 apktool，dex 里没有业务
ls apk/assets/apps/                     # __UNI__xxxxxx = 业务包
wc -c apk/assets/apps/__UNI__*/www/app-service.js   # 业务逻辑+全部 API
```

- 页面路由、接口、密钥都在 `app-service.js`；`app-config.js` 是 webpack runtime，也可能混淆。
- `apk/lib/*/libweexjss.so`、`assets/uni-jsframework*.js` 是框架，不用看。

## Step 2 — 还原字符串数组（不要找现成 deobfuscator）

直接跑 `scripts/js_stringarray_dump.py app-service.js -o deob.js`，它会：找数组函数 → 找 decoder → 截到 `}(数组函数,0xXXXX)` → 补括号 → node 跑出 index→string 映射 → 把所有 `alias(0xNNN)` 调用点替换成字面量。

脚本失效时手工四步：

1. 数组函数：`function aN_0x….(){var _0x….=['…','…']`；decoder：包含 `decodeURIComponent` + `charAt` 的另一个函数。
2. 轮转 IIFE 结尾：`}(<数组函数名>,0xXXXX)`，取最后一次出现的位置。
3. 前缀 = 文件头截到该结尾 + `,0)`（补外层括号），再追加 dump 循环用 node 执行。报 `SyntaxError: Unexpected token ';'` 说明括号没配平，按 `,0)` → `)` → `;` 顺序换一个再试。
4. 收集所有 `var _0xABC=decoder;` 别名（含别名链），把 `名称(0xNNN)` 全量替换成字符串字面量。

替换完再 grep：

```bash
grep -oE "'https?://[^']+'" deob.js | sort -u
grep -oE "'/(api|client|admin|system)/[a-zA-Z0-9_/-]+'" deob.js | sort -u
grep -oE "[0-9a-fA-F]{32,64}" deob.js | sort -u      # AES key 常在这
```

## Step 3 — 还原请求契约

- 响应恒为 `{"o":"<base64密文>"}`，密钥是 bundle 里的 32/64 位 hex，**AES-ECB + PKCS7 + base64** 最常见。
- 请求体两种形态，必须都试，否则一直吃 `加密数据格式无效`：
  - POST：body **直接是密文 base64 字符串**（不是 JSON），包成 `{"o":…}` 会被拒。
  - GET：`?o=<urlsafe base64，去掉 = padding>`，内容是明文 JSON 的密文。
- 验证方式：拿任意响应里的 `o` 解密成 JSON 即通。

## Step 4 — 建会话

- 注册接口不需要验证码时，先注册自己的号；邀请码必填就先用手上的码。
- 登录要图形码：`/api/verifyCode` 回 `{image,uuid}`，ddddocr 解 120x45 四位数字，带 uuid 提交；一次不通换码重试，不要停。
- 把 JWT 的 claims 记下来（`loginType` / `loginId` 前缀如 `app_user:` / `userId` / 随机串）—— 打管理面时要用它判断服务端是怎么认人的。

## Step 5 — 方法差分（最重要的一条）

**同一路径 POST 报业务错误时，必须用 GET 再打一遍。**

真实形态：POST 全量返回 `暂无可用线路，请联系客服反馈`，GET 同路径正常吐数据 —— 闸门是方法级注解，接口没挂。把提取到的全部路径跑一遍 GET（带 `pageNum/pageSize`），记录 `code=200` 且 `data` 非空的，再跑 POST 做对比分类。脚本：`scripts/api_method_sweep.py`。

## Step 6 — 无归属列表 = 账号数据主来源

- 命名像「我的团队 / 最新注册 / 榜单」的列表接口，经常**没加归属过滤**，直接返回全站数据。
- 先空 payload 打一遍，看返回的是自己还是别人。
- 固定 LIMIT（只回 10 条、`pageNum/pageSize/limit/时间过滤`全部无效）时翻不了页 → 定期轮询做增量；重点看字段里有没有 `showPassword`、`phone`、`idCard`、`registerIp` 这类明文列。
- 把 `code=200` 的接口按响应字段再筛一遍，找含 phone/realName/idCard 的，通常不止一个。

## Step 7 — 闸门判读，别烧时间

- **登录接口对所有用户名（含不存在的）返回同一句话 = 前置闸门，不是密码校验。** 先用超短用户名/密码探一下：若冒出「长度必须在 2 到 20 个字符」这类字段校验，说明接口通、闸门在更前面（IP 白名单 / 租户 / 线路）。这时继续爆破纯烧时间，换出口或找前置参数。
- RuoYi / Spring 的指纹与状态码语义、CN 会员盘的「线路」闸门见 `references/cn-member-platform-gates.md`。

## Pitfalls

- 别拿 dex 里的 URL 当 API 基址。uni-app 的域名由 `DomainManager` 动态下发（探测域名列表 + OSS 锁文件链 + 本地缓存），真实基址是 `<任一可用线路域名>/api`。
- 混淆 bundle 直接 grep URL 一定是 0 条，先做 Step 2。
- 剪前缀剪错括号会 `SyntaxError`，按 `,0)` → `)` → `;` 顺序试，别重写解码器。
- 注册接口常带「请勿重复提交」节流（按 IP/秒），间隔 ≥5s，别当接口坏了。
- 换 host 测同一个后端没有意义 —— 同一套代码通常挂在十几个域名后，闸门不会因为换域名消失；要做的是方法差分。
- Spring 的 404 是 JSON `{"timestamp":…,"status":404,"path":…}`，nginx 对未知路径回 SPA HTML —— 用这个区分「路由不存在」和「被前端兜底」。
- 把每个关键响应原文落盘（注册返回、profile、列表首页），后面「证明账号在库里」全靠它。

## Support

- `scripts/js_stringarray_dump.py` — javascript-obfuscator 字符串数组还原 + 调用点替换
- `scripts/api_method_sweep.py` — GET/POST 方法差分扫描与闸门分类
- `references/cn-member-platform-gates.md` — CN 会员盘「线路」闸门、RuoYi 面与登录闸门判读

---

## 脚本清单

本卡自带 2 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `api_method_sweep.py` | GET/POST method-differential sweep for AES-ECB-encrypted CN app APIs. |
| `js_stringarray_dump.py` | Deobfuscate a javascript-obfuscator string-array bundle (uni-app / SPA). |

```bash
cd /root/.hermes/skills/security/hybrid-app-api-contract-mining/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
