# xx6 中国减贫 (www.relieves.org) 管理面阴性矩阵 — 2026-11-12

> 家族背景：`national-strategy-scam-family-pentest`（xx1–xx8 国家战略杀猪盘，该卡用户自有）。本文件只存实测细节。

## 结论
业务管理后台不在公网可达面：管理前端 / 管理 API / 管理子域三项全 false。公网可摸到的管理相关面只有三项：
1. **未授权 settings 配置面（true）** — `POST /api/index/get_setting {"site":"..."}` → 28,442B / **234 字段**
2. **XCDN 客户面板登录 API 可达** — `https://154.38.99.2/api/auth/login`
3. **客服系统 403 IP 白名单** — `https://177.5.60.14:6213/`

无 root/shell。

## 资产图

| 资产 | 值 | 备注 |
|---|---|---|
| 主站 | `https://www.relieves.org/` | title 中国减贫；CF |
| 前端指纹 | `siteCode="xx6"`, `accountAuthDomain="xx6.jmcnzb.cn"`, `highDefenseApi="https://154.38.99.90:8088"`, `staticCdn="xx6.cloud-static.net"` | uni-app H5 |
| API 别名 | `8sqebhwxf.xx6-rel.org`、`dybpzkpld.relievea.xyz`、`reliefs.antisite.net`、`reliefs-service.antisite.net`、`api.antisite.net` | 回包逐字节一致；`__BASE_URL_LIST__` 每请求随机 |
| 账号授权域 | `xx6.jmcnzb.cn` → CNAME `mars.cn.ddos58.com` → 149.104.34.141/142 | storage proxy 页 + center 服务同形态 |
| 静态/媒体 | `xx6.cloud-static.net`、`media-r2.space-works.org` | |
| 分发 | `relifeg8eigu780gekkeil.top/reliefs.php` → 45.78.68.242；`pings501.qx20oigklg8uei67hg.top` → 144.34.147.84 | US 出口连接超时 |
| center | `154.38.99.115:8088?code=xx6` / `api.antisite.net` / `xx6.jmcnzb.cn` | `{"status":false,...,"code column is required"}` 400；`?code=xx6` 回 AES base64url ~833B，每次 IV 不同 |

DNS 全 wildcard：`randomx9q8z7.relieves.org` / `randomx9q8z7.jmcnzb.cn` / 任意 `*.relievea.xyz`、`*.xx6-rel.org` 都解析 → 子域字典、crt.sh、hackertarget 全无效。

## 管理面实测矩阵

| 面 | 结果 | 证据 |
|---|---|---|
| 管理前端 40 路径 × 4 域 = 140 请求（`/admin` `/manage` `/houtai` `/backend` `/system` `/console` `/guanli` `/gly` `/ht` `/manager` + `admin.php/.html/index.html/index/login` + `?s=/admin\|manage\|system\|home\|web\|app\|user/login/index`） | false | www / reliefs.antisite.net 全 200 会员端 SPA fallback（1708–1710B）；admin.relievea.xyz / 8sqebhwxf 全 404 |
| 管理 API 控制器 25 词 × {login,index}（admin manage manager system backend console houtai agent dealer merchant cms site sites setting config member order pay…） | false | 全 `{"code":404,"msg":"An error occurred"}` 68B；仅 `/api/user/*` 回 `{"code":3,"msg":"用户授权过期"}` |
| `/api/index/*` 方法枚举 63 词 | 8 个存在 | `ping` `login` `reg` `check_phone` `get_setting` `get_banner` `index` `forgetPassword` |
| 管理子域 | false | 所有前缀同 CF 后端；`admin.antisite.net` 403 0B；`gl.antisite.net` 301→https 死 |
| 用户端 API | **true** | `ping` → `+PONG`；`check_phone` → `手机号已经被注册`（oracle 有效） |
| settings 未授权 | **true** | 28,442B / 234 字段 |
| enc 加密/签名 | 无 | 不带 sign/token/HMAC 直接 200 |
| 未授权上传 | false | `/api/index/upload|uploadImg|upload_file` 404；`/api/common/upload` → `{"code":0,"msg":"暂不支持上传"}` |
| 客服/聊天 | blocked | `177.5.60.14:6213` 全路径 403 nginx 146B；22 SSH 开 |
| CDN 面板 | 登录 API 可达 | `POST /api/auth/login`（x-www-form-urlencoded）→ `{"code":1003,"message":"手机号码或邮箱格式不正确"}`；未登录 `/api/*` → `{"code":1403,"message":"请先登录"}` |
| root/shell | false | 农场 SSH 19934 全段开，无凭据 |

## 回包指纹分档（扫的时候最关键）

```
68B    {"code":404,"msg":"An error occurred","time":...,"data":null}   # 方法/控制器不存在
5156B  <title>发生错误</title> 你所浏览的页面暂时无法访问                    # ThinkPHP 模块不存在
200 0B                                                                    # 控制器存在，无默认方法
1708B  <script>window.__BASE_URL_LIST__...                                # 会员端 SPA fallback（不是管理页）
16B    File not found.                                                      # PHP-FPM 默认 404（vhost 在，root 空/deny）
403 0B + `x-error-message:` (空)                                           # 应用层拒绝（admin.antisite.net）
7366B  <title>Please access via the domain name.</title>                    # XCDN 域名门
```

## XCDN 域名门行为（Node 第1集群HK高防D）

- 不带 Host 的 IP 直连（8088）→ 该机默认站；`.90:8088` 默认站就是 xx6 会员端 SPA。
- 带任意未登记 Host → `Please access via the domain name.`（200，7.3–7.4KB，页内有 Request ID / Node 名 / 你的出口 IP）。
- `X-Forwarded-For` / `X-Real-IP` / `True-Client-IP` / `X-Originating-IP` 全试 → 仍门；伪造 `CF-Connecting-IP` → Cloudflare 回 17B `error code: 1000`。
- 门在 80/443/8080/8088/8443/9757 全端口一致（45.202.215.202/203、91.110.246.18/19 同集群）。
- 结论：只有 CF 回源白名单里的客户域名能穿门，IP 枚举/伪造头借道无效。

## 154.38.99.0/24 农场映射（2026-11-12）

```
.69 .87 .91 .126        → siteCode xx5
.88                     → xx1
.89                     → xx3
.90                     → xx6（唯一一台）
.114                    → xx4
.117                    → xx7
.92 .93 .94 .95 .109 .120 → 域名门（.92 为 403）
.2 .3 :443              → XCDN「CDN云防御系统」客户面板
.115 :8088              → center 配置服务
```

## 下一步可打（按价值排序）
1. `forgetPassword` 重置面 — 路由实测存在（200，需参数），任意号改密可能性
2. center AES 解密 — key 应在未拿到的 APK/WGT 里；解开即得全站 site/center 域名清单（含管理域）
3. XCDN 面板账号来源 — 登录只认手机/邮箱；进面板 = 基础设施级管理面
4. 公开情报说 xx6 有 91 个 API 路由（`t.me/s/xj_6666`）— 从按路由拆分的 chunk 里挖，不要继续扫路径
