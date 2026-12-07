# iOS `.mobileconfig` 拆解实测（2026-11 国经盘 dl-gmjj.cyqzo.com）

## 场景

中国资金盘/民族盘的 App 下载页 `https://dl-gmjj.cyqzo.com/download.html`，页面里两张下载卡片：

```html
<!-- app1: 正常客户端 -->
Android: https://gmdlhk.fpxjje.com/guomin/gmjj131.apk
iOS:     ./download_asset/apkios/国民经济发展1.31.mobileconfig   (1.76 MB)

<!-- app2: 「专属/客服版」 -->
iOS:     https://ysmlk.wvedkov.cn:8443/api/c/5n6fg6bf
```

APK 已经在前面拆过了（DCloud + 加密 dex，jadx 无 classes），但 **mobileconfig 没人在意** —— 它同时给出了一个新域名和一张签名证书。

## 拉取：中文文件名是 GBK

页面 HTML 是 GBK。用 requests 默认解码后得到 `./download_asset/apkios/å½æ°ç»æµ1.31.mobileconfig`。

```python
import requests, urllib.parse
raw_name = "国民经济发展1.31.mobileconfig"
url = "https://dl-gmjj.cyqzo.com/download_asset/apkios/" + urllib.parse.quote(raw_name.encode("gbk"), safe="")
r = requests.get(url, verify=False, timeout=20)
open("gmjj131.mobileconfig", "wb").write(r.content)   # 1.76 MB, 200
```

用 `raw_name.encode("utf-8")` 拼出来的 URL 是 404 —— 别把 404 当成文件不存在。

## 解析：不要用 plistlib

文件是 CMS (PKCS#7) 签名包裹的 XML plist，里面 `<data>` 块之间夹了 `\x04\x03` 之类的二进制 CMS 字节：

```
plistlib.load()  →  ExpatError / “not well-formed”
```

正确做法：按 latin-1 解码全文（保留 1:1 字节），再按块抽 base64。

```python
txt = open(p, "rb").read().decode("latin-1")
# 字段级提取
for key in ["PayloadType", "PayloadIdentifier", "PayloadDisplayName",
            "PayloadOrganization", "PayloadDescription", "URL",
            "FullScreen", "Icon"]:
    for m in re.finditer(rf"<key>{key}</key>\s*<string>(.*?)</string>", txt, re.S):
        print(key, "=", m.group(1)[:200])
# base64 证书（注意清掉 CMS 二进制字节，只留 base64 字符集）
m = re.search(r"<data>\s*\n([\s\S]{500,}?)\n\s*</data>", txt)
b64 = re.sub(r"[^A-Za-z0-9+/=]", "", m.group(1))
der = base64.b64decode(b64)
open("client.der", "wb").write(der)
# openssl x509 -inform DER -in client.der -noout -subject -issuer -dates -text
```

## 实测内容

```
PayloadOrganization: iphone official certification
PayloadType:  com.apple.security.pkcs1     PayloadIdentifier: com.gmjj.profile.credential1
Description:  Provides device authentication
→ subject: CN = Nmap Software LLC, O = Nmap Software LLC, C = US
→ issuer:  DigiCert Trusted G4 Code Signing RSA4096 SHA384 2021 CA1
→ 有效期:  2024-07-25 → 2027-06-09
→ EKU:     Code Signing

PayloadType:  com.apple.webClip.managed
URL:          https://gmjj.srdaik.com
→ DNS: 103.199.100.155 / 156.247.47.203  (会员站源站)
```

## 两类收获，两类误判要避开

**收获 1：新域名。** `gmjj.srdaik.com` 在整份 APK/H5/证书透明日志里都没出现过；Web Clip 的 URL 就是它。
跟进：`sub` 枚举 `srdaik.com` 只出 `gmjj` 一个；直连源站 IP 全端口 closed（地区封），走代理后确认它与主站同一套前端、`backData` 同为 3250B —— 是**同一个后端的另一个入口域名**，不是新后台。能扩面，不一定是新面。

**收获 2：签名证书 = 归属证据。** 一个做民族资产盘的团伙，用 `Nmap Software LLC` 的 DigiCert 代码签名证书签 iOS 描述文件。这类证书要么是盗用/转卖，要么是壳公司代申请 —— 是写报告时比域名 WHOIS 更有力的归属材料（同族盘可拿 cert serial / 公钥指纹做聚类）。

**误判 1：以为是 mTLS 客户端证书。** `com.apple.security.pkcs1` 看着像客户端证书，但 EKU 是 `Code Signing` 不是 `Client Authentication` —— 拿它去对服务端做 mTLS 是白费。判断看 EKU，不看 PayloadType。

**误判 2：以为 mobileconfig 里会有 API 地址。** 这个产品用的是 Web Clip（只是桌面书签），没有 VPN/WiFi/证书固定配置 —— 没有内网 IP，也没有 API base。有 VPN payload 的产品才有。

## app2 卡片：客服 SaaS 入口

`app2` 的 iOS 链接不是 App，是客服：

```
https://ysmlk.wvedkov.cn:8443/api/c/5n6fg6bf
```

- 直接 GET 返回 80KB 的 Vue SPA（`<title>my-project</title>`，jsjiami 混淆，无外链资源）
- 同一域 `/`、`/admin`、`/login` 全回 997B 的同一壳（SPA fallback）
- `5n6fg6bf` 是客服渠道号 —— 与主站 backData 里 `ios_kefu` 字段完全一致

判读：这是运营方专门给 iOS 用户指的客服入口（安卓那个是 `ccyvra.cn/fazq.html`，一个只有单个对象可读的 S3 桶，`/` 返回 `<Code>AccessDenied</Code>`）。
两个客服域都属同一套「777」系 SaaS（与 `kf.maxgsk.com` / `livechat.maxgsk.com` 同族），STOMP `vid` 可伪造但访客端无客服目的地 —— 见 `live-meeting-audience-osint` 与 `support-chat-platform-pentest`。

## 复用手感

1. 任何有 iOS 下载按钮的盘，先把 `.mobileconfig` 拉下来 —— 成本 1 个请求，回报是新域名 + 签名证书。
2. 文件名是中文就试 GBK：`s.encode('gbk')` → `quote(..., safe='')`。
3. 不要 `plistlib.load()`，latin-1 + 正则抽 `<data>`。
4. 拿到证书就跑 `openssl x509 -text` 看 subject / issuer / EKU / 有效期，存进案卷做归属。
5. Web Clip 的 URL 拿去 DNS + 子域枚举，确认是「新入口」还是「同后端另一壳」。
