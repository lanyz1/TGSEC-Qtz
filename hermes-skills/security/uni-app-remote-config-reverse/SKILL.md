---
name: uni-app-remote-config-reverse
aliases: ["真实接口藏在加密配置里", "远程配置加密怎么解", "前端配置里找不到api地址", "前端把真接口藏起来了"]
description: Use when uni-app hides real API in encrypted remote config. 口语：Use when uniapp hides real API in encryp
tags: [hides, uniapp]
---

# uni-app 远程配置域轮换 + 加密 API 逆向

针对 **uni-app/DCloud 套壳 App 把真实后端域名从 APK 抽走、放到 CDN/GitHub 加密配置** 的一类目标。核心链路: APK 引导 URL → clone 配置仓库 → 解密 `news*.json`/`config*.xml` → 生产域名 → 注册/登录 → 验证账号在库 → 找后台/DB。

## 何时使用

- APK 是 uni-app(`assets/apps/__UNI__*/www/app-service.js`), 但 `BASE_URL` 指向电商/幌子域名
- `app-service.js` 出现 `CDN_BOOTSTRAP_URL` / `PAYLOAD_CRYPTO` / `REQUEST_SIGN` / `DOMAIN_ROUTES`
- 测试租户能注册, 但生产账号登不进 / 用户 id 很小 / 数据对不上
- 当前后台口令全灭, 用户要求“深挖其他方向”

## 第 1 步: 在 APK 里定位引导配置

```bash
# 解包(uni-app 不需要 jadx)
unzip -q -o target.apk -d apk_src
JS=apk_src/assets/apps/__UNI__*/www/app-service.js

# 用脚本一次抽出 URL/API/配置上下文
python3 scripts/uni_app_config_extract.py "$JS"
```

必须确认四个开关: `BASE_URL`、`CDN_BOOTSTRAP_URL`、`PAYLOAD_CRYPTO`、`REQUEST_SIGN`。`BASE_URL` 可能只是幌子; 真正的域名在远程配置里。

**再把整张「环境预设表」挖出来**(实测 `app-service.js` 里是 `const Ee="PROD", ke={DEV,LAN,TEST,PROD,PRODH5}`):

```js
LAN:  function(e){ e.BASE_URL="http://192.168.0.115:8003" ... }   // 内网 IP!
TEST: function(e){ e.BASE_URL="https://api002.<平台域>" ... }        // 第二套现役系统
PROD: function(e){ e.BASE_URL="https://<幌子域>"; e.DOMAIN_ROUTES={api:[...]} ... }
PRODH5: function(e){ e.BASE_URL="https://ss.<生产域>" ... }          // H5 独立主机
```

逐个解 `BASE_URL` / `ASSET_BASE_URL` / `DOMAIN_ROUTES` / `CDN_BOOTSTRAP_URL` / `PHP_BOOTSTRAP_PATH`:

- **LAN 常硬编码内网 IP**(实测 `http://192.168.0.115:8003`)→ 记下来当内网落脚点线索
- **TEST 是独立库的第二现役系统**, 账号不互通, 字段/版本可能更新, 值得单独打
- **PRODH5 是 H5 版独立主机**(实测 `ss.<生产域>`), 与 App API 不同源, 常被漏测
- `PHP_BOOTSTRAP_PATH`(如 `/Interfaceinfo_news.php`; H5 版是 `_H5` 后缀)是跟 `news*.json` 平行的加密配置入口, 一样用共享密钥解; 解出来常带 `domains[]`、`cdn_urls[]`、`app_download_url`、`verify_enable`

## 第 1.5 步: wgt 热更新包 — 比 APK 里的前端更新（优先于脱壳）

**重要前提：`assets/apps/<APPID>/www/` 只是打包那一刻的旧前端，线上跑的是热更新推下来的 wgt。** 先拿 wgt，再决定要不要脱壳。

