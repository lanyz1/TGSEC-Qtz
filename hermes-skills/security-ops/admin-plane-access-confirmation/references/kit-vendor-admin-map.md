# 套件供应商反查与后台 API map

管理 API 封死后的高 ROI 路径：认套件供应商 → 拉同款 demo 后台 → 抽全量路由 → 按方法找漏挂 scope。

## 1. 指纹

- H5 `index.html` 内的隐藏 iframe：`<iframe src="https://google.<vendor>/301.html" style="display:none">`（统计像素，同时是供应商指纹）。
- 会员侧配置的 `app_download_url`、客服链接、`third_pay_notify_url` 常落在供应商或同运营方域名。
- 搜 `site:<vendor> <功能词>`（投资理财/资金盘/期权）找同款 demo 文章；文章固定给「演示地址 / 测试账户 / 后台地址」。

## 2. demo 后台 SPA

- 后台固定 `/admin.html`（Vite，`title=admin`）。
- 主包 `assets/index-*.js` 约 1MB；**API 不在主包**。
- 主包内 `__vite__mapDeps=(i,m=__vite__mapDeps,d=(m.f||(m.f=["./Login-xxx.js","./http-xxx.js",...])))` 是全部 chunk 名。
- 下载：`GET <demo>/assets/<name>`（去掉 `./`，前缀是 `/assets/`）。

```python
import re, glob, os, requests
main = glob.glob("demo_admin/*.js")[0]
s = open(main, encoding="utf-8", errors="replace").read()
seg = s[s.find("__vite__mapDeps"):][:20000]
names = sorted(set(re.findall(r'"\./([A-Za-z0-9_.\-]+\.js)"', seg)))
for n in names:
    r = requests.get(f"{BASE}/assets/{n}", headers=H, timeout=20)
    open(f"demo_admin/{n}", "wb").write(r.content)
```

## 3. 抽路径

```python
import re, glob
paths = set()
for fn in glob.glob("demo_admin/*.js"):
    t = open(fn, encoding="utf-8", errors="replace").read()
    for m in re.finditer(r"['\"`](/[A-Za-z0-9_][A-Za-z0-9_/\-]{1,60})['\"`]", t):
        paths.add(m.group(1))
print(sorted(p for p in paths if any(k in p for k in ("auth","member","invest","product","finance","system","upload","vip","pay_channel"))))
```

## 4. 路由 → 类名 → 方法

- 直连分发：`/index.php/adminapi.<Class>/<method>`。
- 类名变体：`MemberManage` / `Member` / `MemberController`；实测路由 `member/list` → `MemberManage`（`Member` 全 404）。
- 逐方法打：200 + `code:0` + 数据 = 该方法漏挂 scope；401/`无权限` = 有门。

## 5. 高价值未授权方法（实测）

- `SystemManage/config` → 全站配置：`third_pay_merchant_id`、`third_pay_secret_key`、`third_pay_gateway`、`third_pay_notify_url`、`sms_api_url/account/password`。
- `Option/orders|positions|detail|market` → 订单/持仓，行内含 `uid` + `username`（真实手机号）。
- `configSave` 常有鉴权（`无权限`）；只读 config 就够，不要为了写去硬碰。
- 上传类 `upload/image` 有鉴权（401），且 `.php`/`.user.ini` multipart 会被宝塔 WAF 直接断连（curl 52）；`.png`/`.phtml` 才到鉴权层。

## 6. 配置外链 → 兄弟资产

- `third_pay_notify_url` 指向另一域名时，解析其静态主机（`*wc.*` 一类），同路径 `SystemManage/config` 常同样未授权 → 第二平台配置（第二套短信网关凭据、另一个市场与币种）。
- 该静态主机往往同时是**后台 SPA 宿主**：根路径回 200 但 0 字节，`/index.html` 才返回 `title=admin` 的 Vite 包（约 1MB、可能无懒加载 chunk；API 字符串动态拼接搜不到时，路由串 `/app/dashboard`、`/app/users/list` 仍在主包里）。发现即说明同运营方后台入口在公网，可直接对 `/adminapi.SystemManage/config` 与 `/adminapi/auth/login` 做同源验证。
- 两站同套代码、同一运营方；admin 口令是否复用要另测（同样 4 次/15min/IP）。
- 配置里的 SMS 网关凭据要**回放到网关 API 本身**，不是只当字符串收藏：
  - 主用主机常被挡死（本机/普通出口 CONNECT 超时），**同一配置里的备用 `host:port` 往往可达**——primary/backup 两个都各试一次再判死。
  - 网关是极简 HTTP API：`GET /sendSms?account=&password=&mobile=&content=`、`GET /getSms?account=&password=`。三种返回分开读：`{"status":0,"array":[],"cnt":0}` = **认证通过、收件箱为空**；`{"status":-1,"desc":"Authentication failure"}` = 凭据不对；`{"status":-8,"desc":"numbers error"}` = **认证已过、号码格式不对**。别把空 `array` 当认证失败。
  - `getSms` 回正文就是 OTP 拦截通道：先触发目标站一次 `/api/otp/send`，再看 `getSms` 是否出现该号码的记录；账号名带 `OTP` 字样的通常就是收码账号。
  - 号码格式各家不同（`91...` / `+91...` / 纯 10 位都可能被拒）；`numbers error` 说明参数名或格式没对上，试 3–4 种即停。
  - 目标站 `sms_otp_enabled=0` 时拿到网关也不改变其 OTP 面（它根本不下发），这条的价值在**兄弟平台**与「配置面已破」的证据口径。
- 交付写「配置面已破 + 兄弟平台已定位」，不要写成「用户数据已拿」。

## 7. 坑

- chunk 名 `./X.js` → 实际 `/assets/X.js`；拼错全 404。
- demo 账号常「账号已冻结」，只当接口地图。
- `SystemManage/config` 泄露的支付密钥在 `third_pay_enabled=0` 时网关可能已停，测不通不代表密钥无效。
