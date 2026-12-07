# 白标多站版本分叉实测（2026-11，8 站）

目标族：`dzzznr` 系白标（对外自称「新时代项目/算力中国」，微信安全中心 2026-09-22 公告列为传销诈骗违规域名）。
入口：`https://webapp.dzzznr.com/?utm_source=chatgpt.com#/?type=2&code=***`

## 1. 版本 → 前缀 → 库 总表

| 站 | 首页 bundle | 版本号 | API 前缀 | 签名 | 用户库 |
|---|---|---|---|---|---|
| `webapp.dzzznr.com` | `index-evr9lkXm.js` | v5.11.56 | `/front-api/`（63 接口） | RSA-2048 + AES-128-ECB + `base64(JSON)` 指纹 | A（独立，注册全关）|
| `webapp.twtc114.com` | `index-evr9lkXm.js` | v5.11.56 | `/front-api/` | 同上 | A |
| `webapp.cxedy.com` | `index-BBsGuWxI.js` | v1.1.4 | `/apid/`（44 接口） | RSA-1024 + AES-256-ECB + 64hex 指纹 | B |
| `webapp.ceztr.com` | `index-BBsGuWxI.js` | v1.1.4 | `/apid/` | 同上 | B |
| `webapp.fhmpy.com` | `index-D0ykRZ4W.js` | v1.1.2 | `/front/`（60 接口） | RSA-1024 + AES-256-ECB + 64hex 指纹 | C |
| `webapp.mopweb3.com` | — | — | 未知（泛解析 CDN）| — | — |
| `webapp.khx100.com` | — | — | 未知 | — | — |
| `webapp.daxiangnz.com` | — | — | 未知（另有 `admin.` 用户端 = 「管理中国」）| — | — |

**关键教训：不要相信「8 站同库」这句话。** 老号 `13800001234` 等在 cxedy 登录返回`用户不存在/密码错误`，直接证伪。

## 2. 三套前缀的探测命令

```python
# 1) 版本 hash
import re
ver = re.search(r'index-([A-Za-z0-9_-]+)\.js', html).group(1)

# 2) 前缀存在性（同一活出口，一次一个）
for pre in ["/front-api","/apid","/front","/prod-api","/api","/v1"]:
    r = s.get(host + pre + "/login/getCode", params={"mobile":"13800138000","type":"1"})
    # 200 + {"code":200,...} = 前缀对；404 = 不对
```

## 3. 密钥与指纹形状（直接拿去用）

### cxedy / fhmpy（RSA-1024 + AES-256）
```python
# bundle 里两个长 base64 串：先出现的是私钥(PKCS#8, MIICdgIB...), 后出现的是公钥(MIGfMA0G...)
PRIV = load_pem_private_key(b"-----BEGIN PRIVATE KEY-----\n...")
PUB  = load_pem_public_key(b"-----BEGIN PUBLIC KEY-----\n...")

# 响应解密
raw = PRIV.decrypt(base64.b64decode(resp_header["encrypt-key"]), padding.PKCS1v15())
key = base64.b64decode(raw)              # ← 关键：再解一层，得 32 字节
plain = unpad(AES.new(key, AES.MODE_ECB).decrypt(base64.b64decode(body)), 16)
```

### 64hex 指纹（cxedy/fhmpy/ceztr）
```python
json_str = json.dumps({"deviceId":"a1b2c3d4e5f6a7b8","model":"iPhone 13","manufacturer":"Apple",
  "osType":"ios","osVersion":"17","screenWidth":390,"screenHeight":844,"platform":"ios",
  "userAgent":UA,"timeZone":-480,"hardwareConcurrency":8}, separators=(",",":"))
# → 见 SKILL.md §11 的 8 种子哈希
```

## 4. fhmpy 独有接口（v1.1.2，`/front/` 前缀，60 个）

关键几个（v5.11.56 没有）：
```
/front/member/subordinate          下级列表
/front/team/teamSubordinate        团队下级
/front/team/teamInfo               团队统计
/front/team/levelConfig            层级配置
/front/yuebao/getInviteList        邀请记录
/front/yuebao/getOrderList / getRevenue / receiveCapital/{id}
/front/red/getLast / getRedList / getEnvelopeConfig   红包
/front/back/shares/sign / sell / checkSign / getOrderList   股权签约
/front/meeting/getList / config / signin / receive
/front/member/wallet/getInfo / transferWallet
/front/memberBalanceChange/list
```

## 5. 注册字段与错误阶梯（三套一致）

```
username, password, rePassword, paypassword, code, imgCode, uuid, clientId, areaCode, promotionCode
```

真实阶梯（fhmpy v1.1.2 实测）：
```
缺 paypassword      → {"code":500,"msg":"支付密码"}
payPassword/pay_pwd → 同上报"支付密码"（说明字段名没对上）
paypassword(小写)   → {"code":500,"msg":"邀请码不能为空"}
加 promotionCode=100001 → {"code":500,"msg":"非法请求"}
```

`promotionCode` 从页面 prop `invite` 传入，而 `invite` 来自 URL `?type=2&code=XXXXXXXX`。

## 6. 邀请码封堵实测

| 候选 | 结果 |
|---|---|
| `24855808`（twtc114 bundle 硬编码） | fhmpy `非法请求` |
| `1,2,9,89,889,10,11,18,98` | `邀请码错误！` |
| `100000..100005` | `邀请码错误！` |
| `888888,666666,123456,2025,2026` | `邀请码错误！` |
| cxedy 同批 | 同 |

## 7. 客服面（michat）

客服配置明文来自 `/<prefix>/customer/config/list`（**免鉴权**）：
```
cxedy/ceztr: 在线客服 https://chat.manzsh.com/AI/AI.html
             暖聊官方群聊 8257604.cn
             畅言官方群聊 https://mjmxn.ypxsgjs.com/rTRsNsnw/...
```

`chat.manzsh.com/AI/AI.html` → `_MICHAT("cptid","adc85885740fc61b1f")` + `_MICHAT("host","emdalk.miyunchuanmei.cn")`。
`POST /api/chat/init {"cptid":...}` → 200，`visitorid/accountid=164758/coname=甄珍`。
`POST /api/chat/start` → `{"error_code":1020,"description":"block_error"}`，**43 个不同出口全部一致**。

## 8. 失败收口

外部路径已穷尽：3 套后端逆向完、加密全解、109 个接口全 enumerable、注册字段全对、客服/推广图/搜索引擎/枚举全死。
唯一缺口是**一个有效 8 位 `promotionCode`**。