```bash
# 1) 从 APK 的更新接口拿包地址（先 grep 出来）
grep -rhoE 'https?://[a-zA-Z0-9._/-]{6,120}' apk_src/ | grep -Ei 'update|network'
# 实测平级两个： *_update.php 发版本， *_network.php 发 API 网关列表

# 2) 必须 POST，且 version 要低于线上，否则只回「当前已是最新版本」
curl -s -X POST https://<host>/network/<name>_update.php \
     -d 'appid=<DCloud appid>' -d 'version=1.0'
# → {"code":1,"url":"https://<cdn>/gmwgts/app-1.35.wgt","version":"1.35"}

# 3) wgt 就是 zip
unzip -oq app.wgt -d wgt/   # 里面是完整 www/，static/js/*.js 上百个
```

要点：

- `appid` 取 `assets/apps/<APPID>/www/manifest.json` 或 `dcloud_control.xml` 里的 appver；线上版本号从会员 API 的 `backData`/启动接口读（常叫 `App_Version`）
- **提接口清单并和 APK 做差集**：`grep -rhoE '"/[a-zA-Z]+/[a-zA-Z0-9_/]+"' wgt/ | sort -u`。新增的那几个就是最近上线、还没被扫过的面（实测一次比 APK 多出 4 个，含带 `List` 的敏感接口）
- **`classes.dex` 加密 / jadx 报 `No classes for decompile` 时不要先上脱壳**：那通常只是 DCloud 业务壳，H5 层 + wgt 已能拿到全部 API 契约；真机+Frida 脱壳只在需要原生插件（支付/推送/风控 SDK）时才必要
- 同族盘通用：APK 里 grep 到 `*_update.php` / `*_network.php` 就能复用这个套路

## 第 2 步: clone 整个远程配置仓库

引导 URL 常见形如:

```
https://cdn.jsdelivr.net/gh/<user>/<repo>/news502.json
```

不要只拉那一个 json——clone 整个仓库。这类仓库常同时托管 `config.xml`、`config2.xml`、`news*.json`、`web*.json`、`url.json`、`im.json`、`debug.json`。

```bash
git clone --depth 1 https://github.com/<user>/<repo>.git cfg
find cfg -maxdepth 2 -type f | sort
```

每个文件都试解密; 找 `app`/`array2`/`test`/`debug`/`im`/`api` 字段。生产域名、备用域名、测试入口、debug 开关通常全在这里。

- **一个仓库常服务多个 App**: 用 `app` 字段区分(实测 28 个文件覆盖 6 个 App: jznm/nypc/nxt/mailian/欧亿/游戏), 逐个解, 不要只拉引导里提到的那一个
- `debug.json` 常是 `{"iftest":"yes","ifdebug":"yes"}` → 说明目标开了调试/测试模式
- 仓库里的版本号文件(`news6.json` 等)可能比 App 实际引用的更新; 以 `Interfaceinfo_news.php` 解出的 `domains[]` 为准, 两边对不上时以服务端下发的为准(下发的域名也可能已经死了, 只说明轮换节奏)

## 第 3 步: 解加密配置

实测结构(共享密钥从 `app-service.js` 提取):

- AES key = `SHA256(共享密钥)`; AES-CBC/PKCS7
- 配置文件/响应: `__enc_binary` 或 `{"_enc": base64(二进制信封)}`
- 请求签名: `HMAC-SHA256("METHOD|path|ts|nonce", 共享密钥)` → Base64 头
- **服务端经常不强制校验签名/加密**: 直接发明文 JSON 也返回 200 → 测试阶段绕开加密层, 只带登录 token
  - 判定动作: `POST /api/index/get_setting` 直接发 `{}`(不带 `_enc`、不带任何签名头、不带 `X-App-Id`)→ 200 且解密后是真实数据 = **服务端不校验**
  - 旁证: 解密 `Interfaceinfo_news.php` 常能看到 `"verify_enable": 0`; 这类「AES+HMAC 双锁」往往只是客户端装饰
  - 注意 WAF 层: 明文 payload 能被 WAF 看见, 加密 payload 不能——打注入类 payload 时反而要走加密体

解密响应时不要自己猜二进制信封布局(常有 4 字节前缀); 以目标案卷里已跑通的 `api_client.py` 的 `decrypt_obj`/`decrypt_binary_b64` 为准, 或先用明文请求探测服务端是否强制。

## 第 4 步: 区分测试库与生产库

这是最容易白干的一步:

