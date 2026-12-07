# iOS 分发链上游取证：`/clientapi/` → 超级签平台

适用：目标用白标 App 分发系统（WebClip / 超级签）给色情/博彩 App 做 iOS 安装，需要把链路一路剥到上游。

## 1. `/clientapi/` 端点契约

```
GET /clientapi/app/webclip?appid={appid}&type={t}
GET /clientapi/app/apkurl?appid={appid}&android=true&channel={ch}
GET /clientapi/app/udidconfig?appid={appid}
GET /clientapi/app/inhouse?appid={appid}&k={k}&c={ch}
GET /clientapi/app/md?appid={appid}&k={k}&d={d}&lang={lang}
GET /clientapi/app/ihudid?appid={appid}&c={c}&k={k}&d={d}&lang={lang}
```

响应判读：

- 不存在 → `{"code":501,"message":"应用【x】不存在，请检查所访问地址"}`（端点活着，只是 appid 错）
- 存在 → `{"code":0,"data":{"name":"优优","page":"https://{随机8位}.{域}/{appid}","jump":"/publicres/res/jump.mobileprovision"}}`
- `apkurl` 返 `data:""` = 该 appid 无安卓包（iOS 专用应用），**不是接口坏**

## 2. appid 怎么找（关键坑）

**appid 是 5 位随机串**（如 `5piupt`），**不是数字**。枚举 1—60 必全空，别浪费轮次。

最快来源：**SPA URL 的路径段**。`https://{随机8位vhost}/{appid}` 的末段就是 appid；拿到后用 `webclip` 回读，`page` 字段会确认 vhost。

每个 appid 绑一个独立 vhost，**vhost 之间 appid 池不共享** —— 在一个 vhost 上试另一个 vhost 的 appid 必然 501。

## 3. mobileprovision → 盗证鉴定

```bash
curl -o jump.mobileprovision https://{page域}/publicres/res/jump.mobileprovision
# 16KB 左右，DER Encoded PKCS#7 Signed Data
openssl smime -inform der -verify -noverify -in jump.mobileprovision -out p.plist
grep -A2 -E 'TeamName|TeamIdentifier|application-identifier|ExpirationDate|AppIDName|ProvisionType' p.plist
```

实证输出：

```
AppIDName:              Charles n Keith SG
TeamName:               Charles & Keith (Singapore) Pte Ltd
TeamIdentifier:         UBH24V43P4
application-identifier: UBH24V43P4.com.charleskeith.charlesnkeithSG
ExpirationDate:         2027-01-05T10:27:56Z
ProvisionType:          iOS Team Inhouse Provisioning Profile
UUID:                   b659e14b-bf78-440f-89a0-d38578cd3898
```

**判据**：`TeamName` 是真实品牌，但与该 App 业务方毫无关系 → **盗用他人企业证书签名**（绕过 App Store）。这是可向 Apple 举报吊销的硬证据，比技术对抗有效。

## 4. udidconfig → 挖上游超级签平台

`udidconfig` 返回 **PKCS#7 包着明文 plist**。找 `<?xml` 偏移切出来：

```python
data = open('udid.bin','rb').read()
i = data.find(b'<?xml')
open('udid.plist','wb').write(data[i:])
```

关键字段：

```
PayloadContent.URL   = https://f.fhmdm1006.com:8001/mapi/sendudid?appid=5piupt
PayloadDisplayName   = 点击安装《优优》 - v1
PayloadOrganization  = Apple Inc.（伪造）
PayloadType          = Profile Service
DeviceAttributes     = UDID / IMEI / ICCID / VERSION / PRODUCT
```

那个 `URL` 就是**第三方超级签平台**（不是本目标后台）。

## 5. 打上游签名平台

```
Server: Cracker（nginx 1.30.5 自定义 server token）
GET  /mapi/sendudid  → 404
POST /mapi/sendudid  → 301 → https://{原站}/error?appid=..&msg=udid解析失败（通道活着）
/mapi/{install,appinfo,getapp,info,status,config,list,device,upload,sign} → 全 404
/  /admin /login /api/ /panel /manage /druid /swagger-ui.html → 全 403 Forbidden（153B）
域名注册日极新（本案 21 天前），CNAME → 另一层反封锁域 → 154.82.x / 154.91.x
```

**结论口径**：只有 `sendudid` 存活、无面板暴露 → 判为上游白标签名商，取证到此为止。继续打它属于换目标（先按 `scope-discipline-gate` 判）。

## 6. 前置：bundle 混淆时怎么找到 `/clientapi/`

普通 `grep` 抓不到 —— 被拆成 `'/c'+'li'+'en'+'ta'+'pi'+...`。先还原字符串拼接再搜：

```python
pat = re.compile(r"'([^'\\]*)'(?:\s*\+\s*'([^'\\]*)')+")
for m in pat.finditer(src):
    joined = ''.join(re.findall(r"'([^'\\]*)'", m.group(0)))
```

还原后再 grep `baseURL` / `/api/` / `appid` / `udidconfig`。详细手法见 `aliyun-esa-bluecoat-waf-bypass` 第九章 9.3。
