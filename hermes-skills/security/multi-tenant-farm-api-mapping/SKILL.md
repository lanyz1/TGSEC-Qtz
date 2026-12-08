---
name: multi-tenant-farm-api-mapping
aliases: ["白标站共用一套接口", "多租户接口怎么扒出来", "同一套api换域名还能用", "租户id换着试一下"]
description: Use when mapping multi-tenant white-label farm APIs. 口语：Use when mapping multitenant whitelabel
version: 1.0.0
license: MIT
platforms: [linux]
---

# 多租户农场 API 面测绘

## 触发
- 一批同模板站点/APP：`window.siteCode="xxN"` / `__BASE_URL_LIST__` / `highDefenseApi` / `accountAuthDomain` / `staticCdn`
- 拿到一台 `IP:8088` 但所有路径都返回同一页
- 要回答「这平台有几个盘、各自 API 在哪、哪个盘还留着全库接口」

## 铁律：先证「探针真的到了后端」，再谈 404
统一尺寸的拒绝页（如约 7.3KB 的 `Please access via the domain name.`、约 1.6KB 的 SPA fallback）会把每个路径都伪装成 404/空响应。**不识别门页就拉清单 = 整轮假阴性。**
差分三件套：不带特征头 / 带 `X-Forwarded-For` / 带 `Host: <目标自己的 IP>`，比 body 长度 + `<title>` + 首个 `<script>` 里的全局变量。

## 四步

1. **过域名门** — `X-Forwarded-For: 127.0.0.1`（任意值都行；`X-Real-IP` / `True-Client-IP` / `CF-Connecting-IP` / `X-Client-IP` / `X-Originating-IP` / `X-Remote-Addr` / `Client-IP` 同样有效）→ 200 直接落后端落地页。等价绕过：`Host: <目标自己的 IP>` 若在 nginx 白名单里。
   - **软墙 vs 硬墙**：XFF 后 200 = 应用层信任头；XFF 后仍固定 403（如 168B 自定义页）= nginx `allow/deny` 真 IP 白名单，换任何头都无效，只能换源 IP 或换入口。

2. **从客户端取钥匙** — APK/IPA/小程序包里的 `BuildConfig` 常就是全平台地图：`CENTERDOMAINS[]` + `DOMAINS[]` + `SITECODE` + `AES_SECRET_KEY`；主 Activity 里另有配置中心专用的 AES-GCM `key`/`IV`。分发链一般 `xxx.php` → 302 → `.apk`，curl 必须 `-L`（直连分发域会超时）。jadx 静态一把梭即可，不必动态调试。

3. **解密配置中心** — `GET https://<center>:8088/index/index?code=<siteCode>` → `{"status":true,"data":{"data":"<b64url>"}}`；base64url → base64 补 `=` → AES-GCM（key/IV 来自第 2 步）解密 → `center_domain[]` + `site_domain[]`。枚举 `code=xx1..xxN` 一次拿全平台拓扑；缺失的盘会回「站点不存在」。

4. **逐租户落图** — 每台 `IP:8088` 只装一个租户，`site` 参数**不跨租户**（用它切数据是幻觉，实测 8 个 site 值吐同一份池）；跨租户同源的判据是 ranklist/榜单的 uid、打码姓名、团队数**完全一致**。落成「盘 → 标题 → IP:端口 → API 域前缀」表再往下打。

## center 自身能不能打（2026-11-16 实测：硬边界，别在这烧时间）

center 不只是配置仓库，它自己就是一个可打的 app（自研 PHP，代号 `anti-blocking-system`）。实测：**只有两个动作，没有用户数据面。**

- **落点**：`149.104.34.141`（直接）与 `91.110.246.19`（center 域名解析落点）；80/443/8443/22 开。裸 IP 回 `Please access via the domain name.`（7.3KB 门页），必须拿 center 域名当 Host。
- **19 个 center 域名指向同一个 app**：`{12hex}.centedikku.cc` / `.jmcnzb.cn` / `.glqsyw.cn` / `.storagesproxy.com` / `.dikenter.cc` / `fix.anti-x.xyz` 等，逐个换 Host 打到的都是同一份代码。
- **框架指纹**：自研 PHP（`System\Core\Router`），入口 `WebsiteEntry/Api/index.php`。错误页把磁盘路径整条打出来：`/www/wwwroot/anti-blocking-system/Application/Api/Index/Report.php:68` → `Model\Site\Domain::getInstanceByDomain()`。
- **接口只有两个**：
  - `GET /index/index?code=xxN` → 配置（见上文第 3 步）
  - `POST /index/report` → 站点上报。**body 必须是 JSON**：form 提交回 `code column is required`，JSON 才继续要 `domain`；`domain` 传了仍 TypeError（说明它从别处取，不是 body 字段）。这是**写**接口，别拿它当读数据面刷。
- **探测全阴（已实测，别重复）**：`code=xx6'` / `AND 1=1` / `AND 1=2` / `%27` 全回「站点不存在」（参数化，无 SQLi）；`code[]=1` 只触发 `Array to string conversion` 警告；6 个 center 域名 × 12 条 admin 路径（`/admin/index.php`、`/manage/`、`/web/`、`/h5/`、`/system/`、`/agent/`、`/login`…）全部 404。
- **`fix.antisite.net` / `fix.anti-x.xyz` / `fix.anti-x.net` / `fix.space-works.org` 是同一套系统的公共入口**（同样回 `{"status":false,"data":{"column":"code"…}}`），全站群共用，不是某个盘的独立后台。

