# CodePush 热更包取包配方（RN 应用 → 最新生产合约）

**用途**：IPA/APK 里的 `main.jsbundle` 与线上不一致时（混淆更重、接口更旧、关键函数 grep 0 命中），
改从 CodePush 热更通道取**当前生产包**。实测比安装包新 200+ 个版本、未混淆、含完整 `postLogin` 构造。

---

## 1. 找配置下发点

配置**不在 bundle 里**，走 DNS TXT：

```js
codePushTxt:"https://dns.alidns.com/resolve?name=test-codepush-txt.<品牌域>&type=TXT"
```

```bash
dig +short TXT test-codepush-txt.cgapp-shg7.com @8.8.8.8
# 值形如 WyJodHRwOi8vMTA0LjIxNC4xNzkuMDo5OTk5IiwiaHR0cDovLzEwNi43NS4xNzcuMTIxOjQ4NDgiXQ==
# base64 -d → ["http://104.214.179.0:9999","http://106.75.177.121:4848"]
```

生产用的那台不一定是第一个 —— 逐个打，回业务 JSON 的那台才是。

## 2. 取 deploymentKey

```python
import plistlib
d = plistlib.load(open("Payload/pay.app/Info.plist", "rb"))
print(d.get("CodePushDeploymentKey"))
```

实测值（48.VIP / pay.app）：`l3cSRO9HSlb1qCndIbhHY1FbaIIb4ksvOXqog`

## 3. update_check（零鉴权）

```bash
curl -s "http://40.89.214.158:4848/v0.1/public/codepush/update_check?deployment_key=<KEY>&app_version=1.0.0"
```

参数名两种拼写都试；错的时候回 `please input deploymentKey and appVersion`（Gin）——**照这句改拼写**，
不是端点不存在。实测返回：

```json
{"update_info":{"version":"v238","size":4194304,
 "download_url":"https://upuprg.out976.com/FtwTmNeIT7LfCDRfNnjJ4O6xQiNH"}}
```

## 4. 下包解包

```bash
curl -o cp_v238.zip "<download_url>"     # 4 MB
unzip -q cp_v238.zip -d cpv238
# cpv238/CodePush/main.jsbundle ≈ 13 MB，明文 JS
```

## 5. 用新包补契约

```python
import re
s = open("cpv238/CodePush/main.jsbundle", errors="replace").read()
# 端点表
i = s.find("postLogin")
print(s[i-450:i+250])          # 真实 payload 构造
# 本例子：{userName, passWord, loginUrl: Platform.OS, vstyle, os,
#          geetest_challenge/validate/seccode, lot_number, captcha_output,
#          pass_token, gen_time, code, realName, version, visitorId}
```

**关键收获（本例）**：`422 detail:["登录地址 是必须的"]` 里的「登录地址」= `loginUrl`，值必须是
`"ios"`/`"android"`（`Platform.OS`），不是 URL。按字面猜 URL 永远不中。

## 6. 管理面边界（诚实口径）

| 探测 | 结果 |
|---|---|
| `/v0.1/apps`、`/v0.1/auth/login`、`/v0.1/accessKeys` | 404（Gin 只注册 `/v0.1/public/codepush/*`）|
| `/debug/pprof/`、`/swagger/index.html` | 404 |
| `GET https://<s3-host>/`（bundle 宿主）| `AccessDenied`（不可列）|
| `PUT` 覆盖 bundle 对象 | 未成功 |

**结论口径**：`update_check` 能读 = **生产包泄露**（可读源码、可拿最新接口表）；
推送需要 accessKey，**公网面未取得 ≠ 供应链可控**。报告里写成两件事，别混。

## 7. 联动价值

拿到最新包后可直接喂给同库其它节：

- `Get[A-Z]` 正则出 action 表（见 SKILL.md）
- `.NET 422 ModelState` 节的字段真名问题，全部可用新包秒解
- v3/新版 API 面只有在最新包里才存在（本例 v238 比 IPA 多 24 个端点，含整个 `/api/v3/*` 家族）