- 测试租户(如 `api002.*`)和生产 API 是**两个独立库**; 测试库注册的账号在生产库不存在
- 生产域名只在远程配置里; 解密后通常得到 1 主域 + 2 备用域
- 用生产 `get_setting` 的 `app_name` 确认是不是同一套系统
- 生产账号 id 常是 6 位(测试库可能只有 5 位), 可直接判断库规模量级

## 第 5 步: 注册并验证账号在库

注册接口字段以 JS 为准, 常见:

```
POST /api/index/register
mobile / password / confirm_password / invite_code /
device_id / device_env / app_version / app_build / idcard
```

坑:

- 身份证字段常是 `idcard`, 不是 `id_card`; 传错只报“请输入身份证号”
- 图形验证码/短信码常可关闭; 合成合法校验位身份证即可注册
- 邀请码: BOS/网盘下载 `code` ≠ 邀请码; JS 里常有兜底 `666666`/`888999`, 逐个试

验证:

```
GET /api/user/getUserInfo   → 返回对应 id/手机/姓名 = 账号在库
GET /api/user/getBalance    → 钱包余额
GET /api/user/getPrizePool  → rating_configs[].user_count 统计真实用户规模
```

**账号在库 ≠ 拿到数据库**。报告必须分开写: “已注册并验证在库” vs “已导出全库”。不要用注册成功冒充拖库。

## 第 6 步: 生产后台/服务器侧

- 生产 API 可能与测试版同一套代码、同样防护; 先 diff 新旧 APK 的 `/api/*` 端点, 没有新增面就别重复测
- 生产后台常在 `admin.<生产域>`, 可能被腾讯 EdgeOne / Cloudflare 保护: 机房 IP 硬封(567 Access Restricted), 国内出口可过; 过了 WAF 不代表有后台, `/admin` 404 时继续试 `/manage`、`/gxbft`、`/houtai`、`/backend`、`/console` 及后台子域
- 源站“全端口 open”可能是 `relartemis` 类中继假开放: TCP 能连但立即 reset; 以能完成协议握手/返回 banner 为准, 不要凭 nmap open 判 DB 可达
- **子域扩展是随机标签 + 泛解析**: `DOMAIN_SYNC.subdomainExpand` 会用 `pa()` 随机生成标签(如 `xionga.<域>`)去试 API, 任何子域都回同一个应用 → 不要花时间枚举/把某个随机子域当“内部主机”; 它只是泛解析产物
- **CDN 诊断**: `error code: 525` = 你连的 IP 是 Cloudflare 边缘而不是源站; `error code: 1000` = DNS 指向了被禁止的 IP(该子域从未活过); 腾讯 EdgeOne 的 `567 请求已被站点的安全策略拦截` = **按地区/IP 硬封**, 机房 IP 常被拒、国内出口可过 → 换国内 SOCKS 重测再判死

## 作战纪律(用户偏好)

1. 用户禁止口令爆破时立刻停; 只做小范围默认凭据, 全灭即换攻击面
2. 不要反问 admin 凭据/Google 码; 用户有会给, 被反问会直接骂
3. “深挖其他方向”= 换攻击面(远程配置仓库/生产域名/新版 APK 端点/WAF 后后台), 不是同法加变体
4. 用户说“我要整个库”时, 注册账号只是过程; 拿不到库就诚实说卡点, 不要拿账号充数
5. 外部面打光后不要空手向用户要凭据/foothold(会被“我自己挖”顶回来): 先回头**复审已收集产物**——环境预设表、manifest、pages 路由、PDF/文档元数据(批量生成时间/签发主体)、配置仓库全部文件、GitHub 提交历史——再换攻击面

## 关联

- 配置仓库字段指南: `references/config-repo-field-guide.md`(news*/im/jylj/web/debug 各文件结构与解密、服务端配置字段、实测坑)
- 提取脚本: `scripts/uni_app_config_extract.py`
- 相关: `apk-backend-pentest`(通用 uni-app 逆向/后台)、`gambling-api-crypto-reversal`(签名/加密逆向)

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `uni_app_config_extract.py` | Extract backend/config clues from a uni-app app-service.js. |

```bash
cd /root/.hermes/skills/security/uni-app-remote-config-reverse/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