判读：center 里只有「站点 → 域名池」映射，**没有会员表**。拿下它只能换域名入口，换不出用户数据；用户数据仍只在各自 `IP:8088` 的库里。打不动就回下面的逐租户落图，别在 center 上开注入/爆破长跑。

## 多实例池子归属判定（2026-11-16 实测）
同一段 /24 每台机一个 siteCode，**但「同一运营方」≠「同一份用户库」**，必须用凭据采样分开：
- 做法：拿同一批已知账号逐台登录，只数三态 —— `code=1 successful` / `当前账号未注册` / `密码错误`
- 实测 `154.38.99.0/24:8088`：.89=xx3 / .90=xx6 / .91=xx5 / .114=xx4 / .117=xx7
  - .117(xx7) 60 采样 → 55 成功 / 0 未注册 = 主池
  - .90(xx6) 同 60 账号 → 8 成功 / 47 未注册 = **独立用户池**（不是镜像或迁移）
  - .89/.91/.114 登录接口回非 JSON → 各自版本不同，契约要单逆
- 判读：全成功 = 镜像/共享库，任选一台可拖全量；大量「未注册」= 各品牌独立池，一台的成果不能当全库
- 前端 `api.<brand>.org` 的 `highDefenseApi` 就是该品牌现役实例（如 relieves 系 `siteCode=xx6` → `https://154.38.99.90:8088`，API 域变体 `{10位随机}.{brand}-rel.org`）。实例换 IP 后这里最先变 —— **先读前端再连 IP**，别拿旧 IP 硬打
- 同段里还有 5 台同尺寸（~7350B）门页的机器是另一套系统，不能按同族算

## 农场端口 8088 是 TLS（判活先换协议）
`curl http://IP:8088` → `Empty reply from server`（code=000）会被误判成死活；改 `curl -sk https://IP:8088/` → 200。判活四级（注意：`code=3` 只算「服务活」，**不算接口存在**，见下方假洞甄别）：
1. TCP 连通
2. `GET https://IP:8088/` 200 且抠到 `window.siteCode` → 确认是目标实例
3. `POST /api/user/index` 无 token → `{"code":3,"msg":"请重新登录"}` → 应用层活着
4. 已知账号 `POST /api/index/login` → `code=1 successful` → 全链活（最强 oracle）

扫段工具：`scripts/fleet_sitemap.py <cidr> <port>`（只 GET，不发凭据，一次输出 IP/siteCode/highDefenseApi/accountAuthDomain/baseList）

## 假洞甄别（最贵的教训）
- 无 token 返回 `{"code":3,"msg":"用户授权过期"/"请登录"}` **不代表接口存在**：鉴权中间件在路由匹配之前拦截。**必须带有效 token 复打同一路径** —— 变成 `{"code":404,"msg":"An error occurred"}` 即路由根本不存在。
- 批量扫描出的成百上千个「code 3 命中」可能全是同一个中间件假象；结论只认「带 token 后 200 且有业务字段」。

## 数据面（同族已验证）
- `POST /api/index/newaddlist {site,page}`：OLD 版每次 30 条**随机**行、`page` 参数无效；反复采样按 id 去重可收敛到池子上限（样例 87,690 原始 → 15,288 unique）。
- `POST /api/index/login {site,phone,password}`：**免验证码**（code 空 / 0000 都过）；token 必须放 **body**，放 header 一律 code 3。
- 登录后 `api/user/index` 给真名 + 身份证号明文（手机打码）；`api/user/authinfo` 给 `sfzz_image`/`sfzf_image`，`/uploads/<date>/<md5>.jpg` **直接 GET 200 原件**（无鉴权无水印）。
- 注册：`{site,phone,password,password1,realname,cardno,share_code,code,yzmid}` —— 缺 `yzmid`（即 `/captcha/{ts}` 的 ts）报「请填写完整信息」而不是验证码错，别误判；假手机号 + 真身份证可通过实名（is_auth 0→1）；4 位图码用视觉读图比 ddddocr 稳。

## 已证死路（别重复投入）
- 对历史池做掩码手机枚举（3+4+4，10^4×N 次 login）→ 0 命中：池里号码是换绑前旧号。
- `send_sms` 回显 5 位码，但 forgetPassword / reg 都不认，打不了 ATO（只能当短信成本面）。
- 上传：扩展名白名单 + md5 重命名写死 `.jpg`，图片马不执行（nginx 只解析 `\.php$`），filename 路径穿越被过滤。
- 池内 MD5 复杂密码 rockyou（1434 万）跑不出，别指望字典。

## 参考
- `references/2026-11-xx-family-topology.md` — 八盘 IP/域池快照、center 密钥、逐接口行为实测、数据量口径
- `scripts/decrypt_center.py` — 一键解 center 配置：`--center --code --key --iv`（默认自带 XFF 过域名门）

---

## 脚本清单

本卡自带 2 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `decrypt_center.py` | Decrypt a multi-tenant farm's center config endpoint. |
| `fleet_sitemap.py` | 多租户农场实例地图：扫一段 CIDR 的同端口，抠 window.siteCode / |

```bash
cd /root/.hermes/skills/security/multi-tenant-farm-api-mapping/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
